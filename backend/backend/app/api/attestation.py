from fastapi import APIRouter

from app.core.config import settings
from app.services.attestation import chain_configured

router = APIRouter()


@router.get("/status")
def attestation_status():
    configured = chain_configured()
    require = bool(settings.require_onchain_attestation)
    return {
        "configured": configured,
        "required": require,
        "mode": "on-chain" if configured else ("blocked" if require else "mock"),
        "contract": settings.attestation_contract_address,
        "explorer": (
            f"https://sepolia.etherscan.io/address/{settings.attestation_contract_address}"
            if settings.attestation_contract_address
            else None
        ),
        "message": (
            "On-chain attestation ready"
            if configured
            else "Set CHAIN_RPC_URL, ATTESTATION_CONTRACT_ADDRESS, ATTESTER_PRIVATE_KEY"
        ),
    }
