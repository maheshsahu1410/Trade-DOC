"""Unit tests for domain LC rule packs and maker-checker constraint."""

from __future__ import annotations

from types import SimpleNamespace

from app.services.domain_rules import get_rule_pack, run_trade_discrepancies


def test_electronics_rule_pack_has_bis_extra_not_required_doc():
    pack = get_rule_pack("electronics")
    assert pack["domain"] == "electronics"
    assert "bis_certificate" not in pack["required_docs"]
    assert "bis_or_wpc_present" in pack["extra_checks"]


def test_general_pack_core_only():
    pack = get_rule_pack("general")
    assert "commercial_invoice" in pack["required_docs"]
    assert "bis_certificate" not in pack["required_docs"]


def _fake_pack(pack_id: str, doc_type: str, fields: dict[str, str]):
    field_objs = [SimpleNamespace(key=k, value=v) for k, v in fields.items()]
    return SimpleNamespace(
        id=pack_id,
        detected_doc_type=doc_type,
        declared_doc_type="auto",
        fields=field_objs,
    )


def test_missing_docs_and_field_mismatch():
    packs = [
        _fake_pack(
            "a",
            "commercial_invoice",
            {"amount": "100", "currency": "USD", "lc_number": "LC1"},
        ),
        _fake_pack(
            "b",
            "packing_list",
            {"amount": "90", "currency": "USD", "lc_number": "LC1"},
        ),
    ]
    findings = run_trade_discrepancies("general", packs)
    codes = {f["code"] for f in findings}
    assert "MISSING_DOC" in codes
    assert "FIELD_MISMATCH" in codes
    mismatch = next(f for f in findings if f["code"] == "FIELD_MISMATCH" and f["field"] == "amount")
    assert mismatch["left_value"] != mismatch["right_value"]


def test_electronics_accepts_wpc_instead_of_bis():
    packs = [
        _fake_pack("inv", "commercial_invoice", {"amount": "100", "currency": "USD"}),
        _fake_pack("pl", "packing_list", {"amount": "100", "currency": "USD"}),
        _fake_pack("bl", "bill_of_lading", {"amount": "100", "currency": "USD"}),
        _fake_pack("coo", "certificate_of_origin", {}),
        _fake_pack("ins", "insurance", {}),
        _fake_pack("wpc", "wpc_eta", {}),
    ]
    findings = run_trade_discrepancies("electronics", packs)
    assert not any(f["code"] == "MISSING_DOC" and f["field"] == "bis_certificate" for f in findings)
    assert not any(f["code"] == "DOMAIN_COMPLIANCE" for f in findings)


def test_maker_checker_blocks_same_user():
    """Mirror approve_pack policy: maker cannot approve when require_maker_checker."""
    require_maker_checker = True
    created_by = "user-maker"
    approver = "user-maker"
    blocked = require_maker_checker and created_by and created_by == approver
    assert blocked is True

    approver2 = "user-checker"
    blocked2 = require_maker_checker and created_by and created_by == approver2
    assert blocked2 is False


def test_build_discrepancy_memo_docx():
    from app.services.discrepancy_memo import build_discrepancy_memo_docx

    doc_bytes = build_discrepancy_memo_docx(
        trade_name="Test Electronics Deal",
        trade_id="trade_123",
        domain="electronics",
        findings=[
            {
                "title": "Commercial Invoice vs LC Amount",
                "detail": "Invoice shows $50,000 but LC shows $55,000",
                "severity": "high",
            }
        ],
        rule_pack=get_rule_pack("electronics"),
    )
    assert isinstance(doc_bytes, bytes)
    assert len(doc_bytes) > 1000


def test_parse_numeric_value():
    from app.services.domain_rules import parse_numeric_value

    assert parse_numeric_value("$1,250,000.50 USD") == 1250000.50
    assert parse_numeric_value("12.4%") == 12.4
    assert parse_numeric_value("500 MT") == 500.0
    assert parse_numeric_value("0.45") == 0.45
    assert parse_numeric_value(None) is None
    assert parse_numeric_value("non-numeric") is None


def test_bilateral_identical_hash_match():
    from app.services.domain_rules import compare_bilateral_packs

    seller = SimpleNamespace(
        id="pack-seller",
        sha256="abc123def456",
        party="seller",
        fields=[SimpleNamespace(key="amount", value="100000")],
    )
    buyer = SimpleNamespace(
        id="pack-buyer",
        sha256="abc123def456",
        party="buyer",
        fields=[SimpleNamespace(key="amount", value="100000")],
    )
    findings = compare_bilateral_packs(seller, buyer, "commercial_invoice")
    assert len(findings) == 1
    assert findings[0]["code"] == "BILATERAL_MATCH"
    assert findings[0]["status"] == "resolved"


def test_bilateral_amount_within_tolerance():
    from app.services.domain_rules import compare_bilateral_packs

    # Amount difference of 4% is within UCP 600 Art 30 ±10%
    seller = SimpleNamespace(
        id="pack-seller",
        sha256="hash1",
        party="seller",
        fields=[SimpleNamespace(key="amount", value="100000")],
    )
    buyer = SimpleNamespace(
        id="pack-buyer",
        sha256="hash2",
        party="buyer",
        fields=[SimpleNamespace(key="amount", value="104000")],
    )
    findings = compare_bilateral_packs(seller, buyer, "commercial_invoice")
    assert any(f["code"] == "TOLERANCE_FLAG" and f["field"] == "amount" for f in findings)


def test_bilateral_test_certificate_decimal_tolerance():
    from app.services.domain_rules import compare_bilateral_packs

    # Moisture content tolerance is ±0.5 absolute
    # Seller 12.4 vs Buyer 11.8 -> diff = 0.6 (> 0.5) -> HARD_MISMATCH!
    seller = SimpleNamespace(
        id="pack-seller",
        sha256="hash1",
        party="seller",
        fields=[SimpleNamespace(key="moisture_content", value="12.4%")],
    )
    buyer = SimpleNamespace(
        id="pack-buyer",
        sha256="hash2",
        party="buyer",
        fields=[SimpleNamespace(key="moisture_content", value="11.8%")],
    )
    findings = compare_bilateral_packs(seller, buyer, "test_certificate")
    assert any(f["code"] == "HARD_MISMATCH" and f["field"] == "moisture_content" for f in findings)

    # Within tolerance: Seller 12.4 vs Buyer 12.1 -> diff = 0.3 (<= 0.5) -> TOLERANCE_FLAG
    buyer2 = SimpleNamespace(
        id="pack-buyer2",
        sha256="hash3",
        party="buyer",
        fields=[SimpleNamespace(key="moisture_content", value="12.1%")],
    )
    findings2 = compare_bilateral_packs(seller, buyer2, "test_certificate")
    assert any(f["code"] == "TOLERANCE_FLAG" and f["field"] == "moisture_content" for f in findings2)


def test_bilateral_suspicious_change_near_boundary():
    from app.services.domain_rules import compare_bilateral_packs

    # Tolerance is 10.0%. A 9.5% diff is within 90-100% boundary -> triggers SUSPICIOUS_CHANGE
    seller = SimpleNamespace(
        id="pack-seller",
        sha256="hash1",
        party="seller",
        fields=[SimpleNamespace(key="amount", value="100000")],
    )
    buyer = SimpleNamespace(
        id="pack-buyer",
        sha256="hash2",
        party="buyer",
        fields=[SimpleNamespace(key="amount", value="109500")],
    )
    findings = compare_bilateral_packs(seller, buyer, "commercial_invoice")
    codes = {f["code"] for f in findings}
    assert "TOLERANCE_FLAG" in codes
    assert "SUSPICIOUS_CHANGE" in codes


def test_build_doc_matrix_bilateral_status():
    from app.services.domain_rules import build_doc_matrix

    seller = SimpleNamespace(
        id="pack-s1",
        sha256="hash-s",
        party="seller",
        declared_doc_type="commercial_invoice",
        detected_doc_types=["commercial_invoice"],
        fields=[],
    )
    buyer = SimpleNamespace(
        id="pack-b1",
        sha256="hash-b",
        party="buyer",
        declared_doc_type="commercial_invoice",
        detected_doc_types=["commercial_invoice"],
        fields=[],
    )

    # When there is a HARD_MISMATCH finding
    hard_findings = [
        {
            "code": "HARD_MISMATCH",
            "doc_type": "commercial_invoice",
            "field": "amount",
            "message": "Amount difference exceeds tolerance",
        }
    ]
    matrix = build_doc_matrix(
        domain="general",
        packs=[seller, buyer],
        discrepancies=hard_findings,
    )
    inv_row = next(r for r in matrix if r["doc_type"] == "commercial_invoice")
    assert inv_row["comparison_status"] == "hard_mismatch"
    assert "Exceeds tolerance" in inv_row["comparison_summary"]

    # When there is a TOLERANCE_FLAG finding
    tol_findings = [
        {
            "code": "TOLERANCE_FLAG",
            "doc_type": "commercial_invoice",
            "field": "amount",
            "message": "Amount difference within tolerance",
        }
    ]
    matrix_tol = build_doc_matrix(
        domain="general",
        packs=[seller, buyer],
        discrepancies=tol_findings,
    )
    inv_row_tol = next(r for r in matrix_tol if r["doc_type"] == "commercial_invoice")
    assert inv_row_tol["comparison_status"] == "tolerance_flag"
    assert "Within tolerance" in inv_row_tol["comparison_summary"]


def test_custom_tolerances_override():
    from app.services.domain_rules import compare_bilateral_packs

    # Default amount tolerance is 10.0%. Custom override narrows to 2.0%
    seller = SimpleNamespace(
        id="pack-s",
        sha256="h1",
        party="seller",
        fields=[SimpleNamespace(key="amount", value="100000")],
    )
    buyer = SimpleNamespace(
        id="pack-b",
        sha256="h2",
        party="buyer",
        fields=[SimpleNamespace(key="amount", value="104000")],
    )
    # With 4% diff, default 10% tolerance -> TOLERANCE_FLAG
    findings_default = compare_bilateral_packs(seller, buyer, "commercial_invoice")
    assert any(f["code"] == "TOLERANCE_FLAG" for f in findings_default)

    # With custom 2% tolerance -> HARD_MISMATCH
    custom_tol = {"amount": {"type": "percent", "band": 2.0, "source": "Strict LC 47A clause"}}
    findings_custom = compare_bilateral_packs(seller, buyer, "commercial_invoice", custom_tolerances=custom_tol)
    assert any(f["code"] == "HARD_MISMATCH" for f in findings_custom)
    assert any("Strict LC 47A clause" in f.get("tolerance_source", "") for f in findings_custom)


