"""End-to-End Bilateral Bank-to-Bank Workflow Integration Tests."""

from __future__ import annotations

import secrets
import dotenv
dotenv.load_dotenv()
import pytest
from fastapi.testclient import TestClient

from app.main import app


def test_full_bilateral_bank_invite_and_security_gate():
    suffix = secrets.token_hex(4)
    buyer_bic = f"CITI{suffix.upper()}XXX"
    seller_bic = f"SCBL{suffix.upper()}XXX"
    rogue_bic = f"ROGU{suffix.upper()}XXX"

    with TestClient(app) as client:
        # 1. Register Issuing Bank (Buyer's Bank)
        buyer_email = f"buyer_{suffix}@citi.example.com"
        r_buyer = client.post(
            "/api/v1/auth/register",
            json={
                "full_name": "John Buyer Banker",
                "email": buyer_email,
                "organization_name": f"Citibank New York {suffix}",
                "password": "Password123!",
                "swift_bic": buyer_bic,
                "bank_code": f"BNK-CITI-{suffix}",
            },
        )
        assert r_buyer.status_code in {200, 201}, r_buyer.text
        buyer_token = r_buyer.json()["access_token"]
        buyer_headers = {"Authorization": f"Bearer {buyer_token}"}

        # 2. Register Advising Bank (Seller's Bank)
        seller_email = f"seller_{suffix}@sc.example.com"
        r_seller = client.post(
            "/api/v1/auth/register",
            json={
                "full_name": "Alice Seller Banker",
                "email": seller_email,
                "organization_name": f"Standard Chartered Singapore {suffix}",
                "password": "Password123!",
                "swift_bic": seller_bic,
                "bank_code": f"BNK-SCBL-{suffix}",
            },
        )
        assert r_seller.status_code in {200, 201}, r_seller.text
        seller_token = r_seller.json()["access_token"]
        seller_headers = {"Authorization": f"Bearer {seller_token}"}

        # 3. Register Rogue Bank (Unauthorized 3rd Party)
        rogue_email = f"rogue_{suffix}@intruder.example.com"
        r_rogue = client.post(
            "/api/v1/auth/register",
            json={
                "full_name": "Rogue Attacker",
                "email": rogue_email,
                "organization_name": f"Rogue Bank International {suffix}",
                "password": "Password123!",
                "swift_bic": rogue_bic,
                "bank_code": f"BNK-ROGU-{suffix}",
            },
        )
        assert r_rogue.status_code in {200, 201}, r_rogue.text
        rogue_token = r_rogue.json()["access_token"]
        rogue_headers = {"Authorization": f"Bearer {rogue_token}"}

        # 4. Bank 1 queries Bank Directory
        r_dir = client.get("/api/v1/orgs/bank-directory", headers=buyer_headers)
        assert r_dir.status_code == 200
        directory = r_dir.json()
        seller_entry = next((b for b in directory if b.get("swift_bic") == seller_bic), None)
        assert seller_entry is not None

        # 5. Bank 1 creates a trade
        r_trade = client.post(
            "/api/v1/trades",
            headers=buyer_headers,
            json={"name": f"Electronics Bilateral Presentation {suffix}", "domain": "electronics"},
        )
        assert r_trade.status_code == 201
        trade_id = r_trade.json()["id"]

        # 6. Bank 1 invites Bank 2 using its SWIFT BIC
        r_inv = client.post(
            f"/api/v1/trades/{trade_id}/invite-seller-bank",
            headers=buyer_headers,
            json={
                "recipient_email": seller_email,
                "recipient_bic": seller_bic,
                "target_org_id": seller_entry["id"],
                "recipient_org_name": seller_entry["name"],
                "note": "Documentary presentation under LC 2026-001",
            },
        )
        assert r_inv.status_code == 200, r_inv.text
        inv_data = r_inv.json()
        assert inv_data["target_bank_bic"] == seller_bic
        invite_token = inv_data["invite_token"]

        # 7. Bank 2 queries Incoming Invitations
        r_incoming = client.get("/api/v1/trades/incoming-invites", headers=seller_headers)
        assert r_incoming.status_code == 200
        incoming_list = r_incoming.json()
        matching_invite = next((inv for inv in incoming_list if inv["trade_id"] == trade_id), None)
        assert matching_invite is not None
        assert matching_invite["issuing_bank_bic"] == buyer_bic

        # 8. Rogue Bank queries Incoming Invitations (Should NOT see the invite)
        r_rogue_incoming = client.get("/api/v1/trades/incoming-invites", headers=rogue_headers)
        assert r_rogue_incoming.status_code == 200
        assert not any(inv["trade_id"] == trade_id for inv in r_rogue_incoming.json())

        # 9. Security Gate Test: Rogue Bank attempts in-app accept
        r_rogue_accept = client.post(f"/api/v1/trades/{trade_id}/accept-invite", headers=rogue_headers)
        assert r_rogue_accept.status_code == 403
        assert "Security Violation" in r_rogue_accept.json()["detail"]

        # 10. Security Gate Test: Rogue Bank attempts join-by-invite with token
        r_rogue_join = client.post(
            "/api/v1/trades/join-by-invite",
            headers=rogue_headers,
            json={"token": invite_token},
        )
        assert r_rogue_join.status_code == 403
        assert "Security Violation" in r_rogue_join.json()["detail"]

        # 11. Legitimate Bank 2 accepts the invitation in-app
        r_seller_accept = client.post(f"/api/v1/trades/{trade_id}/accept-invite", headers=seller_headers)
        assert r_seller_accept.status_code == 200, r_seller_accept.text
        accepted_trade = r_seller_accept.json()
        assert accepted_trade["advising_bank_org_id"] == seller_entry["id"]

        # 12. Both banks can now access the trade detail
        r_buyer_view = client.get(f"/api/v1/trades/{trade_id}", headers=buyer_headers)
        assert r_buyer_view.status_code == 200
        assert r_buyer_view.json()["user_bank_party"] == "buyer"

        r_seller_view = client.get(f"/api/v1/trades/{trade_id}", headers=seller_headers)
        assert r_seller_view.status_code == 200
        assert r_seller_view.json()["user_bank_party"] == "seller"
