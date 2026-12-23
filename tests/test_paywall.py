"""
Tests for the One-Line HTTP 402 AI API Micro-Payment Middleware (`@aether_paywall`).
"""

import secrets
import unittest

from aetherweave.agent_adapters import (
    AetherAutoPayAgent,
    dispatch_agent_tool,
    get_openai_tools,
)
from aetherweave.paywall import (
    PaymentRequiredError,
    aether_paywall,
    create_payment_header,
)
from aetherweave.v2_upgrades import StatelessPQIdentity


class TestAetherPaywall(unittest.TestCase):
    def test_paywall_402_zk_verify_and_replay_protection(self):
        receiver = "atn15051ac9dea5cc831140ed7bcbe8c6e0b94b1156c"

        @aether_paywall(price_atn=5, receiver=receiver)
        def premium_ai_endpoint(prompt: str, payment_header: str = "") -> dict:
            return {"ok": True, "reply": f"Insight for: {prompt}"}

        # 1. Calling without payment header raises HTTP 402 PaymentRequiredError
        with self.assertRaises(PaymentRequiredError) as ctx:
            premium_ai_endpoint("analyze quantum risk")
        resp_402 = ctx.exception.to_http_response()
        self.assertEqual(resp_402["status_code"], 402)
        self.assertIn("AetherWeave", resp_402["headers"]["WWW-Authenticate"])

        # 2. Valid 768-bit ZK + Stateless PQ payment header unlocks endpoint
        agent = StatelessPQIdentity(name="ai-buyer")
        header = create_payment_header(
            payer_identity=agent,
            payer_old_bal=1000,
            payer_old_blind=secrets.randbelow(1 << 128) + 1,
            receiver_address=receiver,
            amount=5,
            bit_length=16,
        )
        result = premium_ai_endpoint("analyze quantum risk", payment_header=header)
        self.assertTrue(result["ok"])
        self.assertIn("analyze quantum risk", result["reply"])

        # 3. Replaying the exact same payment header MUST be blocked (replay protection!)
        with self.assertRaises(PaymentRequiredError) as replay_ctx:
            premium_ai_endpoint("free second call?", payment_header=header)
        self.assertIn("replay", str(replay_ctx.exception).lower())

        # 4. Payment intended for a different receiver MUST be rejected
        wrong_header = create_payment_header(
            payer_identity=agent,
            payer_old_bal=1000,
            payer_old_blind=secrets.randbelow(1 << 128) + 1,
            receiver_address="atn1_someone_else",
            amount=5,
            bit_length=16,
        )
        with self.assertRaises(PaymentRequiredError):
            premium_ai_endpoint("wrong receiver", payment_header=wrong_header)

    def test_autonomous_402_autopay_agent_and_openai_tools(self):
        tools = get_openai_tools()
        self.assertEqual(len(tools), 2)
        w = dispatch_agent_tool("aether_create_wallet", {"alias": "gpt-agent"})
        self.assertTrue(w["address"].startswith("atn1"))
        q = dispatch_agent_tool("aether_check_free_quota", {"amount_atn": 2.0, "used_today": 1})
        self.assertTrue(q["zero_fee"])

        @aether_paywall(price_atn=5, receiver="atn1_oracle")
        def oracle(q_str: str, payment_header: str = "") -> dict:
            return {"query": q_str, "signal": "OK"}

        @aether_paywall(price_atn=100, receiver="atn1_expensive")
        def expensive_api(q_str: str, payment_header: str = "") -> dict:
            return {"query": q_str}

        agent = AetherAutoPayAgent(initial_balance=500, max_auto_pay_atn=20)
        # Transparently intercepts HTTP 402, generates 768-bit ZK proof, and succeeds!
        res = agent.call_paid_endpoint(oracle, "market-check")
        self.assertEqual(res["signal"], "OK")
        self.assertEqual(agent.paid_calls, 1)
        self.assertEqual(agent.total_spent, 5)

        # Spending cap blocks overpriced endpoint automatically
        with self.assertRaises(PermissionError):
            agent.call_paid_endpoint(expensive_api, "too-costly")


if __name__ == "__main__":
    unittest.main(verbosity=2)
