"""
One-Line AI API Micro-Payment Middleware (`@aether_paywall`) — HTTP 402 Ready.

Allows any Python AI function, Agent tool, or HTTP endpoint (FastAPI/Flask/stdlib)
to charge per-call zero-fee micro-payments with:
- Stateless Post-Quantum Signature verification (StatelessPQIdentity)
- 768-bit Pedersen Zero-Knowledge Conservation & Range Proof verification
- Built-in Nonce Replay Protection (prevents reusing the same payment receipt twice)
- Standard HTTP 402 Payment Required challenge metadata
"""

from __future__ import annotations

import base64
import functools
import json
import secrets
from dataclasses import dataclass
from typing import Any, Callable, Dict, Optional, Set

from .crypto import canonical_json
from .v2_upgrades import StatelessPQIdentity, StatelessPQSignature
from .zk_folding import ZKConfidentialTransferProof, ZKHolographicEngine


class PaymentRequiredError(Exception):
    """Standard HTTP 402 Payment Required exception carrying AetherWeave payment terms."""

    status_code: int = 402

    def __init__(self, message: str, price_atn: float, receiver: str):
        super().__init__(message)
        self.price_atn = price_atn
        self.receiver = receiver
        self.www_authenticate = (
            f'AetherWeave protocol="CHC-v4", currency="ATN", '
            f'price="{price_atn}", receiver="{receiver}", zk="pedersen-768"'
        )

    def to_http_response(self) -> Dict[str, Any]:
        return {
            "status_code": 402,
            "headers": {"WWW-Authenticate": self.www_authenticate},
            "body": {
                "error": "payment_required",
                "message": str(self),
                "price_atn": self.price_atn,
                "receiver": self.receiver,
                "currency": "ATN",
            },
        }


def create_payment_header(
    payer_identity: StatelessPQIdentity,
    payer_old_bal: int,
    payer_old_blind: int,
    receiver_address: str,
    amount: int,
    bit_length: int = 16,
) -> str:
    """
    Create a base64-encoded `X-Aether-Payment` header carrying a real 768-bit
    Zero-Knowledge confidential transfer proof + Stateless PQ signature + unique nonce.
    """
    receiver_blind = secrets.randbelow(1 << 128) + 1
    zk_proof, _, _ = ZKHolographicEngine.create_confidential_transfer(
        sender_old_bal=payer_old_bal,
        sender_old_blind=payer_old_blind,
        receiver_old_bal=0,
        receiver_old_blind=receiver_blind,
        amount=amount,
        public_fee=0,
        bit_length=bit_length,
    )
    nonce = secrets.token_hex(16)
    envelope = {
        "version": "4.0",
        "nonce": nonce,
        "receiver": receiver_address,
        "zk_proof_digest": zk_proof.proof_digest,
        "payer_pubkey": payer_identity.public_key,
    }
    sig = payer_identity.sign(canonical_json(envelope))
    full_payload = {
        "envelope": envelope,
        "signature": sig.to_dict(),
        "zk_proof": zk_proof.to_dict(),
    }
    raw = json.dumps(full_payload, separators=(",", ":")).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii")


def verify_payment_header(
    header_token: str,
    expected_receiver: str,
    spent_nonces: Set[str],
) -> Dict[str, Any]:
    """Verify PQ signature, 768-bit ZK conservation proof, receiver binding, and nonce uniqueness."""
    if not header_token:
        raise ValueError("Missing X-Aether-Payment header")
    try:
        raw = base64.urlsafe_b64decode(header_token.encode("ascii"))
        data = json.loads(raw.decode("utf-8"))
        envelope = data["envelope"]
        sig = StatelessPQSignature.from_dict(data["signature"])
        zk_proof = ZKConfidentialTransferProof.from_dict(data["zk_proof"])
    except Exception as exc:
        raise ValueError(f"Malformed payment header: {exc}") from exc

    if envelope.get("receiver") != expected_receiver:
        raise ValueError("Payment receiver mismatch")

    nonce = str(envelope.get("nonce", ""))
    if not nonce or nonce in spent_nonces:
        raise ValueError("Payment nonce missing or already spent (replay attack blocked)")

    if envelope.get("zk_proof_digest") != zk_proof.proof_digest:
        raise ValueError("ZK proof digest mismatch")

    if not StatelessPQIdentity.verify(canonical_json(envelope), sig, expected_pubkey=envelope.get("payer_pubkey")):
        raise ValueError("Invalid Stateless Post-Quantum signature")

    if not ZKHolographicEngine.verify_confidential_transfer(zk_proof):
        raise ValueError("Invalid 768-bit Zero-Knowledge transfer proof")

    spent_nonces.add(nonce)
    return {
        "verified": True,
        "nonce": nonce,
        "payer_pubkey": envelope["payer_pubkey"],
        "zk_proof_digest": zk_proof.proof_digest,
    }


def aether_paywall(price_atn: float = 0.01, receiver: str = "atn1_default_receiver") -> Callable:
    """
    One-line decorator turning any Python AI function or API handler into a
    zero-fee HTTP 402 micro-payment endpoint.

    Example:
        @aether_paywall(price_atn=1, receiver="atn15051...")
        def generate_report(prompt: str, payment_header: str = ""):
            return {"report": "..."}
    """
    spent_nonces: Set[str] = set()

    def decorator(func: Callable) -> Callable:
        @functools.wraps(func)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            token = kwargs.get("payment_header", "")
            if not token:
                raise PaymentRequiredError(
                    f"Payment of {price_atn} ATN required via X-Aether-Payment header",
                    price_atn=price_atn,
                    receiver=receiver,
                )
            try:
                verify_payment_header(token, expected_receiver=receiver, spent_nonces=spent_nonces)
            except ValueError as exc:
                raise PaymentRequiredError(str(exc), price_atn=price_atn, receiver=receiver) from exc
            return func(*args, **kwargs)

        wrapper._aether_spent_nonces = spent_nonces  # type: ignore[attr-defined]
        return wrapper

    return decorator
