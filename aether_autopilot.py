"""
AetherWeave Mainnet Autopilot & 24/7 Health Sentinel (`aether_autopilot.py`).

Continuously monitors live public Genesis Seed Nodes (Singapore 43.156.0.138:19001..19003),
tracks TCP latency, peer growth, ZK transaction count, Poison-Pill alerts, and cold-wallet
ATN rewards, and writes automated Markdown/JSON operational telemetry reports.

Usage:
    python aether_autopilot.py --once
    python aether_autopilot.py --interval 300
"""

from __future__ import annotations

import argparse
import asyncio
import datetime
import json
import os
import sys
import time
from typing import Any, Dict, List, Tuple

from aetherweave.p2p import P2PClient

DEFAULT_SEEDS: List[Tuple[str, str, int]] = [
    ("sg-seed-0", "43.156.0.138", 19001),
    ("sg-seed-1", "43.156.0.138", 19002),
    ("sg-seed-2", "43.156.0.138", 19003),
]


async def probe_seed(name: str, host: str, port: int, timeout: float = 5.0) -> Dict[str, Any]:
    t0 = time.perf_counter()
    try:
        resp = await P2PClient.call(host, port, {"type": "STATUS"}, timeout=timeout)
        latency_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        if resp.get("ok"):
            return {
                "seed": name,
                "endpoint": f"{host}:{port}",
                "online": True,
                "latency_ms": latency_ms,
                "uptime_sec": resp.get("uptime_sec", 0),
                "pubkey": resp.get("pubkey", ""),
                "reward_address": resp.get("reward_address", ""),
                "reward_balance_atn": resp.get("reward_balance_atn", 0.0),
                "reward_merit_score": resp.get("reward_merit_score", 0.0),
                "known_peers": resp.get("known_peers", 0),
                "zk_tx_count": resp.get("zk_tx_count", 0),
                "poison_pills": resp.get("poison_pills", 0),
                "total_supply_atn": resp.get("economics", {}).get("total_supply_atn", 0.0),
                "commons_pool_atn": resp.get("economics", {}).get("commons_security_pool_atn", 0.0),
            }
        return {"seed": name, "endpoint": f"{host}:{port}", "online": False, "error": str(resp)}
    except Exception as exc:
        return {"seed": name, "endpoint": f"{host}:{port}", "online": False, "error": str(exc)}


async def run_probe_cycle(output_dir: str) -> Dict[str, Any]:
    results = await asyncio.gather(*(probe_seed(n, h, p) for n, h, p in DEFAULT_SEEDS))
    online_count = sum(1 for r in results if r["online"])
    now_utc = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

    report = {
        "timestamp_utc": now_utc,
        "online_seeds": online_count,
        "total_seeds": len(results),
        "healthy": online_count >= 2,
        "seeds": results,
    }

    os.makedirs(output_dir, exist_ok=True)
    with open(os.path.join(output_dir, "mainnet_status.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)

    md_lines = [
        "# AetherWeave Mainnet Live Telemetry Report",
        "",
        f"- **Updated**: `{now_utc}`",
        f"- **Mainnet Health**: `{'HEALTHY' if report['healthy'] else 'DEGRADED'}` ({online_count}/{len(results)} Singapore Genesis Seeds Online)",
        "",
        "| Seed | Endpoint | Status | Latency | Uptime (s) | Reward Addr | Earned ATN | ZK Txs | Poison Pills |",
        "| :--- | :--- | :---: | :---: | :---: | :--- | :---: | :---: | :---: |",
    ]
    for r in results:
        if r["online"]:
            addr_short = r["reward_address"][:16] + "..." if len(r["reward_address"]) > 16 else r["reward_address"]
            md_lines.append(
                f"| `{r['seed']}` | `{r['endpoint']}` | ONLINE | {r['latency_ms']} ms | {r['uptime_sec']} | `{addr_short}` | {r['reward_balance_atn']} | {r['zk_tx_count']} | {r['poison_pills']} |"
            )
        else:
            md_lines.append(
                f"| `{r['seed']}` | `{r['endpoint']}` | OFFLINE | - | - | - | - | - | {r.get('error', 'unreachable')} |"
            )

    with open(os.path.join(output_dir, "MAINNET_STATUS.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(md_lines) + "\n")

    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="AetherWeave 24/7 Mainnet Autopilot Sentinel")
    parser.add_argument("--once", action="store_true", help="Run a single probe cycle and exit")
    parser.add_argument("--strict", action="store_true", help="Exit with code 1 if mainnet health is degraded")
    parser.add_argument("--interval", type=int, default=300, help="Seconds between probe cycles in daemon mode")
    parser.add_argument("--out-dir", default="ops_reports", help="Directory to write telemetry reports")
    args = parser.parse_args()

    if args.once:
        rep = asyncio.run(run_probe_cycle(args.out_dir))
        print(json.dumps(rep, indent=2, ensure_ascii=False))
        if args.strict and not rep["healthy"]:
            sys.exit(1)
        return

    print(f"[Autopilot] Starting 24/7 Mainnet Sentinel (interval={args.interval}s)...", flush=True)
    while True:
        rep = asyncio.run(run_probe_cycle(args.out_dir))
        print(
            f"[{rep['timestamp_utc']}] Mainnet={'HEALTHY' if rep['healthy'] else 'DEGRADED'} "
            f"({rep['online_seeds']}/{rep['total_seeds']} online)",
            flush=True,
        )
        time.sleep(args.interval)


if __name__ == "__main__":
    main()
