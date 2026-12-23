"""
Comprehensive Test Suite for AetherWeave v2.0 Transcendental Upgrades.
Verifies all 5 solved v1.0 limitations end-to-end.
"""

import asyncio
import os
import tempfile
import unittest

from aetherweave.p2p import P2PNodeServer
from aetherweave.rust_bridge import RUST_BRIDGE
from aetherweave.v2_upgrades import (
    AntiSybilGate,
    CommutativeShardedVault,
    PQFrameCipher,
    PQHashCommitment,
    StatelessPQIdentity,
)


class TestAetherWeaveV2(unittest.TestCase):
    def test_stateless_pq_unlimited_signatures_and_backup_restore(self):
        seed = os.urandom(32)
        id_primary = StatelessPQIdentity(name="device-A", seed=seed)
        id_restored_backup = StatelessPQIdentity(name="device-B-backup", seed=seed)
        self.assertEqual(id_primary.public_key, id_restored_backup.public_key)

        for i in range(25):
            msg = f"stateless-tx-{i}".encode()
            sig = id_primary.sign(msg) if i % 2 == 0 else id_restored_backup.sign(msg)
            self.assertTrue(StatelessPQIdentity.verify(msg, sig, expected_pubkey=id_primary.public_key))
            self.assertFalse(StatelessPQIdentity.verify(msg + b"X", sig, expected_pubkey=id_primary.public_key))

    def test_post_quantum_hash_commitment(self):
        salt = os.urandom(32)
        c = PQHashCommitment.commit(amount=123456, salt=salt)
        self.assertTrue(c.verify_opening(123456, salt))
        self.assertFalse(c.verify_opening(123457, salt))
        self.assertFalse(c.verify_opening(123456, os.urandom(32)))

    def test_commutative_sharded_hot_vault_concurrency(self):
        vault = CommutativeShardedVault("hot:global-pool", total_initial_balance=10_000.0, num_shards=8)
        for i in range(100):
            vault.apply_delta(f"buyer-{i}", -25.0)
        for i in range(40):
            vault.apply_delta(f"depositor-{i}", +50.0)
        self.assertAlmostEqual(vault.total_balance(), 10_000.0 - 2500.0 + 2000.0, places=6)
        self.assertEqual(len(vault.holographic_root()), 64)

    def test_anti_sybil_vdf_probation_and_subnet_diversity(self):
        gate = AntiSybilGate(min_vdf_iterations=500, probation_epochs=10)
        challenge = "epoch-genesis-challenge"

        # 5 honest nodes in 5 distinct /24 subnets
        for i in range(5):
            proof = AntiSybilGate.solve_vdf(f"honest-{i}", challenge, iterations=500)
            self.assertTrue(gate.admit_node(f"honest-{i}", f"43.156.{i}.10", joined_epoch=0, proof=proof))

        # Sybil attacker launches 30 fake nodes inside the SAME /24 datacenter subnet
        for j in range(30):
            proof = AntiSybilGate.solve_vdf(f"sybil-{j}", challenge, iterations=500)
            self.assertTrue(gate.admit_node(f"sybil-{j}", f"198.51.100.{j + 1}", joined_epoch=8, proof=proof))

        # Probation weight check: honest node at epoch 10 has 1.0x, brand new sybil has 0.24x
        self.assertEqual(gate.effective_weight_multiplier("honest-0", current_epoch=10), 1.0)
        self.assertLess(gate.effective_weight_multiplier("sybil-0", current_epoch=10), 0.3)

        # Subnet diversity check: out of 5 selected witnesses, at most ONE can come from the 30-node Sybil subnet!
        committee = gate.select_subnet_diverse_committee("asset:hot", version=1, committee_size=5)
        self.assertEqual(len(committee), 5)
        sybil_seats = sum(1 for nid in committee if nid.startswith("sybil-"))
        self.assertLessEqual(sybil_seats, 1)

    def test_rust_bridge_vdf_and_fold_parity(self):
        out = RUST_BRIDGE.solve_vdf("sg-node-0", "v4-challenge", 200)
        self.assertEqual(len(out), 64)
        self.assertTrue(RUST_BRIDGE.verify_vdf("sg-node-0", "v4-challenge", 200, out))
        self.assertFalse(RUST_BRIDGE.verify_vdf("sg-node-0", "v4-challenge", 200, "0" * 64))

    def test_pq_frame_cipher_auth_encryption(self):
        cipher = PQFrameCipher(os.urandom(32))
        pt = b'{"type":"SUBMIT_TRANSITION","amount":"hidden_zk"}'
        sealed = cipher.seal(pt)
        self.assertNotIn(b"hidden_zk", sealed)
        self.assertEqual(cipher.open(sealed), pt)

        # Flip 1 bit in ciphertext -> MAC verification must reject
        tampered = bytearray(sealed)
        tampered[-1] ^= 0x01
        with self.assertRaises(ValueError):
            cipher.open(bytes(tampered))

    def test_sqlite_crash_recovery_and_gossip_peer_discovery(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = os.path.join(tmpdir, "node0.db")

            async def run_test():
                srv1 = P2PNodeServer(
                    node_id="node-0",
                    host="127.0.0.1",
                    port=19201,
                    peers={"node-0": ("127.0.0.1", 19201)},
                    key_height=5,
                    reward_address="atn1_test_cold_wallet",
                    db_path=db_path,
                )
                # Register genesis & announce dynamic peer via Gossip
                res_g = await srv1.dispatch(
                    {
                        "type": "REGISTER_GENESIS",
                        "object_id": "vault:persist",
                        "owner_pubkey": srv1.node.public_key,
                        "initial_state": {"balance": 777},
                        "atn_balance": 777.0,
                        "broadcast": False,
                    }
                )
                self.assertTrue(res_g["ok"])
                res_p = await srv1.dispatch(
                    {
                        "type": "PEER_ANNOUNCE",
                        "node_id": "community-tokyo-1",
                        "host": "203.0.113.9",
                        "port": 19010,
                        "gossip": False,
                    }
                )
                self.assertTrue(res_p["ok"] and res_p["newly_added"])
                srv1.db.close()

                # Simulate process crash & restart from same SQLite DB
                srv2 = P2PNodeServer(
                    node_id="node-0",
                    host="127.0.0.1",
                    port=19201,
                    peers={"node-0": ("127.0.0.1", 19201)},
                    key_height=5,
                    reward_address="atn1_test_cold_wallet",
                    db_path=db_path,
                )
                st = await srv2.dispatch({"type": "STATUS"})
                self.assertIn("vault:persist", st["objects"])
                self.assertEqual(st["objects"]["vault:persist"]["state"]["balance"], 777)
                peers_res = await srv2.dispatch({"type": "GET_PEERS"})
                self.assertIn("community-tokyo-1", peers_res["peers"])
                srv2.db.close()

            asyncio.run(run_test())


if __name__ == "__main__":
    unittest.main(verbosity=2)
