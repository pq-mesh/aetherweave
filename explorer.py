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
  <title>AetherWeave v3.0 — Singapore Live Mainnet Quantum Radar</title>
  <style>
    :root { --bg:#03050a; --card:rgba(10,16,32,0.78); --bd:rgba(148,163,184,0.16); --cyan:#38bdf8; --green:#34d399; --gold:#fbbf24; --purple:#a855f7; --rose:#fb7185; --text:#f1f5f9; --muted:#94a3b8; }
    * { box-sizing:border-box; margin:0; padding:0; }
    body { font-family:"Inter","Segoe UI","PingFang SC",sans-serif; background:radial-gradient(ellipse at 50% -15%,#132347 0%,var(--bg) 60%); color:var(--text); min-height:100vh; padding:22px; overflow-x:hidden; }
    .wrap { max-width:1260px; margin:0 auto; }
    header { display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:14px; padding:14px 20px; border-radius:16px; background:rgba(7,11,22,0.8); backdrop-filter:blur(18px); border:1px solid var(--bd); margin-bottom:20px; }
    h1 { font-size:1.38rem; font-weight:800; background:linear-gradient(90deg,#fff,var(--cyan),var(--purple),var(--green)); -webkit-background-clip:text; -webkit-text-fill-color:transparent; }
    .sub { color:var(--muted); font-size:0.82rem; margin-top:3px; }
    .hdr-right { display:flex; align-items:center; gap:12px; flex-wrap:wrap; }
    .live-badge { display:inline-flex; align-items:center; gap:8px; padding:6px 14px; border-radius:999px; font-family:monospace; font-size:0.8rem; color:var(--green); background:rgba(52,211,153,0.1); border:1px solid rgba(52,211,153,0.35); }
    .dot { width:9px; height:9px; border-radius:50%; background:var(--green); box-shadow:0 0 12px var(--green); animation:blink 1.8s infinite; }
    .dot.off { background:var(--rose); box-shadow:0 0 12px var(--rose); animation:none; }
    @keyframes blink { 0%,100%{opacity:1;transform:scale(1)} 50%{opacity:0.45;transform:scale(1.4)} }
    .nav-btn { text-decoration:none; padding:8px 16px; border-radius:10px; font-size:0.84rem; font-weight:700; color:#050811; background:linear-gradient(135deg,#fbbf24,#f59e0b); }

    .top-grid { display:grid; grid-template-columns:1.35fr 1fr; gap:18px; margin-bottom:20px; }
    @media (max-width:920px){ .top-grid{ grid-template-columns:1fr; } }

    .card { background:var(--card); backdrop-filter:blur(16px); border:1px solid var(--bd); border-radius:18px; padding:20px; position:relative; overflow:hidden; }
    .card h2 { font-size:1.02rem; font-weight:700; display:flex; align-items:center; gap:8px; margin-bottom:10px; }
    #radarCanvas { width:100%; height:270px; background:radial-gradient(circle at 50% 50%,#0b152c 0%,#03060e 100%); border-radius:12px; border:1px solid rgba(56,189,248,0.2); display:block; }

    .node-grid { display:grid; grid-template-columns:repeat(auto-fit,minmax(280px,1fr)); gap:16px; margin-bottom:20px; }
    .node-card { background:var(--card); border:1px solid var(--bd); border-radius:16px; padding:18px; transition:border-color 0.2s,transform 0.2s; }
    .node-card:hover { border-color:rgba(56,189,248,0.45); transform:translateY(-2px); }
    .kv { font-size:0.82rem; color:var(--muted); line-height:1.8; margin-top:10px; font-family:monospace; }
    .kv b { color:var(--text); }

    .faucet-bar { display:flex; gap:10px; flex-wrap:wrap; margin-top:10px; }
    input { flex:1; min-width:200px; background:#03060e; border:1px solid var(--bd); color:#fff; padding:11px 14px; border-radius:10px; font-family:monospace; font-size:0.86rem; }
    button { background:linear-gradient(135deg,#0ea5e9,#7c3aed); color:#fff; border:none; padding:11px 18px; border-radius:10px; font-weight:700; cursor:pointer; font-size:0.86rem; box-shadow:0 6px 24px rgba(124,58,237,0.35); }
    button:hover { filter:brightness(1.1); }
    pre { background:#02040a; border:1px solid var(--bd); border-radius:12px; padding:14px; font-size:0.78rem; color:#93c5fd; margin-top:12px; max-height:185px; overflow:auto; font-family:"Cascadia Code",Consolas,monospace; }
  </style>
</head>
<body>
  <div class="wrap">
    <header>
      <div>
        <h1>AetherWeave v3.0 · 新加坡主网量子雷达指挥中心</h1>
        <div class="sub">Live 3-Node Post-Quantum SQLite WAL Mesh (`43.156.0.138:19001..19003`) · 实时拓扑心跳 · 768-bit 零知识交易实测</div>
      </div>
      <div class="hdr-right">
        <div class="live-badge"><span class="dot"></span><span id="syncTime">SYNCING...</span></div>
        <a class="nav-btn" href="/pioneer">🏆 免费铸造创世先驱证书</a>
      </div>
    </header>

    <div class="top-grid">
      <div class="card">
        <h2>🛰️ 新加坡 3 节点实时量子拓扑雷达 (60fps Live Mesh)</h2>
        <canvas id="radarCanvas" width="680" height="270"></canvas>
      </div>
      <div class="card">
        <h2>🛡️ 实时 768-bit 零知识水龙头 (真上链 · 0 手续费)</h2>
        <p style="font-size:0.82rem;color:var(--muted);">输入抗量子地址或代号，点击即刻在新加坡 3 个公网节点上完成真实零知识证明与 O(1) 全息折叠（10 秒冷却）：</p>
        <div class="faucet-bar">
          <input id="addrIn" placeholder="atn1_your_agent_or_wallet" value="atn1_live_explorer" />
          <button onclick="sendFaucet()">⚡ 发射真实 ZK 交易</button>
        </div>
        <pre id="txOut">&gt; Ready. Click button to execute a real 768-bit ZK transition across all 3 Singapore nodes.</pre>
      </div>
    </div>

    <div class="node-grid" id="nodeGrid"></div>
  </div>
  <script>
    const rc = document.getElementById("radarCanvas");
    const rctx = rc.getContext("2d");
    const nPos = [
      { id: "node-0", x: 340, y: 58, online: true },
      { id: "node-1", x: 145, y: 215, online: true },
      { id: "node-2", x: 535, y: 215, online: true }
    ];
    let beams = [], rings = [], angle = 0;

    function spawnBeam(a, b, color = "#38bdf8") {
      beams.push({ x1: a.x, y1: a.y, x2: b.x, y2: b.y, t: 0, color });
    }
    setInterval(() => {
      const i = Math.floor(Math.random() * 3), j = (i + 1 + Math.floor(Math.random() * 2)) % 3;
      if (nPos[i].online && nPos[j].online) spawnBeam(nPos[i], nPos[j], "#38bdf8");
    }, 650);

    function drawRadar() {
      rctx.clearRect(0, 0, rc.width, rc.height);
      angle += 0.015;

      // Radar rings & sweep
      rctx.save();
      rctx.translate(340, 145);
      [48, 92, 136].forEach(r => {
        rctx.strokeStyle = "rgba(56,189,248,0.1)";
        rctx.lineWidth = 1;
        rctx.beginPath(); rctx.arc(0, 0, r, 0, Math.PI * 2); rctx.stroke();
      });
      rctx.rotate(angle);
      const sg = rctx.createLinearGradient(0, 0, 140, 0);
      sg.addColorStop(0, "rgba(56,189,248,0.22)");
      sg.addColorStop(1, "rgba(56,189,248,0)");
      rctx.fillStyle = sg;
      rctx.beginPath(); rctx.moveTo(0, 0); rctx.arc(0, 0, 136, 0, 0.55); rctx.closePath(); rctx.fill();
      rctx.restore();

      // Static triangle links
      rctx.strokeStyle = "rgba(56,189,248,0.22)";
      rctx.lineWidth = 1.5;
      for (let i = 0; i < 3; i++) {
        const a = nPos[i], b = nPos[(i + 1) % 3];
        rctx.beginPath(); rctx.moveTo(a.x, a.y); rctx.lineTo(b.x, b.y); rctx.stroke();
      }

      // Live photon beams
      beams = beams.filter(b => b.t < 1);
      beams.forEach(b => {
        b.t += 0.032;
        const x = b.x1 + (b.x2 - b.x1) * b.t;
        const y = b.y1 + (b.y2 - b.y1) * b.t;
        rctx.save();
        rctx.shadowColor = b.color; rctx.shadowBlur = 14;
        rctx.fillStyle = "#fff";
        rctx.beginPath(); rctx.arc(x, y, 4.5, 0, Math.PI * 2); rctx.fill();
        rctx.restore();
      });

      // Shockwave rings on ZK finality
      rings = rings.filter(r => r.a > 0.02);
      rings.forEach(r => {
        rctx.strokeStyle = `rgba(251,191,36,${r.a})`;
        rctx.lineWidth = 2.5;
        rctx.beginPath(); rctx.arc(r.x, r.y, r.r, 0, Math.PI * 2); rctx.stroke();
        r.r += 2.8; r.a *= 0.94;
      });

      // Draw 3 Singapore nodes
      nPos.forEach(n => {
        const col = n.online ? "#34d399" : "#fb7185";
        rctx.save();
        rctx.shadowColor = col; rctx.shadowBlur = 18;
        rctx.fillStyle = "#081022";
        rctx.strokeStyle = col;
        rctx.lineWidth = 2.5;
        rctx.beginPath(); rctx.arc(n.x, n.y, 20, 0, Math.PI * 2); rctx.fill(); rctx.stroke();
        rctx.restore();
        rctx.fillStyle = "#fff";
        rctx.font = "bold 11px monospace";
        rctx.textAlign = "center";
        rctx.fillText(n.id, n.x, n.y + 4);
      });
      requestAnimationFrame(drawRadar);
    }
    drawRadar();

    async function load() {
      const r = await fetch("/api/mainnet");
      const d = await r.json();
      document.getElementById("syncTime").textContent = `ONLINE ${d.online_nodes}/${d.total_nodes} · ${d.timestamp_utc}`;
      const list = Object.values(d.nodes);
      list.forEach((n, idx) => { if (nPos[idx]) nPos[idx].online = !!n.ok; });
      document.getElementById("nodeGrid").innerHTML = list.map(n => `
        <div class="node-card">
          <div style="display:flex;justify-content:space-between;align-items:center;">
            <strong><span class="dot ${n.ok?'':'off'}" style="display:inline-block;margin-right:8px;"></span>${n.node_id}</strong>
            <span style="color:var(--cyan);font-family:monospace;font-size:0.78rem;">tcp://43.156.0.138:${n.port || '?'}</span>
          </div>
          <div class="kv">
            UPTIME   : <b>${n.uptime_sec ?? 0}s</b> · PEERS: <b>${n.known_peers ?? 0}</b><br/>
            PQ PUBKEY: <b>${n.pubkey || '-'}</b><br/>
            ZK TXS   : <b style="color:var(--green)">${n.zk_tx_count ?? 0}</b> · POISON PILLS: <b style="color:var(--rose)">${n.poison_pills ?? 0}</b><br/>
            REWARD   : <b style="color:var(--gold)">${n.reward_address ? n.reward_address.slice(0,22)+'...' : '-'}</b>
          </div>
        </div>
      `).join("");
    }
    async function sendFaucet() {
      const addr = document.getElementById("addrIn").value || "atn1_live_explorer";
      document.getElementById("txOut").textContent = "> Generating 768-bit Pedersen ZK proof & collecting 3/3 Singapore witness votes...";
      for (let i = 0; i < 3; i++) spawnBeam(nPos[i], nPos[(i + 1) % 3], "#fbbf24");
      const r = await fetch("/api/faucet", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({recipient: addr})
      });
      const res = await r.json();
      if (res.ok) nPos.forEach(n => rings.push({ x: n.x, y: n.y, r: 22, a: 1.0 }));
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
  <title>AetherWeave — 免费铸造你的全球后量子创世先驱证书 (Zero-Login)</title>
  <style>
    :root { --bg:#050811; --card:#0c1427; --bd:#1e2f52; --cyan:#38bdf8; --green:#34d399; --gold:#fbbf24; --purple:#c084fc; --text:#e2e8f0; --muted:#94a3b8; }
    * { box-sizing:border-box; margin:0; padding:0; }
    body { font-family:"Segoe UI","PingFang SC",sans-serif; background:radial-gradient(ellipse at top,#18274d,var(--bg) 62%); color:var(--text); min-height:100vh; padding:26px 18px; }
    .wrap { max-width:980px; margin:0 auto; text-align:center; }
    .tag { display:inline-block; padding:5px 14px; border-radius:999px; font-size:0.78rem; font-weight:700; color:var(--gold); background:rgba(251,191,36,0.12); border:1px solid rgba(251,191,36,0.4); margin-bottom:14px; }
    h1 { font-size:clamp(1.7rem,4vw,2.6rem); background:linear-gradient(90deg,#fff,var(--cyan),var(--purple),var(--gold)); -webkit-background-clip:text; -webkit-text-fill-color:transparent; margin-bottom:10px; }
    p.sub { color:var(--muted); font-size:0.95rem; max-width:680px; margin:0 auto 24px; }
    .box { background:var(--card); border:1px solid var(--bd); border-radius:16px; padding:22px; margin-bottom:22px; }
    .row { display:flex; gap:10px; flex-wrap:wrap; justify-content:center; }
    input { flex:1; min-width:240px; max-width:420px; background:#050914; border:1px solid var(--bd); color:#fff; padding:12px 16px; border-radius:10px; font-size:0.95rem; }
    button { background:linear-gradient(135deg,#0284c7,#7c3aed); color:#fff; border:none; padding:12px 22px; border-radius:10px; font-weight:700; font-size:0.95rem; cursor:pointer; }
    button.gold { background:linear-gradient(135deg,#d97706,#f59e0b); color:#050811; }
    button.ghost { background:#12203b; border:1px solid var(--bd); color:var(--text); }
    #status { margin-top:12px; font-family:monospace; font-size:0.84rem; color:var(--green); min-height:22px; }
    canvas { width:100%; max-width:920px; border-radius:14px; border:1px solid var(--bd); box-shadow:0 20px 50px rgba(0,0,0,0.6); display:none; margin:18px auto 14px; }
    .actions { display:none; justify-content:center; gap:12px; flex-wrap:wrap; margin-top:8px; }
  </style>
</head>
<body>
  <div class="wrap">
    <div class="tag">ZERO-LOGIN · LIVE SINGAPORE MAINNET · 768-BIT ZK PROOF</div>
    <h1>免费铸造你的「后量子创世先驱证书」</h1>
    <p class="sub">无需注册、无需登录、0 手续费。输入你的名字或极客代号，1 秒在新加坡 3 节点公网主网上真实完成一笔 768-bit 零知识全息折叠交易，领取全球唯一递增编号与高清全息身份海报！</p>

    <div class="box">
      <div class="row">
        <input id="nick" maxlength="28" placeholder="输入你的昵称 / 代号 (如 Satoshi_2026)" />
        <button id="mintBtn" onclick="mintPioneer()">⚡ 1 秒免登录铸造创世证书</button>
      </div>
      <div id="status">主网就绪：新加坡 3 节点 SQLite WAL 持久化集群实时在线。</div>
      <canvas id="certCanvas" width="1200" height="675"></canvas>
      <div class="actions" id="actionBar">
        <button class="gold" onclick="downloadCert()">⬇️ 下载高清 PNG 证书海报</button>
        <button class="ghost" onclick="shareX()">𝕏 一键发 X 炫耀我的先驱编号</button>
        <button class="ghost" onclick="window.location.href='/'">🌐 查看主网实时浏览器</button>
      </div>
    </div>
  </div>
  <script>
    let lastMint = null;
    async function mintPioneer() {
      const nick = (document.getElementById("nick").value || "Anonymous_Pioneer").trim();
      const btn = document.getElementById("mintBtn");
      const st = document.getElementById("status");
      btn.disabled = true;
      st.textContent = "正在新加坡 3 节点主网上生成 768-bit 零知识证明并完成 O(1) 全息折叠...";
      try {
        const r = await fetch("/api/faucet", {
          method: "POST",
          headers: {"Content-Type": "application/json"},
          body: JSON.stringify({recipient: nick})
        });
        const data = await r.json();
        if (!data.ok) {
          st.textContent = "提示：" + (data.error || "请等待 10 秒冷却后再试");
          btn.disabled = false;
          return;
        }
        lastMint = { nick, version: data.version, digest: data.fold_digest, votes: data.votes, bytes: data.proof_bytes };
        renderCertificate(lastMint);
        st.textContent = `🎉 铸造成功！你是全球第 #${String(data.version).padStart(4,'0')} 号后量子创世先驱（3/3 节点见证通过，全息证明 ${data.proof_bytes} B）`;
      } catch (e) {
        st.textContent = "网络请求失败：" + e;
      }
      btn.disabled = false;
    }

    function renderCertificate(m) {
      const c = document.getElementById("certCanvas");
      const ctx = c.getContext("2d");
      c.style.display = "block";
      document.getElementById("actionBar").style.display = "flex";

      // Deep space background
      const g = ctx.createLinearGradient(0, 0, 1200, 675);
      g.addColorStop(0, "#050914");
      g.addColorStop(0.5, "#0d1833");
      g.addColorStop(1, "#060b18");
      ctx.fillStyle = g;
      ctx.fillRect(0, 0, 1200, 675);

      // Subtle holographic grid
      ctx.strokeStyle = "rgba(56,189,248,0.08)";
      ctx.lineWidth = 1;
      for (let x = 0; x < 1200; x += 48) { ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, 675); ctx.stroke(); }
      for (let y = 0; y < 675; y += 48) { ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(1200, y); ctx.stroke(); }

      // Glowing border
      const bg = ctx.createLinearGradient(0, 0, 1200, 675);
      bg.addColorStop(0, "#38bdf8");
      bg.addColorStop(0.5, "#c084fc");
      bg.addColorStop(1, "#34d399");
      ctx.strokeStyle = bg;
      ctx.lineWidth = 4;
      ctx.strokeRect(28, 28, 1144, 619);

      // Emblem on right
      ctx.save();
      ctx.translate(970, 290);
      ctx.strokeStyle = "rgba(56,189,248,0.5)";
      ctx.lineWidth = 3;
      ctx.beginPath(); ctx.arc(0, 0, 125, 0, Math.PI * 2); ctx.stroke();
      ctx.strokeStyle = "rgba(192,132,252,0.7)";
      ctx.beginPath(); ctx.moveTo(-80, -90); ctx.lineTo(80, 90); ctx.lineTo(-80, 90); ctx.lineTo(80, -90); ctx.closePath(); ctx.stroke();
      ctx.fillStyle = "#34d399";
      ctx.font = "bold 22px monospace";
      ctx.textAlign = "center";
      ctx.fillText("O(1) VERIFIED", 0, 8);
      ctx.restore();

      // Header & Title
      ctx.fillStyle = "#38bdf8";
      ctx.font = "bold 20px monospace";
      ctx.fillText("AETHERWEAVE & AETHERON (ATN) · POST-QUANTUM MAINNET", 72, 95);

      ctx.fillStyle = "#fbbf24";
      ctx.font = "bold 56px monospace";
      ctx.fillText(`GENESIS PIONEER #${String(m.version).padStart(4, "0")}`, 72, 178);

      ctx.fillStyle = "#94a3b8";
      ctx.font = "22px sans-serif";
      ctx.fillText("CERTIFIED ON LIVE SINGAPORE 3-NODE SQLITE WAL MESH FOR:", 72, 236);

      ctx.fillStyle = "#ffffff";
      ctx.font = "bold 46px sans-serif";
      ctx.fillText(m.nick, 72, 304);

      // Telemetry box
      ctx.fillStyle = "rgba(5,9,20,0.75)";
      ctx.fillRect(72, 348, 720, 195);
      ctx.strokeStyle = "rgba(56,189,248,0.35)";
      ctx.lineWidth = 1.5;
      ctx.strokeRect(72, 348, 720, 195);

      ctx.font = "18px monospace";
      ctx.fillStyle = "#34d399";
      ctx.fillText(`✓ 768-bit Pedersen Zero-Knowledge Proof : VERIFIED`, 94, 392);
      ctx.fillStyle = "#e2e8f0";
      ctx.fillText(`✓ Witness Quorum Consensus             : ${m.votes}/3 Singapore Nodes`, 94, 430);
      ctx.fillText(`✓ O(1) Holographic Proof Size          : ${m.bytes} Bytes (Constant)`, 94, 468);
      ctx.fillStyle = "#c084fc";
      ctx.fillText(`✓ Fold Digest: ${m.digest.slice(0, 42)}...`, 94, 506);

      // Footer
      ctx.fillStyle = "#94a3b8";
      ctx.font = "18px monospace";
      ctx.fillText("Mint yours free (zero-login): https://pq-mesh.github.io/aetherweave/  |  GitHub: pq-mesh/aetherweave", 72, 608);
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
      const text = encodeURIComponent(`Just minted my zero-login Post-Quantum Genesis Pioneer #${num} certificate on the live AetherWeave mainnet (768-bit ZK proof, ${lastMint.bytes}B O(1) folding, 0 fee)!\n\nMint yours free:`);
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
