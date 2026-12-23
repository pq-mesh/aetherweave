"""
Tests for the One-Line HTTP 402 AI API Micro-Payment Middleware (`@aether_paywall`).
"""

import secrets
import unittest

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


if __name__ == "__main__":
    unittest.main(verbosity=2)
