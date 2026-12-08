"""Pack share token hashing + expiry helpers."""

from datetime import datetime, timedelta, timezone

from app.core.security import hash_token, is_expired, new_raw_token
from app.models.entities import PackShare


def test_share_token_hashed_not_stored_raw():
    raw = new_raw_token(16)
    h = hash_token(raw)
    assert h != raw
    assert len(h) == 64
    assert hash_token(raw) == h


def test_pack_share_expiry_flag():
    share = PackShare(
        pack_id="p1",
        organization_id="o1",
        token_hash=hash_token("abc"),
        created_by_user_id="u1",
        expires_at=datetime.now(timezone.utc) - timedelta(hours=1),
    )
    assert is_expired(share.expires_at) is True
    share.expires_at = datetime.now(timezone.utc) + timedelta(days=1)
    assert is_expired(share.expires_at) is False
