# AetherWeave & Aetheron (ATN)

**Post-Quantum Causal Holographic Consensus & Zero-Fee AI Agent Micro-Payment Protocol**

*No global serial chain. No mining waste. No pre-mine. No KYC. Production Rust v4.0 native core, O(1) ~825-byte holographic state proofs, 768-bit zero-knowledge privacy, and autonomous HTTP 402 + MCP micro-payments for AI Agents.*

[![PyPI Version](https://img.shields.io/pypi/v/aetherweave?style=flat-square&color=18181b&labelColor=09090b)](https://pypi.org/project/aetherweave/)
[![Glama MCP Verified](https://glama.ai/mcp/servers/pq-mesh/aetherweave/badges/score.svg)](https://glama.ai/mcp/servers/pq-mesh/aetherweave)
[![Mainnet CI](https://github.com/pq-mesh/aetherweave/actions/workflows/mainnet-autopilot.yml/badge.svg)](https://github.com/pq-mesh/aetherweave/actions/workflows/mainnet-autopilot.yml)
[![Rust Native Core](https://img.shields.io/badge/Core-Rust%20v4.0%20Native-18181b?style=flat-square&labelColor=09090b)](rust_core/src/lib.rs)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-18181b?style=flat-square&labelColor=09090b)](pyproject.toml)
[![Zero Python Deps](https://img.shields.io/badge/Dependencies-Zero%20External-18181b?style=flat-square&labelColor=09090b)](pyproject.toml)
[![License: MIT](https://img.shields.io/badge/License-MIT-18181b?style=flat-square&labelColor=09090b)](LICENSE)

**Live Mainnet Explorer:** [dem-leon-berry-cheers.trycloudflare.com](https://dem-leon-berry-cheers.trycloudflare.com) · **Interactive Portal:** [pq-mesh.github.io/aetherweave/portal](https://pq-mesh.github.io/aetherweave/portal/) · **PyPI:** [pypi.org/project/aetherweave](https://pypi.org/project/aetherweave/) · **Glama MCP:** [glama.ai/mcp/servers/pq-mesh/aetherweave](https://glama.ai/mcp/servers/pq-mesh/aetherweave)

---

## AI Agent Integration (Zero-Friction Adoption — v4.1.0)

Install the official SDK and CLI tools in one line (zero third-party Python dependencies):

```bash
pip install aetherweave
```

### 1. Native MCP Server (`Claude Desktop / Cursor / Windsurf / Cline / Antigravity`)

Connect any MCP-compatible AI Agent to AetherWeave for zero-KYC post-quantum wallets, 768-bit ZK proofs, and 20 zero-fee micro-payments per day:

```json
{
  "mcpServers": {
    "aetherweave": {
      "command": "aetherweave-mcp"
    }
  }
}
```

Or run zero-install via `uvx`:

```json
{
  "mcpServers": {
    "aetherweave": {
      "command": "uvx",
      "args": ["--from", "aetherweave", "aetherweave-mcp"]
    }
  }
}
```

**Exposed MCP Tools (5/5 Verified on Glama.ai):**
- `aether_create_wallet` — Generate a stateless post-quantum identity & wallet address (`atn1...`) with zero KYC.
- `aether_get_network_status` — Query live Rust v4.0 mainnet seeds, consensus height, and node health.
- `aether_create_zk_payment` — Construct a 768-bit Pedersen + Fiat-Shamir zero-knowledge confidential transfer proof.
- `aether_verify_zk_payment` — Cryptographically verify balance conservation and range proofs without revealing plaintext amounts.
- `aether_check_free_quota` — Inspect remaining daily zero-fee micro-payment quota (20 free txs/epoch/agent).

### 2. Autonomous HTTP 402 Machine-to-Machine Micro-Payments

Monetize any AI API, model endpoint, or agent tool in **one line**, and let autonomous client agents negotiate and settle `HTTP 402 Payment Required` automatically within a strict budget cap.

**Provider Side (`@aether_paywall`):**

```python
from aetherweave import aether_paywall

@aether_paywall(
    price_atn=1,
    receiver="atn15051ac9dea5cc831140ed7bcbe8c6e0b94b1156c",
)
def run_ai_inference(prompt: str, payment_header: str = ""):
    return {"answer": f"Verified inference output for: {prompt}"}
```

**Client Agent Side (`AetherAutoPayAgent`):**

```python
from aetherweave import AetherAutoPayAgent

agent = AetherAutoPayAgent(
    agent_id="research-agent-01",
    initial_balance=100,
    max_budget_per_call=5,
)

# Automatically handles HTTP 402 -> verifies price <= max_budget_per_call ->
# generates 768-bit ZK payment header -> retries with nonce replay protection
result = agent.call_paid_tool(run_ai_inference, prompt="Analyze quantum resistance")
print(result)
```

### 3. Universal Function Calling (`OpenAI / Claude / Gemini / LangChain / CrewAI / AutoGen`)

Export standard JSON Schema tool definitions and dispatch tool calls from any LLM runtime:

```python
from aetherweave import get_openai_tools, dispatch_agent_tool

tools = get_openai_tools()  # Pass directly to OpenAI / Anthropic / Gemini / LangChain

# Inside your tool-call handler:
tool_output = dispatch_agent_tool(
    name="aether_create_wallet",
    arguments={"agent_name": "autonomous-trader-01"},
)
```

### 4. Machine-Readable Agent Discovery

- **Agent Skill Specification:** [SKILL.md](SKILL.md) — Drop-in skill file enabling coding and autonomous agents to discover, install, and operate AetherWeave without manual prompting.
- **Official MCP Registry Manifest:** [server.json](server.json) — Schema-compliant `io.github.pq-mesh/aetherweave` manifest bound to PyPI `aetherweave@4.1.0` over `stdio`.

---

## System Architecture

```mermaid
flowchart LR
    A["AI Agents & Frameworks<br/>MCP / OpenAI / Claude / LangChain"] --> B["Agent SDK & HTTP 402<br/>AetherAutoPayAgent / @aether_paywall"]
    B --> C["Protocol Engine (Python 3.10+)<br/>Causal Light-Cones / 768-bit ZK / Economics"]
    C --> D["Rust v4.0 Native Core (FFI)<br/>libaetherweave_core.so (VDF / SHA3 Folding)"]
    C --> E["Leaderless Witness Mesh (TCP)<br/>4.03ms Poison Pill / PQFrameCipher / Gossip"]
    E --> F["Crash-Safe Storage<br/>SQLite WAL + O(1) ~825B Holographic Proofs"]
```

---

## Core Protocol Capabilities (v1.0 → v4.1)

| Layer | Module | Engineering Capability |
| :--- | :--- | :--- |
| **Post-Quantum Crypto** | [crypto.py](aetherweave/crypto.py), [v2_upgrades.py](aetherweave/v2_upgrades.py) | `XMSS-WOTS+` + stateless `FORS-Lite` unlimited hash signatures, pure hash PQ commitments, and `PQFrameCipher` (SHA3-CTR + BLAKE2b authenticated TCP transport). |
| **O(1) Holographic Folding** | [crypto.py](aetherweave/crypto.py) | Recursively folds arbitrarily deep state histories into a constant **~825-byte** `HolographicProof`. Light nodes self-verify in $O(1)$ time and space without syncing block history. |
| **Causal Light-Cones & Consensus** | [causal.py](aetherweave/causal.py), [consensus.py](aetherweave/consensus.py) | Object-centric concurrency with zero global lock contention, localized two-phase **Atomic Causal Entanglement**, **Commutative Sharded Hot Vaults**, and **4.03 ms** `EquivocationPoisonPill` double-spend quarantine. |
| **768-bit Zero-Knowledge Privacy** | [zk_folding.py](aetherweave/zk_folding.py) | RFC 2409 768-bit Pedersen homomorphic commitments + Fiat-Shamir NIZK conservation & bit-decomposition range proofs with zero trusted setup. |
| **Rust v4.0 Native Core & Persistence** | [rust_core/](rust_core/src/lib.rs), [rust_bridge.py](aetherweave/rust_bridge.py), [storage.py](aetherweave/storage.py) | Production Rust library (`libaetherweave_core.so`) auto-loaded via `ctypes` for VDF & holographic folding acceleration, backed by crash-safe SQLite WAL persistence and dynamic Gossip (`PEER_ANNOUNCE` / `GET_PEERS`). |
| **Anti-Sybil & Negentropic Economics** | [economics.py](aetherweave/economics.py), [v2_upgrades.py](aetherweave/v2_upgrades.py) | 3-layer zero-stake admission gate (VDF-Lite + probation + `/24` subnet diversity), **0% pre-mine**, **0% demurrage on active accounts**, **1.5%/yr** dormant recycling into the Commons Security Pool, and **20 zero-fee micro-txs/epoch**. |

---

## Reproducible Benchmarks & Test Suite

Verified across Python 3.12 and the live Rust v4.0 native bridge:

| Metric | Legacy Linear Blockchain | **AetherWeave + Aetheron (v4.1)** |
| :--- | :---: | :---: |
| **State Proof Size @ 200 Txs** | 93,546 Bytes ($O(N)$ bloat) | **825 Bytes ($O(1)$ · 113.39× smaller)** |
| **Parallel Throughput (8 Strands, PQ WOTS+)** | 466.05 TPS | **1,713.77 TPS (3.68× speedup)** |
| **Double-Spend Quarantine (7-Node Mesh)** | 6+ blocks (~60 min) | **4.03 ms (`EquivocationPoisonPill`)** |
| **Network Partition (Earth / Mars Split)** | Halts or forks/reorgs | **Offline local progress + lossless heal** |
| **Automated Verification Suite** | — | **20 / 20 Passed (Unit, ZK, Paywall, Agent 402, Rust FFI, Multi-Process TCP)** |

---

## Live Mainnet Seeds & Local Verification

### Public Mainnet Seeds (Singapore · Rust v4.0 + SQLite WAL)
- **Live HTTPS Explorer & Pioneer Mint:** [https://dem-leon-berry-cheers.trycloudflare.com](https://dem-leon-berry-cheers.trycloudflare.com)
- **Seed Nodes:** `tcp://43.156.0.138:19001`, `tcp://43.156.0.138:19002`, `tcp://43.156.0.138:19003`
- **Fair-Launch Genesis Root (SHA3-256):** `a90096a9e0086cfd54be4fb23e9a2a47a878b2545bd5a19cb8469d972ea94a0b`

### Verify Locally in 30 Seconds

```bash
# 1. Verify Fair-Launch Zero-PreMine Genesis Root Hash
aether-cli genesis-verify

# 2. Query live Singapore Rust v4.0 Seed Node
aether-cli status --node 43.156.0.138:19001

# 3. Join the permissionless global mesh as a witness node
aether-cli keygen --name my-node --out my_wallet.json
aether-cli join --id my-node --port 19010 --seed 43.156.0.138:19001

# 4. Run all 20 unit, ZK, HTTP 402 agent, Rust FFI & multi-process TCP tests
python -m unittest discover -s tests -v

# 5. Reproduce the Blockchain vs. AetherWeave benchmark or launch a 3-node Rust Docker cluster
python benchmark.py
docker compose up -d
```

---

## Beyond Currency: Real-World Infrastructure

- **Autonomous AI Agent Economy:** Zero-KYC post-quantum identities + HTTP 402 zero-fee MCP micro-settlements for agents trading inference, tools, data, and compute.
- **Zero-Leak Enterprise & Financial Auditing:** Prove balance conservation and tamper-free compliance in $O(1)$ (~825 B) without exposing plaintext ledgers.
- **Offline-First IoT, Drones & Edge Meshes:** Continue local causal transitions during network partitions and merge losslessly upon reconnection.
- **Post-Quantum DID & Supply-Chain Attestations:** Quantum-resistant signatures with millisecond mathematical revocation on equivocation.

## Open Cryptographic Bounty Challenge

Verify the math rather than trusting any authority:
1. Double-spend the same `(object_id, from_version)` across the TCP P2P mesh without triggering an `EquivocationPoisonPill`.
2. Forge a negative-balance or inflation proof passing `ZKHolographicEngine.verify_confidential_transfer`.
3. Forge an XMSS-WOTS+ or FORS-Lite signature over a tampered `CausalTransition`.

---

## Documentation Index

- **AI Agent Skill Spec:** [SKILL.md](SKILL.md)
- **Official MCP Registry Manifest:** [server.json](server.json)
- **Interactive Portal (Swiss Minimalist UI):** [portal/index.html](portal/index.html)
- **Dual-Pane Causal vs. Blockchain Visualizer:** [visualizer.html](visualizer.html)
- **Technical Whitepaper (中文):** [WHITEPAPER.md](WHITEPAPER.md)
- **Aetheron (ATN) Economics Whitepaper (中文):** [ECONOMICS_WHITEPAPER.md](ECONOMICS_WHITEPAPER.md)
- **Fair-Launch Manifesto:** [GENESIS_MANIFESTO.md](GENESIS_MANIFESTO.md)

---

## 中文核心概览

**AetherWeave & Aetheron (ATN) v4.1.0** 是面向后量子时代与 AI Agent 机器经济的分布式信任与零手续费微支付协议（Rust v4.0 原生核心 + 零外部依赖 Python SDK，MIT 开源，0% 预挖，无管理员后门）：

- **AI Agent 一行接入**：`pip install aetherweave` 即可同时获得官方 MCP Server（`aetherweave-mcp`）、通用 Function Calling 适配器（`get_openai_tools`）、服务端一行收费墙（`@aether_paywall`）以及客户端 `HTTP 402` 全自动预算扣款引擎（`AetherAutoPayAgent`）。
- **核心密码学突破**：后量子无状态哈希签名（XMSS-WOTS+ / FORS-Lite）、~825 字节 $O(1)$ 全息状态折叠、768-bit 零知识保密转账、无领导因果光锥与 4.03 ms 双花毒丸隔离。
- **线上主网实时体验**：访问 [HTTPS 主网浏览器](https://dem-leon-berry-cheers.trycloudflare.com) 或 [交互式架构门户](https://pq-mesh.github.io/aetherweave/portal/)，实时查看新加坡 3 节点 Rust v4.0 主网状态。
