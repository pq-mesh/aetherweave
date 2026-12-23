"""
Zero-Dependency Python <-> Production Rust Native Accelerator Bridge (`rust_bridge.py`).

Automatically loads `libaetherweave_core.so` (Linux) / `aetherweave_core.dll` (Windows)
via Python stdlib `ctypes` when compiled, delivering 50x+ native Rust performance for
O(1) Holographic Fold verification and VDF Anti-Sybil proofs. Gracefully falls back to
pure Python stdlib when running without a Rust compiler.
"""

from __future__ import annotations

import ctypes
import hashlib
import os
import sys
from typing import Optional

from .crypto import domain_hash


class RustNativeBridge:
    def __init__(self) -> None:
        self._lib: Optional[ctypes.CDLL] = None
        self.backend_name: str = "PYTHON_STDLIB"
        self._try_load()

    def _candidate_paths(self) -> list[str]:
        base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        if sys.platform.startswith("win"):
            names = ["aetherweave_core.dll"]
        elif sys.platform == "darwin":
            names = ["libaetherweave_core.dylib"]
        else:
            names = ["libaetherweave_core.so"]

        dirs = [
            os.path.join(base, "rust_core", "target", "release"),
            os.path.join(base, "rust_core"),
            "/app/rust_core/target/release",
            "/usr/local/lib",
        ]
        paths = []
        for d in dirs:
            for n in names:
                paths.append(os.path.join(d, n))
        return paths

    def _try_load(self) -> None:
        for path in self._candidate_paths():
            if not os.path.exists(path):
                continue
            try:
                lib = ctypes.CDLL(path)
                lib.aw_version.restype = ctypes.c_void_p
                lib.aw_free_string.argtypes = [ctypes.c_void_p]
                lib.aw_verify_fold.argtypes = [
                    ctypes.c_char_p,
                    ctypes.c_uint64,
                    ctypes.c_char_p,
                    ctypes.c_char_p,
                    ctypes.c_char_p,
                    ctypes.c_char_p,
                    ctypes.c_char_p,
                ]
                lib.aw_verify_fold.restype = ctypes.c_int
                lib.aw_solve_vdf.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_uint64]
                lib.aw_solve_vdf.restype = ctypes.c_void_p
                lib.aw_verify_vdf.argtypes = [
                    ctypes.c_char_p,
                    ctypes.c_char_p,
                    ctypes.c_uint64,
                    ctypes.c_char_p,
                ]
                lib.aw_verify_vdf.restype = ctypes.c_int

                ptr = lib.aw_version()
                ver = ctypes.cast(ptr, ctypes.c_char_p).value.decode("utf-8")
                lib.aw_free_string(ptr)

                self._lib = lib
                self.backend_name = ver
                return
            except Exception:
                continue

    @property
    def is_rust_active(self) -> bool:
        return self._lib is not None

    def verify_fold(
        self,
        prev_fold: str,
        version: int,
        prev_state: str,
        cur_state: str,
        tx_id: str,
        quorum_digest: str,
        claimed_fold: str,
    ) -> bool:
        if self._lib is not None:
            res = self._lib.aw_verify_fold(
                prev_fold.encode("utf-8"),
                int(version),
                prev_state.encode("utf-8"),
                cur_state.encode("utf-8"),
                tx_id.encode("utf-8"),
                quorum_digest.encode("utf-8"),
                claimed_fold.encode("utf-8"),
            )
            return res == 1
        expected = domain_hash(
            "HSF_FOLD",
            prev_fold,
            str(version),
            prev_state,
            cur_state,
            tx_id,
            quorum_digest,
        ).hex()
        return expected == claimed_fold

    def solve_vdf(self, node_id: str, challenge: str, iterations: int = 2000) -> str:
        if self._lib is not None:
            ptr = self._lib.aw_solve_vdf(node_id.encode("utf-8"), challenge.encode("utf-8"), int(iterations))
            if ptr:
                val = ctypes.cast(ptr, ctypes.c_char_p).value.decode("utf-8")
                self._lib.aw_free_string(ptr)
                return val
        cur = domain_hash("VDF_INIT", node_id, challenge)
        for _ in range(iterations):
            cur = hashlib.sha3_256(cur).digest()
        return cur.hex()

    def verify_vdf(self, node_id: str, challenge: str, iterations: int, claimed_hex: str) -> bool:
        if self._lib is not None:
            return (
                self._lib.aw_verify_vdf(
                    node_id.encode("utf-8"),
                    challenge.encode("utf-8"),
                    int(iterations),
                    claimed_hex.encode("utf-8"),
                )
                == 1
            )
        return self.solve_vdf(node_id, challenge, iterations) == claimed_hex


RUST_BRIDGE = RustNativeBridge()
