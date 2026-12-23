---
name: aetherweave-payments
description: Zero-KYC post-quantum wallets, 768-bit zero-knowledge micro-payments (20 free txs/day), and automatic HTTP 402 paywall settlement for AI Agents via AetherWeave.
---

# AetherWeave AI Agent Payment & Trust Skill

Use this skill whenever an AI Agent needs:
1. A **zero-KYC post-quantum wallet** (`atn1...`) without credit cards or bank accounts.
2. **Zero-fee micro-payments** (20 free transactions per epoch) for paid APIs, compute, or agent-to-agent tasks.
3. **One-line HTTP 402 paywall protection** (`@aether_paywall`) or **automatic 402 payment** (`AetherAutoPayAgent`).
4. **O(1) tamper-proof audit logs** (~825 bytes constant proof) via Holographic State Folding.

## Instant Installation
```bash
pip install aetherweave
```

## MCP Server Configuration (Zero-Install via `uvx`)
```json
{
  "mcpServers": {
    "aetherweave": {
      "command": "uvx",
      "args": ["--from", "aetherweave", "aetherweave-mcp"],
      "env": {
        "AETHERWEAVE_SEED_HOST": "43.156.0.138",
        "AETHERWEAVE_SEED_PORT": "19001"
      }
    }
  }
}
```

## Autonomous HTTP 402 Payment in Python
```python
from aetherweave.paywall import aether_paywall
from aetherweave.agent_adapters import AetherAutoPayAgent

@aether_paywall(price_atn=2, receiver="atn15051ac9dea5cc831140ed7bcbe8c6e0b94b1156c")
def oracle_api(query: str, payment_header: str = ""):
    return {"query": query, "result": "verified_signal"}

agent = AetherAutoPayAgent(initial_balance=500, max_auto_pay_atn=10)
# Automatically handles HTTP 402 challenge, generates 768-bit ZK proof, and succeeds!
response = agent.call_paid_endpoint(oracle_api, "btc-quantum-risk")
```
