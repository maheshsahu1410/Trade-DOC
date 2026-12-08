from __future__ import annotations

import hashlib
import logging
from typing import Any

from fastapi import HTTPException

from app.core.config import settings

logger = logging.getLogger(__name__)

ATTEST_ABI = [
    {
        "inputs": [
            {"internalType": "bytes32", "name": "packId", "type": "bytes32"},
            {"internalType": "bytes32", "name": "docHash", "type": "bytes32"},
            {"internalType": "bytes32", "name": "resultHash", "type": "bytes32"},
        ],
        "name": "attest",
        "outputs": [],
        "stateMutability": "nonpayable",
        "type": "function",
    },
    {
        "inputs": [{"internalType": "bytes32", "name": "packId", "type": "bytes32"}],
        "name": "getRecord",
        "outputs": [
            {"internalType": "bytes32", "name": "docHash", "type": "bytes32"},
            {"internalType": "bytes32", "name": "resultHash", "type": "bytes32"},
            {"internalType": "uint64", "name": "timestamp", "type": "uint64"},
            {"internalType": "address", "name": "attester", "type": "address"},
            {"internalType": "bool", "name": "exists", "type": "bool"},
        ],
        "stateMutability": "view",
        "type": "function",
    },
]


def chain_configured() -> bool:
    return bool(
        settings.chain_rpc_url
        and settings.attestation_contract_address
        and settings.attester_private_key
    )


def attestation_record_id(pack_id: str, result_hash: str) -> str:
    """On-chain key for one approved extraction version (re-OCR gets a new key)."""
    return hashlib.sha256(f"{pack_id}:{result_hash}".encode()).hexdigest()


def to_bytes32(hex_str: str) -> bytes:
    h = hex_str[2:] if hex_str.startswith("0x") else hex_str
    return bytes.fromhex(h.zfill(64)[-64:])


def _web3_contract():
    from eth_account import Account
    from web3 import Web3

    if not chain_configured():
        raise HTTPException(
            503,
            "Blockchain attestation is required but not configured. "
            "Set CHAIN_RPC_URL, ATTESTATION_CONTRACT_ADDRESS, and ATTESTER_PRIVATE_KEY.",
        )

    w3 = Web3(Web3.HTTPProvider(settings.chain_rpc_url, request_kwargs={"timeout": 60}))
    if not w3.is_connected():
        raise HTTPException(503, "Cannot reach chain RPC — check CHAIN_RPC_URL")

    account = Account.from_key(settings.attester_private_key)
    contract = w3.eth.contract(
        address=Web3.to_checksum_address(settings.attestation_contract_address),
        abi=ATTEST_ABI,
    )
    return w3, account, contract


def _fee_fields(w3) -> dict[str, int]:
    """Prefer EIP-1559 fees from the network; fall back to a safe Sepolia default."""
    try:
        latest = w3.eth.get_block("latest")
        base = int(latest.get("baseFeePerGas") or 0)
        try:
            tip = int(w3.eth.max_priority_fee)
        except Exception:  # noqa: BLE001
            tip = w3.to_wei("2", "gwei")
        tip = max(tip, w3.to_wei("1", "gwei"))
        max_fee = max(base * 2 + tip, w3.to_wei("20", "gwei"))
        return {
            "maxFeePerGas": max_fee,
            "maxPriorityFeePerGas": tip,
        }
    except Exception:  # noqa: BLE001
        logger.warning("Fee estimation failed; using fixed Sepolia fees")
        return {
            "maxFeePerGas": w3.to_wei("50", "gwei"),
            "maxPriorityFeePerGas": w3.to_wei("2", "gwei"),
        }


def get_on_chain_record(pack_id: str, result_hash: str) -> dict[str, Any]:
    w3, _account, contract = _web3_contract()
    record_id = attestation_record_id(pack_id, result_hash)
    doc_hash, res_hash, timestamp, attester, exists = contract.functions.getRecord(
        to_bytes32(record_id)
    ).call()
    return {
        "record_id": record_id,
        "exists": bool(exists),
        "doc_hash": "0x" + doc_hash.hex() if isinstance(doc_hash, (bytes, bytearray)) else str(doc_hash),
        "result_hash": "0x" + res_hash.hex() if isinstance(res_hash, (bytes, bytearray)) else str(res_hash),
        "timestamp": int(timestamp),
        "attester": attester,
        "contract": settings.attestation_contract_address,
        "explorer_tx_base": "https://sepolia.etherscan.io/tx/",
        "explorer_address": f"https://sepolia.etherscan.io/address/{settings.attestation_contract_address}",
    }


def attest_hashes(pack_id: str, doc_hash: str, result_hash: str) -> dict[str, Any]:
    """Submit attestation on-chain. Mock only when REQUIRE_ONCHAIN is false and chain unset."""
    require = bool(getattr(settings, "require_onchain_attestation", True))

    if not chain_configured():
        if require:
            raise HTTPException(
                503,
                "Blockchain attestation is required. Configure Sepolia chain settings in .env.",
            )
        mock_tx = f"0xmock{doc_hash[:24]}{result_hash[:24]}"
        logger.info("Attestation mocked for pack %s → %s", pack_id, mock_tx)
        return {
            "tx_hash": mock_tx,
            "mocked": True,
            "pack_id": pack_id,
            "doc_hash": doc_hash,
            "result_hash": result_hash,
            "record_id": attestation_record_id(pack_id, result_hash),
        }

    try:
        from web3 import Web3

        w3, account, contract = _web3_contract()
        record_id = attestation_record_id(pack_id, result_hash)
        pack_bytes = to_bytes32(record_id)
        doc_bytes = to_bytes32(doc_hash)
        result_bytes = to_bytes32(result_hash)

        existing = contract.functions.getRecord(pack_bytes).call()
        if existing[4]:  # exists
            # Already on-chain for this extraction version — treat as success.
            return {
                "tx_hash": "",
                "mocked": False,
                "already_on_chain": True,
                "pack_id": pack_id,
                "doc_hash": doc_hash,
                "result_hash": result_hash,
                "record_id": record_id,
            }

        fees = _fee_fields(w3)
        nonce = w3.eth.get_transaction_count(account.address, "pending")
        tx = contract.functions.attest(pack_bytes, doc_bytes, result_bytes).build_transaction(
            {
                "from": account.address,
                "nonce": nonce,
                "gas": 250000,
                "chainId": w3.eth.chain_id,
                **fees,
            }
        )
        signed = account.sign_transaction(tx)
        raw = getattr(signed, "raw_transaction", None) or signed.rawTransaction
        tx_hash = w3.eth.send_raw_transaction(raw)
        receipt = w3.eth.wait_for_transaction_receipt(tx_hash, timeout=180)
        if int(receipt.status) != 1:
            raise HTTPException(502, "On-chain attestation transaction reverted")

        raw_hash = receipt.transactionHash
        if isinstance(raw_hash, (bytes, bytearray)):
            tx_hex = Web3.to_hex(raw_hash)
        else:
            tx_hex = str(raw_hash)
        if not tx_hex.startswith("0x"):
            tx_hex = "0x" + tx_hex

        return {
            "tx_hash": tx_hex,
            "mocked": False,
            "already_on_chain": False,
            "pack_id": pack_id,
            "doc_hash": doc_hash,
            "result_hash": result_hash,
            "record_id": record_id,
            "block_number": receipt.blockNumber,
            "explorer_url": f"https://sepolia.etherscan.io/tx/{tx_hex}",
        }
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001
        logger.exception("On-chain attest failed")
        raise HTTPException(502, f"On-chain attestation failed: {exc}") from exc
