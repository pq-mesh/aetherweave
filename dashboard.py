"""
Live Web Operations Console for the Deployed Multi-Process AetherWeave TCP Cluster.

Talks over real TCP sockets to live `node_daemon.py` OS processes on ports 19001..19005,
allowing real-time inspection, Zero-Knowledge Confidential Aetheron (ATN) transfers,
live cross-process Double-Spend Poison Pill injection, and Epoch advancement.
"""

from __future__ import annotations

import asyncio
import json
import secrets
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict, Tuple

from aetherweave.causal import CausalTransition, VectorClock
from aetherweave.crypto import PQIdentity
from aetherweave.p2p import P2PClient, _serialize_transition
from aetherweave.zk_folding import ZKHolographicEngine, pedersen_commit

CLUSTER_NODES: Dict[str, Tuple[str, int]] = {
    "node-0": ("127.0.0.1", 19001),
    "node-1": ("127.0.0.1", 19002),
    "node-2": ("127.0.0.1", 19003),
    "node-3": ("127.0.0.1", 19004),
    "node-4": ("127.0.0.1", 19005),
}

# Live demo wallet state held by the console for issuing real PQ + ZK transactions
DEMO_WALLETS: Dict[str, Dict[str, Any]] = {}


def init_demo_wallets() -> None:
    if DEMO_WALLETS:
        return
    for name, bal in [("atn:alice", 10000), ("atn:bob", 5000), ("atn:mallory", 2000)]:
        ident = PQIdentity(name=name, height=7)
        blind = secrets.randbelow(1 << 128) + 1
        commit = pedersen_commit(bal, blind)
        DEMO_WALLETS[name] = {
            "identity": ident,
            "balance": bal,
            "blinding": blind,
            "commitment": hex(commit),
            "version": 0,
            "vc": VectorClock({name: 0}),
            "fold_digest": "",
        }


async def bootstrap_genesis_on_cluster() -> Dict[str, Any]:
    init_demo_wallets()
    host, port = CLUSTER_NODES["node-0"]
    results = {}
    for oid, w in DEMO_WALLETS.items():
        resp = await P2PClient.call(
            host,
            port,
            {
                "type": "REGISTER_GENESIS",
                "object_id": oid,
                "owner_pubkey": w["identity"].public_key,
                "initial_state": {
                    "currency": "ATN",
                    "confidential_commitment": w["commitment"],
                    "privacy_mode": "ZK_PEDERSEN_HSF",
                },
                "atn_balance": float(w["balance"]),
                "broadcast": True,
            },
        )
        if resp.get("ok"):
            w["fold_digest"] = resp["fold_digest"]
        results[oid] = resp
    return results


async def fetch_cluster_status() -> Dict[str, Any]:
    tasks = {
        nid: P2PClient.call(host, port, {"type": "STATUS"}, timeout=2.5)
        for nid, (host, port) in CLUSTER_NODES.items()
    }
    raw = await asyncio.gather(*tasks.values(), return_exceptions=True)
    nodes_status = {}
    for nid, res in zip(tasks.keys(), raw):
        if isinstance(res, dict) and res.get("ok"):
            nodes_status[nid] = res
        else:
            nodes_status[nid] = {"ok": False, "node_id": nid, "error": str(res)}
    return {
        "nodes": nodes_status,
        "wallets": {
            oid: {
                "version": w["version"],
                "local_secret_balance_atn": w["balance"],
                "public_commitment_prefix": w["commitment"][:22] + "...",
            }
            for oid, w in DEMO_WALLETS.items()
        },
    }


async def execute_live_zk_transfer(amount: int = 125) -> Dict[str, Any]:
    init_demo_wallets()
    alice = DEMO_WALLETS["atn:alice"]
    bob = DEMO_WALLETS["atn:bob"]
    if alice["balance"] < amount:
        return {"ok": False, "error": "Alice confidential balance insufficient"}

    proof, new_a_blind, new_b_blind = ZKHolographicEngine.create_confidential_transfer(
        sender_old_bal=alice["balance"],
        sender_old_blind=alice["blinding"],
        receiver_old_bal=bob["balance"],
        receiver_old_blind=bob["blinding"],
        amount=amount,
        public_fee=0,
        bit_length=16,
    )

    new_vc = alice["vc"].tick("atn:alice")
    tx = CausalTransition(
        object_id="atn:alice",
        from_version=alice["version"],
        to_version=alice["version"] + 1,
        prev_fold_digest=alice["fold_digest"],
        new_state={
            "currency": "ATN",
            "confidential_commitment": hex(proof.sender_new_commit),
            "zk_proof_digest": proof.proof_digest[:24],
            "privacy_mode": "ZK_PEDERSEN_HSF",
        },
        new_owner_pubkey=alice["identity"].public_key,
        vector_clock=new_vc.to_dict(),
    ).sign_with(alice["identity"])

    host, port = CLUSTER_NODES["node-0"]
    resp = await P2PClient.call(
        host,
        port,
        {
            "type": "SUBMIT_TRANSITION",
            "tx": _serialize_transition(tx),
            "zk_proof": proof.to_dict(),
        },
        timeout=10.0,
    )
    if resp.get("ok"):
        alice["balance"] -= amount
        alice["blinding"] = new_a_blind
        alice["commitment"] = hex(proof.sender_new_commit)
        alice["version"] += 1
        alice["vc"] = new_vc
        alice["fold_digest"] = resp["fold_digest"]

        bob["balance"] += amount
        bob["blinding"] = new_b_blind
        bob["commitment"] = hex(proof.receiver_new_commit)
    return resp


async def execute_live_double_spend() -> Dict[str, Any]:
    init_demo_wallets()
    m = DEMO_WALLETS["atn:mallory"]
    tx1 = CausalTransition(
        object_id="atn:mallory",
        from_version=m["version"],
        to_version=m["version"] + 1,
        prev_fold_digest=m["fold_digest"],
        new_state={"currency": "ATN", "spend": "honest_merchant_A"},
        new_owner_pubkey=m["identity"].public_key,
        vector_clock=m["vc"].tick("atn:mallory").to_dict(),
    ).sign_with(m["identity"])

    tx2 = CausalTransition(
        object_id="atn:mallory",
        from_version=m["version"],
        to_version=m["version"] + 1,
        prev_fold_digest=m["fold_digest"],
        new_state={"currency": "ATN", "spend": "evil_double_spend_B"},
        new_owner_pubkey=m["identity"].public_key,
        vector_clock=m["vc"].tick("atn:mallory").to_dict(),
    ).sign_with(m["identity"])

    host, port = CLUSTER_NODES["node-1"]
    r1 = await P2PClient.call(host, port, {"type": "SUBMIT_TRANSITION", "tx": _serialize_transition(tx1)}, timeout=8.0)
    r2 = await P2PClient.call(host, port, {"type": "SUBMIT_TRANSITION", "tx": _serialize_transition(tx2)}, timeout=8.0)
    return {"first_tx": r1, "double_spend_response": r2}


async def execute_advance_epoch() -> Dict[str, Any]:
    host, port = CLUSTER_NODES["node-0"]
    return await P2PClient.call(host, port, {"type": "ADVANCE_EPOCH", "broadcast": True}, timeout=5.0)


HTML_PAGE = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8" />
  <title>AetherWeave & Aetheron (ATN) 实网多进程集群控制台</title>
  <style>
    :root { --bg:#060a14; --card:#0d1629; --bd:#1c2d4d; --cyan:#38bdf8; --green:#34d399; --gold:#fbbf24; --rose:#fb7185; --purple:#c084fc; --text:#e2e8f0; --muted:#94a3b8; }
    * { box-sizing:border-box; margin:0; padding:0; }
    body { font-family:"Segoe UI","PingFang SC",sans-serif; background:radial-gradient(circle at top,#111d3a,var(--bg) 65%); color:var(--text); padding:20px; }
    .wrap { max-width:1320px; margin:0 auto; }
    header { display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:12px; border-bottom:1px solid var(--bd); padding-bottom:14px; margin-bottom:18px; }
    h1 { font-size:1.45rem; background:linear-gradient(90deg,var(--cyan),var(--purple),var(--green)); -webkit-background-clip:text; -webkit-text-fill-color:transparent; }
    .sub { font-size:0.84rem; color:var(--muted); margin-top:4px; }
    .btns { display:flex; gap:10px; flex-wrap:wrap; }
    button { background:#14213d; color:var(--text); border:1px solid var(--bd); padding:9px 14px; border-radius:8px; font-weight:600; cursor:pointer; font-size:0.85rem; }
    button:hover { border-color:var(--cyan); box-shadow:0 0 12px rgba(56,189,248,0.25); }
    button.zk { background:linear-gradient(135deg,#0284c7,#7c3aed); border:none; }
    button.ds { border-color:rgba(251,113,133,0.6); color:var(--rose); }
    button.ep { border-color:rgba(52,211,153,0.6); color:var(--green); }
    .grid { display:grid; grid-template-columns:repeat(auto-fit,minmax(235px,1fr)); gap:14px; margin-bottom:18px; }
    .card { background:var(--card); border:1px solid var(--bd); border-radius:12px; padding:14px; }
    .node-head { display:flex; justify-content:space-between; align-items:center; margin-bottom:8px; }
    .dot { width:9px; height:9px; border-radius:50%; background:var(--green); display:inline-block; margin-right:6px; box-shadow:0 0 8px var(--green); }
    .dot.off { background:var(--rose); box-shadow:0 0 8px var(--rose); }
    .kv { font-size:0.8rem; color:var(--muted); line-height:1.65; }
    .kv b { color:var(--text); }
    .econ-grid { display:grid; grid-template-columns:repeat(4,1fr); gap:12px; margin-bottom:18px; }
    .stat { background:#0a1222; border:1px solid var(--bd); border-radius:10px; padding:12px; text-align:center; }
    .stat .l { font-size:0.76rem; color:var(--muted); }
    .stat .v { font-size:1.25rem; font-weight:700; margin-top:4px; color:var(--cyan); }
    pre { background:#050912; border:1px solid var(--bd); border-radius:10px; padding:12px; font-size:0.78rem; color:#cbd5e1; max-height:220px; overflow:auto; }
  </style>
</head>
<body>
  <div class="wrap">
    <header>
      <div>
        <h1>AetherWeave 实网多进程集群 &amp; Aetheron (ATN) 经济学控制台</h1>
        <div class="sub">直连 5 个真实 TCP OS 进程 (127.0.0.1:19001~19005) · 768-bit 零知识 Pedersen 全息隐私 · 负熵热力学货币</div>
      </div>
      <div class="btns">
        <button class="zk" onclick="doZK()">🛡️ 发起真实 ZK 隐匿 ATN 转账</button>
        <button class="ds" onclick="doDoubleSpend()">☠️ 注入跨进程双花 (触发数学毒丸)</button>
        <button class="ep" onclick="doEpoch()">⏳ 推进 Aetheron 经济学纪元</button>
        <button onclick="refresh()">↻ 刷新实网状态</button>
      </div>
    </header>

    <div class="econ-grid" id="econGrid"></div>
    <div class="grid" id="nodesGrid"></div>

    <div class="card">
      <h3 style="font-size:0.92rem;color:var(--muted);margin-bottom:8px;">实时 TCP P2P 交易与密码学回执日志</h3>
      <pre id="logOut">正在连接 5 个真实 TCP 节点进程...</pre>
    </div>
  </div>
  <script>
    function setLog(obj) {
      document.getElementById("logOut").textContent = JSON.stringify(obj, null, 2);
    }
    async function refresh() {
      const r = await fetch("/api/cluster");
      const data = await r.json();
      const nodes = Object.values(data.nodes);
      const firstOk = nodes.find(n => n.ok);
      if (firstOk && firstOk.economics) {
        const e = firstOk.economics;
        document.getElementById("econGrid").innerHTML = `
          <div class="stat"><div class="l">Aetheron (ATN) 总供给</div><div class="v">${e.total_supply_atn.toLocaleString()} ATN</div></div>
          <div class="stat"><div class="l">当前热力学纪元 (Epoch)</div><div class="v" style="color:var(--green)">#${e.current_epoch}</div></div>
          <div class="stat"><div class="l">公共见证安全池 (Commons Pool)</div><div class="v" style="color:var(--gold)">${e.commons_security_pool_atn.toFixed(4)} ATN</div></div>
          <div class="stat"><div class="l">休眠熵回流总量 (Demurrage)</div><div class="v" style="color:var(--purple)">${e.cumulative_demurrage_recycled_atn.toFixed(4)} ATN</div></div>
        `;
      }
      document.getElementById("nodesGrid").innerHTML = nodes.map(n => `
        <div class="card">
          <div class="node-head">
            <strong><span class="dot ${n.ok ? '' : 'off'}"></span>${n.node_id}</strong>
            <span style="font-size:0.75rem;color:var(--cyan)">TCP :${n.port || '?'}</span>
          </div>
          <div class="kv">
            OS PID: <b>${n.pid || 'OFFLINE'}</b><br/>
            后量子公钥: <b>${n.pubkey || '-'}</b><br/>
            收款地址: <b style="color:var(--gold)">${n.reward_address ? n.reward_address.slice(0,18)+'...' : '-'}</b><br/>
            已赚奖励: <b style="color:var(--green)">${(n.reward_balance_atn ?? 0).toFixed(4)} ATN</b> (功绩 ${n.reward_merit_score ?? 0})<br/>
            ZK 隐匿交易数: <b style="color:var(--cyan)">${n.zk_tx_count ?? 0}</b> · 毒丸: <b style="color:var(--rose)">${n.poison_pills ?? 0}</b>
          </div>
        </div>
      `).join("");
    }
    async function doZK() {
      setLog({status: "正在生成 768-bit Pedersen 零知识守恒+范围证明并广播至 5 个 TCP 节点进程..."});
      const r = await fetch("/api/zk-transfer", {method:"POST"});
      setLog(await r.json());
      refresh();
    }
    async function doDoubleSpend() {
      setLog({status: "正在向 TCP 集群注入同版本冲突双花交易..."});
      const r = await fetch("/api/double-spend", {method:"POST"});
      setLog(await r.json());
      refresh();
    }
    async function doEpoch() {
      const r = await fetch("/api/advance-epoch", {method:"POST"});
      setLog(await r.json());
      refresh();
    }
    refresh();
    setInterval(refresh, 4000);
  </script>
</body>
</html>"""


class DashboardHandler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:
        return  # Keep console clean

    def _send_json(self, data: Any, status: int = 200) -> None:
        raw = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self) -> None:
        if self.path == "/":
            raw = HTML_PAGE.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
        elif self.path == "/api/cluster":
            data = asyncio.run(fetch_cluster_status())
            self._send_json(data)
        else:
            self._send_json({"error": "not_found"}, status=404)

    def do_POST(self) -> None:
        if self.path == "/api/zk-transfer":
            res = asyncio.run(execute_live_zk_transfer(125))
            self._send_json(res)
        elif self.path == "/api/double-spend":
            res = asyncio.run(execute_live_double_spend())
            self._send_json(res)
        elif self.path == "/api/advance-epoch":
            res = asyncio.run(execute_advance_epoch())
            self._send_json(res)
        else:
            self._send_json({"error": "not_found"}, status=404)


def run_dashboard(host: str = "127.0.0.1", port: int = 18888) -> None:
    asyncio.run(bootstrap_genesis_on_cluster())
    server = ThreadingHTTPServer((host, port), DashboardHandler)
    print(f"[Dashboard] Live AetherWeave Console running at http://{host}:{port}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    run_dashboard()
