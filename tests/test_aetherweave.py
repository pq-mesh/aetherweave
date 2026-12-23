"""
Comprehensive Unit & Adversarial Security Test Suite for AetherWeave.
"""

import unittest

from aetherweave import (
    AetherNetwork,
    AetherNode,
    CausalStateObject,
    CausalTransition,
    EntanglementIntent,
    EquivocationPoisonPill,
    HolographicFolder,
    PQIdentity,
    VectorClock,
)


class TestAetherWeave(unittest.TestCase):
    def test_post_quantum_xmss_wots_sign_verify_and_tamper(self):
        alice = PQIdentity(name="alice", height=4)
        bob = PQIdentity(name="bob", height=4)
        msg = b"AetherWeave post-quantum causal transition payload"

        sig = alice.sign(msg)
        self.assertTrue(PQIdentity.verify(msg, sig, expected_pubkey=alice.public_key))
        # Tampered message must fail
        self.assertFalse(PQIdentity.verify(msg + b"!", sig, expected_pubkey=alice.public_key))
        # Wrong expected public key must fail
        self.assertFalse(PQIdentity.verify(msg, sig, expected_pubkey=bob.public_key))
        # OTS index strictly increments
        sig2 = alice.sign(msg)
        self.assertEqual(sig2.ots_index, sig.ots_index + 1)
        self.assertEqual(alice.remaining_signatures, 14)

    def test_holographic_state_folding_constant_o1_size(self):
        obj_id = "asset:quantum-001"
        state = {"balance": 1000, "nonce": 0}
        proof = HolographicFolder.create_genesis_proof(obj_id, state)
        self.assertTrue(HolographicFolder.verify_proof_step(proof, state))
        size_v0 = proof.byte_size()

        for step in range(1, 101):
            state = {"balance": 1000 - step, "nonce": step}
            proof = HolographicFolder.fold_transition(
                prev_proof=proof,
                new_state=state,
                tx_id=f"tx-{step:04d}",
                quorum_digest=f"quorum-{step:04d}",
            )
            self.assertTrue(HolographicFolder.verify_proof_step(proof, state))

        size_v100 = proof.byte_size()
        # Proof size remains O(1) constant (only tiny digit length diff from version/tx_id strings)
        self.assertLess(abs(size_v100 - size_v0), 64)
        # Tampering with state breaks O(1) verification immediately
        tampered = {"balance": 999999, "nonce": 100}
        self.assertFalse(HolographicFolder.verify_proof_step(proof, tampered))

    def test_parallel_causal_strands_zero_contention(self):
        net = AetherNetwork(num_nodes=5, committee_size=3, quorum_threshold=3, key_height=6)
        alice = PQIdentity(name="alice", height=5)
        bob = PQIdentity(name="bob", height=5)

        obj_a = net.register_genesis_object("strand:alice", alice, {"balance": 500})
        obj_b = net.register_genesis_object("strand:bob", bob, {"balance": 800})

        tx_a = CausalTransition(
            object_id="strand:alice",
            from_version=0,
            to_version=1,
            prev_fold_digest=obj_a.holographic_proof.current_fold_digest,
            new_state={"balance": 450},
            new_owner_pubkey=alice.public_key,
            vector_clock=obj_a.vector_clock.tick("strand:alice").to_dict(),
        ).sign_with(alice)

        tx_b = CausalTransition(
            object_id="strand:bob",
            from_version=0,
            to_version=1,
            prev_fold_digest=obj_b.holographic_proof.current_fold_digest,
            new_state={"balance": 850},
            new_owner_pubkey=bob.public_key,
            vector_clock=obj_b.vector_clock.tick("strand:bob").to_dict(),
        ).sign_with(bob)

        ok_a, cert_a, pill_a, _ = net.submit_transition(tx_a)
        ok_b, cert_b, pill_b, _ = net.submit_transition(tx_b)

        self.assertTrue(ok_a and cert_a is not None and pill_a is None)
        self.assertTrue(ok_b and cert_b is not None and pill_b is None)

        # Their vector clocks are space-like concurrent (independent causal cones)
        vc_a = net.nodes["node-0"].store.get("strand:alice").vector_clock
        vc_b = net.nodes["node-0"].store.get("strand:bob").vector_clock
        self.assertTrue(vc_a.is_concurrent(vc_b))

    def test_atomic_causal_entanglement_transfer(self):
        net = AetherNetwork(num_nodes=5, committee_size=3, quorum_threshold=3, key_height=6)
        alice = PQIdentity(name="alice", height=5)
        bob = PQIdentity(name="bob", height=5)

        obj_a = net.register_genesis_object("wallet:alice", alice, {"balance": 1000.0})
        obj_b = net.register_genesis_object("wallet:bob", bob, {"balance": 200.0})

        intent = EntanglementIntent.create_atomic_transfer(
            sender_obj=obj_a,
            receiver_obj=obj_b,
            sender_identity=alice,
            receiver_identity=bob,
            amount=325.5,
        )
        ok, certs, pill, status = net.submit_entanglement(intent)
        self.assertTrue(ok, msg=status)
        self.assertEqual(len(certs), 2)
        self.assertIsNone(pill)

        for node in net.nodes.values():
            a_now = node.store.get("wallet:alice")
            b_now = node.store.get("wallet:bob")
            self.assertEqual(a_now.state["balance"], 674.5)
            self.assertEqual(b_now.state["balance"], 525.5)
            self.assertEqual(a_now.version, 1)
            self.assertEqual(b_now.version, 1)
            self.assertTrue(a_now.verify_self())
            self.assertTrue(b_now.verify_self())

    def test_double_spend_equivocation_poison_pill(self):
        net = AetherNetwork(num_nodes=5, committee_size=5, quorum_threshold=4, key_height=6)
        mallory = PQIdentity(name="mallory", height=5)
        obj_m = net.register_genesis_object("wallet:mallory", mallory, {"balance": 100})

        # Mallory signs two conflicting transitions from version 0 (double spend!)
        tx_honest = CausalTransition(
            object_id="wallet:mallory",
            from_version=0,
            to_version=1,
            prev_fold_digest=obj_m.holographic_proof.current_fold_digest,
            new_state={"balance": 0, "to": "merchant_A"},
            new_owner_pubkey=mallory.public_key,
            vector_clock=obj_m.vector_clock.tick("wallet:mallory").to_dict(),
        ).sign_with(mallory)

        tx_double_spend = CausalTransition(
            object_id="wallet:mallory",
            from_version=0,
            to_version=1,
            prev_fold_digest=obj_m.holographic_proof.current_fold_digest,
            new_state={"balance": 0, "to": "merchant_B"},
            new_owner_pubkey=mallory.public_key,
            vector_clock=obj_m.vector_clock.tick("wallet:mallory").to_dict(),
        ).sign_with(mallory)

        ok1, _, pill1, _ = net.submit_transition(tx_honest)
        self.assertTrue(ok1)
        self.assertIsNone(pill1)

        # Second conflicting transition triggers Poison Pill immediately
        ok2, _, pill2, reason = net.submit_transition(tx_double_spend)
        self.assertFalse(ok2)
        self.assertIsNotNone(pill2)
        self.assertTrue(pill2.verify())
        self.assertIn("EQUIVOCATION", reason)

        # Every node in the mesh must now quarantine Mallory and freeze the object
        for node in net.nodes.values():
            self.assertTrue(node.consensus.is_quarantined(mallory.public_key))
            self.assertTrue(node.store.get("wallet:mallory").frozen)

    def test_network_partition_offline_progress_and_lossless_heal(self):
        net = AetherNetwork(num_nodes=6, committee_size=3, quorum_threshold=2, key_height=6)
        earth_user = PQIdentity(name="earth", height=5)
        mars_user = PQIdentity(name="mars", height=5)

        obj_earth = net.register_genesis_object("asset:earth", earth_user, {"balance": 100})
        obj_mars = net.register_genesis_object("asset:mars", mars_user, {"balance": 100})

        # Partition the mesh into two completely disconnected islands
        net.set_partitions([
            ["node-0", "node-1", "node-2"],  # Earth island
            ["node-3", "node-4", "node-5"],  # Mars island
        ])

        tx_earth = CausalTransition(
            object_id="asset:earth",
            from_version=0,
            to_version=1,
            prev_fold_digest=obj_earth.holographic_proof.current_fold_digest,
            new_state={"balance": 70},
            new_owner_pubkey=earth_user.public_key,
            vector_clock=obj_earth.vector_clock.tick("asset:earth").to_dict(),
        ).sign_with(earth_user)

        tx_mars = CausalTransition(
            object_id="asset:mars",
            from_version=0,
            to_version=1,
            prev_fold_digest=obj_mars.holographic_proof.current_fold_digest,
            new_state={"balance": 40},
            new_owner_pubkey=mars_user.public_key,
            vector_clock=obj_mars.vector_clock.tick("asset:mars").to_dict(),
        ).sign_with(mars_user)

        ok_e, _, _, _ = net.submit_transition(tx_earth, entry_node_id="node-0")
        ok_m, _, _, _ = net.submit_transition(tx_mars, entry_node_id="node-3")
        self.assertTrue(ok_e)
        self.assertTrue(ok_m)

        # Before heal, Mars nodes do not know Earth's update yet
        self.assertEqual(net.nodes["node-3"].store.get("asset:earth").version, 0)
        self.assertEqual(net.nodes["node-0"].store.get("asset:mars").version, 0)

        # Heal partition -> lossless holographic merge with zero forks
        report = net.heal_partitions()
        self.assertEqual(report["poison_pills_triggered"], 0)
        self.assertGreaterEqual(report["merged_updates"], 6)

        for node in net.nodes.values():
            self.assertEqual(node.store.get("asset:earth").state["balance"], 70)
            self.assertEqual(node.store.get("asset:mars").state["balance"], 40)
            self.assertTrue(node.store.get("asset:earth").verify_self())
            self.assertTrue(node.store.get("asset:mars").verify_self())

    def test_network_partition_double_spend_caught_on_heal(self):
        net = AetherNetwork(num_nodes=6, committee_size=3, quorum_threshold=2, key_height=6)
        evil = PQIdentity(name="evil", height=5)
        obj = net.register_genesis_object("asset:evil", evil, {"balance": 500})

        net.set_partitions([
            ["node-0", "node-1", "node-2"],
            ["node-3", "node-4", "node-5"],
        ])

        tx_island_a = CausalTransition(
            object_id="asset:evil",
            from_version=0,
            to_version=1,
            prev_fold_digest=obj.holographic_proof.current_fold_digest,
            new_state={"balance": 0, "spent_on": "Earth"},
            new_owner_pubkey=evil.public_key,
            vector_clock=obj.vector_clock.tick("asset:evil").to_dict(),
        ).sign_with(evil)

        tx_island_b = CausalTransition(
            object_id="asset:evil",
            from_version=0,
            to_version=1,
            prev_fold_digest=obj.holographic_proof.current_fold_digest,
            new_state={"balance": 0, "spent_on": "Mars"},
            new_owner_pubkey=evil.public_key,
            vector_clock=obj.vector_clock.tick("asset:evil").to_dict(),
        ).sign_with(evil)

        self.assertTrue(net.submit_transition(tx_island_a, entry_node_id="node-0")[0])
        self.assertTrue(net.submit_transition(tx_island_b, entry_node_id="node-3")[0])

        # The moment partitions reconnect, cross-island Poison Pill activates everywhere
        report = net.heal_partitions()
        self.assertGreaterEqual(report["poison_pills_triggered"], 1)
        for node in net.nodes.values():
            self.assertTrue(node.consensus.is_quarantined(evil.public_key))
            self.assertTrue(node.store.get("asset:evil").frozen)

    def test_stateless_light_node_o1_sync(self):
        net = AetherNetwork(num_nodes=5, committee_size=3, quorum_threshold=3, key_height=7)
        user = PQIdentity(name="user", height=6)
        net.register_genesis_object("vault:01", user, {"balance": 1000})

        for i in range(1, 21):
            cur = net.nodes["node-0"].store.get("vault:01")
            tx = CausalTransition(
                object_id="vault:01",
                from_version=cur.version,
                to_version=cur.version + 1,
                prev_fold_digest=cur.holographic_proof.current_fold_digest,
                new_state={"balance": 1000 - i * 10},
                new_owner_pubkey=user.public_key,
                vector_clock=cur.vector_clock.tick("vault:01").to_dict(),
            ).sign_with(user)
            ok, _, _, _ = net.submit_transition(tx)
            self.assertTrue(ok)

        # Brand new zero-history light node joins and syncs in O(1)
        light_node = AetherNode(node_id="light-mobile", key_height=4)
        latest_obj = net.nodes["node-0"].store.get("vault:01")
        latest_cert = net.nodes["node-0"].certificates[("vault:01", 20)]

        status = light_node.sync_object_stateless(
            remote_obj=latest_obj,
            cert=latest_cert,
            witness_pubkeys=net.witness_pubkeys,
            quorum_threshold=3,
        )
        self.assertEqual(status, "ADOPTED")
        synced = light_node.store.get("vault:01")
        self.assertEqual(synced.version, 20)
        self.assertEqual(synced.state["balance"], 800)
        self.assertTrue(synced.verify_self())


if __name__ == "__main__":
    unittest.main(verbosity=2)
