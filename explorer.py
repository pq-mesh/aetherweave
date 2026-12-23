"""
AetherWeave Public Live Mainnet Explorer & Rate-Limited ZK Faucet (`explorer.py`).

Designed to run inside Docker alongside the 3 Singapore Genesis Seed Nodes
(`node-0:19001`, `node-1:19002`, `node-2:19003`) and expose a public, CORS-enabled
real-time Mainnet Explorer on port 18888.
"""

from __future__ import annotations

import asyncio
import json
import os
import secrets
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict, Tuple

from aetherweave.causal import CausalTransition, VectorClock
from aetherweave.crypto import PQIdentity
from aetherweave.p2p import P2PClient, _serialize_transition
from aetherweave.zk_folding import ZKHolographicEngine, pedersen_commit


def _parse_seed_env() -> Dict[str, Tuple[str, int]]:
    raw = os.environ.get(
        "AETHERWEAVE_EXPLORER_SEEDS",
        "node-0=node-0:19001,node-1=node-1:19002,node-2=node-2:19003",
    )
    out: Dict[str, Tuple[str, int]] = {}
    for item in raw.split(","):
        item = item.strip()
        if not item:
            continue
        nid, addr = item.split("=", 1)
        host, port_s = addr.rsplit(":", 1)
        out[nid.strip()] = (host.strip(), int(port_s))
    return out


SEED_NODES = _parse_seed_env()
PUBLIC_FAUCET_STATE: Dict[str, Any] = {}
LAST_FAUCET_BY_IP: Dict[str, float] = {}
FAUCET_COOLDOWN_SEC = 10.0


async def ensure_faucet_initialized() -> None:
    if PUBLIC_FAUCET_STATE:
        return
    ident = PQIdentity(name="mainnet-faucet", height=8)
    blind = secrets.randbelow(1 << 128) + 1
    bal = 50000
    commit = pedersen_commit(bal, blind)
    first_host, first_port = next(iter(SEED_NODES.values()))
    resp = await P2PClient.call(
        first_host,
        first_port,
        {
            "type": "REGISTER_GENESIS",
            "object_id": "atn:public_faucet",
            "owner_pubkey": ident.public_key,
            "initial_state": {
                "currency": "ATN",
                "role": "PUBLIC_ZK_FAUCET",
                "confidential_commitment": hex(commit),
            },
            "atn_balance": float(bal),
            "broadcast": True,
        },
        timeout=5.0,
    )
    PUBLIC_FAUCET_STATE.update(
        {
            "identity": ident,
            "balance": bal,
            "blinding": blind,
            "version": 0,
            "vc": VectorClock({"atn:public_faucet": 0}),
            "fold_digest": resp.get("fold_digest", ""),
        }
    )


async def fetch_live_mainnet() -> Dict[str, Any]:
    tasks = {
        nid: P2PClient.call(host, port, {"type": "STATUS"}, timeout=3.0)
        for nid, (host, port) in SEED_NODES.items()
    }
    raw = await asyncio.gather(*tasks.values(), return_exceptions=True)
    nodes = {}
    online = 0
    for nid, res in zip(tasks.keys(), raw):
        if isinstance(res, dict) and res.get("ok"):
            nodes[nid] = res
            online += 1
        else:
            nodes[nid] = {"ok": False, "node_id": nid, "error": str(res)}
    return {
        "protocol": "AetherWeave v3.0",
        "online_nodes": online,
        "total_nodes": len(SEED_NODES),
        "timestamp_utc": time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime()),
        "nodes": nodes,
    }


async def run_public_zk_faucet_tx(recipient_hint: str) -> Dict[str, Any]:
    await ensure_faucet_initialized()
    f = PUBLIC_FAUCET_STATE
    amount = 10
    if f["balance"] < amount:
        return {"ok": False, "error": "Faucet depleted"}

    recv_blind = secrets.randbelow(1 << 128) + 1
    proof, new_f_blind, _ = ZKHolographicEngine.create_confidential_transfer(
        sender_old_bal=f["balance"],
        sender_old_blind=f["blinding"],
        receiver_old_bal=0,
        receiver_old_blind=recv_blind,
        amount=amount,
        public_fee=0,
        bit_length=16,
    )
    new_vc = f["vc"].tick("atn:public_faucet")
    tx = CausalTransition(
        object_id="atn:public_faucet",
        from_version=f["version"],
        to_version=f["version"] + 1,
        prev_fold_digest=f["fold_digest"],
        new_state={
            "currency": "ATN",
            "role": "PUBLIC_ZK_FAUCET",
            "recipient": recipient_hint[:48],
            "confidential_commitment": hex(proof.sender_new_commit),
            "zk_proof_digest": proof.proof_digest[:24],
        },
        new_owner_pubkey=f["identity"].public_key,
        vector_clock=new_vc.to_dict(),
    ).sign_with(f["identity"])

    first_host, first_port = next(iter(SEED_NODES.values()))
    resp = await P2PClient.call(
        first_host,
        first_port,
        {
            "type": "SUBMIT_TRANSITION",
            "tx": _serialize_transition(tx),
            "zk_proof": proof.to_dict(),
        },
        timeout=10.0,
    )
    if resp.get("ok"):
        f["balance"] -= amount
        f["blinding"] = new_f_blind
        f["version"] += 1
        f["vc"] = new_vc
        f["fold_digest"] = resp["fold_digest"]
    return resp


EXPLORER_HTML = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>AetherWeave Live Mainnet Explorer — 全球实网浏览器与零知识水龙头</title>
  <style>
    :root { --bg:#050811; --card:#0c1427; --bd:#1e2f52; --cyan:#38bdf8; --green:#34d399; --gold:#fbbf24; --purple:#c084fc; --rose:#fb7185; --text:#e2e8f0; --muted:#94a3b8; }
    * { box-sizing:border-box; margin:0; padding:0; }
    body { font-family:"Segoe UI","PingFang SC",sans-serif; background:radial-gradient(circle at top,#132042,var(--bg) 60%); color:var(--text); padding:22px; }
    .wrap { max-width:1240px; margin:0 auto; }
    header { display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:12px; border-bottom:1px solid var(--bd); padding-bottom:16px; margin-bottom:20px; }
    h1 { font-size:1.5rem; background:linear-gradient(90deg,var(--cyan),var(--purple),var(--green)); -webkit-background-clip:text; -webkit-text-fill-color:transparent; }
    .sub { color:var(--muted); font-size:0.85rem; margin-top:4px; }
    .grid { display:grid; grid-template-columns:repeat(auto-fit,minmax(300px,1fr)); gap:16px; margin-bottom:20px; }
    .card { background:var(--card); border:1px solid var(--bd); border-radius:14px; padding:18px; }
    .dot { width:10px; height:10px; border-radius:50%; background:var(--green); display:inline-block; margin-right:7px; box-shadow:0 0 10px var(--green); }
    .dot.off { background:var(--rose); box-shadow:0 0 10px var(--rose); }
    .kv { font-size:0.83rem; color:var(--muted); line-height:1.75; margin-top:8px; }
    .kv b { color:var(--text); }
    .faucet-bar { display:flex; gap:10px; flex-wrap:wrap; margin-top:12px; }
    input { flex:1; min-width:240px; background:#050914; border:1px solid var(--bd); color:var(--text); padding:10px 14px; border-radius:9px; font-family:monospace; }
    button { background:linear-gradient(135deg,#0284c7,#7c3aed); color:#fff; border:none; padding:10px 18px; border-radius:9px; font-weight:700; cursor:pointer; }
    pre { background:#04070f; border:1px solid var(--bd); border-radius:10px; padding:14px; font-size:0.8rem; color:#cbd5e1; margin-top:12px; max-height:220px; overflow:auto; }
  </style>
</head>
<body>
  <div class="wrap">
    <header>
      <div>
        <h1>AetherWeave v3.0 全球实网浏览器 (Singapore Live Mainnet)</h1>
        <div class="sub">直连新加坡 3 节点 SQLite WAL 持久化公网主网 · 实时心跳监控 · 768-bit 零知识公开测试水龙头</div>
      </div>
      <div id="syncTime" style="font-family:monospace;font-size:0.82rem;color:var(--green);">Connecting...</div>
    </header>

    <div class="grid" id="nodeGrid"></div>

    <div class="card">
      <h2 style="font-size:1.1rem;">🛡️ 公开 768-bit 零知识测试水龙头（亲测真实跨节点共识与 O(1) 全息折叠）</h2>
      <p style="font-size:0.85rem;color:var(--muted);margin-top:4px;">输入任意抗量子地址（如 <code>atn1...</code> 或昵称），点击即可在新加坡 3 个真实节点上执行一笔 0 手续费零知识隐匿转账（每 IP 冷却 10 秒）：</p>
      <div class="faucet-bar">
        <input id="addrIn" placeholder="atn1_your_agent_or_wallet_address" value="atn1_visitor_demo" />
        <button onclick="sendFaucet()">⚡ 发起真实主网 ZK 交易 (+10 ATN)</button>
      </div>
      <pre id="txOut">等待发起实网零知识交易...</pre>
    </div>
  </div>
  <script>
    async function load() {
      const r = await fetch("/api/mainnet");
      const d = await r.json();
      document.getElementById("syncTime").textContent = `ONLINE ${d.online_nodes}/${d.total_nodes} · ${d.timestamp_utc}`;
      document.getElementById("nodeGrid").innerHTML = Object.values(d.nodes).map(n => `
        <div class="card">
          <div style="display:flex;justify-content:space-between;align-items:center;">
            <strong><span class="dot ${n.ok?'':'off'}"></span>${n.node_id}</strong>
            <span style="color:var(--cyan);font-size:0.78rem;">TCP :${n.port || '?'}</span>
          </div>
          <div class="kv">
            在线时长: <b>${n.uptime_sec ?? 0}s</b><br/>
            后量子公钥: <b>${n.pubkey || '-'}</b><br/>
            已见证 ZK 隐匿交易: <b style="color:var(--green)">${n.zk_tx_count ?? 0}</b><br/>
            毒丸拦截数: <b style="color:var(--rose)">${n.poison_pills ?? 0}</b> · 已知节点: <b>${n.known_peers ?? 0}</b><br/>
            收款地址: <b style="color:var(--gold)">${n.reward_address ? n.reward_address.slice(0,22)+'...' : '-'}</b>
          </div>
        </div>
      `).join("");
    }
    async function sendFaucet() {
      const addr = document.getElementById("addrIn").value || "atn1_visitor";
      document.getElementById("txOut").textContent = "正在生成 768-bit Pedersen 零知识证明并在新加坡 3 节点达成共识...";
      const r = await fetch("/api/faucet", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({recipient: addr})
      });
      document.getElementById("txOut").textContent = JSON.stringify(await r.json(), null, 2);
      load();
    }
    load();
    setInterval(load, 5000);
  </script>
</body>
</html>"""


class ExplorerHandler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:
        return

    def _send(self, code: int, ctype: str, body: bytes) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self) -> None:
        self._send(204, "text/plain", b"")

    def do_GET(self) -> None:
        if self.path == "/" or self.path == "/index.html":
            self._send(200, "text/html; charset=utf-8", EXPLORER_HTML.encode("utf-8"))
        elif self.path == "/api/mainnet":
            data = asyncio.run(fetch_live_mainnet())
            self._send(200, "application/json; charset=utf-8", json.dumps(data, ensure_ascii=False).encode("utf-8"))
        else:
            self._send(404, "application/json", b'{"error":"not_found"}')

    def do_POST(self) -> None:
        if self.path == "/api/faucet":
            client_ip = self.client_address[0]
            now = time.time()
            if now - LAST_FAUCET_BY_IP.get(client_ip, 0.0) < FAUCET_COOLDOWN_SEC:
                self._send(429, "application/json", b'{"ok":false,"error":"Rate limited: wait 10 seconds"}')
                return
            LAST_FAUCET_BY_IP[client_ip] = now
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length) if length > 0 else b"{}"
            try:
                body = json.loads(raw.decode("utf-8"))
            except Exception:
                body = {}
            recipient = str(body.get("recipient", "atn1_visitor"))
            try:
                res = asyncio.run(run_public_zk_faucet_tx(recipient))
                self._send(200, "application/json; charset=utf-8", json.dumps(res, ensure_ascii=False).encode("utf-8"))
            except Exception as exc:
                self._send(500, "application/json; charset=utf-8", json.dumps({"ok": False, "error": str(exc)}).encode("utf-8"))
        else:
            self._send(404, "application/json", b'{"error":"not_found"}')


def main() -> None:
    host = os.environ.get("EXPLORER_HOST", "0.0.0.0")
    port = int(os.environ.get("EXPLORER_PORT", "18888"))
    server = ThreadingHTTPServer((host, port), ExplorerHandler)
    print(f"[Explorer] Public Mainnet Explorer listening on http://{host}:{port}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
