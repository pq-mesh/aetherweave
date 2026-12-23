"""
AetherWeave & Aetheron (ATN) Command-Line Client (`aether_cli.py`).

Zero-KYC, permissionless CLI for anyone in the world to:
1. Generate an offline Post-Quantum XMSS-WOTS+ wallet identity (`keygen`)
2. Verify the Fair-Launch Mainnet Genesis Root Hash (`genesis-verify`)
3. Join an existing P2P mesh as a new live TCP witness node (`join`)
4. Query live node telemetry & Aetheron economics (`status`)
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys

from aetherweave.crypto import PQIdentity
from aetherweave.genesis import verify_genesis_file, write_genesis_file
from aetherweave.p2p import P2PClient, P2PNodeServer


def cmd_keygen(args: argparse.Namespace) -> None:
    ident = PQIdentity(name=args.name, height=args.height)
    wallet = {
        "name": args.name,
        "algorithm": "XMSS-WOTS+ (w=16, Post-Quantum)",
        "tree_height": args.height,
        "max_signatures": ident.max_signatures,
        "public_address": f"atn1{ident.public_key[:40]}",
        "public_key_hex": ident.public_key,
        "secret_seed_hex": ident._secret_seed.hex(),
    }
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump(wallet, f, indent=2, ensure_ascii=False)
        print(f"Post-Quantum wallet saved to {args.out}")
    print(json.dumps({k: v for k, v in wallet.items() if k != "secret_seed_hex"}, indent=2, ensure_ascii=False))


def cmd_genesis_verify(args: argparse.Namespace) -> None:
    path = args.file
    if not os.path.exists(path):
        write_genesis_file(path)
    ok, digest = verify_genesis_file(path)
    if ok:
        print(f"[VERIFIED] Fair-Launch Genesis Root Hash: {digest}")
    else:
        print(f"[FAILED] {digest}", file=sys.stderr)
        sys.exit(1)


async def _run_join(args: argparse.Namespace) -> None:
    seed_host, seed_port_s = args.seed.rsplit(":", 1)
    seed_port = int(seed_port_s)
    peers = {
        "seed-0": (seed_host, seed_port),
        args.id: (args.host, args.port),
    }
    server = P2PNodeServer(
        node_id=args.id,
        host=args.host,
        port=args.port,
        peers=peers,
        committee_size=3,
        quorum_threshold=2,
        key_height=args.height,
    )
    await server.start()
    discovered = await server.discover_peers()
    print(
        f"[AetherWeave] Node '{args.id}' joined P2P mesh on tcp://{args.host}:{args.port} "
        f"(seed={args.seed}, discovered_peers={len(discovered)}, PQ_pubkey={server.node.public_key[:16]}...)",
        flush=True,
    )
    if args.once:
        await server.stop()
        return
    try:
        await asyncio.Event().wait()
    finally:
        await server.stop()


def cmd_join(args: argparse.Namespace) -> None:
    asyncio.run(_run_join(args))


def cmd_status(args: argparse.Namespace) -> None:
    host, port_s = args.node.rsplit(":", 1)
    resp = asyncio.run(P2PClient.call(host, int(port_s), {"type": "STATUS"}, timeout=4.0))
    print(json.dumps(resp, indent=2, ensure_ascii=False))


def main() -> None:
    parser = argparse.ArgumentParser(prog="aether_cli", description="AetherWeave & Aetheron (ATN) Permissionless CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    p_kg = sub.add_parser("keygen", help="Generate offline Post-Quantum XMSS-WOTS+ wallet")
    p_kg.add_argument("--name", default="anonymous")
    p_kg.add_argument("--height", type=int, default=7)
    p_kg.add_argument("--out", default="")
    p_kg.set_defaults(func=cmd_keygen)

    p_gv = sub.add_parser("genesis-verify", help="Verify Fair-Launch Genesis Root Hash")
    p_gv.add_argument("--file", default="genesis.json")
    p_gv.set_defaults(func=cmd_genesis_verify)

    p_join = sub.add_parser("join", help="Join live P2P network as a permissionless witness node")
    p_join.add_argument("--id", default="community-node-1")
    p_join.add_argument("--host", default="127.0.0.1")
    p_join.add_argument("--port", type=int, default=19010)
    p_join.add_argument("--seed", default="43.156.0.138:19001")
    p_join.add_argument("--height", type=int, default=6)
    p_join.add_argument("--once", action="store_true", help="Connect, verify handshake, and exit (for smoke test)")
    p_join.set_defaults(func=cmd_join)

    p_st = sub.add_parser("status", help="Query a live AetherWeave node via TCP")
    p_st.add_argument("--node", default="43.156.0.138:19001")
    p_st.set_defaults(func=cmd_status)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
