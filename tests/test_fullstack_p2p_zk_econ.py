"""
End-to-End Full-Stack Tests:
1. Zero-Knowledge Privacy Holographic Folding (Pedersen + NIZK Conservation + Range Proof)
2. Aetheron (ATN) Negentropic Economics Engine (Demurrage Recycling, Quadratic Merit, Free Quota)
3. Real Multi-Process OS TCP P2P Cluster (3 independent OS processes via subprocess + real TCP sockets)
"""

import asyncio
import os
import secrets
import subprocess
import sys
import time
import unittest

from aetherweave.causal import CausalTransition, VectorClock
from aetherweave.crypto import PQIdentity
from aetherweave.economics import AetheronEconomicsEngine, EconomicParameters
from aetherweave.p2p import P2PClient, _serialize_transition
from aetherweave.zk_folding import (
    ZKConfidentialTransferProof,
    ZKHolographicEngine,
    pedersen_commit,
)


class TestFullStackAetherWeave(unittest.TestCase):
    def test_zk_confidential_transfer_and_forgery_rejection(self):
        sender_blind = secrets.randbelow(1 << 128) + 1
        receiver_blind = secrets.randbelow(1 << 128) + 1

        proof, _, _ = ZKHolographicEngine.create_confidential_transfer(
            sender_old_bal=5000,
            sender_old_blind=sender_blind,
            receiver_old_bal=1200,
            receiver_old_blind=receiver_blind,
            amount=777,
            public_fee=3,
            bit_length=16,
        )
        # Valid NIZK proof must verify without revealing amount 777 or balances
        self.assertTrue(ZKHolographicEngine.verify_confidential_transfer(proof))

        # Forgery attempt 1: inflate public_fee mismatch
        forged_fee = ZKConfidentialTransferProof(
            sender_old_commit=proof.sender_old_commit,
            sender_new_commit=proof.sender_new_commit,
            receiver_old_commit=proof.receiver_old_commit,
            receiver_new_commit=proof.receiver_new_commit,
            amount_commit=proof.amount_commit,
            public_fee=proof.public_fee + 1,
            sender_eq_nonce=proof.sender_eq_nonce,
            sender_eq_resp=proof.sender_eq_resp,
            receiver_eq_nonce=proof.receiver_eq_nonce,
            receiver_eq_resp=proof.receiver_eq_resp,
            amount_range_proof=proof.amount_range_proof,
            sender_balance_range_proof=proof.sender_balance_range_proof,
        )
        self.assertFalse(ZKHolographicEngine.verify_confidential_transfer(forged_fee))

        # Forgery attempt 2: swap receiver new commitment to inflate minted ATN
        inflated_receiver = pedersen_commit(1200 + 777 + 100, secrets.randbelow(1 << 128) + 1)
        forged_inflate = ZKConfidentialTransferProof(
            sender_old_commit=proof.sender_old_commit,
            sender_new_commit=proof.sender_new_commit,
            receiver_old_commit=proof.receiver_old_commit,
            receiver_new_commit=inflated_receiver,
            amount_commit=proof.amount_commit,
            public_fee=proof.public_fee,
            sender_eq_nonce=proof.sender_eq_nonce,
            sender_eq_resp=proof.sender_eq_resp,
            receiver_eq_nonce=proof.receiver_eq_nonce,
            receiver_eq_resp=proof.receiver_eq_resp,
            amount_range_proof=proof.amount_range_proof,
            sender_balance_range_proof=proof.sender_balance_range_proof,
        )
        self.assertFalse(ZKHolographicEngine.verify_confidential_transfer(forged_inflate))

    def test_aetheron_negentropic_economics_vs_bitcoin_flaws(self):
        params = EconomicParameters(
            dormancy_grace_epochs=2,
            annual_dormancy_decay_rate=0.0365,  # 0.01% per epoch on dormant accounts
            epochs_per_year=365,
            free_micro_quota_per_epoch=5,
        )
        econ = AetheronEconomicsEngine(params)
        econ.mint_genesis_account("alice_active", 10_000.0)
        econ.mint_genesis_account("bob_active", 10_000.0)
        econ.mint_genesis_account("satoshi_dormant", 100_000.0)
        econ.mint_genesis_account("witness_small", 0.0)
        econ.mint_genesis_account("witness_whale", 0.0)

        # 1. Free micro-payment quota: active user pays 0 fee within quota
        r = econ.record_transfer("alice_active", "bob_active", 50.0)
        self.assertEqual(r["fee"], 0.0)

        # 2. Quadratic witness meritocracy: whale has 100x ops but only 10x weight (sqrt(100) = 10)
        econ.record_witness_negentropy("witness_small", 1)
        econ.record_witness_negentropy("witness_whale", 100)
        self.assertAlmostEqual(
            econ.quadratic_witness_weight("witness_whale") / econ.quadratic_witness_weight("witness_small"),
            10.0,
            places=5,
        )

        # 3. Advance 4 epochs while keeping alice/bob active and satoshi_dormant idle
        for _ in range(4):
            econ.record_transfer("alice_active", "bob_active", 1.0)
            econ.record_transfer("bob_active", "alice_active", 1.0)
            econ.record_witness_negentropy("witness_small", 5)
            econ.advance_epoch()

        # Dormant hoarding account recycled gentle entropy into Commons Pool & paid witnesses
        self.assertLess(econ.accounts["satoshi_dormant"].balance, 100_000.0)
        self.assertGreater(econ.cumulative_demurrage_recycled, 0.0)
        self.assertGreater(econ.accounts["witness_small"].balance, 0.0)
        # Active accounts suffered ZERO demurrage!
        self.assertEqual(econ.accounts["alice_active"].balance, 9950.0)
        self.assertEqual(econ.accounts["bob_active"].balance, 10050.0)

        # 4. Poison-pill total slashing on equivocator
        slashed = econ.slash_equivocator("satoshi_dormant")
        self.assertGreater(slashed, 99_000.0)
        self.assertTrue(econ.accounts["satoshi_dormant"].quarantined)
        self.assertEqual(econ.accounts["satoshi_dormant"].balance, 0.0)

    def test_real_multiprocess_tcp_p2p_zk_and_poison_pill(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        nodes = {
            "p2p-0": ("127.0.0.1", 19101),
            "p2p-1": ("127.0.0.1", 19102),
            "p2p-2": ("127.0.0.1", 19103),
        }
        peers_arg = ",".join(f"{nid}={h}:{p}" for nid, (h, p) in nodes.items())
        procs = []

        try:
            for nid, (h, p) in nodes.items():
                cmd = [
                    sys.executable,
                    os.path.join(base_dir, "node_daemon.py"),
                    "--id", nid,
                    "--host", h,
                    "--port", str(p),
                    "--peers", peers_arg,
                    "--committee", "3",
                    "--quorum", "2",
                    "--key-height", "6",
                ]
                procs.append(subprocess.Popen(cmd, cwd=base_dir, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))

            async def run_p2p_scenario():
                # Wait for all 3 real OS TCP processes to bind
                deadline = time.time() + 15.0
                while time.time() < deadline:
                    ready = 0
                    for h, p in nodes.values():
                        try:
                            res = await P2PClient.call(h, p, {"type": "PING"}, timeout=1.0)
                            if res.get("ok"):
                                ready += 1
                        except Exception:
                            pass
                    if ready == 3:
                        break
                    await asyncio.sleep(0.25)
                self.assertEqual(ready, 3, "All 3 real TCP P2P OS processes must start")

                # 1. Register genesis wallets across all 3 real TCP processes
                alice = PQIdentity(name="p2p_alice", height=5)
                bob = PQIdentity(name="p2p_bob", height=5)
                a_blind = secrets.randbelow(1 << 128) + 1
                b_blind = secrets.randbelow(1 << 128) + 1

                reg_a = await P2PClient.call(
                    "127.0.0.1", 19101,
                    {
                        "type": "REGISTER_GENESIS",
                        "object_id": "atn:p2p_alice",
                        "owner_pubkey": alice.public_key,
                        "initial_state": {"commitment": hex(pedersen_commit(2000, a_blind))},
                        "atn_balance": 2000.0,
                        "broadcast": True,
                    },
                )
                self.assertTrue(reg_a["ok"])

                # 2. Submit real ZK Confidential Transfer across all 3 TCP OS processes
                zk_proof, _, _ = ZKHolographicEngine.create_confidential_transfer(
                    sender_old_bal=2000,
                    sender_old_blind=a_blind,
                    receiver_old_bal=500,
                    receiver_old_blind=b_blind,
                    amount=333,
                    public_fee=0,
                    bit_length=16,
                )
                vc = VectorClock({"atn:p2p_alice": 1})
                tx_zk = CausalTransition(
                    object_id="atn:p2p_alice",
                    from_version=0,
                    to_version=1,
                    prev_fold_digest=reg_a["fold_digest"],
                    new_state={"commitment": hex(zk_proof.sender_new_commit), "zk": zk_proof.proof_digest[:16]},
                    new_owner_pubkey=alice.public_key,
                    vector_clock=vc.to_dict(),
                ).sign_with(alice)

                res_zk = await P2PClient.call(
                    "127.0.0.1", 19101,
                    {
                        "type": "SUBMIT_TRANSITION",
                        "tx": _serialize_transition(tx_zk),
                        "zk_proof": zk_proof.to_dict(),
                    },
                    timeout=10.0,
                )
                self.assertTrue(res_zk["ok"], msg=res_zk)
                self.assertTrue(res_zk["is_zk"])
                self.assertEqual(res_zk["version"], 1)

                # Verify all 3 separate OS processes converged to version 1 with O(1) proof
                for nid, (h, p) in nodes.items():
                    st = await P2PClient.call(h, p, {"type": "STATUS"})
                    self.assertEqual(st["objects"]["atn:p2p_alice"]["version"], 1)
                    self.assertEqual(st["zk_tx_count"], 1)

                # 3. Inject cross-process Double-Spend from version 0 -> Poison Pill kills attacker on all 3 OS processes!
                tx_evil = CausalTransition(
                    object_id="atn:p2p_alice",
                    from_version=0,
                    to_version=1,
                    prev_fold_digest=reg_a["fold_digest"],
                    new_state={"commitment": "0xdeadbeef_double_spend"},
                    new_owner_pubkey=alice.public_key,
                    vector_clock=vc.to_dict(),
                ).sign_with(alice)

                res_evil = await P2PClient.call(
                    "127.0.0.1", 19102,
                    {"type": "SUBMIT_TRANSITION", "tx": _serialize_transition(tx_evil)},
                    timeout=8.0,
                )
                self.assertFalse(res_evil["ok"])
                self.assertIn("poison_pill", res_evil)

                for nid, (h, p) in nodes.items():
                    st = await P2PClient.call(h, p, {"type": "STATUS"})
                    self.assertGreaterEqual(st["poison_pills"], 1)
                    self.assertTrue(st["objects"]["atn:p2p_alice"]["frozen"])

            asyncio.run(run_p2p_scenario())
        finally:
            for proc in procs:
                try:
                    proc.terminate()
                except Exception:
                    pass
            for proc in procs:
                try:
                    proc.wait(timeout=3)
                except Exception:
                    proc.kill()


if __name__ == "__main__":
    unittest.main(verbosity=2)
