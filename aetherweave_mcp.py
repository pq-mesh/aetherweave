"""
AetherWeave & Aetheron (ATN) Native MCP Server (`aetherweave_mcp.py`).

Enables any MCP-compatible AI Agent (Antigravity, Claude, Cursor, Codex, custom agents)
to natively hold post-quantum XMSS-WOTS+ identities, verify the fair-launch genesis,
inspect the live multi-process P2P mesh, and execute zero-knowledge confidential
zero-fee micro-payments over standard JSON-RPC 2.0 stdio transport.
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
import urllib.request
from typing import Any, Dict, List

from aetherweave.crypto import PQIdentity
from aetherweave.economics import AetheronEconomicsEngine
from aetherweave.genesis import verify_genesis_file, write_genesis_file
from aetherweave.p2p import P2PClient

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_DASHBOARD_URL = os.environ.get("AETHERWEAVE_DASHBOARD_URL", "http://127.0.0.1:18888")
DEFAULT_SEED_HOST = os.environ.get("AETHERWEAVE_SEED_HOST", "127.0.0.1")
DEFAULT_SEED_PORT = int(os.environ.get("AETHERWEAVE_SEED_PORT", "19001"))

TOOLS_SCHEMA: List[Dict[str, Any]] = [
    {
        "name": "aether_keygen",
        "description": "Generate an offline Post-Quantum XMSS-WOTS+ wallet address for an AI Agent (Zero-KYC).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Agent or wallet alias", "default": "ai-agent"},
                "height": {"type": "integer", "description": "XMSS Merkle tree height (4..10)", "default": 6},
            },
        },
    },
    {
        "name": "aether_genesis_verify",
        "description": "Cryptographically verify the Fair-Launch Zero-PreMine Genesis Root Hash.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "aether_cluster_status",
        "description": "Query the live AetherWeave multi-process TCP P2P node for health, O(1) proofs, and Aetheron economics.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "host": {"type": "string", "default": "127.0.0.1"},
                "port": {"type": "integer", "default": 19001},
            },
        },
    },
    {
        "name": "aether_zk_pay",
        "description": "Execute a real 768-bit Zero-Knowledge confidential Aetheron (ATN) micro-payment on the live TCP mesh.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "dashboard_url": {"type": "string", "default": "http://127.0.0.1:18888"},
            },
        },
    },
    {
        "name": "aether_fee_quote",
        "description": "Calculate hyperbolic micro-payment fee (0 ATN within the 20 tx/epoch free quota).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "amount_atn": {"type": "number", "description": "Transfer amount in ATN", "default": 1.0},
                "tx_used_this_epoch": {"type": "integer", "description": "Transactions already sent this epoch", "default": 0},
                "local_load_ratio": {"type": "number", "description": "Local causal strand load (0.0 - 0.99)", "default": 0.1},
            },
        },
    },
]


def _http_post(url: str) -> Dict[str, Any]:
    req = urllib.request.Request(url, data=b"", method="POST")
    with urllib.request.urlopen(req, timeout=10) as resp:
        return json.loads(resp.read().decode("utf-8"))


def handle_tool_call(name: str, args: Dict[str, Any]) -> Dict[str, Any]:
    if name == "aether_keygen":
        alias = str(args.get("name", "ai-agent"))
        height = max(4, min(10, int(args.get("height", 6))))
        ident = PQIdentity(name=alias, height=height)
        return {
            "name": alias,
            "algorithm": "XMSS-WOTS+ (w=16, Post-Quantum)",
            "public_address": f"atn1{ident.public_key[:40]}",
            "public_key_hex": ident.public_key,
            "max_signatures": ident.max_signatures,
        }

    if name == "aether_genesis_verify":
        gpath = os.path.join(BASE_DIR, "genesis.json")
        if not os.path.exists(gpath):
            write_genesis_file(gpath)
        ok, digest = verify_genesis_file(gpath)
        return {"verified": ok, "genesis_root_hash": digest, "premine_atn": 0, "admin_keys": 0}

    if name == "aether_cluster_status":
        host = str(args.get("host", DEFAULT_SEED_HOST))
        port = int(args.get("port", DEFAULT_SEED_PORT))
        return asyncio.run(P2PClient.call(host, port, {"type": "STATUS"}, timeout=4.0))

    if name == "aether_zk_pay":
        url = str(args.get("dashboard_url", DEFAULT_DASHBOARD_URL)).rstrip("/") + "/api/zk-transfer"
        return _http_post(url)

    if name == "aether_fee_quote":
        amount = float(args.get("amount_atn", 1.0))
        used = int(args.get("tx_used_this_epoch", 0))
        load = float(args.get("local_load_ratio", 0.1))
        econ = AetheronEconomicsEngine()
        acc = econ.mint_genesis_account("agent_quote", 1000.0)
        acc.tx_count_this_epoch = used
        fee = econ.calculate_hyperbolic_fee("agent_quote", amount, load)
        remaining_free = max(0, econ.params.free_micro_quota_per_epoch - used)
        return {
            "amount_atn": amount,
            "fee_atn": fee,
            "free_quota_remaining": remaining_free,
            "zero_fee_eligible": fee == 0.0,
        }

    raise ValueError(f"Unknown tool: {name}")


def handle_rpc_request(req: Dict[str, Any]) -> Dict[str, Any] | None:
    req_id = req.get("id")
    method = req.get("method", "")
    params = req.get("params") or {}

    if method == "notifications/initialized":
        return None

    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": "2024-11-05",
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "aetherweave-mcp", "version": "1.0.0"},
            },
        }

    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS_SCHEMA}}

    if method == "tools/call":
        tname = params.get("name", "")
        targs = params.get("arguments") or {}
        try:
            out = handle_tool_call(tname, targs)
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps(out, ensure_ascii=False, indent=2)}],
                    "isError": False,
                },
            }
        except Exception as exc:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps({"error": str(exc)}, ensure_ascii=False)}],
                    "isError": True,
                },
            }

    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "error": {"code": -32601, "message": f"Method not found: {method}"},
    }


def main() -> None:
    for line in sys.stdin:
        line = line.lstrip("\ufeff").strip()
        if not line:
            continue
        try:
            req = json.loads(line)
            resp = handle_rpc_request(req)
            if resp is not None:
                sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
                sys.stdout.flush()
        except Exception as exc:
            err = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": str(exc)}}
            sys.stdout.write(json.dumps(err) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
