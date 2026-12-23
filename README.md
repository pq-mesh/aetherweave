# AetherWeave & Aetheron (ATN)

> **Post-Quantum Causal Holographic Consensus & Negentropic Manifold Money**  
> *No global serial chain. No mining waste. No pre-mine. No admin keys. O(1) holographic state. 768-bit zero-knowledge privacy. Native AI Agent zero-fee micro-payments.*

[![Mainnet Autopilot CI](https://github.com/pq-mesh/aetherweave/actions/workflows/mainnet-autopilot.yml/badge.svg)](https://github.com/pq-mesh/aetherweave/actions/workflows/mainnet-autopilot.yml)
[![Glama MCP Score](https://glama.ai/mcp/servers/pq-mesh/aetherweave/badges/score.svg)](https://glama.ai/mcp/servers/pq-mesh/aetherweave)
[![License: MIT](https://img.shields.io/badge/License-MIT-34d399.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-38bdf8.svg)](https://www.python.org/)
[![Zero Dependencies](https://img.shields.io/badge/Dependencies-Zero%20External-c084fc.svg)](#quick-start)
[![Fair Launch](https://img.shields.io/badge/Pre--Mine-0%25%20Fair%20Launch-fbbf24.svg)](genesis.json)

---

## Why Transcend Blockchains?

Legacy blockchains force an asynchronous universe into a single global serial queue, burning energy or locking capital to buy ordering while bloating full-node storage ($O(N)$) and exposing balances in plaintext.

**AetherWeave** replaces blocks and linear chains with five first-principles cryptographic primitives — **100% implemented, tested, and reproducible in pure Python stdlib**:

1. **Object-Centric Causal Light-Cones & Atomic Entanglement** ([causal.py](aetherweave/causal.py))  
   Unrelated objects evolve concurrently with zero global lock contention. Multi-object transfers use localized two-phase **Atomic Causal Entanglement**.
2. **$O(1)$ Holographic State Folding** ([crypto.py](aetherweave/crypto.py))  
   Recursively folds arbitrarily deep state histories into a constant **~825-byte** `HolographicProof`. Light nodes sync and self-verify in $O(1)$ time & space with zero block history.
3. **Leaderless Local Witnesses + Equivocation "Poison Pill"** ([consensus.py](aetherweave/consensus.py))  
   Zero PoW, zero PoS stake lockup. Any double-spend automatically synthesizes a self-verifying `EquivocationPoisonPill` that spreads across the TCP mesh and permanently quarantines the attacker in **~4 ms**.
4. **Post-Quantum XMSS-WOTS+ & 768-bit Zero-Knowledge Privacy** ([zk_folding.py](aetherweave/zk_folding.py))  
   Native hash-based post-quantum signatures + RFC 2409 768-bit Pedersen homomorphic commitments + Fiat-Shamir NIZK conservation & bit-decomposition range proofs (no trusted setup).
5. **Aetheron (ATN): Negentropic Manifold Currency** ([economics.py](aetherweave/economics.py))  
   Replaces Bitcoin's hoarding trap & security-budget cliff with **Proof of Useful Negentropy (PoUN)**, **0% demurrage on active accounts**, gentle **1.5%/yr dormancy entropy recycling** into a perpetual Commons Security Pool, and **20 zero-fee micro-payments/epoch** for humans & AI Agents.

---

## v2.0 Transcendental Upgrades (All 5 v1.0 Trade-Offs Solved)

- **Stateless Post-Quantum Signatures** ([v2_upgrades.py](aetherweave/v2_upgrades.py)): SPHINCS-style FORS-Lite hash signatures — unlimited signatures, zero state counter, 100% safe across multi-device wallet backups.
- **Pure Hash-Based Post-Quantum Commitments**: Eliminates discrete-log assumptions for end-to-end quantum resistance.
- **Commutative Sharded Hot Vaults**: Splits high-contention hot objects into K parallel CRDT shards with O(1) deterministic aggregation.
- **3-Layer Zero-Stake Anti-Sybil Gate**: Sequential VDF-Lite admission proof + probation epoch ramp + mandatory `/24` IP subnet diversity (single-datacenter Sybil farms capped at 1 witness seat).
- **Crash-Safe SQLite WAL Persistence + Dynamic Gossip + PQ Frame Cipher** ([storage.py](aetherweave/storage.py)): Survives restarts/power loss with automatic peer discovery and SHA3-CTR + BLAKE2b authenticated TCP encryption.

---

## Beyond Currency: Real-World Infrastructure Use Cases

Aetheron (ATN) is only the economic fuel — **AetherWeave** itself is a post-blockchain distributed trust OS built for:
- **AI Agent Identity & Machine Economy**: Zero-KYC post-quantum identities + zero-fee MCP micro-settlements for autonomous agents trading compute, data, and APIs.
- **Zero-Leak Enterprise & Financial Auditing**: Prove balance conservation and tamper-free compliance in O(1) (~825 B) without ever exposing plaintext records.
- **Offline-First IoT, Drones & Deep-Space Meshes**: Continue local state progression during network partitions and merge losslessly upon reconnection.
- **Post-Quantum DID & Software Supply-Chain Security**: Quantum-resistant XMSS-WOTS+ attestations with 4ms equivocation Poison-Pill revocation.

---

## Real Reproducible Benchmarks (Python 3.12)

| Metric | Legacy Linear Blockchain | **AetherWeave + Aetheron** |
| :--- | :---: | :---: |
| **Storage @ 200 Txs** | 93,546 Bytes ($O(N)$ bloat) | **825 Bytes ($O(1)$ · 113.39× smaller)** |
| **Parallel Throughput (8 Strands, PQ WOTS+)** | 466.05 TPS | **1,713.77 TPS (3.68× speedup)** |
| **Double-Spend Mesh Quarantine (7 Nodes)** | Wait 6+ blocks (~60 min) | **4.03 ms (Mathematical Poison Pill)** |
| **Network Partition (Earth / Mars Split)** | Halts or forks/reorgs | **Offline local progress + lossless heal** |
| **Full-Stack Unit + Multi-Process TCP Tests** | — | **11 / 11 Passed (3.52s)** |

---

## Quick Start (Verify in 30 Seconds)

```bash
# 1. Verify the Fair-Launch Zero-PreMine Genesis Root Hash
python aether_cli.py genesis-verify

# 2. Run all 11 unit, ZK forgery, economics & real multi-process TCP P2P tests
python -m unittest discover -s tests -v

# 3. Reproduce the Blockchain vs. AetherWeave benchmark
python benchmark.py

# 4. Deploy a live 5-node multi-process TCP P2P cluster + Web Console (http://127.0.0.1:18888)
python deploy_cluster.py
```

### Join Live Mainnet Public Seed Nodes (Singapore)
```bash
# Query live Genesis Seed Node
python aether_cli.py status --node 43.156.0.138:19001

# Join the live global mesh as a permissionless witness node
python aether_cli.py keygen --name my-node --out my_wallet.json
python aether_cli.py join --id my-node --port 19010 --seed 43.156.0.138:19001

# Or deploy your own 3-node seed cluster via Docker
docker compose up -d
```

### One-Line HTTP 402 AI API Micro-Payment Middleware (`@aether_paywall`)
Turn any Python AI function or API endpoint into a zero-fee, zero-KYC, 768-bit ZK micro-payment service with built-in replay protection:
```python
from aetherweave.paywall import aether_paywall, create_payment_header

@aether_paywall(price_atn=1, receiver="atn15051ac9dea5cc831140ed7bcbe8c6e0b94b1156c")
def run_ai_inference(prompt: str, payment_header: str = ""):
    return {"answer": f"AI insight for: {prompt}"}
```

### Native AI Agent Integration (MCP Server)
Connect any MCP-compatible AI Agent directly to [aetherweave_mcp.py](aetherweave_mcp.py) for zero-KYC post-quantum wallets and zero-fee confidential micro-payments:
```json
{
  "mcpServers": {
    "aetherweave": {
      "command": "python",
      "args": ["aetherweave_mcp.py"]
    }
  }
}
```

---

## Open Cryptographic Bounty Challenge

Don't trust a founder — try to break the math:
1. Double-spend the same `(object_id, from_version)` across the TCP P2P mesh without triggering an `EquivocationPoisonPill`.
2. Forge a negative-balance or inflation proof passing `ZKHolographicEngine.verify_confidential_transfer`.
3. Forge an XMSS-WOTS+ signature over a tampered `CausalTransition`.

---

## Documentation & Interactive Portal

- **Interactive Portal (IPFS / GitHub Pages Ready)**: [portal/index.html](portal/index.html)
- **Dual-Pane Causal vs. Blockchain Visualizer**: [visualizer.html](visualizer.html)
- **Technical Whitepaper (中文)**: [WHITEPAPER.md](WHITEPAPER.md)
- **Aetheron (ATN) Economics Whitepaper (中文)**: [ECONOMICS_WHITEPAPER.md](ECONOMICS_WHITEPAPER.md)
- **Fair-Launch Manifesto & Launch Guide**: [GENESIS_MANIFESTO.md](GENESIS_MANIFESTO.md)
- **Fair-Launch Genesis Root (SHA3-256)**: `a90096a9e0086cfd54be4fb23e9a2a47a878b2545bd5a19cb8469d972ea94a0b`

---

## 中文简介

**AetherWeave & Aetheron (ATN)** 是一套从第一性原理重构、彻底超越线性区块链与比特币经济学的下一代分布式信任与负熵货币协议（纯 Python 零外部依赖，MIT 开源，0% 预挖，无管理员后门）。运行 `python deploy_cluster.py` 即可在本地拉起 5 个真实独立 TCP 节点进程与 `http://127.0.0.1:18888` 实时控制台；打开 `portal/index.html` 可直接体验交互式因果光锥与双花毒丸模拟。
