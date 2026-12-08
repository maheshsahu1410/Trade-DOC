"""Persistence operations against MongoDB collections."""

from __future__ import annotations

from datetime import datetime
import re

from pymongo import DESCENDING
from pymongo.errors import DuplicateKeyError

from app.core import mongo
from app.models.entities import (
    TOKEN_EMAIL_VERIFICATION,
    TOKEN_REFRESH,
    AuditEvent,
    AuthToken,
    Membership,
    Organization,
    PackShare,
    Trade,
    TradePack,
    User,
    utcnow,
)

__all__ = ["DuplicateKeyError", "Store"]


class Store:
    def ping(self) -> None:
        mongo.ping()

    def get_user(self, user_id: str | None) -> User | None:
        if not user_id:
            return None
        doc = mongo.collection(mongo.USERS).find_one({"_id": user_id}, **mongo.session_kwargs())
        return User.from_doc(doc) if doc else None

    def get_user_by_email(self, email: str) -> User | None:
        doc = mongo.collection(mongo.USERS).find_one({"email": email}, **mongo.session_kwargs())
        return User.from_doc(doc) if doc else None

    def insert_user(self, user: User) -> User:
        mongo.collection(mongo.USERS).insert_one(user.to_doc(), **mongo.session_kwargs())
        return user

    def save_user(self, user: User) -> None:
        mongo.collection(mongo.USERS).replace_one(
            {"_id": user.id}, user.to_doc(), **mongo.session_kwargs()
        )

    def attach_memberships(self, user: User) -> User:
        user.memberships = self.memberships_for_user(user.id)
        return user

    def get_organization(self, org_id: str) -> Organization | None:
        doc = mongo.collection(mongo.ORGANIZATIONS).find_one({"_id": org_id}, **mongo.session_kwargs())
        return Organization.from_doc(doc) if doc else None

    def get_organization_by_slug(self, slug: str) -> Organization | None:
        doc = mongo.collection(mongo.ORGANIZATIONS).find_one({"slug": slug}, **mongo.session_kwargs())
        return Organization.from_doc(doc) if doc else None

    def insert_organization(self, org: Organization) -> Organization:
        mongo.collection(mongo.ORGANIZATIONS).insert_one(org.to_doc(), **mongo.session_kwargs())
        return org

    def save_organization(self, org: Organization) -> Organization:
        mongo.collection(mongo.ORGANIZATIONS).replace_one(
            {"_id": org.id}, org.to_doc(), **mongo.session_kwargs()
        )
        return org

    def get_organization_by_bic_or_code(self, identifier: str) -> Organization | None:
        raw = (identifier or "").strip()
        if not raw:
            return None
        regex = re.compile(f"^{re.escape(raw)}$", re.IGNORECASE)
        doc = mongo.collection(mongo.ORGANIZATIONS).find_one(
            {"$or": [{"swift_bic": regex}, {"bank_code": regex}, {"_id": raw}]},
            **mongo.session_kwargs(),
        )
        return Organization.from_doc(doc) if doc else None

    def list_bank_directory(
        self,
        query: str | None = None,
        exclude_org_id: str | None = None,
    ) -> list[Organization]:
        filter_dict: dict = {}
        if exclude_org_id:
            filter_dict["_id"] = {"$ne": exclude_org_id}
        if query and query.strip():
            q = query.strip()
            regex = re.compile(re.escape(q), re.IGNORECASE)
            filter_dict["$or"] = [
                {"name": regex},
                {"swift_bic": regex},
                {"bank_code": regex},
                {"contact_email": regex},
            ]
        cursor = mongo.collection(mongo.ORGANIZATIONS).find(filter_dict, **mongo.session_kwargs()).sort("name", 1)
        return [Organization.from_doc(d) for d in cursor]

    def memberships_for_user(self, user_id: str) -> list[Membership]:
        rows = list(
            mongo.collection(mongo.MEMBERSHIPS).find({"user_id": user_id}, **mongo.session_kwargs())
        )
        if not rows:
            return []
        org_ids = list({row["organization_id"] for row in rows})
        orgs = {
            doc["_id"]: Organization.from_doc(doc)
            for doc in mongo.collection(mongo.ORGANIZATIONS).find(
                {"_id": {"$in": org_ids}}, **mongo.session_kwargs()
            )
        }
        return [
            Membership.from_doc(row, organization=orgs.get(row["organization_id"]))
            for row in rows
        ]

    def get_membership(self, user_id: str, organization_id: str) -> Membership | None:
        doc = mongo.collection(mongo.MEMBERSHIPS).find_one(
            {"user_id": user_id, "organization_id": organization_id},
            **mongo.session_kwargs(),
        )
        if not doc:
            return None
        org = self.get_organization(doc["organization_id"])
        return Membership.from_doc(doc, organization=org)

    def insert_membership(self, membership: Membership) -> Membership:
        mongo.collection(mongo.MEMBERSHIPS).insert_one(membership.to_doc(), **mongo.session_kwargs())
        return membership

    def list_org_members(self, organization_id: str) -> list[dict]:
        """Memberships for an org joined with user profile fields."""
        rows = list(
            mongo.collection(mongo.MEMBERSHIPS)
            .find({"organization_id": organization_id}, **mongo.session_kwargs())
            .sort("created_at", DESCENDING)
        )
        if not rows:
            return []
        org = self.get_organization(organization_id)
        user_ids = [row["user_id"] for row in rows]
        users = {
            doc["_id"]: User.from_doc(doc)
            for doc in mongo.collection(mongo.USERS).find(
                {"_id": {"$in": user_ids}}, **mongo.session_kwargs()
            )
        }
        out: list[dict] = []
        for row in rows:
            user = users.get(row["user_id"])
            membership = Membership.from_doc(row, organization=org)
            out.append(
                {
                    "membership_id": row["_id"],
                    "user_id": row["user_id"],
                    "role": membership.role.value,
                    "custom_role_id": membership.custom_role_id,
                    "role_label": membership.role_label,
                    "joined_at": row.get("created_at"),
                    "email": user.email if user else None,
                    "full_name": user.full_name if user else None,
                    "is_active": bool(user.is_active) if user else False,
                    "email_verified": bool(user.email_verified_at) if user else False,
                }
            )
        return out

    def clear_membership_custom_role(self, organization_id: str, custom_role_id: str) -> int:
        """Drop custom_role_id from members when a custom role is deleted."""
        result = mongo.collection(mongo.MEMBERSHIPS).update_many(
            {"organization_id": organization_id, "custom_role_id": custom_role_id},
            {"$set": {"custom_role_id": None}},
            **mongo.session_kwargs(),
        )
        return int(result.modified_count or 0)

    def insert_token(self, token: AuthToken) -> AuthToken:
        mongo.collection(mongo.AUTH_TOKENS).insert_one(token.to_doc(), **mongo.session_kwargs())
        return token

    def get_token(self, kind: str, token_hash: str) -> AuthToken | None:
        doc = mongo.collection(mongo.AUTH_TOKENS).find_one(
            {"kind": kind, "token_hash": token_hash},
            **mongo.session_kwargs(),
        )
        return AuthToken.from_doc(doc) if doc else None

    def save_token(self, token: AuthToken) -> None:
        mongo.collection(mongo.AUTH_TOKENS).replace_one(
            {"_id": token.id}, token.to_doc(), **mongo.session_kwargs()
        )

    def revoke_refresh_tokens(self, user_id: str, *, now: datetime | None = None) -> None:
        mongo.collection(mongo.AUTH_TOKENS).update_many(
            {"user_id": user_id, "kind": TOKEN_REFRESH, "revoked_at": None},
            {"$set": {"revoked_at": now or utcnow()}},
            **mongo.session_kwargs(),
        )

    def latest_unused_verification(self, user_id: str) -> AuthToken | None:
        doc = mongo.collection(mongo.AUTH_TOKENS).find_one(
            {"user_id": user_id, "kind": TOKEN_EMAIL_VERIFICATION, "used_at": None},
            sort=[("created_at", DESCENDING)],
            **mongo.session_kwargs(),
        )
        return AuthToken.from_doc(doc) if doc else None

    def get_pack(self, pack_id: str) -> TradePack | None:
        doc = mongo.collection(mongo.TRADE_PACKS).find_one({"_id": pack_id}, **mongo.session_kwargs())
        return TradePack.from_doc(doc) if doc else None

    def list_packs(self, organization_id: str) -> list[TradePack]:
        cursor = (
            mongo.collection(mongo.TRADE_PACKS)
            .find(
                {"organization_id": organization_id},
                {"pages": 0, "fields": 0},
                **mongo.session_kwargs(),
            )
            .sort("created_at", DESCENDING)
        )
        return [TradePack.from_doc(doc) for doc in cursor]

    def list_packs_by_deal(self, organization_id: str, deal_id: str) -> list[TradePack]:
        cursor = mongo.collection(mongo.TRADE_PACKS).find(
            {"organization_id": organization_id, "deal_id": deal_id},
            **mongo.session_kwargs(),
        )
        return [TradePack.from_doc(doc) for doc in cursor]

    def list_packs_by_trade(self, organization_id: str, trade_id: str) -> list[TradePack]:
        trade = self.get_trade(trade_id)
        org_ids = [organization_id]
        if trade:
            if trade.organization_id:
                org_ids.append(trade.organization_id)
            if trade.advising_bank_org_id:
                org_ids.append(trade.advising_bank_org_id)
            org_ids = list(dict.fromkeys(org_ids))
        cursor = (
            mongo.collection(mongo.TRADE_PACKS)
            .find(
                {"trade_id": trade_id, "organization_id": {"$in": org_ids}},
                {"pages.ocr_text": 0},
                **mongo.session_kwargs(),
            )
            .sort("created_at", DESCENDING)
        )
        return [TradePack.from_doc(doc) for doc in cursor]

    def get_trade(self, trade_id: str) -> Trade | None:
        doc = mongo.collection(mongo.TRADES).find_one({"_id": trade_id}, **mongo.session_kwargs())
        return Trade.from_doc(doc) if doc else None

    def get_trade_by_invite(self, token: str) -> Trade | None:
        doc = mongo.collection(mongo.TRADES).find_one(
            {"counterparty_invite_token": token}, **mongo.session_kwargs()
        )
        return Trade.from_doc(doc) if doc else None

    def list_incoming_trade_invites(
        self,
        *,
        organization: Organization,
        user_email: str,
    ) -> list[Trade]:
        """Find pending trade invitations targeted to this bank organization or user."""
        email_clean = (user_email or "").strip().lower()
        or_clauses: list[dict] = [{"target_advising_bank_org_id": organization.id}]

        bics = [b.upper() for b in [organization.swift_bic, organization.bank_code] if b]
        if bics:
            regex_list = [re.compile(f"^{re.escape(b)}$", re.IGNORECASE) for b in bics]
            or_clauses.append({"target_advising_bank_bic": {"$in": regex_list}})

        if email_clean:
            or_clauses.append({"counterparty_invite_email": email_clean})

        query = {
            "advising_bank_org_id": None,
            "organization_id": {"$ne": organization.id},
            "$or": or_clauses,
        }
        cursor = (
            mongo.collection(mongo.TRADES)
            .find(query, **mongo.session_kwargs())
            .sort("updated_at", DESCENDING)
        )
        return [Trade.from_doc(doc) for doc in cursor]

    def list_trades_visible(
        self,
        *,
        organization_id: str,
        user_id: str,
        see_all: bool,
    ) -> list[Trade]:
        org_filter = {
            "$or": [
                {"organization_id": organization_id},
                {"advising_bank_org_id": organization_id},
            ]
        }
        if see_all:
            query = org_filter
        else:
            query = {
                "$and": [
                    org_filter,
                    {
                        "$or": [
                            {"created_by_user_id": user_id},
                            {"assignee_ids": user_id},
                            {"advising_bank_org_id": organization_id},
                        ]
                    },
                ]
            }
        cursor = (
            mongo.collection(mongo.TRADES)
            .find(query, **mongo.session_kwargs())
            .sort("created_at", DESCENDING)
        )
        return [Trade.from_doc(doc) for doc in cursor]


    def insert_trade(self, trade: Trade) -> Trade:
        now = utcnow()
        trade.created_at = trade.created_at or now
        trade.updated_at = now
        mongo.collection(mongo.TRADES).insert_one(trade.to_doc(), **mongo.session_kwargs())
        return trade

    def save_trade(self, trade: Trade) -> Trade:
        trade.updated_at = utcnow()
        mongo.collection(mongo.TRADES).replace_one(
            {"_id": trade.id}, trade.to_doc(), **mongo.session_kwargs()
        )
        return trade

    def delete_trade(self, trade_id: str, organization_id: str) -> list[str]:
        """Delete trade and its packs. Returns deleted pack ids."""
        packs = self.list_packs_by_trade(organization_id, trade_id)
        pack_ids = [p.id for p in packs]
        for pack_id in pack_ids:
            self.delete_pack(pack_id)
        mongo.collection(mongo.TRADES).delete_one(
            {"_id": trade_id, "organization_id": organization_id},
            **mongo.session_kwargs(),
        )
        return pack_ids

    def insert_pack(self, pack: TradePack) -> TradePack:
        now = utcnow()
        pack.created_at = pack.created_at or now
        pack.updated_at = now
        mongo.collection(mongo.TRADE_PACKS).insert_one(pack.to_doc(), **mongo.session_kwargs())
        return pack

    def save_pack(self, pack: TradePack) -> TradePack:
        pack.updated_at = utcnow()
        mongo.collection(mongo.TRADE_PACKS).replace_one(
            {"_id": pack.id}, pack.to_doc(), upsert=True, **mongo.session_kwargs()
        )
        return pack

    def delete_pack(self, pack_id: str) -> None:
        mongo.collection(mongo.TRADE_PACKS).delete_one({"_id": pack_id}, **mongo.session_kwargs())

    def add_audit(
        self,
        *,
        action: str,
        entity_type: str,
        entity_id: str | None = None,
        organization_id: str | None = None,
        actor_user_id: str | None = None,
        meta: dict | None = None,
    ) -> None:
        event = AuditEvent(
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            organization_id=organization_id,
            actor_user_id=actor_user_id,
            meta=meta,
        )
        mongo.collection(mongo.AUDIT_EVENTS).insert_one(event.to_doc(), **mongo.session_kwargs())

    def insert_pack_share(self, share: PackShare) -> PackShare:
        mongo.collection(mongo.PACK_SHARES).insert_one(share.to_doc(), **mongo.session_kwargs())
        return share

    def save_pack_share(self, share: PackShare) -> PackShare:
        mongo.collection(mongo.PACK_SHARES).replace_one(
            {"_id": share.id}, share.to_doc(), **mongo.session_kwargs()
        )
        return share

    def get_pack_share(self, share_id: str) -> PackShare | None:
        doc = mongo.collection(mongo.PACK_SHARES).find_one({"_id": share_id}, **mongo.session_kwargs())
        return PackShare.from_doc(doc) if doc else None

    def get_pack_share_by_token_hash(self, token_hash: str) -> PackShare | None:
        doc = mongo.collection(mongo.PACK_SHARES).find_one(
            {"token_hash": token_hash}, **mongo.session_kwargs()
        )
        return PackShare.from_doc(doc) if doc else None

    def list_pack_shares(self, organization_id: str, pack_id: str) -> list[PackShare]:
        cursor = (
            mongo.collection(mongo.PACK_SHARES)
            .find(
                {"organization_id": organization_id, "pack_id": pack_id},
                **mongo.session_kwargs(),
            )
            .sort("created_at", DESCENDING)
        )
        return [PackShare.from_doc(doc) for doc in cursor]

    def get_pack_by_sha256(self, sha256: str) -> TradePack | None:
        doc = mongo.collection(mongo.TRADE_PACKS).find_one(
            {"sha256": sha256},
            {"pages": 0, "fields": 0},
            **mongo.session_kwargs(),
        )
        return TradePack.from_doc(doc) if doc else None
