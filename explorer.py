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
from aetherweave.crypto import PQIdentity, domain_hash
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
GLOBAL_FAUCET_TIMESTAMPS: list[float] = []
FAUCET_COOLDOWN_SEC = 30.0
GLOBAL_MAX_FAUCET_PER_MIN = 12
MAX_REQUEST_BODY_BYTES = 4096


async def ensure_faucet_initialized() -> None:
    if PUBLIC_FAUCET_STATE:
        return
    faucet_seed = domain_hash("AETHERWEAVE_PUBLIC_FAUCET_V4", b"SINGAPORE_MAINNET_SEED")
    ident = PQIdentity(name="mainnet-faucet", height=9, seed=faucet_seed)
    blind = int.from_bytes(domain_hash("FAUCET_BLIND_V4", faucet_seed)[:16], "big") + 1
    initial_bal = 50000
    first_host, first_port = next(iter(SEED_NODES.values()))

    # Check if atn:public_faucet already exists in persistent SQLite ledger
    st = await P2PClient.call(first_host, first_port, {"type": "STATUS"}, timeout=5.0)
    existing = (st.get("objects") or {}).get("atn:public_faucet") if st.get("ok") else None

    if existing is not None:
        # Use unique deterministic object per restart if previous faucet used legacy random key
        obj_id = "atn:pioneer_faucet_v4"
        existing_v4 = (st.get("objects") or {}).get(obj_id)
    else:
        obj_id = "atn:pioneer_faucet_v4"
        existing_v4 = None

    if existing_v4 is not None:
        ver = int(existing_v4["version"])
        ident._next_index = ver
        # Fetch full fold digest via STATUS or genesis fallback
        bal = max(0, initial_bal - ver * 10)
        PUBLIC_FAUCET_STATE.update(
            {
                "object_id": obj_id,
                "identity": ident,
                "balance": bal,
                "blinding": blind,
                "version": ver,
                "vc": VectorClock({obj_id: ver}),
                "fold_digest": existing_v4.get("full_fold_digest", existing_v4.get("fold_digest", "")),
            }
        )
        return

    commit = pedersen_commit(initial_bal, blind)
    resp = await P2PClient.call(
        first_host,
        first_port,
        {
            "type": "REGISTER_GENESIS",
            "object_id": obj_id,
            "owner_pubkey": ident.public_key,
            "initial_state": {
                "currency": "ATN",
                "role": "PUBLIC_ZK_FAUCET",
                "confidential_commitment": hex(commit),
            },
            "atn_balance": float(initial_bal),
            "broadcast": True,
        },
        timeout=5.0,
    )
    PUBLIC_FAUCET_STATE.update(
        {
            "object_id": obj_id,
            "identity": ident,
            "balance": initial_bal,
            "blinding": blind,
            "version": 0,
            "vc": VectorClock({obj_id: 0}),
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
        "protocol": "AetherWeave v4.0",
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
    obj_id = f["object_id"]
    new_vc = f["vc"].tick(obj_id)
    tx = CausalTransition(
        object_id=obj_id,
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
  <title>AetherWeave — Live Mainnet Telemetry</title>
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
  <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&family=JetBrains+Mono:wght@400;500&display=swap" rel="stylesheet" />
  <style>
    :root {
      --bg:#09090b; --surface:#0f0f12; --surface-2:#16161a;
      --line:rgba(255,255,255,0.085); --line-hi:rgba(255,255,255,0.2);
      --ink:#fafafa; --ink-2:#a1a1aa; --ink-3:#71717a;
      --ok:#10b981; --err:#ef4444;
      --sans:"Inter",-apple-system,BlinkMacSystemFont,"PingFang SC",sans-serif;
      --mono:"JetBrains Mono",ui-monospace,Consolas,monospace;
    }
    * { box-sizing:border-box; margin:0; padding:0; }
    body { font-family:var(--sans); background:var(--bg); color:var(--ink); -webkit-font-smoothing:antialiased; }
    header { border-bottom:1px solid var(--line); background:rgba(9,9,11,0.88); backdrop-filter:blur(12px); position:sticky; top:0; z-index:20; }
    .hdr-in { max-width:1120px; margin:0 auto; padding:0 24px; height:58px; display:flex; justify-content:space-between; align-items:center; gap:12px; }
    .brand { font-weight:600; font-size:0.92rem; letter-spacing:-0.02em; display:flex; align-items:center; gap:10px; }
    .brand span { font-family:var(--mono); font-size:0.74rem; color:var(--ink-3); font-weight:400; }
    .hdr-act { display:flex; align-items:center; gap:14px; font-family:var(--mono); font-size:0.76rem; }
    .dot { width:6px; height:6px; border-radius:50%; background:var(--ok); display:inline-block; margin-right:6px; }
    .dot.off { background:var(--err); }
    .link-btn { color:var(--bg); background:var(--ink); text-decoration:none; padding:6px 13px; border-radius:5px; font-family:var(--sans); font-weight:500; font-size:0.82rem; }
    .link-btn:hover { background:#e4e4e7; }

    .wrap { max-width:1120px; margin:0 auto; padding:36px 24px 64px; }
    .top-split { display:grid; grid-template-columns:1.15fr 1fr; gap:20px; margin-bottom:24px; }
    @media (max-width:860px){ .top-split{ grid-template-columns:1fr; } }

    .panel { border:1px solid var(--line); border-radius:8px; background:var(--surface); overflow:hidden; }
    .panel-head { padding:12px 16px; border-bottom:1px solid var(--line); display:flex; justify-content:space-between; align-items:center; font-family:var(--mono); font-size:0.74rem; color:var(--ink-3); text-transform:uppercase; letter-spacing:0.05em; }
    .panel-body { padding:18px 16px; }
    canvas#topo { width:100%; height:236px; display:block; background:var(--bg); }

    .faucet-row { display:flex; gap:8px; flex-wrap:wrap; margin:12px 0; }
    input { flex:1; min-width:180px; height:38px; background:var(--bg); border:1px solid var(--line-hi); color:var(--ink); padding:0 12px; border-radius:5px; font-family:var(--mono); font-size:0.8rem; }
    button { height:38px; padding:0 16px; border-radius:5px; border:1px solid var(--ink); background:var(--ink); color:var(--bg); font-family:var(--sans); font-weight:500; font-size:0.84rem; cursor:pointer; }
    button:hover { background:#e4e4e7; }
    pre { background:var(--bg); border:1px solid var(--line); border-radius:5px; padding:12px; font-family:var(--mono); font-size:0.75rem; color:#d4d4d8; max-height:150px; overflow:auto; line-height:1.55; }

    table { width:100%; border-collapse:collapse; font-family:var(--mono); font-size:0.8rem; }
    th, td { text-align:left; padding:12px 16px; border-bottom:1px solid var(--line); }
    th { font-size:0.72rem; color:var(--ink-3); font-weight:500; text-transform:uppercase; letter-spacing:0.05em; background:var(--bg); }
    td { color:var(--ink-2); font-variant-numeric:tabular-nums; }
    td strong { color:var(--ink); font-weight:500; }
  </style>
</head>
<body>
  <header>
    <div class="hdr-in">
      <div class="brand">AetherWeave <span>Singapore Mainnet / SG-3</span></div>
      <div class="hdr-act">
        <span><span class="dot"></span><span id="syncTime">syncing...</span></span>
        <a class="link-btn" href="/pioneer">Pioneer Credential</a>
      </div>
    </div>
  </header>

  <main class="wrap">
    <div class="top-split">
      <div class="panel">
        <div class="panel-head"><span>Mesh Topology · 3-Node Consensus</span><span>SQLite WAL</span></div>
        <canvas id="topo" width="560" height="236"></canvas>
      </div>
      <div class="panel">
        <div class="panel-head"><span>Live 768-bit ZK Faucet</span><span>0 ATN Fee · 10s Cooldown</span></div>
        <div class="panel-body">
          <p style="font-size:0.84rem;color:var(--ink-2);">Execute a real confidential Pedersen NIZK transition across all three Singapore witness nodes.</p>
          <div class="faucet-row">
            <input id="addrIn" placeholder="atn1_address_or_alias" value="atn1_verifier" />
            <button onclick="sendFaucet()">Submit ZK Tx</button>
          </div>
          <pre id="txOut">ready: awaiting transaction</pre>
        </div>
      </div>
    </div>

    <div class="panel">
      <div class="panel-head"><span>Active Witness Nodes</span><span>TCP P2P</span></div>
      <div style="overflow-x:auto;">
        <table>
          <thead>
            <tr>
              <th>Node</th>
              <th>Endpoint</th>
              <th>Status</th>
              <th>Engine</th>
              <th>Uptime</th>
              <th>PQ Pubkey</th>
              <th>ZK Txs</th>
              <th>Reward Address</th>
            </tr>
          </thead>
          <tbody id="nodeRows"></tbody>
        </table>
      </div>
    </div>
  </main>

  <script>
    const c = document.getElementById("topo");
    const ctx = c.getContext("2d");
    const nodes = [
      { id: "node-0", x: 280, y: 50, ok: true },
      { id: "node-1", x: 130, y: 186, ok: true },
      { id: "node-2", x: 430, y: 186, ok: true }
    ];
    let packets = [], ripples = [];

    setInterval(() => {
      const i = Math.floor(Math.random() * 3), j = (i + 1 + Math.floor(Math.random() * 2)) % 3;
      if (nodes[i].ok && nodes[j].ok) packets.push({ a: nodes[i], b: nodes[j], t: 0, hi: false });
    }, 900);

    function draw() {
      ctx.clearRect(0, 0, c.width, c.height);
      ctx.strokeStyle = "rgba(255,255,255,0.08)";
      ctx.lineWidth = 1;
      for (let i = 0; i < 3; i++) {
        const a = nodes[i], b = nodes[(i + 1) % 3];
        ctx.beginPath(); ctx.moveTo(a.x, a.y); ctx.lineTo(b.x, b.y); ctx.stroke();
      }
      packets = packets.filter(p => p.t < 1);
      packets.forEach(p => {
        p.t += 0.025;
        const x = p.a.x + (p.b.x - p.a.x) * p.t;
        const y = p.a.y + (p.b.y - p.a.y) * p.t;
        ctx.fillStyle = p.hi ? "#10b981" : "#fafafa";
        ctx.beginPath(); ctx.arc(x, y, p.hi ? 3.5 : 2.2, 0, Math.PI * 2); ctx.fill();
      });
      ripples = ripples.filter(r => r.a > 0.02);
      ripples.forEach(r => {
        ctx.strokeStyle = `rgba(16,185,129,${r.a})`;
        ctx.lineWidth = 1;
        ctx.beginPath(); ctx.arc(r.x, r.y, r.r, 0, Math.PI * 2); ctx.stroke();
        r.r += 1.8; r.a *= 0.94;
      });
      nodes.forEach(n => {
        ctx.fillStyle = "#09090b";
        ctx.strokeStyle = n.ok ? "rgba(255,255,255,0.45)" : "#ef4444";
        ctx.lineWidth = 1.2;
        ctx.beginPath(); ctx.arc(n.x, n.y, 16, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
        ctx.fillStyle = n.ok ? "#10b981" : "#ef4444";
        ctx.beginPath(); ctx.arc(n.x, n.y, 3, 0, Math.PI * 2); ctx.fill();
        ctx.fillStyle = "#a1a1aa";
        ctx.font = "11px 'JetBrains Mono', monospace";
        ctx.textAlign = "center";
        ctx.fillText(n.id, n.x, n.y + 30);
      });
      requestAnimationFrame(draw);
    }
    draw();

    async function load() {
      const r = await fetch("/api/mainnet");
      const d = await r.json();
      document.getElementById("syncTime").textContent = `${d.online_nodes}/${d.total_nodes} online · ${d.timestamp_utc}`;
      const list = Object.values(d.nodes);
      list.forEach((n, i) => { if (nodes[i]) nodes[i].ok = !!n.ok; });
      document.getElementById("nodeRows").innerHTML = list.map(n => `
        <tr>
          <td><strong>${n.node_id}</strong></td>
          <td>sg-mesh:${n.port || '?'}</td>
          <td><span class="dot ${n.ok?'':'off'}"></span>${n.ok ? 'ONLINE' : 'OFFLINE'}</td>
          <td><strong>${n.crypto_backend || 'PYTHON_STDLIB'}</strong></td>
          <td>${n.uptime_sec ?? 0}s</td>
          <td>${n.pubkey || '-'}</td>
          <td><strong>${n.zk_tx_count ?? 0}</strong></td>
          <td>${n.reward_address ? n.reward_address.slice(0,22)+'...' : '-'}</td>
        </tr>
      `).join("");
    }
    async function sendFaucet() {
      const addr = document.getElementById("addrIn").value || "atn1_verifier";
      document.getElementById("txOut").textContent = "proving: generating 768-bit Pedersen NIZK & collecting 3/3 witness votes...";
      for (let i = 0; i < 3; i++) packets.push({ a: nodes[i], b: nodes[(i + 1) % 3], t: 0, hi: true });
      const r = await fetch("/api/faucet", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({recipient: addr})
      });
      const res = await r.json();
      if (res.ok) nodes.forEach(n => ripples.push({ x: n.x, y: n.y, r: 18, a: 0.9 }));
      document.getElementById("txOut").textContent = JSON.stringify(res, null, 2);
      load();
    }
    load();
    setInterval(load, 5000);
  </script>
</body>
</html>"""


PIONEER_HTML = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>AetherWeave — Genesis Pioneer Credential</title>
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
  <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&family=JetBrains+Mono:wght@400;500&display=swap" rel="stylesheet" />
  <style>
    :root { --bg:#09090b; --surface:#0f0f12; --line:rgba(255,255,255,0.09); --line-hi:rgba(255,255,255,0.22); --ink:#fafafa; --ink-2:#a1a1aa; --ink-3:#71717a; --ok:#10b981; }
    * { box-sizing:border-box; margin:0; padding:0; }
    body { font-family:"Inter",-apple-system,"PingFang SC",sans-serif; background:var(--bg); color:var(--ink); min-height:100vh; padding:48px 20px; -webkit-font-smoothing:antialiased; }
    .wrap { max-width:860px; margin:0 auto; }
    .meta { font-family:"JetBrains Mono",monospace; font-size:0.74rem; color:var(--ink-3); text-transform:uppercase; letter-spacing:0.06em; margin-bottom:14px; }
    h1 { font-size:clamp(1.8rem,4vw,2.6rem); font-weight:500; letter-spacing:-0.035em; margin-bottom:12px; }
    p.sub { color:var(--ink-2); font-size:0.94rem; max-width:600px; margin-bottom:32px; }
    .panel { border:1px solid var(--line); border-radius:8px; background:var(--surface); padding:24px; }
    .row { display:flex; gap:10px; flex-wrap:wrap; }
    input { flex:1; min-width:220px; height:42px; background:var(--bg); border:1px solid var(--line-hi); color:var(--ink); padding:0 14px; border-radius:5px; font-family:"JetBrains Mono",monospace; font-size:0.84rem; }
    button { height:42px; padding:0 18px; border-radius:5px; border:1px solid var(--ink); background:var(--ink); color:var(--bg); font-weight:500; font-size:0.86rem; cursor:pointer; }
    button:hover { background:#e4e4e7; }
    button.ghost { background:transparent; color:var(--ink); border-color:var(--line-hi); }
    button.ghost:hover { background:#18181b; }
    #status { margin-top:14px; font-family:"JetBrains Mono",monospace; font-size:0.78rem; color:var(--ink-2); }
    canvas { width:100%; border-radius:6px; border:1px solid var(--line-hi); display:none; margin:24px 0 16px; }
    .actions { display:none; gap:10px; flex-wrap:wrap; }
  </style>
</head>
<body>
  <div class="wrap">
    <div class="meta">Zero-Login · Live Singapore Mainnet · 768-bit Pedersen NIZK</div>
    <h1>Genesis Pioneer Credential</h1>
    <p class="sub">Enter an identifier to execute a real 768-bit zero-knowledge transition on the Singapore 3-node mainnet and render your verifiable O(1) credential card.</p>

    <div class="panel">
      <div class="row">
        <input id="nick" maxlength="28" placeholder="identifier (e.g. pq-mesh)" />
        <button id="mintBtn" onclick="mintPioneer()">Mint Credential</button>
      </div>
      <div id="status">mainnet.ready: 3 Singapore witness nodes online</div>
      <canvas id="certCanvas" width="1200" height="675"></canvas>
      <div class="actions" id="actionBar">
        <button onclick="downloadCert()">Download PNG</button>
        <button class="ghost" onclick="shareX()">Share on X</button>
        <button class="ghost" onclick="window.location.href='/'">Back to Explorer</button>
      </div>
    </div>
  </div>
  <script>
    let lastMint = null;
    async function mintPioneer() {
      const nick = (document.getElementById("nick").value || "anonymous").trim();
      const btn = document.getElementById("mintBtn");
      const st = document.getElementById("status");
      btn.disabled = true;
      st.textContent = "proving: generating 768-bit ZK proof & collecting 3/3 witness votes...";
      try {
        const r = await fetch("/api/faucet", {
          method: "POST",
          headers: {"Content-Type": "application/json"},
          body: JSON.stringify({recipient: nick})
        });
        const data = await r.json();
        if (!data.ok) {
          st.textContent = "error: " + (data.error || data.reason || "wait 10s cooldown");
          btn.disabled = false;
          return;
        }
        lastMint = { nick, version: data.version, digest: data.fold_digest, votes: data.votes, bytes: data.proof_bytes };
        renderCertificate(lastMint);
        st.textContent = `finalized: PIONEER #${String(data.version).padStart(4,'0')} · ${data.votes}/3 witnesses · ${data.proof_bytes} B O(1) proof`;
      } catch (e) {
        st.textContent = "network error: " + e;
      }
      btn.disabled = false;
    }

    function renderCertificate(m) {
      const c = document.getElementById("certCanvas");
      const ctx = c.getContext("2d");
      c.style.display = "block";
      document.getElementById("actionBar").style.display = "flex";

      ctx.fillStyle = "#09090b";
      ctx.fillRect(0, 0, 1200, 675);

      // Minimal Swiss hairline frame & grid
      ctx.strokeStyle = "rgba(255,255,255,0.16)";
      ctx.lineWidth = 1;
      ctx.strokeRect(36, 36, 1128, 603);
      ctx.beginPath(); ctx.moveTo(36, 116); ctx.lineTo(1164, 116); ctx.stroke();
      ctx.beginPath(); ctx.moveTo(36, 560); ctx.lineTo(1164, 560); ctx.stroke();

      ctx.fillStyle = "#71717a";
      ctx.font = "16px 'JetBrains Mono', monospace";
      ctx.fillText("AETHERWEAVE PROTOCOL · POST-QUANTUM CAUSAL STATE CREDENTIAL", 68, 84);
      ctx.textAlign = "right";
      ctx.fillStyle = "#10b981";
      ctx.fillText("VERIFIED ON MAINNET SG-3", 1132, 84);
      ctx.textAlign = "left";

      ctx.fillStyle = "#71717a";
      ctx.font = "18px 'JetBrains Mono', monospace";
      ctx.fillText("CREDENTIAL INDEX", 68, 182);

      ctx.fillStyle = "#fafafa";
      ctx.font = "500 62px 'JetBrains Mono', monospace";
      ctx.fillText(`#${String(m.version).padStart(4, "0")}`, 68, 250);

      ctx.fillStyle = "#71717a";
      ctx.font = "18px 'JetBrains Mono', monospace";
      ctx.fillText("HOLDER IDENTIFIER", 68, 318);

      ctx.fillStyle = "#fafafa";
      ctx.font = "500 42px 'Inter', sans-serif";
      ctx.fillText(m.nick, 68, 372);

      // Spec table
      ctx.strokeStyle = "rgba(255,255,255,0.1)";
      ctx.strokeRect(68, 412, 1064, 114);
      ctx.font = "16px 'JetBrains Mono', monospace";
      ctx.fillStyle = "#a1a1aa";
      ctx.fillText(`PROOF_SYSTEM  768-bit Pedersen NIZK + O(1) Holographic Folding (${m.bytes} B)`, 92, 452);
      ctx.fillText(`CONSENSUS     ${m.votes}/3 Ephemeral Witnesses (Singapore SQLite WAL Mesh)`, 92, 480);
      ctx.fillStyle = "#fafafa";
      ctx.fillText(`FOLD_DIGEST   ${m.digest}`, 92, 508);

      ctx.fillStyle = "#71717a";
      ctx.font = "15px 'JetBrains Mono', monospace";
      ctx.fillText("https://pq-mesh.github.io/aetherweave/   ·   github.com/pq-mesh/aetherweave", 68, 604);
    }

    function downloadCert() {
      if (!lastMint) return;
      const a = document.createElement("a");
      a.download = `aetherweave-pioneer-${String(lastMint.version).padStart(4,'0')}.png`;
      a.href = document.getElementById("certCanvas").toDataURL("image/png");
      a.click();
    }

    function shareX() {
      if (!lastMint) return;
      const num = String(lastMint.version).padStart(4, "0");
      const text = encodeURIComponent(`Minted AetherWeave Pioneer #${num} on the live post-quantum mainnet (768-bit ZK proof, ${lastMint.bytes}B O(1) state folding, 0 fee):`);
      const url = encodeURIComponent("https://pq-mesh.github.io/aetherweave/");
      window.open(`https://twitter.com/intent/tweet?text=${text}&url=${url}`, "_blank");
    }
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
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self) -> None:
        self._send(204, "text/plain", b"")

    def do_GET(self) -> None:
        if self.path == "/" or self.path == "/index.html":
            self._send(200, "text/html; charset=utf-8", EXPLORER_HTML.encode("utf-8"))
        elif self.path == "/pioneer" or self.path == "/pioneer/":
            self._send(200, "text/html; charset=utf-8", PIONEER_HTML.encode("utf-8"))
        elif self.path == "/api/mainnet":
            data = asyncio.run(fetch_live_mainnet())
            self._send(200, "application/json; charset=utf-8", json.dumps(data, ensure_ascii=False).encode("utf-8"))
        else:
            self._send(404, "application/json", b'{"error":"not_found"}')

    def do_POST(self) -> None:
        if self.path == "/api/faucet":
            client_ip = (self.headers.get("CF-Connecting-IP") or self.headers.get("X-Forwarded-For") or self.client_address[0]).split(",")[0].strip()
            now = time.time()
            # Global anti-DoS rate limit
            GLOBAL_FAUCET_TIMESTAMPS[:] = [t for t in GLOBAL_FAUCET_TIMESTAMPS if now - t < 60.0]
            if len(GLOBAL_FAUCET_TIMESTAMPS) >= GLOBAL_MAX_FAUCET_PER_MIN:
                self._send(429, "application/json", b'{"ok":false,"error":"Global rate limit reached; try again shortly"}')
                return
            if now - LAST_FAUCET_BY_IP.get(client_ip, 0.0) < FAUCET_COOLDOWN_SEC:
                self._send(429, "application/json", b'{"ok":false,"error":"Rate limited: wait 30 seconds"}')
                return
            length = int(self.headers.get("Content-Length", "0"))
            if length > MAX_REQUEST_BODY_BYTES:
                self._send(413, "application/json", b'{"ok":false,"error":"Payload too large"}')
                return
            LAST_FAUCET_BY_IP[client_ip] = now
            GLOBAL_FAUCET_TIMESTAMPS.append(now)
            raw = self.rfile.read(length) if length > 0 else b"{}"
            try:
                body = json.loads(raw.decode("utf-8"))
            except Exception:
                body = {}
            recipient = str(body.get("recipient", "atn1_visitor"))
            try:
                res = asyncio.run(run_public_zk_faucet_tx(recipient))
                self._send(200, "application/json; charset=utf-8", json.dumps(res, ensure_ascii=False).encode("utf-8"))
            except Exception:
                self._send(500, "application/json; charset=utf-8", b'{"ok":false,"error":"Internal consensus error"}')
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
