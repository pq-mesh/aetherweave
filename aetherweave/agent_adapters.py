"""
Universal AI Agent Adapters & Autonomous HTTP 402 Auto-Pay Client (`agent_adapters.py`).

Makes AetherWeave plug-and-play across OpenAI Function Calling, Gemini Tools,
LangChain, CrewAI, AutoGen, and custom Python Agents with ZERO external dependencies:
1. `get_openai_tools()` / `dispatch_agent_tool()` — drop-in tool schemas & executor.
2. `AetherAutoPayAgent` — automatically handles `PaymentRequiredError` (HTTP 402)
   by inspecting the challenge terms, minting a 768-bit ZK payment header, and
   retrying the paid API call with zero human intervention.
"""

from __future__ import annotations

import secrets
from typing import Any, Callable, Dict, List

from .economics import AetheronEconomicsEngine
from .paywall import PaymentRequiredError, create_payment_header
from .v2_upgrades import StatelessPQIdentity


def get_openai_tools() -> List[Dict[str, Any]]:
    """
    Standard OpenAI / Gemini / DeepSeek compatible function-calling tool definitions.
    Pass directly into `client.chat.completions.create(tools=get_openai_tools())`.
    """
    return [
        {
            "type": "function",
            "function": {
                "name": "aether_create_wallet",
                "description": "Generate a zero-KYC stateless post-quantum wallet for an AI Agent.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "alias": {"type": "string", "description": "Agent wallet name", "default": "agent"}
                    },
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "aether_check_free_quota",
                "description": "Check remaining daily zero-fee micro-payment quota (20 free txs/epoch) and fee quote.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "amount_atn": {"type": "number", "default": 1.0},
                        "used_today": {"type": "integer", "default": 0},
                    },
                },
            },
        },
    ]


def dispatch_agent_tool(name: str, arguments: Dict[str, Any]) -> Dict[str, Any]:
    """Execute a tool call requested by any LLM Agent."""
    if name == "aether_create_wallet":
        alias = str(arguments.get("alias", "agent"))
        ident = StatelessPQIdentity(name=alias)
        return {
            "alias": alias,
            "algorithm": "Stateless-FORS-PQ",
            "address": f"atn1{ident.public_key[:40]}",
            "public_key": ident.public_key,
        }
    if name == "aether_check_free_quota":
        amount = float(arguments.get("amount_atn", 1.0))
        used = int(arguments.get("used_today", 0))
        econ = AetheronEconomicsEngine()
        acc = econ.mint_genesis_account("agent", 1000.0)
        acc.tx_count_this_epoch = used
        fee = econ.calculate_hyperbolic_fee("agent", amount)
        return {
            "fee_atn": fee,
            "zero_fee": fee == 0.0,
            "free_quota_remaining": max(0, econ.params.free_micro_quota_per_epoch - used),
        }
    raise ValueError(f"Unknown AetherWeave agent tool: {name}")


class AetherAutoPayAgent:
    """
    Autonomous HTTP 402 Auto-Pay Client for AI Agents.

    When calling any `@aether_paywall`-protected API or function:
    1. Attempts the call normally.
    2. If `PaymentRequiredError` (HTTP 402) is raised and price <= `max_auto_pay_atn`,
       automatically generates a 768-bit ZK + Stateless PQ payment header and retries.
    3. Enforces strict local budget caps so an autonomous agent can never overspend.
    """

    def __init__(self, name: str = "auto-agent", initial_balance: int = 1000, max_auto_pay_atn: int = 50):
        self.identity = StatelessPQIdentity(name=name)
        self.address = f"atn1{self.identity.public_key[:40]}"
        self.balance = initial_balance
        self.blinding = secrets.randbelow(1 << 128) + 1
        self.max_auto_pay_atn = max_auto_pay_atn
        self.total_spent = 0
        self.paid_calls = 0

    def call_paid_endpoint(self, endpoint: Callable, *args: Any, **kwargs: Any) -> Any:
        """Transparently invoke an endpoint, auto-paying HTTP 402 challenges within budget."""
        try:
            return endpoint(*args, **kwargs)
        except PaymentRequiredError as challenge:
            price = int(round(challenge.price_atn))
            if price > self.max_auto_pay_atn:
                raise PermissionError(
                    f"Auto-pay blocked: requested {price} ATN exceeds agent cap {self.max_auto_pay_atn} ATN"
                ) from challenge
            if price > self.balance:
                raise ValueError(f"Insufficient agent balance: {self.balance} < {price}") from challenge

            header = create_payment_header(
                payer_identity=self.identity,
                payer_old_bal=self.balance,
                payer_old_blind=self.blinding,
                receiver_address=challenge.receiver,
                amount=price,
                bit_length=16,
            )
            kwargs["payment_header"] = header
            result = endpoint(*args, **kwargs)
            self.balance -= price
            self.total_spent += price
            self.paid_calls += 1
            return result
