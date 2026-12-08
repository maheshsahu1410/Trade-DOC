"""Unit tests for Bilateral Trade Finance workflow and Two-Bank Access Model."""

from __future__ import annotations

from types import SimpleNamespace
from datetime import datetime, timezone

from app.models.entities import OrgRole, Trade, TradeStatus, PackStatus
from app.api.trades import _can_access_trade


def test_two_bank_trade_access():
    buyer_org_id = "org-buyer-bank"
    seller_org_id = "org-seller-bank"
    stranger_org_id = "org-stranger-bank"

    trade = Trade(
        name="Import LC 2026-001",
        organization_id=buyer_org_id,
        created_by_user_id="user-buyer-1",
        advising_bank_org_id=seller_org_id,
    )

    buyer_ctx = SimpleNamespace(
        organization_id=buyer_org_id,
        user=SimpleNamespace(id="user-buyer-1"),
        role=OrgRole.admin,
        membership=SimpleNamespace(organization=None),
    )
    seller_ctx = SimpleNamespace(
        organization_id=seller_org_id,
        user=SimpleNamespace(id="user-seller-1"),
        role=OrgRole.operator,
        membership=SimpleNamespace(organization=None),
    )
    stranger_ctx = SimpleNamespace(
        organization_id=stranger_org_id,
        user=SimpleNamespace(id="user-stranger"),
        role=OrgRole.admin,
        membership=SimpleNamespace(organization=None),
    )

    # Buyer bank and Seller bank both have access
    assert _can_access_trade(buyer_ctx, trade) is True
    assert _can_access_trade(seller_ctx, trade) is True

    # Unconnected third party bank does not have access
    assert _can_access_trade(stranger_ctx, trade) is False


def test_dual_bank_approval_status_progression():
    trade = Trade(
        name="Rice Export LC",
        organization_id="org-buyer",
        created_by_user_id="u-buyer",
        advising_bank_org_id="org-seller",
    )

    now = datetime.now(timezone.utc)

    # Initially draft
    assert trade.status == TradeStatus.draft

    # Buyer approves first
    trade.buyer_approved_at = now
    trade.buyer_approved_by_user_id = "u-buyer"
    # Status progression check
    if trade.buyer_approved_at and (not trade.advising_bank_org_id or trade.seller_approved_at):
        trade.status = TradeStatus.approved
    elif trade.buyer_approved_at:
        trade.status = TradeStatus.buyer_approved
    assert trade.status == TradeStatus.buyer_approved

    # Seller approves next
    trade.seller_approved_at = now
    trade.seller_approved_by_user_id = "u-seller"
    if trade.buyer_approved_at and (not trade.advising_bank_org_id or trade.seller_approved_at):
        trade.status = TradeStatus.approved
    assert trade.status == TradeStatus.approved


def test_attestation_gating_unacknowledged_hard_mismatch():
    trade = Trade(
        name="Steel Coil Trade",
        organization_id="org-buyer",
        created_by_user_id="u-buyer",
        advising_bank_org_id="org-seller",
        buyer_approved_at=datetime.now(timezone.utc),
        seller_approved_at=datetime.now(timezone.utc),
        discrepancies=[
            {
                "code": "HARD_MISMATCH",
                "field": "amount",
                "acknowledged_by_buyer": True,
                "acknowledged_by_seller": False,  # Not yet acknowledged by seller bank!
            }
        ],
    )

    unack_hard = [
        d
        for d in trade.discrepancies
        if d.get("code") == "HARD_MISMATCH"
        and not (d.get("acknowledged_by_buyer") and d.get("acknowledged_by_seller"))
    ]
    # Gate condition triggers block
    assert len(unack_hard) == 1

    # Once seller also acknowledges
    trade.discrepancies[0]["acknowledged_by_seller"] = True
    unack_hard_resolved = [
        d
        for d in trade.discrepancies
        if d.get("code") == "HARD_MISMATCH"
        and not (d.get("acknowledged_by_buyer") and d.get("acknowledged_by_seller"))
    ]
    assert len(unack_hard_resolved) == 0


def test_attestation_gating_unilateral_approval_blocked():
    # Advising bank is connected, but only buyer approved
    trade = Trade(
        name="Electronics Bilateral",
        organization_id="org-buyer",
        created_by_user_id="u-buyer",
        advising_bank_org_id="org-seller",
        buyer_approved_at=datetime.now(timezone.utc),
        seller_approved_at=None,  # Seller has not approved
    )

    mutual_approved = bool(
        not trade.advising_bank_org_id or (trade.buyer_approved_at and trade.seller_approved_at)
    )
    assert mutual_approved is False

    # Once seller approves as well
    trade.seller_approved_at = datetime.now(timezone.utc)
    mutual_approved_now = bool(
        not trade.advising_bank_org_id or (trade.buyer_approved_at and trade.seller_approved_at)
    )
    assert mutual_approved_now is True


def test_targeted_bank_bic_security_verification():
    from app.models.entities import Organization

    # Trade targeted specifically to Standard Chartered Singapore
    target_bic = "SCBLSGSGXXX"
    trade = Trade(
        name="Singapore-London Electronic LC",
        organization_id="org-buyer-bank",
        created_by_user_id="u-buyer-1",
        target_advising_bank_bic=target_bic,
        target_advising_bank_name="Standard Chartered Bank (Singapore)",
    )

    # Legitimate bank with matching SWIFT BIC
    scb_org = Organization(
        name="Standard Chartered Singapore",
        slug="scb-sg",
        id="org-scb",
        swift_bic="SCBLSGSGXXX",
        bank_code="BNK-SCB-01",
    )

    # Intruder bank with different SWIFT BIC
    intruder_org = Organization(
        name="Rogue Bank Corp",
        slug="rogue-bank",
        id="org-rogue",
        swift_bic="ROGUUS33XXX",
        bank_code="BNK-ROG-99",
    )

    def verify_bank_authorization(user_org: Organization, target_trade: Trade) -> bool:
        if target_trade.target_advising_bank_org_id and target_trade.target_advising_bank_org_id != user_org.id:
            return False
        if target_trade.target_advising_bank_bic:
            user_bics = {b.upper() for b in [user_org.swift_bic, user_org.bank_code] if b}
            if target_trade.target_advising_bank_bic.upper() not in user_bics:
                return False
        return True

    # Legitimate bank passes security verification
    assert verify_bank_authorization(scb_org, trade) is True

    # Rogue bank is rejected by security gating
    assert verify_bank_authorization(intruder_org, trade) is False


def test_organization_and_trade_bank_identifiers_persistence():
    from app.models.entities import Organization

    org = Organization(
        name="Citibank N.A. London",
        slug="citi-london",
        id="org-citi-lon",
        swift_bic="CITIGB2LXXX",
        bank_code="BNK-CITI-LON-01",
        branch_name="Canary Wharf Branch",
        contact_email="trade.ops@citi.com",
    )
    doc = org.to_doc()
    assert doc["swift_bic"] == "CITIGB2LXXX"
    assert doc["bank_code"] == "BNK-CITI-LON-01"
    assert doc["branch_name"] == "Canary Wharf Branch"

    rehydrated = Organization.from_doc(doc)
    assert rehydrated.swift_bic == "CITIGB2LXXX"
    assert rehydrated.bank_code == "BNK-CITI-LON-01"
    assert rehydrated.branch_name == "Canary Wharf Branch"

    trade = Trade(
        name="Machinery LC Trade",
        organization_id=org.id,
        created_by_user_id="u-1",
        target_advising_bank_bic="BARCGB22XXX",
        target_advising_bank_org_id="org-barclays",
        target_advising_bank_name="Barclays Bank UK",
        issuing_bank_name=org.name,
        issuing_bank_bic=org.swift_bic,
    )
    trade_doc = trade.to_doc()
    assert trade_doc["target_advising_bank_bic"] == "BARCGB22XXX"
    assert trade_doc["target_advising_bank_org_id"] == "org-barclays"
    assert trade_doc["issuing_bank_bic"] == "CITIGB2LXXX"

    rehydrated_trade = Trade.from_doc(trade_doc)
    assert rehydrated_trade.target_advising_bank_bic == "BARCGB22XXX"
    assert rehydrated_trade.target_advising_bank_org_id == "org-barclays"
    assert rehydrated_trade.issuing_bank_bic == "CITIGB2LXXX"


def test_live_compare_objects_evaluation():
    from app.models.entities import TradePack, ExtractedField
    from app.api.trades import get_trade_live_compare

    buyer_org_id = "org-citi"
    seller_org_id = "org-scb"

    trade = Trade(
        name="Electronics LC Trade",
        organization_id=buyer_org_id,
        created_by_user_id="u-buyer",
        advising_bank_org_id=seller_org_id,
        issuing_bank_name="Citibank New York",
        advising_bank_name="Standard Chartered Singapore",
    )

    seller_pack = TradePack(
        organization_id=seller_org_id,
        trade_id=trade.id,
        filename="seller_invoice.pdf",
        party="seller",
        declared_doc_type="commercial_invoice",
        fields=[
            ExtractedField(pack_id="p-seller", key="total_amount", value="150,000.00 USD"),
            ExtractedField(pack_id="p-seller", key="currency", value="USD"),
            ExtractedField(pack_id="p-seller", key="invoice_number", value="INV-2026-991"),
            ExtractedField(pack_id="p-seller", key="gross_weight", value="10,000 KG"),
        ],
    )

    buyer_pack = TradePack(
        organization_id=buyer_org_id,
        trade_id=trade.id,
        filename="buyer_copy.pdf",
        party="buyer",
        declared_doc_type="commercial_invoice",
        fields=[
            ExtractedField(pack_id="p-buyer", key="total_amount", value="150000.00"),
            ExtractedField(pack_id="p-buyer", key="currency", value="USD"),
            ExtractedField(pack_id="p-buyer", key="invoice_number", value="INV-2026-991"),
            ExtractedField(pack_id="p-buyer", key="gross_weight", value="10,400 KG"),
        ],
    )

    class MockStore:
        def get_trade(self, tid):
            return trade if tid == trade.id else None

        def list_packs_by_trade(self, org_id, tid):
            return [seller_pack, buyer_pack]

    buyer_ctx = SimpleNamespace(
        organization_id=buyer_org_id,
        user=SimpleNamespace(id="u-buyer"),
        role=OrgRole.admin,
        membership=SimpleNamespace(organization=None),
    )

    resp = get_trade_live_compare(trade.id, ctx=buyer_ctx, store=MockStore())
    assert resp.trade_id == trade.id
    assert len(resp.seller_docs) == 1
    assert len(resp.buyer_docs) == 1

    amt_obj = next(o for o in resp.objects if o.field_key == "total_amount")
    assert amt_obj.status == "match"

    cur_obj = next(o for o in resp.objects if o.field_key == "currency")
    assert cur_obj.status == "match"

    wt_obj = next(o for o in resp.objects if o.field_key == "gross_weight")
    assert wt_obj.status == "tolerance"


def test_discrepancy_acknowledge_reject_and_reset():
    from app.api.trades import DiscrepancyAcknowledge, acknowledge_discrepancy
    from app.models.entities import OrgRole, Trade
    from types import SimpleNamespace

    disc_id = "disc-101"
    trade = Trade(
        name="Auto Components Bilateral Trade",
        organization_id="org-buyer",
        created_by_user_id="u-buyer",
        advising_bank_org_id="org-seller",
        discrepancies=[
            {
                "id": disc_id,
                "code": "HARD_MISMATCH",
                "field": "invoice_number",
                "message": "Invoice mismatch",
                "acknowledged_by_buyer": False,
                "acknowledged_by_seller": False,
                "rejected_by_buyer": False,
                "rejected_by_seller": False,
                "status": "pending",
            }
        ],
    )

    class MockStore:
        def __init__(self):
            self.saved_trade = None
            self.audits = []

        def get_trade(self, tid):
            return trade

        def save_trade(self, t):
            self.saved_trade = t

        def add_audit(self, **kwargs):
            self.audits.append(kwargs)

        def list_packs_by_trade(self, org_id, tid):
            return []

        def get_user(self, uid):
            return None

    mock_store = MockStore()
    buyer_ctx = SimpleNamespace(
        organization_id="org-buyer",
        user=SimpleNamespace(id="u-buyer"),
        role=OrgRole.reviewer,
        membership=SimpleNamespace(organization=None),
    )
    seller_ctx = SimpleNamespace(
        organization_id="org-seller",
        user=SimpleNamespace(id="u-seller"),
        role=OrgRole.reviewer,
        membership=SimpleNamespace(organization=None),
    )

    # 1. Buyer Acknowledges
    acknowledge_discrepancy(
        trade_id=trade.id,
        discrepancy_id=disc_id,
        body=DiscrepancyAcknowledge(party="buyer", action="acknowledge"),
        ctx=buyer_ctx,
        store=mock_store,
    )
    d = trade.discrepancies[0]
    assert d["acknowledged_by_buyer"] is True
    assert d["rejected_by_buyer"] is False
    assert d["status"] == "partially_acknowledged"

    # 2. Buyer Rejects (overrides previous acknowledgment)
    acknowledge_discrepancy(
        trade_id=trade.id,
        discrepancy_id=disc_id,
        body=DiscrepancyAcknowledge(party="buyer", action="reject"),
        ctx=buyer_ctx,
        store=mock_store,
    )
    d = trade.discrepancies[0]
    assert d["acknowledged_by_buyer"] is False
    assert d["rejected_by_buyer"] is True
    assert d["status"] == "rejected"
    assert mock_store.audits[-1]["action"] == "discrepancy_rejected"

    # 3. Buyer Un-acknowledges / Resets back to Pending
    acknowledge_discrepancy(
        trade_id=trade.id,
        discrepancy_id=disc_id,
        body=DiscrepancyAcknowledge(party="buyer", action="unacknowledge"),
        ctx=buyer_ctx,
        store=mock_store,
    )
    d = trade.discrepancies[0]
    assert d["acknowledged_by_buyer"] is False
    assert d["rejected_by_buyer"] is False
    assert d["status"] == "pending"

    # 4. Both Buyer and Seller Acknowledge -> status becomes acknowledged
    acknowledge_discrepancy(
        trade_id=trade.id,
        discrepancy_id=disc_id,
        body=DiscrepancyAcknowledge(party="buyer", action="acknowledge"),
        ctx=buyer_ctx,
        store=mock_store,
    )
    acknowledge_discrepancy(
        trade_id=trade.id,
        discrepancy_id=disc_id,
        body=DiscrepancyAcknowledge(party="seller", action="acknowledge"),
        ctx=seller_ctx,
        store=mock_store,
    )
    d = trade.discrepancies[0]
    assert d["acknowledged_by_buyer"] is True
    assert d["acknowledged_by_seller"] is True
    assert d["status"] == "acknowledged"


def test_bulk_acknowledge_discrepancies():
    from app.api.trades import DiscrepancyBulkAcknowledge, acknowledge_all_discrepancies
    from app.models.entities import OrgRole, Trade

    trade = Trade(
        organization_id="org-buyer",
        created_by_user_id="u-buyer",
        advising_bank_org_id="org-seller",
        domain="electronics",
        name="Test Bulk Ack Trade",
        discrepancies=[
            {
                "id": "d-1",
                "code": "HARD_MISMATCH",
                "field": "bl_number",
                "acknowledged_by_buyer": False,
                "acknowledged_by_seller": False,
                "status": "pending",
            },
            {
                "id": "d-2",
                "code": "HARD_MISMATCH",
                "field": "signatory_date",
                "acknowledged_by_buyer": False,
                "acknowledged_by_seller": False,
                "status": "pending",
            },
            {
                "id": "d-3",
                "code": "TOLERANCE_FLAG",
                "field": "net_weight",
                "acknowledged_by_buyer": False,
                "acknowledged_by_seller": False,
                "status": "pending",
            },
        ],
    )

    class MockStore:
        def __init__(self):
            self.saved_trades = []
            self.audits = []

        def get_trade(self, tid):
            return trade if tid == trade.id else None

        def save_trade(self, t):
            self.saved_trades.append(t)

        def add_audit(self, **kwargs):
            self.audits.append(kwargs)

        def list_packs_by_trade(self, org_id, tid):
            return []

        def get_organization(self, oid):
            return None

        def get_user(self, uid):
            return None

    mock_store = MockStore()
    buyer_ctx = SimpleNamespace(
        organization_id="org-buyer",
        user=SimpleNamespace(id="u-buyer"),
        role=OrgRole.reviewer,
        membership=SimpleNamespace(organization=None),
    )
    seller_ctx = SimpleNamespace(
        organization_id="org-seller",
        user=SimpleNamespace(id="u-seller"),
        role=OrgRole.reviewer,
        membership=SimpleNamespace(organization=None),
    )

    # Bulk ack hard mismatches as Buyer
    acknowledge_all_discrepancies(
        trade_id=trade.id,
        body=DiscrepancyBulkAcknowledge(party="buyer", action="acknowledge", only_hard=True),
        ctx=buyer_ctx,
        store=mock_store,
    )
    assert trade.discrepancies[0]["acknowledged_by_buyer"] is True
    assert trade.discrepancies[1]["acknowledged_by_buyer"] is True
    assert trade.discrepancies[2]["acknowledged_by_buyer"] is False  # only_hard was True

    # Bulk ack hard mismatches as Seller
    acknowledge_all_discrepancies(
        trade_id=trade.id,
        body=DiscrepancyBulkAcknowledge(party="seller", action="acknowledge", only_hard=True),
        ctx=seller_ctx,
        store=mock_store,
    )
    assert trade.discrepancies[0]["acknowledged_by_seller"] is True
    assert trade.discrepancies[1]["acknowledged_by_seller"] is True
    assert trade.discrepancies[0]["status"] == "acknowledged"
    assert trade.discrepancies[1]["status"] == "acknowledged"



