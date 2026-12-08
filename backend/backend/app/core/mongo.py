"""MongoDB client, indexes, and multi-document transactions.

One process-wide client (connection pool). Request handlers share it.
Transactions run only when the deployment is a replica set or Atlas
(mongodb+srv). A standalone local mongod still enforces unique indexes;
multi-document writes then run sequentially.
"""

from __future__ import annotations

import logging
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar

from pymongo import ASCENDING, DESCENDING, MongoClient
from pymongo.collection import Collection
from pymongo.errors import OperationFailure

from app.core.config import settings

logger = logging.getLogger(__name__)

_client: MongoClient | None = None
_db = None
_transactions_enabled = False
_session_ctx: ContextVar = ContextVar("mongo_session", default=None)

USERS = "users"
ORGANIZATIONS = "organizations"
MEMBERSHIPS = "memberships"
AUTH_TOKENS = "auth_tokens"
TRADE_PACKS = "trade_packs"
TRADES = "trades"
AUDIT_EVENTS = "audit_events"
PACK_SHARES = "pack_shares"


def session_kwargs() -> dict:
    session = _session_ctx.get()
    if session is None:
        return {}
    return {"session": session}


def collection(name: str) -> Collection:
    if _db is None:
        raise RuntimeError("MongoDB is not connected. Call init_mongo() at startup.")
    return _db[name]


def ping() -> None:
    if _client is None:
        raise RuntimeError("MongoDB is not connected")
    _client.admin.command("ping")


def init_mongo() -> None:
    global _client, _db, _transactions_enabled
    if _client is not None:
        return

    _client = MongoClient(
        settings.mongodb_uri,
        tz_aware=True,
        appname="tradedoc-api",
        serverSelectionTimeoutMS=15000,
        connectTimeoutMS=15000,
        maxPoolSize=50,
        retryWrites=True,
        uuidRepresentation="standard",
    )
    _db = _client[settings.mongodb_database]
    ping()
    hello = _client.admin.command("hello")
    _transactions_enabled = bool(hello.get("setName") or hello.get("msg") == "isdbgrid")
    _ensure_schema()
    logger.info(
        "MongoDB connected db=%s transactions=%s",
        settings.mongodb_database,
        _transactions_enabled,
    )


def close_mongo() -> None:
    global _client, _db
    if _client is not None:
        _client.close()
    _client = None
    _db = None


@contextmanager
def transaction() -> Iterator[None]:
    """Commit multi-document work together when the server supports it."""
    if not _transactions_enabled or _client is None:
        yield
        return

    with _client.start_session() as session:
        try:
            session.start_transaction()
        except OperationFailure as exc:
            # Standalone servers reject transactions (code 20).
            if exc.code == 20:
                yield
                return
            raise
        token = _session_ctx.set(session)
        try:
            yield
        except Exception:
            session.abort_transaction()
            raise
        else:
            session.commit_transaction()
        finally:
            _session_ctx.reset(token)


def _ensure_schema() -> None:
    assert _db is not None
    specs: list[tuple[str, dict]] = [
        (USERS, _object_schema(["_id", "email", "password_hash", "full_name", "is_active", "created_at"])),
        (ORGANIZATIONS, _object_schema(["_id", "name", "slug", "created_at"])),
        (MEMBERSHIPS, _object_schema(["_id", "user_id", "organization_id", "role", "created_at"])),
        (AUTH_TOKENS, _object_schema(["_id", "kind", "user_id", "token_hash", "expires_at", "created_at"])),
        (
            TRADE_PACKS,
            _object_schema(
                ["_id", "organization_id", "filename", "sha256", "status", "created_at", "updated_at"]
            ),
        ),
        (
            TRADES,
            _object_schema(
                ["_id", "organization_id", "name", "created_by_user_id", "status", "created_at", "updated_at"]
            ),
        ),
        (AUDIT_EVENTS, _object_schema(["_id", "action", "entity_type", "created_at"])),
        (
            PACK_SHARES,
            _object_schema(
                [
                    "_id",
                    "pack_id",
                    "organization_id",
                    "token_hash",
                    "created_by_user_id",
                    "expires_at",
                    "created_at",
                ]
            ),
        ),
    ]
    existing = set(_db.list_collection_names())
    for name, validator in specs:
        try:
            if name not in existing:
                _db.create_collection(name, validator=validator, validationLevel="moderate")
            else:
                _db.command("collMod", name, validator=validator, validationLevel="moderate")
        except OperationFailure as exc:
            logger.warning("Collection validator skipped for %s: %s", name, exc)

    _db[USERS].create_index("email", unique=True, name="users_email_unique")
    _db[ORGANIZATIONS].create_index("slug", unique=True, name="organizations_slug_unique")
    _db[MEMBERSHIPS].create_index(
        [("user_id", ASCENDING), ("organization_id", ASCENDING)],
        unique=True,
        name="memberships_user_org_unique",
    )
    _db[MEMBERSHIPS].create_index("organization_id", name="memberships_org")
    _db[MEMBERSHIPS].create_index("user_id", name="memberships_user")
    _db[AUTH_TOKENS].create_index("token_hash", unique=True, name="auth_tokens_hash_unique")
    _db[AUTH_TOKENS].create_index("expires_at", expireAfterSeconds=0, name="auth_tokens_ttl")
    _db[AUTH_TOKENS].create_index(
        [("user_id", ASCENDING), ("kind", ASCENDING), ("created_at", DESCENDING)],
        name="auth_tokens_user_kind",
    )
    _db[TRADE_PACKS].create_index(
        [("organization_id", ASCENDING), ("created_at", DESCENDING)],
        name="trade_packs_org_created",
    )
    _db[TRADE_PACKS].create_index(
        [("organization_id", ASCENDING), ("trade_id", ASCENDING), ("created_at", DESCENDING)],
        name="trade_packs_org_trade",
    )
    _db[TRADE_PACKS].create_index("sha256", name="trade_packs_sha256")
    _db[TRADES].create_index(
        [("organization_id", ASCENDING), ("created_at", DESCENDING)],
        name="trades_org_created",
    )
    _db[TRADES].create_index(
        [("organization_id", ASCENDING), ("created_by_user_id", ASCENDING)],
        name="trades_org_creator",
    )
    _db[TRADES].create_index(
        [("organization_id", ASCENDING), ("assignee_ids", ASCENDING)],
        name="trades_org_assignees",
    )
    _db[AUDIT_EVENTS].create_index(
        [("organization_id", ASCENDING), ("created_at", DESCENDING)],
        name="audit_org_created",
    )
    _db[PACK_SHARES].create_index("token_hash", unique=True, name="pack_shares_token_unique")
    _db[PACK_SHARES].create_index(
        [("pack_id", ASCENDING), ("created_at", DESCENDING)],
        name="pack_shares_pack_created",
    )
    _db[PACK_SHARES].create_index(
        [("organization_id", ASCENDING), ("created_at", DESCENDING)],
        name="pack_shares_org_created",
    )
    _db[PACK_SHARES].create_index("expires_at", name="pack_shares_expires")


def _object_schema(required: list[str]) -> dict:
    return {
        "$jsonSchema": {
            "bsonType": "object",
            "required": required,
            "additionalProperties": True,
        }
    }
