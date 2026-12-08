"""Database lifecycle. The API talks to MongoDB through Store."""

from collections.abc import Generator

from pymongo.errors import PyMongoError

from app.core.mongo import close_mongo, init_mongo
from app.core.store import Store


def init_db() -> None:
    try:
        init_mongo()
    except PyMongoError as exc:
        raise RuntimeError(
            "Could not connect to MongoDB. Set MONGODB_URI (Atlas or mongodb://localhost:27017)."
        ) from exc


def close_db() -> None:
    close_mongo()


def get_db() -> Generator[Store, None, None]:
    yield Store()
