"""
SQLite Persistent Storage Engine (WAL Mode) for AetherWeave v2.0.

Solves v1.0 in-memory volatility: persists O(1) Holographic Causal Objects,
Aetheron (ATN) economic balances, Poison-Pill quarantine blacklist, and
dynamically discovered Gossip peers across restarts & power loss.
"""

from __future__ import annotations

import json
import os
import sqlite3
from typing import Any, Dict, List, Optional, Tuple


class SQLiteLedgerStore:
    """Durable, crash-safe SQLite (WAL) persistence backend for AetherWeave nodes."""

    def __init__(self, db_path: str):
        self.db_path = db_path
        parent = os.path.dirname(os.path.abspath(db_path))
        if parent:
            os.makedirs(parent, exist_ok=True)
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.execute("PRAGMA journal_mode=WAL;")
        self._conn.execute("PRAGMA synchronous=NORMAL;")
        self._init_schema()

    def _init_schema(self) -> None:
        self._conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS causal_objects (
                object_id TEXT PRIMARY KEY,
                owner_pubkey TEXT NOT NULL,
                version INTEGER NOT NULL,
                frozen INTEGER NOT NULL DEFAULT 0,
                state_json TEXT NOT NULL,
                vector_clock_json TEXT NOT NULL,
                proof_json TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS economics_accounts (
                account_id TEXT PRIMARY KEY,
                balance REAL NOT NULL,
                last_active_epoch INTEGER NOT NULL,
                merit_score REAL NOT NULL,
                quarantined INTEGER NOT NULL DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS economics_meta (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS poison_pills (
                pill_id TEXT PRIMARY KEY,
                object_id TEXT NOT NULL,
                owner_pubkey TEXT NOT NULL,
                payload_json TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS discovered_peers (
                node_id TEXT PRIMARY KEY,
                host TEXT NOT NULL,
                port INTEGER NOT NULL,
                pubkey TEXT DEFAULT ''
            );
            """
        )
        self._conn.commit()

    def save_object(
        self,
        object_id: str,
        owner_pubkey: str,
        version: int,
        frozen: bool,
        state: Dict[str, Any],
        vector_clock: Dict[str, int],
        proof_dict: Dict[str, Any],
    ) -> None:
        self._conn.execute(
            """
            INSERT INTO causal_objects
                (object_id, owner_pubkey, version, frozen, state_json, vector_clock_json, proof_json)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(object_id) DO UPDATE SET
                owner_pubkey=excluded.owner_pubkey,
                version=excluded.version,
                frozen=excluded.frozen,
                state_json=excluded.state_json,
                vector_clock_json=excluded.vector_clock_json,
                proof_json=excluded.proof_json
            """,
            (
                object_id,
                owner_pubkey,
                version,
                1 if frozen else 0,
                json.dumps(state, ensure_ascii=False),
                json.dumps(vector_clock),
                json.dumps(proof_dict),
            ),
        )
        self._conn.commit()

    def load_all_objects(self) -> List[Dict[str, Any]]:
        cur = self._conn.execute(
            "SELECT object_id, owner_pubkey, version, frozen, state_json, vector_clock_json, proof_json FROM causal_objects"
        )
        rows = []
        for oid, pk, ver, frz, sj, vcj, pj in cur.fetchall():
            rows.append(
                {
                    "object_id": oid,
                    "owner_pubkey": pk,
                    "version": ver,
                    "frozen": bool(frz),
                    "state": json.loads(sj),
                    "vector_clock": json.loads(vcj),
                    "proof": json.loads(pj),
                }
            )
        return rows

    def save_account(
        self,
        account_id: str,
        balance: float,
        last_active_epoch: int,
        merit_score: float,
        quarantined: bool,
    ) -> None:
        self._conn.execute(
            """
            INSERT INTO economics_accounts
                (account_id, balance, last_active_epoch, merit_score, quarantined)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(account_id) DO UPDATE SET
                balance=excluded.balance,
                last_active_epoch=excluded.last_active_epoch,
                merit_score=excluded.merit_score,
                quarantined=excluded.quarantined
            """,
            (account_id, balance, last_active_epoch, merit_score, 1 if quarantined else 0),
        )
        self._conn.commit()

    def load_all_accounts(self) -> List[Dict[str, Any]]:
        cur = self._conn.execute(
            "SELECT account_id, balance, last_active_epoch, merit_score, quarantined FROM economics_accounts"
        )
        return [
            {
                "account_id": aid,
                "balance": bal,
                "last_active_epoch": ep,
                "merit_score": ms,
                "quarantined": bool(q),
            }
            for aid, bal, ep, ms, q in cur.fetchall()
        ]

    def set_meta(self, key: str, value: Any) -> None:
        self._conn.execute(
            "INSERT INTO economics_meta (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, json.dumps(value)),
        )
        self._conn.commit()

    def get_meta(self, key: str, default: Any = None) -> Any:
        cur = self._conn.execute("SELECT value FROM economics_meta WHERE key = ?", (key,))
        row = cur.fetchone()
        return json.loads(row[0]) if row else default

    def save_poison_pill(self, pill_id: str, object_id: str, owner_pubkey: str, payload: Dict[str, Any]) -> None:
        self._conn.execute(
            """
            INSERT OR REPLACE INTO poison_pills (pill_id, object_id, owner_pubkey, payload_json)
            VALUES (?, ?, ?, ?)
            """,
            (pill_id, object_id, owner_pubkey, json.dumps(payload)),
        )
        self._conn.commit()

    def load_poison_pills(self) -> List[Dict[str, Any]]:
        cur = self._conn.execute("SELECT pill_id, object_id, owner_pubkey, payload_json FROM poison_pills")
        return [
            {"pill_id": pid, "object_id": oid, "owner_pubkey": pk, "payload": json.loads(pj)}
            for pid, oid, pk, pj in cur.fetchall()
        ]

    def save_peer(self, node_id: str, host: str, port: int, pubkey: str = "") -> None:
        self._conn.execute(
            """
            INSERT INTO discovered_peers (node_id, host, port, pubkey)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(node_id) DO UPDATE SET
                host=excluded.host,
                port=excluded.port,
                pubkey=CASE WHEN excluded.pubkey != '' THEN excluded.pubkey ELSE discovered_peers.pubkey END
            """,
            (node_id, host, port, pubkey),
        )
        self._conn.commit()

    def load_peers(self) -> Dict[str, Tuple[str, int]]:
        cur = self._conn.execute("SELECT node_id, host, port FROM discovered_peers")
        return {nid: (host, int(port)) for nid, host, port in cur.fetchall()}

    def close(self) -> None:
        self._conn.close()
