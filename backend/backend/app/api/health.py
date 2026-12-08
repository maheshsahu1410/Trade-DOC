from fastapi import APIRouter, Depends, HTTPException
from pymongo.errors import PyMongoError

from app.core.db import get_db
from app.core.store import Store

router = APIRouter()


@router.get("/health")
def health(store: Store = Depends(get_db)):
    try:
        store.ping()
    except (PyMongoError, RuntimeError) as exc:
        raise HTTPException(503, "database unavailable") from exc
    return {"status": "ok", "service": "lc-ocr-api", "database": "mongodb"}
