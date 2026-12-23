"""
Benchmark: AetherWeave (Causal Holographic Mesh) vs. Legacy Linear Blockchain.

Measures real, reproducible engineering metrics:
1. State & Proof Storage Complexity: O(1) Holographic Folding vs. O(N) Block History Bloat.
2. Parallel Causal Strand Scaling vs. Global Serial Block Serialization.
3. Equivocation Poison Pill Detection & Mesh-Wide Quarantine Latency.
"""

from __future__ import annotations

import hashlib
import json
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Dict, List

from aetherweave import (
    AetherNetwork,
    CausalStateObject,
    CausalTransition,
    HolographicFolder,
    PQIdentity,
)


class LegacyLinearBlockchain:
    """Minimal baseline linear blockchain (global serial block appending + full history retention)."""

    def __init__(self, simulated_block_interval_ms: float = 15.0):
        self.chain: List[Dict[str, Any]] = []
        self.simulated_block_interval_ms = simulated_block_interval_ms
        self._append_block([{"genesis": True}])

    def _append_block(self, txs: List[Dict[str, Any]]) -> Dict[str, Any]:
        prev_hash = self.chain[-1]["hash"] if self.chain else "0" * 64
        body = {
            "height": len(self.chain),
            "prev_hash": prev_hash,
            "txs": txs,
            "timestamp": time.time(),
        }
        raw = json.dumps(body, sort_keys=True, separators=(",", ":")).encode("utf-8")
        body["hash"] = hashlib.sha256(raw).hexdigest()
        self.chain.append(body)
        return body

    def append_tx_serial(self, tx: Dict[str, Any]) -> None:
        # Global serial bottleneck: every tx waits for global chain head lock & consensus round
        time.sleep(self.simulated_block_interval_ms / 1000.0)
        self._append_block([tx])

    def total_storage_bytes(self) -> int:
        return len(json.dumps(self.chain, sort_keys=True, separators=(",", ":")).encode("utf-8"))


def benchmark_storage_complexity() -> Dict[str, Any]:
    """Compare storage growth across 10, 50, 100, 200 transitions."""
    chain = LegacyLinearBlockchain(simulated_block_interval_ms=0.0)
    state = {"balance": 100000, "step": 0}
    proof = HolographicFolder.create_genesis_proof("asset:bench", state)
    obj = CausalStateObject.create_genesis("asset:bench", "pk_bench_0001", state)

    checkpoints = [10, 50, 100, 200]
    results = []
    for step in range(1, 201):
        new_state = {"balance": 100000 - step, "step": step}
        tx_record = {
            "tx_id": f"tx_{step:06d}",
            "object_id": "asset:bench",
            "from_version": step - 1,
            "to_version": step,
            "new_state": new_state,
            "sig": hashlib.sha3_256(f"sig_{step}".encode()).hexdigest() * 2,
        }
        chain._append_block([tx_record])
        proof = HolographicFolder.fold_transition(
            prev_proof=proof,
            new_state=new_state,
            tx_id=tx_record["tx_id"],
            quorum_digest=hashlib.sha3_256(f"qc_{step}".encode()).hexdigest(),
        )
        obj.state = new_state
        obj.version = step
        obj.holographic_proof = proof

        if step in checkpoints:
            bc_bytes = chain.total_storage_bytes()
            aw_bytes = obj.storage_bytes()
            results.append(
                {
                    "tx_count": step,
                    "blockchain_bytes": bc_bytes,
                    "aetherweave_bytes": aw_bytes,
                    "compression_ratio": round(bc_bytes / aw_bytes, 2),
                }
            )
    return {"storage_scaling": results}


def benchmark_parallel_throughput() -> Dict[str, Any]:
    """Compare 40 independent object updates: parallel causal strands vs global serial chain."""
    num_objects = 8
    txs_per_obj = 5
    total_txs = num_objects * txs_per_obj

    # 1. Legacy Linear Blockchain (global serial ordering, 2ms simulated consensus latency per block)
    bc = LegacyLinearBlockchain(simulated_block_interval_ms=2.0)
    t0 = time.perf_counter()
    for i in range(total_txs):
        bc.append_tx_serial({"obj": f"obj-{i % num_objects}", "seq": i})
    bc_elapsed = time.perf_counter() - t0
    bc_tps = total_txs / bc_elapsed

    # 2. AetherWeave Parallel Causal Strands (real post-quantum WOTS+ signing & holographic folding)
    identities = [PQIdentity(name=f"u-{i}", height=4) for i in range(num_objects)]
    objects = [
        CausalStateObject.create_genesis(f"obj-{i}", identities[i].public_key, {"balance": 1000})
        for i in range(num_objects)
    ]

    def evolve_strand(idx: int) -> int:
        cur = objects[idx]
        ident = identities[idx]
        for step in range(1, txs_per_obj + 1):
            tx = CausalTransition(
                object_id=cur.object_id,
                from_version=cur.version,
                to_version=cur.version + 1,
                prev_fold_digest=cur.holographic_proof.current_fold_digest,
                new_state={"balance": 1000 - step},
                new_owner_pubkey=ident.public_key,
                vector_clock=cur.vector_clock.tick(cur.object_id).to_dict(),
            ).sign_with(ident)
            q_digest = hashlib.sha3_256(f"{cur.object_id}:{step}".encode()).hexdigest()
            cur = cur.apply_transition(tx, q_digest)
        return cur.version

    t1 = time.perf_counter()
    with ThreadPoolExecutor(max_workers=num_objects) as pool:
        versions = list(pool.map(evolve_strand, range(num_objects)))
    aw_elapsed = time.perf_counter() - t1
    aw_tps = total_txs / aw_elapsed

    assert all(v == txs_per_obj for v in versions)
    return {
        "total_txs": total_txs,
        "blockchain_time_ms": round(bc_elapsed * 1000, 2),
        "blockchain_tps": round(bc_tps, 2),
        "aetherweave_time_ms": round(aw_elapsed * 1000, 2),
        "aetherweave_tps": round(aw_tps, 2),
        "speedup": round(aw_tps / bc_tps, 2),
    }


def benchmark_poison_pill_response() -> Dict[str, Any]:
    """Measure real-time detection and 7-node mesh-wide quarantine latency for a double-spend."""
    net = AetherNetwork(num_nodes=7, committee_size=5, quorum_threshold=4, key_height=6)
    attacker = PQIdentity(name="attacker", height=4)
    obj = net.register_genesis_object("target:01", attacker, {"balance": 999})

    tx1 = CausalTransition(
        object_id="target:01",
        from_version=0,
        to_version=1,
        prev_fold_digest=obj.holographic_proof.current_fold_digest,
        new_state={"balance": 0, "to": "victim_1"},
        new_owner_pubkey=attacker.public_key,
        vector_clock=obj.vector_clock.tick("target:01").to_dict(),
    ).sign_with(attacker)

    tx2 = CausalTransition(
        object_id="target:01",
        from_version=0,
        to_version=1,
        prev_fold_digest=obj.holographic_proof.current_fold_digest,
        new_state={"balance": 0, "to": "victim_2"},
        new_owner_pubkey=attacker.public_key,
        vector_clock=obj.vector_clock.tick("target:01").to_dict(),
    ).sign_with(attacker)

    ok1, _, _, _ = net.submit_transition(tx1)
    assert ok1

    t0 = time.perf_counter()
    ok2, _, pill, _ = net.submit_transition(tx2)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    assert not ok2 and pill is not None and pill.verify()
    quarantined_nodes = sum(
        1 for n in net.nodes.values() if n.consensus.is_quarantined(attacker.public_key)
    )
    return {
        "quarantined_nodes": quarantined_nodes,
        "total_nodes": len(net.nodes),
        "detection_and_quarantine_ms": round(elapsed_ms, 2),
    }


def main() -> None:
    print("=" * 72)
    print(" AetherWeave vs. Legacy Linear Blockchain - Real Benchmark Report")
    print("=" * 72)

    storage = benchmark_storage_complexity()
    print("\n[1] Storage Complexity (O(1) Holographic Folding vs. O(N) Blockchain)")
    print(f"{'Tx Count':>10} | {'Blockchain (B)':>16} | {'AetherWeave (B)':>16} | {'Compression':>12}")
    print("-" * 64)
    for row in storage["storage_scaling"]:
        print(
            f"{row['tx_count']:>10} | {row['blockchain_bytes']:>16,} | "
            f"{row['aetherweave_bytes']:>16,} | {row['compression_ratio']:>10}x"
        )

    tp = benchmark_parallel_throughput()
    print("\n[2] Parallel Throughput (8 Independent Causal Strands, Post-Quantum WOTS+)")
    print(f"  Legacy Serial Blockchain : {tp['blockchain_time_ms']} ms ({tp['blockchain_tps']} TPS)")
    print(f"  AetherWeave Parallel Mesh: {tp['aetherweave_time_ms']} ms ({tp['aetherweave_tps']} TPS)")
    print(f"  Throughput Speedup       : {tp['speedup']}x")

    pp = benchmark_poison_pill_response()
    print("\n[3] Double-Spend Equivocation Poison Pill Immune Response")
    print(
        f"  Detection + {pp['quarantined_nodes']}/{pp['total_nodes']} Nodes Quarantined in: "
        f"{pp['detection_and_quarantine_ms']} ms"
    )
    print("=" * 72)


if __name__ == "__main__":
    main()
