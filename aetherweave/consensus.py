"""
Leaderless Zero-Stake Ephemeral Witness Consensus & Equivocation Poison Pill.

Core Paradigm Shift:
- Zero PoW mining, zero PoS capital lockup, zero global block proposer.
- For each (object_id, from_version, prev_fold_digest), an Ephemeral Witness
  Committee is deterministically sampled via verifiable hash-sorting (VRF-like).
- Any double-spend attempt (two valid signatures by the same owner for the same
  object_id and from_version) automatically creates a self-verifying
  `EquivocationPoisonPill`. Any node receiving it verifies the fraud in O(1)
  time and permanently quarantines the attacker without global governance.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set, Tuple

from .causal import CausalStateObject, CausalTransition
from .crypto import PQIdentity, PQSignature, canonical_json, domain_hash


@dataclass(frozen=True)
class EquivocationPoisonPill:
    """
    Self-verifying cryptographic proof of double-spending (equivocation).
    Acts as a mathematical immune response: spreads across the mesh and
    instantly neutralizes the attacker in O(1) verification time.
    """

    object_id: str
    conflicting_version: int
    owner_pubkey: str
    tx_a: CausalTransition
    tx_b: CausalTransition
    pill_id: str = ""

    def __post_init__(self) -> None:
        if not self.pill_id:
            a_id, b_id = sorted([self.tx_a.tx_id, self.tx_b.tx_id])
            pid = domain_hash("POISON_PILL", self.object_id, str(self.conflicting_version), a_id, b_id).hex()
            object.__setattr__(self, "pill_id", pid)

    def verify(self) -> bool:
        """
        Verify in O(1) that `tx_a` and `tx_b` constitute undeniable double-spend fraud.
        """
        if self.tx_a.object_id != self.object_id or self.tx_b.object_id != self.object_id:
            return False
        if self.tx_a.from_version != self.conflicting_version or self.tx_b.from_version != self.conflicting_version:
            return False
        if self.tx_a.tx_id == self.tx_b.tx_id:
            return False
        return (
            self.tx_a.verify_signature(self.owner_pubkey)
            and self.tx_b.verify_signature(self.owner_pubkey)
        )


@dataclass(frozen=True)
class WitnessVote:
    """A single witness's post-quantum signed attestation for a transition."""

    witness_id: str
    witness_pubkey: str
    tx_id: str
    object_id: str
    to_version: int
    signature: PQSignature

    def verify(self) -> bool:
        payload = canonical_json(
            {
                "tx_id": self.tx_id,
                "object_id": self.object_id,
                "to_version": self.to_version,
            }
        )
        return PQIdentity.verify(payload, self.signature, expected_pubkey=self.witness_pubkey)


@dataclass(frozen=True)
class QuorumCertificate:
    """
    Local finality certificate proving >= 2f+1 ephemeral witnesses attested
    to a specific transition without blocking unrelated objects.
    """

    tx_id: str
    object_id: str
    to_version: int
    votes: List[WitnessVote]
    quorum_digest: str = ""

    def __post_init__(self) -> None:
        if not self.quorum_digest:
            vote_ids = sorted(f"{v.witness_id}:{v.signature.ots_index}" for v in self.votes)
            qd = domain_hash("QUORUM_CERT", self.tx_id, self.object_id, str(self.to_version), *vote_ids).hex()
            object.__setattr__(self, "quorum_digest", qd)

    def verify(self, committee_pubkeys: Dict[str, str], threshold: int) -> bool:
        if len(self.votes) < threshold:
            return False
        seen_witnesses: Set[str] = set()
        for vote in self.votes:
            if vote.witness_id in seen_witnesses:
                return False
            expected_pk = committee_pubkeys.get(vote.witness_id)
            if expected_pk is None or expected_pk != vote.witness_pubkey:
                return False
            if vote.tx_id != self.tx_id or vote.object_id != self.object_id or vote.to_version != self.to_version:
                return False
            if not vote.verify():
                return False
            seen_witnesses.add(vote.witness_id)
        return len(seen_witnesses) >= threshold


class WitnessCommittee:
    """
    Deterministic, leaderless ephemeral committee selector.
    Uses hash-sorting on (object_id, version, prev_fold_digest, witness_id)
    so different objects map to different witness subsets concurrently.
    """

    @staticmethod
    def select_witnesses(
        all_witness_ids: List[str],
        object_id: str,
        from_version: int,
        prev_fold_digest: str,
        committee_size: int,
    ) -> List[str]:
        if not all_witness_ids:
            return []
        k = min(committee_size, len(all_witness_ids))
        scored = [
            (
                domain_hash("WITNESS_SORT", object_id, str(from_version), prev_fold_digest, wid),
                wid,
            )
            for wid in all_witness_ids
        ]
        scored.sort(key=lambda item: item[0])
        return [wid for _, wid in scored[:k]]


class ConsensusEngine:
    """
    Tracks witness attestations, detects equivocation, emits Poison Pills,
    and quarantines Byzantine actors across the causal mesh.
    """

    def __init__(self, committee_size: int = 5, quorum_threshold: int = 4):
        if quorum_threshold > committee_size or quorum_threshold < 1:
            raise ValueError("Invalid quorum threshold")
        self.committee_size = committee_size
        self.quorum_threshold = quorum_threshold
        self.quarantined_pubkeys: Set[str] = set()
        self.poison_pills: Dict[str, EquivocationPoisonPill] = {}
        # (object_id, from_version) -> first seen valid transition
        self._observed_txs: Dict[Tuple[str, int], CausalTransition] = {}

    def is_quarantined(self, pubkey: str) -> bool:
        return pubkey in self.quarantined_pubkeys

    def inspect_transition(
        self,
        tx: CausalTransition,
        expected_owner_pubkey: str,
    ) -> Tuple[bool, Optional[EquivocationPoisonPill], str]:
        """
        Validate a transition and check for double-spending equivocation.
        Returns (is_valid, optional_poison_pill, reason).
        """
        if self.is_quarantined(expected_owner_pubkey):
            return False, None, "Owner is permanently quarantined by a prior Poison Pill"

        if not tx.verify_signature(expected_owner_pubkey):
            return False, None, "Invalid post-quantum signature"

        key = (tx.object_id, tx.from_version)
        existing = self._observed_txs.get(key)
        if existing is not None:
            if existing.tx_id == tx.tx_id:
                return True, None, "Idempotent duplicate transition"
            # Double-spend detected! Construct a mathematical Poison Pill
            pill = EquivocationPoisonPill(
                object_id=tx.object_id,
                conflicting_version=tx.from_version,
                owner_pubkey=expected_owner_pubkey,
                tx_a=existing,
                tx_b=tx,
            )
            self.ingest_poison_pill(pill)
            return False, pill, f"EQUIVOCATION DETECTED! Poison Pill {pill.pill_id[:12]} triggered."

        self._observed_txs[key] = tx
        return True, None, "OK"

    def ingest_poison_pill(self, pill: EquivocationPoisonPill) -> bool:
        """
        Verify and activate a received Poison Pill.
        Returns True if the pill is valid and newly quarantined the attacker.
        """
        if not pill.verify():
            return False
        self.poison_pills[pill.pill_id] = pill
        self.quarantined_pubkeys.add(pill.owner_pubkey)
        return True

    def create_vote(self, witness_id: str, witness_identity: PQIdentity, tx: CausalTransition) -> WitnessVote:
        payload = canonical_json(
            {
                "tx_id": tx.tx_id,
                "object_id": tx.object_id,
                "to_version": tx.to_version,
            }
        )
        sig = witness_identity.sign(payload)
        return WitnessVote(
            witness_id=witness_id,
            witness_pubkey=witness_identity.public_key,
            tx_id=tx.tx_id,
            object_id=tx.object_id,
            to_version=tx.to_version,
            signature=sig,
        )
