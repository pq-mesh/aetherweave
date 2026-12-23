# Global MCP Registry Submission Pack (`awesome-mcp-servers` & `mcp.so`)

Use these ready-to-submit entries to list **AetherWeave MCP Server** in the world's top open-source AI Agent & MCP directories (free, high-signal developer discovery):

## 1. Markdown Entry for `punkpeye/awesome-mcp-servers` (Finance / Payments / Crypto section)

```markdown
- [pq-mesh/aetherweave](https://github.com/pq-mesh/aetherweave) 🐍 🏠 - Post-quantum causal holographic consensus & Aetheron (ATN) MCP server giving AI Agents zero-KYC XMSS-WOTS+ wallets, 768-bit zero-knowledge privacy, and 20 zero-fee micro-payments/epoch (`aether_keygen`, `aether_genesis_verify`, `aether_cluster_status`, `aether_fee_quote`, `aether_zk_pay`).
```

## 2. Pull Request Title & Description

- **PR Title**: `Add AetherWeave MCP Server (Post-Quantum Zero-Fee AI Agent Micro-Payments)`
- **PR Body**:
```markdown
Adds [AetherWeave](https://github.com/pq-mesh/aetherweave) (`aetherweave_mcp.py`), a zero-dependency Python JSON-RPC 2.0 stdio MCP server providing:
- Offline post-quantum wallet generation (`aether_keygen`)
- Fair-launch genesis verification (`aether_genesis_verify`)
- Live multi-process TCP mesh telemetry (`aether_cluster_status`)
- Hyperbolic fee & 20 free micro-tx/epoch quota queries (`aether_fee_quote`)
- 768-bit Pedersen NIZK confidential micro-payments (`aether_zk_pay`)

MIT licensed, 17/17 tests passing in CI, live public Singapore seed nodes at `tcp://43.156.0.138:19001..19003`.
```
