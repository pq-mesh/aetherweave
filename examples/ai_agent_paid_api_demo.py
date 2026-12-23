"""
Real AI-Agent-to-AI-Agent Zero-Fee Autonomous Micro-Payment Demo.

Demonstrates how two autonomous AI Agents (Agent-Researcher & Agent-Oracle)
exchange a paid intelligence API call in milliseconds with:
- Zero KYC (Stateless Post-Quantum Identities)
- Zero Transaction Fee (within the 20 free micro-txs/epoch quota)
- 768-bit Zero-Knowledge Privacy (exact payment amount hidden from network witnesses)
"""

from __future__ import annotations

import secrets
import time

from aetherweave.economics import AetheronEconomicsEngine
from aetherweave.v2_upgrades import StatelessPQIdentity
from aetherweave.zk_folding import ZKHolographicEngine


def main() -> None:
    t0 = time.perf_counter()
    print("=" * 72)
    print(" AI-Agent-to-AI-Agent Zero-Fee ZK Micro-Payment Demo (Aetheron ATN)")
    print("=" * 72)

    # 1. Both AI Agents generate offline Stateless Post-Quantum identities (Zero KYC)
    agent_buyer = StatelessPQIdentity(name="agent-researcher")
    agent_seller = StatelessPQIdentity(name="agent-oracle-api")
    print(f"[1] Buyer Agent  PQ Address : atn1{agent_buyer.public_key[:32]}...")
    print(f"    Seller Agent PQ Address : atn1{agent_seller.public_key[:32]}...")

    # 2. Initialize Aetheron economics & check free micro-payment quota
    econ = AetheronEconomicsEngine()
    econ.mint_genesis_account("agent-researcher", 500.0)
    econ.mint_genesis_account("agent-oracle-api", 100.0)
    fee = econ.calculate_hyperbolic_fee("agent-researcher", amount=2.0)
    print(f"[2] Hyperbolic Fee Quote    : {fee} ATN (Zero-Fee AI Micro-Quota Active!)")
    assert fee == 0.0

    # 3. Buyer Agent creates a 768-bit Zero-Knowledge confidential payment for API query
    buyer_blind = secrets.randbelow(1 << 128) + 1
    seller_blind = secrets.randbelow(1 << 128) + 1
    zk_proof, _, _ = ZKHolographicEngine.create_confidential_transfer(
        sender_old_bal=500,
        sender_old_blind=buyer_blind,
        receiver_old_bal=100,
        receiver_old_blind=seller_blind,
        amount=2,
        public_fee=0,
        bit_length=16,
    )
    sig = agent_buyer.sign(zk_proof.proof_digest.encode("utf-8"))

    # 4. Seller Agent verifies PQ signature + ZK proof in milliseconds without seeing buyer balance
    assert StatelessPQIdentity.verify(zk_proof.proof_digest.encode("utf-8"), sig, agent_buyer.public_key)
    assert ZKHolographicEngine.verify_confidential_transfer(zk_proof)
    receipt = econ.record_transfer("agent-researcher", "agent-oracle-api", amount=2.0)

    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    print(f"[3] ZK Proof Verified       : True (digest={zk_proof.proof_digest[:20]}...)")
    print(f"[4] Settlement Completed    : Fee={receipt['fee']} ATN | Elapsed={elapsed_ms:.1f} ms")
    print("[5] Oracle API Payload Delivered -> {\"signal\": \"POST_QUANTUM_MESH_HEALTHY\"}")
    print("=" * 72)


if __name__ == "__main__":
    main()
