"""
Distributed Causal Mesh Network Simulator.

Demonstrates AetherWeave's breakthrough capabilities in a multi-node setting:
1. Parallel object-level execution & finality (zero global bottleneck).
2. Atomic Cross-Object Causal Entanglement (transfers/swaps).
3. Network Partition & Offline Execution -> Lossless Causal Merge on Heal.
4. Real-time Equivocation Poison Pill propagation & attacker quarantine.
5. O(1) Stateless Light-Node Synchronization (no block history download).
"""

from __future__ import annotations

import copy
from typing import Any, Dict, List, Optional, Set, Tuple

from .causal import CausalStateObject, CausalStrandStore, CausalTransition, EntanglementIntent
from .consensus import (
    ConsensusEngine,
    EquivocationPoisonPill,
    QuorumCertificate,
    WitnessCommittee,
    WitnessVote,
)
from .crypto import PQIdentity


class AetherNode:
    """A full or witness node in the AetherWeave causal mesh."""

    def __init__(
        self,
        node_id: str,
        committee_size: int = 5,
        quorum_threshold: int = 4,
        key_height: int = 8,
        keep_history: bool = False,
    ):
        self.node_id = node_id
        self.identity = PQIdentity(name=node_id, height=key_height)
        self.store = CausalStrandStore(keep_history=keep_history)
        self.consensus = ConsensusEngine(
            committee_size=committee_size,
            quorum_threshold=quorum_threshold,
        )
        self.certificates: Dict[Tuple[str, int], QuorumCertificate] = {}

    @property
    def public_key(self) -> str:
        return self.identity.public_key

    def register_genesis(self, obj: CausalStateObject) -> None:
        self.store.register_genesis(obj)

    def vote_on_transition(self, tx: CausalTransition) -> Tuple[Optional[WitnessVote], Optional[EquivocationPoisonPill], str]:
        obj = self.store.get(tx.object_id)
        if obj is None:
            return None, None, f"Object {tx.object_id} not found on node {self.node_id}"
        if obj.frozen:
            return None, None, f"Object {tx.object_id} is frozen"

        ok, pill, reason = self.consensus.inspect_transition(tx, obj.owner_pubkey)
        if pill is not None:
            obj.frozen = True
            return None, pill, reason
        if not ok:
            return None, None, reason

        vote = self.consensus.create_vote(self.node_id, self.identity, tx)
        return vote, None, "VOTED"

    def commit_transition(
        self,
        tx: CausalTransition,
        cert: QuorumCertificate,
        witness_pubkeys: Dict[str, str],
        quorum_threshold: int,
    ) -> CausalStateObject:
        if self.consensus.is_quarantined(self.store.objects[tx.object_id].owner_pubkey):
            raise RuntimeError("Cannot commit transition for quarantined owner")
        if not cert.verify(witness_pubkeys, quorum_threshold):
            raise ValueError("Invalid QuorumCertificate")
        updated = self.store.apply(tx, cert.quorum_digest)
        self.certificates[(tx.object_id, updated.version)] = cert
        return updated

    def receive_poison_pill(self, pill: EquivocationPoisonPill) -> bool:
        activated = self.consensus.ingest_poison_pill(pill)
        if activated:
            obj = self.store.get(pill.object_id)
            if obj is not None:
                obj.frozen = True
        return activated

    def sync_object_stateless(
        self,
        remote_obj: CausalStateObject,
        cert: Optional[QuorumCertificate] = None,
        witness_pubkeys: Optional[Dict[str, str]] = None,
        quorum_threshold: int = 1,
    ) -> str:
        """
        O(1) Stateless Sync: verify only the constant-size HolographicProof
        (and optionally latest QuorumCertificate) without downloading history.
        """
        if self.consensus.is_quarantined(remote_obj.owner_pubkey):
            return "REJECTED_QUARANTINED"
        if cert is not None and witness_pubkeys is not None:
            if not cert.verify(witness_pubkeys, quorum_threshold):
                return "REJECTED_BAD_CERT"
        return self.store.merge_remote_object(remote_obj)


class AetherNetwork:
    """
    Orchestrates a multi-node AetherWeave mesh with partition simulation,
    ephemeral committee routing, poison-pill epidemic broadcast, and healing.
    """

    def __init__(
        self,
        num_nodes: int = 7,
        committee_size: int = 5,
        quorum_threshold: int = 4,
        key_height: int = 9,
    ):
        self.committee_size = committee_size
        self.quorum_threshold = quorum_threshold
        self.nodes: Dict[str, AetherNode] = {
            f"node-{i}": AetherNode(
                node_id=f"node-{i}",
                committee_size=committee_size,
                quorum_threshold=quorum_threshold,
                key_height=key_height,
            )
            for i in range(num_nodes)
        }
        self.witness_pubkeys: Dict[str, str] = {
            nid: node.public_key for nid, node in self.nodes.items()
        }
        # Network partitions: list of disjoint node_id sets (default: single connected mesh)
        self.partitions: List[Set[str]] = [set(self.nodes.keys())]

    def set_partitions(self, groups: List[List[str]]) -> None:
        """Split the network into isolated partitions (simulating offline/WAN split)."""
        self.partitions = [set(g) for g in groups]

    def heal_partitions(self) -> Dict[str, Any]:
        """
        Reconnect all partitions and perform lossless causal state merge +
        equivocation detection across previously isolated islands.
        """
        self.partitions = [set(self.nodes.keys())]
        merged_count = 0
        poison_pills_triggered: List[EquivocationPoisonPill] = []

        node_list = list(self.nodes.values())
        # 1. Cross-check seen transitions for equivocation during partition
        seen_global: Dict[Tuple[str, int], Tuple[CausalTransition, str]] = {}
        for node in node_list:
            for (obj_id, from_ver), tx in node.store.seen_transitions.items():
                obj = node.store.get(obj_id)
                owner_pk = tx.signature.signer_id if tx.signature else (obj.owner_pubkey if obj else "")
                key = (obj_id, from_ver)
                if key in seen_global:
                    prev_tx, prev_owner = seen_global[key]
                    if prev_tx.tx_id != tx.tx_id:
                        pill = EquivocationPoisonPill(
                            object_id=obj_id,
                            conflicting_version=from_ver,
                            owner_pubkey=prev_owner,
                            tx_a=prev_tx,
                            tx_b=tx,
                        )
                        if pill.verify():
                            poison_pills_triggered.append(pill)
                            self.broadcast_poison_pill(pill)
                else:
                    seen_global[key] = (tx, owner_pk)

        # 2. Propagate poison pills & converge non-conflicting objects via O(1) holographic merge
        all_object_ids: Set[str] = set()
        for node in node_list:
            all_object_ids.update(node.store.objects.keys())

        for obj_id in all_object_ids:
            # Find highest non-frozen version across nodes
            candidates = [
                n.store.objects[obj_id]
                for n in node_list
                if obj_id in n.store.objects
            ]
            if any(c.frozen for c in candidates):
                for n in node_list:
                    if obj_id in n.store.objects:
                        n.store.objects[obj_id].frozen = True
                continue
            best = max(candidates, key=lambda o: o.version)
            for n in node_list:
                res = n.sync_object_stateless(best)
                if res == "ADOPTED":
                    merged_count += 1

        return {
            "merged_updates": merged_count,
            "poison_pills_triggered": len(poison_pills_triggered),
            "pills": poison_pills_triggered,
        }

    def _get_partition_for(self, node_id: str) -> Set[str]:
        for part in self.partitions:
            if node_id in part:
                return part
        return {node_id}

    def register_genesis_object(
        self,
        object_id: str,
        owner_identity: PQIdentity,
        initial_state: Dict[str, Any],
    ) -> CausalStateObject:
        obj = CausalStateObject.create_genesis(object_id, owner_identity.public_key, initial_state)
        for node in self.nodes.values():
            node.register_genesis(obj)
        return obj

    def broadcast_poison_pill(self, pill: EquivocationPoisonPill, scope_nodes: Optional[Set[str]] = None) -> int:
        targets = scope_nodes if scope_nodes is not None else set(self.nodes.keys())
        infected = 0
        for nid in targets:
            if self.nodes[nid].receive_poison_pill(pill):
                infected += 1
        return infected

    def submit_transition(
        self,
        tx: CausalTransition,
        entry_node_id: str = "node-0",
        local_quorum_override: Optional[int] = None,
    ) -> Tuple[bool, Optional[QuorumCertificate], Optional[EquivocationPoisonPill], str]:
        """
        Submit a causal transition into the mesh via `entry_node_id`.
        Routes to the deterministic Ephemeral Witness Committee within the
        reachable partition, collects votes, and commits in O(1) rounds.
        """
        reachable = sorted(self._get_partition_for(entry_node_id))
        entry_node = self.nodes[entry_node_id]
        obj = entry_node.store.get(tx.object_id)
        if obj is None:
            return False, None, None, f"Object {tx.object_id} unknown"
        if obj.frozen or entry_node.consensus.is_quarantined(obj.owner_pubkey):
            return False, None, None, "Object or owner is quarantined by Poison Pill"

        committee = WitnessCommittee.select_witnesses(
            all_witness_ids=reachable,
            object_id=tx.object_id,
            from_version=tx.from_version,
            prev_fold_digest=tx.prev_fold_digest,
            committee_size=min(self.committee_size, len(reachable)),
        )
        required_votes = (
            local_quorum_override
            if local_quorum_override is not None
            else min(self.quorum_threshold, len(committee))
        )

        votes: List[WitnessVote] = []
        for wid in committee:
            vote, pill, reason = self.nodes[wid].vote_on_transition(tx)
            if pill is not None:
                # Immediately broadcast Poison Pill across reachable partition
                self.broadcast_poison_pill(pill, scope_nodes=set(reachable))
                return False, None, pill, reason
            if vote is not None:
                votes.append(vote)

        if len(votes) < required_votes:
            return False, None, None, f"Quorum not reached: {len(votes)}/{required_votes}"

        cert = QuorumCertificate(
            tx_id=tx.tx_id,
            object_id=tx.object_id,
            to_version=tx.to_version,
            votes=votes,
        )

        # Commit across reachable partition
        for nid in reachable:
            self.nodes[nid].commit_transition(tx, cert, self.witness_pubkeys, required_votes)

        return True, cert, None, "FINALIZED"

    def submit_entanglement(
        self,
        intent: EntanglementIntent,
        entry_node_id: str = "node-0",
    ) -> Tuple[bool, List[QuorumCertificate], Optional[EquivocationPoisonPill], str]:
        """
        Atomically validate and commit all transitions in a Cross-Object Causal Entanglement.
        Two-phase local commit: verify & collect witness votes for ALL entangled objects
        before mutating any state, guaranteeing atomicity without global locks.
        """
        reachable = sorted(self._get_partition_for(entry_node_id))
        certs: List[QuorumCertificate] = []

        # Phase 1: Collect witness votes for every entangled object
        for tx in intent.transitions:
            obj = self.nodes[entry_node_id].store.get(tx.object_id)
            if obj is None:
                return False, [], None, f"Missing object {tx.object_id}"
            committee = WitnessCommittee.select_witnesses(
                all_witness_ids=reachable,
                object_id=tx.object_id,
                from_version=tx.from_version,
                prev_fold_digest=tx.prev_fold_digest,
                committee_size=min(self.committee_size, len(reachable)),
            )
            votes: List[WitnessVote] = []
            for wid in committee:
                vote, pill, reason = self.nodes[wid].vote_on_transition(tx)
                if pill is not None:
                    self.broadcast_poison_pill(pill, scope_nodes=set(reachable))
                    return False, [], pill, reason
                if vote is not None:
                    votes.append(vote)
            required = min(self.quorum_threshold, len(committee))
            if len(votes) < required:
                return False, [], None, f"Entanglement quorum failed on {tx.object_id}"
            certs.append(
                QuorumCertificate(
                    tx_id=tx.tx_id,
                    object_id=tx.object_id,
                    to_version=tx.to_version,
                    votes=votes,
                )
            )

        # Phase 2: Atomic commit across reachable nodes
        for tx, cert in zip(intent.transitions, certs):
            required = min(self.quorum_threshold, len(cert.votes))
            for nid in reachable:
                self.nodes[nid].commit_transition(tx, cert, self.witness_pubkeys, required)

        return True, certs, None, "ENTANGLEMENT_FINALIZED"
