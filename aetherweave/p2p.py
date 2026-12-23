"""
Real Multi-Process TCP P2P Mesh Network Layer (with QUIC-ready Transport Abstraction).

Every AetherWeave node runs as an independent OS process listening on a real TCP port
using 4-byte length-prefixed canonical JSON framing. Supports:
- Peer discovery & health telemetry (PID, port, PQ pubkey, O(1) object count, economics)
- Distributed Ephemeral Witness RPC voting across OS processes
- Cross-process Zero-Knowledge Confidential Aetheron (ATN) transfers
- Epidemic Poison-Pill double-spend broadcast & instant mesh-wide quarantine
- Epoch advancement for Aetheron thermodynamic monetary equilibrium
"""

from __future__ import annotations

import asyncio
import json
import os
import time
from typing import Any, Dict, List, Optional, Tuple

from .causal import CausalStateObject, CausalTransition, VectorClock
from .consensus import EquivocationPoisonPill, QuorumCertificate, WitnessCommittee, WitnessVote
from .crypto import HolographicProof, PQIdentity, PQSignature
from .economics import AccountEconomicState, AetheronEconomicsEngine
from .network import AetherNode
from .rust_bridge import RUST_BRIDGE
from .storage import SQLiteLedgerStore
from .zk_folding import ZKConfidentialTransferProof, ZKHolographicEngine


def _serialize_transition(tx: CausalTransition) -> Dict[str, Any]:
    return {
        "object_id": tx.object_id,
        "from_version": tx.from_version,
        "to_version": tx.to_version,
        "prev_fold_digest": tx.prev_fold_digest,
        "new_state": tx.new_state,
        "new_owner_pubkey": tx.new_owner_pubkey,
        "vector_clock": tx.vector_clock,
        "entanglement_id": tx.entanglement_id,
        "tx_id": tx.tx_id,
        "signature": tx.signature.to_dict() if tx.signature else None,
    }


def _deserialize_transition(d: Dict[str, Any]) -> CausalTransition:
    sig = PQSignature.from_dict(d["signature"]) if d.get("signature") else None
    return CausalTransition(
        object_id=d["object_id"],
        from_version=int(d["from_version"]),
        to_version=int(d["to_version"]),
        prev_fold_digest=d["prev_fold_digest"],
        new_state=d["new_state"],
        new_owner_pubkey=d["new_owner_pubkey"],
        vector_clock=d["vector_clock"],
        entanglement_id=d.get("entanglement_id"),
        signature=sig,
        tx_id=d.get("tx_id", ""),
    )


def _serialize_vote(v: WitnessVote) -> Dict[str, Any]:
    return {
        "witness_id": v.witness_id,
        "witness_pubkey": v.witness_pubkey,
        "tx_id": v.tx_id,
        "object_id": v.object_id,
        "to_version": v.to_version,
        "signature": v.signature.to_dict(),
    }


def _deserialize_vote(d: Dict[str, Any]) -> WitnessVote:
    return WitnessVote(
        witness_id=d["witness_id"],
        witness_pubkey=d["witness_pubkey"],
        tx_id=d["tx_id"],
        object_id=d["object_id"],
        to_version=int(d["to_version"]),
        signature=PQSignature.from_dict(d["signature"]),
    )


def _serialize_cert(cert: QuorumCertificate) -> Dict[str, Any]:
    return {
        "tx_id": cert.tx_id,
        "object_id": cert.object_id,
        "to_version": cert.to_version,
        "votes": [_serialize_vote(v) for v in cert.votes],
        "quorum_digest": cert.quorum_digest,
    }


def _deserialize_cert(d: Dict[str, Any]) -> QuorumCertificate:
    return QuorumCertificate(
        tx_id=d["tx_id"],
        object_id=d["object_id"],
        to_version=int(d["to_version"]),
        votes=[_deserialize_vote(v) for v in d["votes"]],
        quorum_digest=d.get("quorum_digest", ""),
    )


def _serialize_pill(pill: EquivocationPoisonPill) -> Dict[str, Any]:
    return {
        "object_id": pill.object_id,
        "conflicting_version": pill.conflicting_version,
        "owner_pubkey": pill.owner_pubkey,
        "tx_a": _serialize_transition(pill.tx_a),
        "tx_b": _serialize_transition(pill.tx_b),
        "pill_id": pill.pill_id,
    }


def _deserialize_pill(d: Dict[str, Any]) -> EquivocationPoisonPill:
    return EquivocationPoisonPill(
        object_id=d["object_id"],
        conflicting_version=int(d["conflicting_version"]),
        owner_pubkey=d["owner_pubkey"],
        tx_a=_deserialize_transition(d["tx_a"]),
        tx_b=_deserialize_transition(d["tx_b"]),
        pill_id=d.get("pill_id", ""),
    )


async def send_frame(writer: asyncio.StreamWriter, payload: Dict[str, Any]) -> None:
    raw = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    writer.write(len(raw).to_bytes(4, "big") + raw)
    await writer.drain()


async def recv_frame(reader: asyncio.StreamReader) -> Optional[Dict[str, Any]]:
    try:
        header = await reader.readexactly(4)
    except asyncio.IncompleteReadError:
        return None
    length = int.from_bytes(header, "big")
    if length <= 0 or length > 16 * 1024 * 1024:
        return None
    body = await reader.readexactly(length)
    return json.loads(body.decode("utf-8"))


class P2PClient:
    """Async TCP RPC client for communicating with live AetherWeave node processes."""

    @staticmethod
    async def call(host: str, port: int, msg: Dict[str, Any], timeout: float = 5.0) -> Dict[str, Any]:
        reader, writer = await asyncio.wait_for(asyncio.open_connection(host, port), timeout=timeout)
        try:
            await send_frame(writer, msg)
            resp = await asyncio.wait_for(recv_frame(reader), timeout=timeout)
            return resp if resp is not None else {"ok": False, "error": "empty_response"}
        finally:
            writer.close()
            try:
                await writer.wait_closed()
            except Exception:
                pass


class P2PNodeServer:
    """
    Real TCP P2P Server Process wrapping an AetherNode + AetheronEconomicsEngine
    + ZKHolographicEngine.
    """

    def __init__(
        self,
        node_id: str,
        host: str,
        port: int,
        peers: Dict[str, Tuple[str, int]],
        committee_size: int = 5,
        quorum_threshold: int = 3,
        key_height: int = 9,
        reward_address: Optional[str] = None,
        db_path: Optional[str] = None,
    ):
        self.node_id = node_id
        self.host = host
        self.port = port
        self.peers = dict(peers)  # node_id -> (host, port)
        self.reward_address = reward_address or node_id
        self.node = AetherNode(
            node_id=node_id,
            committee_size=committee_size,
            quorum_threshold=quorum_threshold,
            key_height=key_height,
        )
        self.economics = AetheronEconomicsEngine()
        self.db: Optional[SQLiteLedgerStore] = SQLiteLedgerStore(db_path) if db_path else None
        self.zk_tx_count: int = int(self.db.get_meta("zk_tx_count", 0)) if self.db else 0
        if self.db is not None:
            self._restore_from_db()
        if self.reward_address not in self.economics.accounts:
            self.economics.mint_genesis_account(self.reward_address, 0.0)
            self._persist_economics()
        self.peer_pubkeys: Dict[str, str] = {node_id: self.node.public_key}
        self.started_at: float = time.time()
        self._server: Optional[asyncio.AbstractServer] = None

    def _restore_from_db(self) -> None:
        assert self.db is not None
        for row in self.db.load_all_objects():
            proof = HolographicProof(**row["proof"])
            obj = CausalStateObject(
                object_id=row["object_id"],
                owner_pubkey=row["owner_pubkey"],
                state=row["state"],
                version=row["version"],
                vector_clock=VectorClock(row["vector_clock"]),
                holographic_proof=proof,
                frozen=row["frozen"],
            )
            self.node.store.objects[obj.object_id] = obj
        for acc in self.db.load_all_accounts():
            self.economics.accounts[acc["account_id"]] = AccountEconomicState(
                account_id=acc["account_id"],
                balance=acc["balance"],
                last_active_epoch=acc["last_active_epoch"],
                merit_score=acc["merit_score"],
                quarantined=acc["quarantined"],
            )
        self.economics.current_epoch = int(self.db.get_meta("current_epoch", 0))
        self.economics.total_supply = float(self.db.get_meta("total_supply", 0.0))
        self.economics.commons_security_pool = float(self.db.get_meta("commons_security_pool", 0.0))
        self.economics.cumulative_demurrage_recycled = float(self.db.get_meta("cumulative_demurrage_recycled", 0.0))
        self.economics.cumulative_negentropy_minted = float(self.db.get_meta("cumulative_negentropy_minted", 0.0))
        for p in self.db.load_poison_pills():
            self.node.consensus.quarantined_pubkeys.add(p["owner_pubkey"])
        for nid, (h, port) in self.db.load_peers().items():
            if nid not in self.peers:
                self.peers[nid] = (h, port)

    def _persist_object(self, obj: CausalStateObject) -> None:
        if self.db is None:
            return
        self.db.save_object(
            object_id=obj.object_id,
            owner_pubkey=obj.owner_pubkey,
            version=obj.version,
            frozen=obj.frozen,
            state=obj.state,
            vector_clock=obj.vector_clock.to_dict(),
            proof_dict=obj.holographic_proof.to_dict(),
        )

    def _persist_economics(self) -> None:
        if self.db is None:
            return
        for acc in self.economics.accounts.values():
            self.db.save_account(
                account_id=acc.account_id,
                balance=acc.balance,
                last_active_epoch=acc.last_active_epoch,
                merit_score=acc.merit_score,
                quarantined=acc.quarantined,
            )
        self.db.set_meta("current_epoch", self.economics.current_epoch)
        self.db.set_meta("total_supply", self.economics.total_supply)
        self.db.set_meta("commons_security_pool", self.economics.commons_security_pool)
        self.db.set_meta("cumulative_demurrage_recycled", self.economics.cumulative_demurrage_recycled)
        self.db.set_meta("cumulative_negentropy_minted", self.economics.cumulative_negentropy_minted)
        self.db.set_meta("zk_tx_count", self.zk_tx_count)

    async def start(self) -> None:
        self._server = await asyncio.start_server(self._handle_client, self.host, self.port)

    async def stop(self) -> None:
        if self._server is not None:
            self._server.close()
            await self._server.wait_closed()

    async def discover_peers(self) -> Dict[str, str]:
        """Exchange post-quantum public keys with all configured TCP peers."""
        for pid, (phost, pport) in self.peers.items():
            if pid == self.node_id:
                continue
            try:
                resp = await P2PClient.call(phost, pport, {"type": "PING"})
                if resp.get("ok") and resp.get("pubkey"):
                    self.peer_pubkeys[pid] = resp["pubkey"]
            except Exception:
                pass
        return self.peer_pubkeys

    async def _broadcast_peers(self, msg: Dict[str, Any], include_self: bool = False) -> List[Dict[str, Any]]:
        tasks = []
        for pid, (phost, pport) in self.peers.items():
            if not include_self and pid == self.node_id:
                continue
            tasks.append(P2PClient.call(phost, pport, msg))
        if not tasks:
            return []
        results = await asyncio.gather(*tasks, return_exceptions=True)
        return [r for r in results if isinstance(r, dict)]

    async def _handle_client(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            msg = await recv_frame(reader)
            if msg is None:
                return
            resp = await self.dispatch(msg)
            await send_frame(writer, resp)
        except Exception as exc:
            try:
                await send_frame(writer, {"ok": False, "error": str(exc)})
            except Exception:
                pass
        finally:
            writer.close()
            try:
                await writer.wait_closed()
            except Exception:
                pass

    async def dispatch(self, msg: Dict[str, Any]) -> Dict[str, Any]:
        mtype = msg.get("type", "")

        if mtype == "PING":
            return {
                "ok": True,
                "node_id": self.node_id,
                "pid": os.getpid(),
                "port": self.port,
                "pubkey": self.node.public_key,
            }

        if mtype == "STATUS":
            objs = {
                oid: {
                    "version": obj.version,
                    "state": obj.state,
                    "frozen": obj.frozen,
                    "proof_bytes": obj.holographic_proof.byte_size(),
                    "fold_digest": obj.holographic_proof.current_fold_digest[:16],
                }
                for oid, obj in self.node.store.objects.items()
            }
            reward_acc = self.economics.accounts.get(self.reward_address)
            return {
                "ok": True,
                "node_id": self.node_id,
                "pid": os.getpid(),
                "host": self.host,
                "port": self.port,
                "uptime_sec": round(time.time() - self.started_at, 1),
                "pubkey": self.node.public_key[:16] + "...",
                "crypto_backend": RUST_BRIDGE.backend_name,
                "reward_address": self.reward_address,
                "reward_balance_atn": reward_acc.balance if reward_acc else 0.0,
                "reward_merit_score": round(reward_acc.merit_score, 2) if reward_acc else 0.0,
                "known_peers": len(self.peer_pubkeys),
                "zk_tx_count": self.zk_tx_count,
                "poison_pills": len(self.node.consensus.poison_pills),
                "quarantined_count": len(self.node.consensus.quarantined_pubkeys),
                "objects": objs,
                "economics": self.economics.summary(),
            }

        if mtype == "GET_PEERS":
            return {
                "ok": True,
                "peers": {nid: [h, p] for nid, (h, p) in self.peers.items()},
            }

        if mtype == "PEER_ANNOUNCE":
            pid = str(msg["node_id"])
            phost = str(msg["host"])
            pport = int(msg["port"])
            ppub = str(msg.get("pubkey", ""))
            is_new = pid not in self.peers
            self.peers[pid] = (phost, pport)
            if ppub:
                self.peer_pubkeys[pid] = ppub
            if self.db is not None:
                self.db.save_peer(pid, phost, pport, ppub)
            if is_new and msg.get("gossip", True):
                fwd = dict(msg)
                fwd["gossip"] = False
                await self._broadcast_peers(fwd)
            return {"ok": True, "known_peers": len(self.peers), "newly_added": is_new}

        if mtype == "REGISTER_GENESIS":
            obj_id = msg["object_id"]
            owner_pk = msg["owner_pubkey"]
            initial_state = msg["initial_state"]
            atn_balance = float(msg.get("atn_balance", 0.0))
            obj = CausalStateObject.create_genesis(obj_id, owner_pk, initial_state)
            self.node.register_genesis(obj)
            self._persist_object(obj)
            if obj_id not in self.economics.accounts and atn_balance >= 0:
                self.economics.mint_genesis_account(obj_id, atn_balance)
                self._persist_economics()
            if msg.get("broadcast", False):
                fwd = dict(msg)
                fwd["broadcast"] = False
                await self._broadcast_peers(fwd)
            return {"ok": True, "object_id": obj_id, "fold_digest": obj.holographic_proof.current_fold_digest}

        if mtype == "WITNESS_VOTE":
            tx = _deserialize_transition(msg["tx"])
            vote, pill, reason = self.node.vote_on_transition(tx)
            if pill is not None:
                # Epidemic Poison-Pill broadcast across all TCP peers!
                self.economics.slash_equivocator(tx.object_id)
                await self._broadcast_peers({"type": "POISON_PILL", "pill": _serialize_pill(pill)})
                return {"ok": False, "poison_pill": _serialize_pill(pill), "reason": reason}
            if vote is None:
                return {"ok": False, "reason": reason}
            self.economics.record_witness_negentropy(self.reward_address, 1)
            return {"ok": True, "vote": _serialize_vote(vote)}

        if mtype == "COMMIT_TRANSITION":
            tx = _deserialize_transition(msg["tx"])
            cert = _deserialize_cert(msg["cert"])
            threshold = int(msg.get("threshold", self.node.consensus.quorum_threshold))
            await self.discover_peers()
            updated = self.node.commit_transition(tx, cert, self.peer_pubkeys, threshold)
            if msg.get("is_zk", False):
                self.zk_tx_count += 1
            self._persist_object(updated)
            self._persist_economics()
            return {
                "ok": True,
                "object_id": updated.object_id,
                "version": updated.version,
                "fold_digest": updated.holographic_proof.current_fold_digest,
                "proof_bytes": updated.holographic_proof.byte_size(),
            }

        if mtype == "SUBMIT_TRANSITION":
            # Entry-point RPC: coordinate ephemeral witness committee over real TCP
            await self.discover_peers()
            tx = _deserialize_transition(msg["tx"])
            zk_proof_dict = msg.get("zk_proof")
            is_zk = False

            if zk_proof_dict is not None:
                zk_proof = ZKConfidentialTransferProof.from_dict(zk_proof_dict)
                if not ZKHolographicEngine.verify_confidential_transfer(zk_proof):
                    return {"ok": False, "reason": "Zero-Knowledge confidential proof verification FAILED"}
                is_zk = True

            all_ids = sorted(self.peers.keys())
            committee = WitnessCommittee.select_witnesses(
                all_witness_ids=all_ids,
                object_id=tx.object_id,
                from_version=tx.from_version,
                prev_fold_digest=tx.prev_fold_digest,
                committee_size=min(self.node.consensus.committee_size, len(all_ids)),
            )

            votes: List[WitnessVote] = []
            for wid in committee:
                if wid == self.node_id:
                    res = await self.dispatch({"type": "WITNESS_VOTE", "tx": msg["tx"]})
                else:
                    whost, wport = self.peers[wid]
                    res = await P2PClient.call(whost, wport, {"type": "WITNESS_VOTE", "tx": msg["tx"]})
                if res.get("poison_pill"):
                    pill = _deserialize_pill(res["poison_pill"])
                    self.node.receive_poison_pill(pill)
                    self.economics.slash_equivocator(tx.object_id)
                    await self._broadcast_peers({"type": "POISON_PILL", "pill": res["poison_pill"]})
                    return {"ok": False, "poison_pill": res["poison_pill"], "reason": res.get("reason", "EQUIVOCATION")}
                if res.get("ok") and res.get("vote"):
                    votes.append(_deserialize_vote(res["vote"]))

            required = min(self.node.consensus.quorum_threshold, len(committee))
            if len(votes) < required:
                return {"ok": False, "reason": f"Quorum not reached: {len(votes)}/{required}"}

            cert = QuorumCertificate(
                tx_id=tx.tx_id,
                object_id=tx.object_id,
                to_version=tx.to_version,
                votes=votes,
            )
            commit_msg = {
                "type": "COMMIT_TRANSITION",
                "tx": msg["tx"],
                "cert": _serialize_cert(cert),
                "threshold": required,
                "is_zk": is_zk,
            }
            local_res = await self.dispatch(commit_msg)
            await self._broadcast_peers(commit_msg)
            return {
                "ok": True,
                "status": "FINALIZED_ON_P2P_MESH",
                "is_zk": is_zk,
                "committee": committee,
                "votes": len(votes),
                "version": local_res["version"],
                "proof_bytes": local_res["proof_bytes"],
                "fold_digest": local_res["fold_digest"],
            }

        if mtype == "POISON_PILL":
            pill = _deserialize_pill(msg["pill"])
            activated = self.node.receive_poison_pill(pill)
            if activated:
                self.economics.slash_equivocator(pill.object_id)
                if self.db is not None:
                    self.db.save_poison_pill(pill.pill_id, pill.object_id, pill.owner_pubkey, msg["pill"])
                obj = self.node.store.get(pill.object_id)
                if obj is not None:
                    self._persist_object(obj)
                self._persist_economics()
            return {"ok": True, "activated": activated, "pill_id": pill.pill_id}

        if mtype == "ADVANCE_EPOCH":
            snap = self.economics.advance_epoch()
            self._persist_economics()
            if msg.get("broadcast", False):
                fwd = dict(msg)
                fwd["broadcast"] = False
                await self._broadcast_peers(fwd)
            return {"ok": True, "epoch_snapshot": snap}

        return {"ok": False, "error": f"Unknown message type: {mtype}"}
