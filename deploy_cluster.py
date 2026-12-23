"""
One-Click Multi-Process Deployment Script for AetherWeave & Aetheron (ATN).

Spawns 5 independent OS processes running `node_daemon.py` on TCP ports 19001..19005,
verifies mesh readiness, bootstraps Aetheron genesis wallets, and launches the live
Web Operations Console at http://127.0.0.1:18888.
"""

from __future__ import annotations

import asyncio
import os
import subprocess
import sys
import time
from typing import List

from aetherweave.p2p import P2PClient
from dashboard import CLUSTER_NODES, run_dashboard


def build_peers_arg() -> str:
    return ",".join(f"{nid}={host}:{port}" for nid, (host, port) in CLUSTER_NODES.items())


async def wait_for_cluster_ready(timeout_sec: float = 20.0) -> bool:
    deadline = time.time() + timeout_sec
    while time.time() < deadline:
        ready = 0
        for nid, (host, port) in CLUSTER_NODES.items():
            try:
                resp = await P2PClient.call(host, port, {"type": "PING"}, timeout=1.0)
                if resp.get("ok"):
                    ready += 1
            except Exception:
                pass
        if ready == len(CLUSTER_NODES):
            return True
        await asyncio.sleep(0.35)
    return False


def main() -> None:
    base_dir = os.path.dirname(os.path.abspath(__file__))
    peers_arg = build_peers_arg()
    procs: List[subprocess.Popen] = []

    print("=" * 70)
    print(" Deploying AetherWeave 5-Node Real Multi-Process TCP P2P Cluster")
    print("=" * 70)

    reward_addr = os.environ.get("AETHERWEAVE_REWARD_ADDRESS", "").strip()
    reward_file = os.path.join(base_dir, "reward_address.txt")
    if not reward_addr and os.path.exists(reward_file):
        with open(reward_file, "r", encoding="utf-8") as f:
            reward_addr = f.read().strip()
    if reward_addr:
        print(f"  * Binding Public-Only Witness Reward Address (Cold Wallet Mode): {reward_addr}")

    try:
        for nid, (host, port) in CLUSTER_NODES.items():
            cmd = [
                sys.executable,
                os.path.join(base_dir, "node_daemon.py"),
                "--id", nid,
                "--host", host,
                "--port", str(port),
                "--peers", peers_arg,
                "--committee", "5",
                "--quorum", "3",
                "--key-height", "8",
            ]
            if reward_addr:
                cmd.extend(["--reward-address", reward_addr])
            proc = subprocess.Popen(cmd, cwd=base_dir)
            procs.append(proc)
            print(f"  -> Spawned {nid} (PID={proc.pid}) on tcp://{host}:{port}")

        print("Waiting for all 5 TCP node processes to finish post-quantum keygen & bind...")
        ok = asyncio.run(wait_for_cluster_ready(timeout_sec=25.0))
        if not ok:
            raise RuntimeError("Cluster failed to become ready in time")

        print("ALL 5 INDEPENDENT TCP NODE PROCESSES ARE LIVE & CONNECTED!")
        print("Launching Live Web Operations Console at http://127.0.0.1:18888 ...")
        print("Press Ctrl+C to gracefully shut down the entire cluster.")
        run_dashboard(host="127.0.0.1", port=18888)
    except KeyboardInterrupt:
        print("\nShutting down AetherWeave cluster...")
    finally:
        for proc in procs:
            try:
                proc.terminate()
            except Exception:
                pass
        for proc in procs:
            try:
                proc.wait(timeout=3)
            except Exception:
                proc.kill()
        print("All cluster processes terminated cleanly.")


if __name__ == "__main__":
    main()
