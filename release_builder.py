"""
Reproducible Genesis Release Packager (`release_builder.py`).

Generates:
1. `genesis.json` with deterministic Post-Quantum Fair-Launch Root Hash
2. `dist/aetherweave-v1.0-genesis.zip` containing full clean source, whitepapers, Docker & CLI
3. `dist/SHA256SUMS.txt` cryptographic integrity manifest for independent verification
"""

from __future__ import annotations

import hashlib
import os
import zipfile

from aetherweave.genesis import verify_genesis_file, write_genesis_file

INCLUDE_FILES = [
    "LICENSE",
    "README.md",
    "WHITEPAPER.md",
    "ECONOMICS_WHITEPAPER.md",
    "GENESIS_MANIFESTO.md",
    "genesis.json",
    "Dockerfile",
    "docker-compose.yml",
    "aether_cli.py",
    "aetherweave_mcp.py",
    "node_daemon.py",
    "dashboard.py",
    "deploy_cluster.py",
    "benchmark.py",
    "visualizer.html",
    "portal/index.html",
    "aetherweave/__init__.py",
    "aetherweave/crypto.py",
    "aetherweave/causal.py",
    "aetherweave/consensus.py",
    "aetherweave/network.py",
    "aetherweave/zk_folding.py",
    "aetherweave/economics.py",
    "aetherweave/p2p.py",
    "aetherweave/genesis.py",
    "aetherweave/storage.py",
    "aetherweave/v2_upgrades.py",
    "tests/test_aetherweave.py",
    "tests/test_fullstack_p2p_zk_econ.py",
    "tests/test_v2_upgrades.py",
]


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def build_release() -> None:
    base_dir = os.path.dirname(os.path.abspath(__file__))
    genesis_path = os.path.join(base_dir, "genesis.json")
    doc = write_genesis_file(genesis_path)
    ok, digest = verify_genesis_file(genesis_path)
    assert ok, f"Genesis verification failed: {digest}"

    dist_dir = os.path.join(base_dir, "dist")
    os.makedirs(dist_dir, exist_ok=True)
    zip_path = os.path.join(dist_dir, "aetherweave-v1.0-genesis.zip")

    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for rel in INCLUDE_FILES:
            full = os.path.join(base_dir, rel)
            if not os.path.exists(full):
                raise FileNotFoundError(f"Missing release file: {rel}")
            zf.write(full, arcname=f"aetherweave-v1.0/{rel}")

    sums_path = os.path.join(dist_dir, "SHA256SUMS.txt")
    lines = [
        f"{sha256_file(zip_path)}  aetherweave-v1.0-genesis.zip",
        f"{sha256_file(genesis_path)}  genesis.json",
    ]
    with open(sums_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")

    print("=" * 72)
    print(" AetherWeave v1.0 Fair-Launch Genesis Release Built Successfully!")
    print("=" * 72)
    print(f"  Genesis Root Hash : {doc['genesis_root_hash']}")
    print(f"  Release Archive   : {zip_path} ({os.path.getsize(zip_path):,} bytes)")
    print(f"  Checksum Manifest : {sums_path}")
    print("=" * 72)


if __name__ == "__main__":
    build_release()
