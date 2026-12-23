"""
Causal Light-Cone Partial Order & Atomic Causal Entanglement Engine.

Core Paradigm Shift:
- Eliminates global linear blockchains. Unrelated objects evolve in parallel
  along independent causal strands with zero global contention.
- Cross-object interactions (e.g., atomic value transfer or asset swaps) use
  Atomic Causal Entanglement: only the involved objects lock and fold together,
  leaving the rest of the network completely unaffected.
- Supports offline/partitioned execution and mathematically lossless merge
  upon reconnection, unless cryptographic equivocation occurs.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from .crypto import (
    HolographicFolder,
    HolographicProof,
    PQIdentity,
    PQSignature,
    canonical_json,
    domain_hash,
)


@dataclass
class VectorClock:
    """Logical causal vector clock for relativistic partial-order tracking."""

    clocks: Dict[str, int] = field(default_factory=dict)

    def tick(self, actor_id: str) -> "VectorClock":
        new_clocks = dict(self.clocks)
        new_clocks[actor_id] = new_clocks.get(actor_id, 0) + 1
        return VectorClock(new_clocks)

    def merge(self, other: "VectorClock") -> "VectorClock":
        keys = set(self.clocks.keys()) | set(other.clocks.keys())
        return VectorClock({k: max(self.clocks.get(k, 0), other.clocks.get(k, 0)) for k in keys})

    def happens_before(self, other: "VectorClock") -> bool:
        """True if self causally precedes other (self < other)."""
        keys = set(self.clocks.keys()) | set(other.clocks.keys())
        less_or_eq = all(self.clocks.get(k, 0) <= other.clocks.get(k, 0) for k in keys)
        strictly_less = any(self.clocks.get(k, 0) < other.clocks.get(k, 0) for k in keys)
        return less_or_eq and strictly_less

    def is_concurrent(self, other: "VectorClock") -> bool:
        """True if neither event causally precedes the other (space-like separated)."""
        return not self.happens_before(other) and not other.happens_before(self) and self.clocks != other.clocks

    def to_dict(self) -> Dict[str, int]:
        return dict(self.clocks)


@dataclass
class CausalTransition:
    """
    A signed, post-quantum state transition on a single Causal Strand.
    """

    object_id: str
    from_version: int
    to_version: int
    prev_fold_digest: str
    new_state: Dict[str, Any]
    new_owner_pubkey: str
    vector_clock: Dict[str, int]
    entanglement_id: Optional[str] = None
    signature: Optional[PQSignature] = None
    tx_id: str = ""

    def __post_init__(self) -> None:
        if not self.tx_id:
            self.tx_id = self.compute_tx_id()

    def payload_bytes(self) -> bytes:
        return canonical_json(
            {
                "object_id": self.object_id,
                "from_version": self.from_version,
                "to_version": self.to_version,
                "prev_fold_digest": self.prev_fold_digest,
                "new_state": self.new_state,
                "new_owner_pubkey": self.new_owner_pubkey,
                "vector_clock": self.vector_clock,
                "entanglement_id": self.entanglement_id,
            }
        )

    def compute_tx_id(self) -> str:
        return domain_hash("CAUSAL_TX", self.payload_bytes()).hex()

    def sign_with(self, identity: PQIdentity) -> "CausalTransition":
        self.signature = identity.sign(self.payload_bytes())
        return self

    def verify_signature(self, expected_owner_pubkey: str) -> bool:
        if self.signature is None:
            return False
        if self.tx_id != self.compute_tx_id():
            return False
        return PQIdentity.verify(self.payload_bytes(), self.signature, expected_pubkey=expected_owner_pubkey)


@dataclass
class EntanglementIntent:
    """
    Atomic Causal Entanglement across multiple independent objects.
    Binds two or more transitions under a single deterministic `entanglement_id`
    so they commit atomically without locking the global network.
    """

    entanglement_id: str
    transitions: List[CausalTransition]

    @classmethod
    def create_atomic_transfer(
        cls,
        sender_obj: "CausalStateObject",
        receiver_obj: "CausalStateObject",
        sender_identity: PQIdentity,
        receiver_identity: PQIdentity,
        amount: float,
    ) -> "EntanglementIntent":
        if amount <= 0:
            raise ValueError("Transfer amount must be positive")
        sender_bal = float(sender_obj.state.get("balance", 0.0))
        if sender_bal < amount:
            raise ValueError(f"Insufficient balance: {sender_bal} < {amount}")

        receiver_bal = float(receiver_obj.state.get("balance", 0.0))
        merged_vc = sender_obj.vector_clock.merge(receiver_obj.vector_clock)
        sender_vc = merged_vc.tick(sender_obj.object_id)
        receiver_vc = merged_vc.tick(receiver_obj.object_id)

        ent_id = domain_hash(
            "CAUSAL_ENTANGLEMENT",
            sender_obj.object_id,
            str(sender_obj.version),
            receiver_obj.object_id,
            str(receiver_obj.version),
            f"{amount:.8f}",
        ).hex()

        new_sender_state = copy.deepcopy(sender_obj.state)
        new_sender_state["balance"] = round(sender_bal - amount, 8)
        new_receiver_state = copy.deepcopy(receiver_obj.state)
        new_receiver_state["balance"] = round(receiver_bal + amount, 8)

        t_sender = CausalTransition(
            object_id=sender_obj.object_id,
            from_version=sender_obj.version,
            to_version=sender_obj.version + 1,
            prev_fold_digest=sender_obj.holographic_proof.current_fold_digest,
            new_state=new_sender_state,
            new_owner_pubkey=sender_obj.owner_pubkey,
            vector_clock=sender_vc.to_dict(),
            entanglement_id=ent_id,
        ).sign_with(sender_identity)

        t_receiver = CausalTransition(
            object_id=receiver_obj.object_id,
            from_version=receiver_obj.version,
            to_version=receiver_obj.version + 1,
            prev_fold_digest=receiver_obj.holographic_proof.current_fold_digest,
            new_state=new_receiver_state,
            new_owner_pubkey=receiver_obj.owner_pubkey,
            vector_clock=receiver_vc.to_dict(),
            entanglement_id=ent_id,
        ).sign_with(receiver_identity)

        return cls(entanglement_id=ent_id, transitions=[t_sender, t_receiver])


@dataclass
class CausalStateObject:
    """
    A self-contained Causal Strand object carrying its current state,
    owner's post-quantum public key, causal vector clock, and O(1) HolographicProof.
    """

    object_id: str
    owner_pubkey: str
    state: Dict[str, Any]
    version: int
    vector_clock: VectorClock
    holographic_proof: HolographicProof
    frozen: bool = False  # Set to True if an Equivocation Poison Pill triggers on this strand

    @classmethod
    def create_genesis(cls, object_id: str, owner_pubkey: str, initial_state: Dict[str, Any]) -> "CausalStateObject":
        proof = HolographicFolder.create_genesis_proof(object_id, initial_state)
        vc = VectorClock({object_id: 0})
        return cls(
            object_id=object_id,
            owner_pubkey=owner_pubkey,
            state=copy.deepcopy(initial_state),
            version=0,
            vector_clock=vc,
            holographic_proof=proof,
            frozen=False,
        )

    def apply_transition(self, tx: CausalTransition, quorum_digest: str) -> "CausalStateObject":
        if self.frozen:
            raise RuntimeError(f"Object {self.object_id} is frozen due to equivocation poison pill")
        if tx.object_id != self.object_id:
            raise ValueError("Transition object_id mismatch")
        if tx.from_version != self.version or tx.to_version != self.version + 1:
            raise ValueError(f"Causal version mismatch: expected {self.version}->{self.version + 1}, got {tx.from_version}->{tx.to_version}")
        if tx.prev_fold_digest != self.holographic_proof.current_fold_digest:
            raise ValueError("Causal parent fold digest mismatch")
        if not tx.verify_signature(self.owner_pubkey):
            raise ValueError("Invalid post-quantum signature on transition")

        new_proof = HolographicFolder.fold_transition(
            prev_proof=self.holographic_proof,
            new_state=tx.new_state,
            tx_id=tx.tx_id,
            quorum_digest=quorum_digest,
        )
        new_vc = self.vector_clock.merge(VectorClock(tx.vector_clock))
        return CausalStateObject(
            object_id=self.object_id,
            owner_pubkey=tx.new_owner_pubkey,
            state=copy.deepcopy(tx.new_state),
            version=tx.to_version,
            vector_clock=new_vc,
            holographic_proof=new_proof,
            frozen=False,
        )

    def verify_self(self) -> bool:
        """Stateless O(1) self-verification using only the HolographicProof."""
        return HolographicFolder.verify_proof_step(self.holographic_proof, self.state)

    def storage_bytes(self) -> int:
        """Total bytes required to store this pruned object (constant O(1) w.r.t. history)."""
        payload = {
            "object_id": self.object_id,
            "owner_pubkey": self.owner_pubkey,
            "state": self.state,
            "version": self.version,
            "vector_clock": self.vector_clock.to_dict(),
            "proof": self.holographic_proof.to_dict(),
        }
        return len(canonical_json(payload))


class CausalStrandStore:
    """
    Local-first object store supporting O(1) holographic pruning and
    partition-resilient causal state merging.
    """

    def __init__(self, keep_history: bool = False):
        self.objects: Dict[str, CausalStateObject] = {}
        self.keep_history = keep_history
        self.history_log: Dict[str, List[CausalTransition]] = {}
        # Track seen (object_id, from_version) -> CausalTransition for equivocation detection
        self.seen_transitions: Dict[Tuple[str, int], CausalTransition] = {}

    def register_genesis(self, obj: CausalStateObject) -> None:
        if obj.object_id in self.objects:
            return
        if not obj.verify_self():
            raise ValueError("Invalid genesis holographic proof")
        self.objects[obj.object_id] = copy.deepcopy(obj)

    def get(self, object_id: str) -> Optional[CausalStateObject]:
        return self.objects.get(object_id)

    def apply(self, tx: CausalTransition, quorum_digest: str) -> CausalStateObject:
        obj = self.objects.get(tx.object_id)
        if obj is None:
            raise KeyError(f"Unknown causal object: {tx.object_id}")
        updated = obj.apply_transition(tx, quorum_digest)
        self.objects[tx.object_id] = updated
        self.seen_transitions[(tx.object_id, tx.from_version)] = tx
        if self.keep_history:
            self.history_log.setdefault(tx.object_id, []).append(tx)
        return updated

    def merge_remote_object(self, remote_obj: CausalStateObject) -> str:
        """
        Partition-resilient lossless merge for a single object.
        Returns one of: 'ADOPTED', 'KEPT_LOCAL', 'IDENTICAL', 'CONFLICT'.
        """
        if not remote_obj.verify_self():
            raise ValueError("Remote object failed O(1) holographic verification")

        local = self.objects.get(remote_obj.object_id)
        if local is None:
            self.objects[remote_obj.object_id] = copy.deepcopy(remote_obj)
            return "ADOPTED"

        if local.frozen or remote_obj.frozen:
            local.frozen = True
            return "CONFLICT"

        if remote_obj.version > local.version:
            if remote_obj.holographic_proof.genesis_commitment != local.holographic_proof.genesis_commitment:
                return "CONFLICT"
            self.objects[remote_obj.object_id] = copy.deepcopy(remote_obj)
            return "ADOPTED"
        elif remote_obj.version < local.version:
            return "KEPT_LOCAL"
        else:
            if remote_obj.holographic_proof.current_fold_digest == local.holographic_proof.current_fold_digest:
                return "IDENTICAL"
            return "CONFLICT"
