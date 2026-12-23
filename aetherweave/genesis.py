"""
AetherWeave Mainnet v1.0 Fair-Launch Genesis Specification.

Modeled after Bitcoin's fair launch, upgraded for the post-quantum era:
- Zero Pre-Mine (0% founder allocation, 0% VC allocation)
- Zero Admin Keys / Zero Kill Switches
- Deterministic Post-Quantum Genesis Root Hash verifiable by every node
"""

from __future__ import annotations

import json
import os
from typing import Any, Dict

from .crypto import canonical_json, domain_hash

GENESIS_SPEC: Dict[str, Any] = {
    "protocol": "AetherWeave-CHC-v1.0",
    "currency": "Aetheron (ATN)",
    "launch_model": "FAIR_LAUNCH_ZERO_PREMINE_ZERO_ADMIN_KEY",
    "genesis_timestamp_utc": "2026-12-23T00:00:00Z",
    "genesis_headline": "AetherWeave Genesis 2026-12-23: Beyond Linear Chains — Post-Quantum Causal Holographic Consensus & Negentropic Money",
    "cryptography": {
        "hash": "SHA3-256 + BLAKE2b (Domain-Separated)",
        "signature": "XMSS-WOTS+ (w=16, Post-Quantum)",
        "privacy": "768-bit RFC2409 Pedersen + Fiat-Shamir NIZK Range/Conservation",
        "state_folding": "O(1) Recursive Holographic State Folding",
    },
    "economics": {
        "premine_atn": 0,
        "founder_tax": 0.0,
        "emission_mechanism": "Proof of Useful Negentropy (PoUN)",
        "dormancy_grace_epochs": 30,
        "annual_dormancy_demurrage": 0.015,
        "free_micro_quota_per_epoch": 20,
        "witness_weight_formula": "sqrt(merit_score)",
    },
    "default_seed_nodes": [
        "43.156.0.138:19001",
        "43.156.0.138:19002",
        "43.156.0.138:19003",
    ],
}


def compute_genesis_hash(spec: Dict[str, Any] = GENESIS_SPEC) -> str:
    return domain_hash("AETHERWEAVE_MAINNET_GENESIS_V1", canonical_json(spec)).hex()


def write_genesis_file(path: str) -> Dict[str, Any]:
    doc = dict(GENESIS_SPEC)
    doc["genesis_root_hash"] = compute_genesis_hash(GENESIS_SPEC)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(doc, f, indent=2, ensure_ascii=False)
    return doc


def verify_genesis_file(path: str) -> tuple[bool, str]:
    if not os.path.exists(path):
        return False, "genesis.json not found"
    with open(path, "r", encoding="utf-8") as f:
        doc = json.load(f)
    claimed = doc.pop("genesis_root_hash", "")
    expected = compute_genesis_hash(doc)
    if claimed != expected:
        return False, f"Genesis hash mismatch: claimed={claimed}, expected={expected}"
    return True, expected
