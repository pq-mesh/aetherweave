"""
Standalone OS Process Daemon for a single AetherWeave P2P TCP Node.

Usage:
    python node_daemon.py --id node-0 --port 19001 --peers "node-0=127.0.0.1:19001,node-1=127.0.0.1:19002,..."
"""

from __future__ import annotations

import argparse
import asyncio
import signal
import sys
from typing import Dict, Tuple

from aetherweave.p2p import P2PNodeServer


def parse_peers(peers_str: str) -> Dict[str, Tuple[str, int]]:
    result: Dict[str, Tuple[str, int]] = {}
    for item in peers_str.split(","):
        item = item.strip()
        if not item:
            continue
        nid, addr = item.split("=", 1)
        host, port_s = addr.rsplit(":", 1)
        result[nid.strip()] = (host.strip(), int(port_s))
    return result


async def run_node(args: argparse.Namespace) -> None:
    peers = parse_peers(args.peers)
    server = P2PNodeServer(
        node_id=args.id,
        host=args.host,
        port=args.port,
        peers=peers,
        committee_size=args.committee,
        quorum_threshold=args.quorum,
        key_height=args.key_height,
    )
    await server.start()
    print(f"[AetherWeave] {args.id} listening on tcp://{args.host}:{args.port} (PQ pubkey={server.node.public_key[:16]}...)", flush=True)

    stop_event = asyncio.Event()

    def _stop(*_a: object) -> None:
        stop_event.set()

    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            signal.signal(sig, _stop)
        except Exception:
            pass

    try:
        await stop_event.wait()
    finally:
        await server.stop()


def main() -> None:
    parser = argparse.ArgumentParser(description="AetherWeave P2P TCP Node Daemon")
    parser.add_argument("--id", required=True, help="Node identifier (e.g. node-0)")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--peers", required=True, help="Comma-separated node_id=host:port list")
    parser.add_argument("--committee", type=int, default=5)
    parser.add_argument("--quorum", type=int, default=3)
    parser.add_argument("--key-height", type=int, default=9)
    args = parser.parse_args()
    try:
        asyncio.run(run_node(args))
    except KeyboardInterrupt:
        sys.exit(0)


if __name__ == "__main__":
    main()
