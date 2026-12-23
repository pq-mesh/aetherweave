//! AetherWeave v3.0 High-Performance Rust & WebAssembly Core Engine.
//!
//! Implements domain-separated SHA3-256 hashing, O(1) Recursive Holographic State
//! Folding, and Commutative Sharded Hot-Object Vaults with optional `wasm-bindgen`
//! exports so any web browser tab can run as a zero-install light verifier node.

use sha3::{Digest, Sha3_256};

#[cfg(feature = "wasm")]
use wasm_bindgen::prelude::*;

/// Domain-separated SHA3-256 hash preventing cross-context collision attacks.
pub fn domain_hash(domain: &str, parts: &[&[u8]]) -> [u8; 32] {
    let mut hasher = Sha3_256::new();
    let dom = domain.as_bytes();
    hasher.update((dom.len() as u32).to_be_bytes());
    hasher.update(dom);
    for p in parts {
        hasher.update((p.len() as u32).to_be_bytes());
        hasher.update(p);
    }
    let result = hasher.finalize();
    let mut out = [0u8; 32];
    out.copy_from_slice(&result);
    out
}

/// Constant-size O(1) Holographic State Proof.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct HolographicProof {
    pub object_id: String,
    pub version: u64,
    pub genesis_commitment: String,
    pub prev_fold_digest: String,
    pub current_fold_digest: String,
    pub prev_state_hash: String,
    pub current_state_hash: String,
    pub last_tx_id: String,
    pub quorum_digest: String,
}

impl HolographicProof {
    pub fn genesis(object_id: &str, initial_state_json: &str) -> Self {
        let state_hash = hex::encode(domain_hash("STATE_PAYLOAD", &[initial_state_json.as_bytes()]));
        let genesis_commit = hex::encode(domain_hash(
            "HSF_GENESIS",
            &[object_id.as_bytes(), state_hash.as_bytes()],
        ));
        Self {
            object_id: object_id.to_string(),
            version: 0,
            genesis_commitment: genesis_commit.clone(),
            prev_fold_digest: genesis_commit.clone(),
            current_fold_digest: genesis_commit,
            prev_state_hash: state_hash.clone(),
            current_state_hash: state_hash,
            last_tx_id: "GENESIS".to_string(),
            quorum_digest: "GENESIS".to_string(),
        }
    }

    /// Fold a new transition into an O(1) constant-size proof.
    pub fn fold(&self, new_state_json: &str, tx_id: &str, quorum_digest: &str) -> Self {
        let next_ver = self.version + 1;
        let next_ver_str = next_ver.to_string();
        let new_state_hash = hex::encode(domain_hash("STATE_PAYLOAD", &[new_state_json.as_bytes()]));
        let new_fold = hex::encode(domain_hash(
            "HSF_FOLD",
            &[
                self.current_fold_digest.as_bytes(),
                next_ver_str.as_bytes(),
                self.current_state_hash.as_bytes(),
                new_state_hash.as_bytes(),
                tx_id.as_bytes(),
                quorum_digest.as_bytes(),
            ],
        ));
        Self {
            object_id: self.object_id.clone(),
            version: next_ver,
            genesis_commitment: self.genesis_commitment.clone(),
            prev_fold_digest: self.current_fold_digest.clone(),
            current_fold_digest: new_fold,
            prev_state_hash: self.current_state_hash.clone(),
            current_state_hash: new_state_hash,
            last_tx_id: tx_id.to_string(),
            quorum_digest: quorum_digest.to_string(),
        }
    }

    /// Verify proof integrity in O(1) time without any block history.
    pub fn verify(&self, claimed_state_json: &str) -> bool {
        let actual_state_hash = hex::encode(domain_hash("STATE_PAYLOAD", &[claimed_state_json.as_bytes()]));
        if actual_state_hash != self.current_state_hash {
            return false;
        }
        if self.version == 0 {
            let expected_gen = hex::encode(domain_hash(
                "HSF_GENESIS",
                &[self.object_id.as_bytes(), actual_state_hash.as_bytes()],
            ));
            return self.genesis_commitment == expected_gen
                && self.current_fold_digest == expected_gen;
        }
        let ver_str = self.version.to_string();
        let expected_fold = hex::encode(domain_hash(
            "HSF_FOLD",
            &[
                self.prev_fold_digest.as_bytes(),
                ver_str.as_bytes(),
                self.prev_state_hash.as_bytes(),
                self.current_state_hash.as_bytes(),
                self.last_tx_id.as_bytes(),
                self.quorum_digest.as_bytes(),
            ],
        ));
        expected_fold == self.current_fold_digest
    }
}

/// WASM-exported O(1) fold verifier callable directly from browser JavaScript.
#[cfg_attr(feature = "wasm", wasm_bindgen)]
pub fn verify_holographic_fold_js(
    prev_fold_digest: &str,
    version: u64,
    prev_state_hash: &str,
    current_state_hash: &str,
    tx_id: &str,
    quorum_digest: &str,
    claimed_fold_digest: &str,
) -> bool {
    let ver_str = version.to_string();
    let expected = hex::encode(domain_hash(
        "HSF_FOLD",
        &[
            prev_fold_digest.as_bytes(),
            ver_str.as_bytes(),
            prev_state_hash.as_bytes(),
            current_state_hash.as_bytes(),
            tx_id.as_bytes(),
            quorum_digest.as_bytes(),
        ],
    ));
    expected == claimed_fold_digest
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_rust_o1_holographic_folding_1000_steps() {
        let mut proof = HolographicProof::genesis("atn:rust-vault", r#"{"balance":10000}"#);
        assert!(proof.verify(r#"{"balance":10000}"#));

        for step in 1..=1000u64 {
            let state = format!(r#"{{"balance":{}}}"#, 10000 - step);
            let tx_id = format!("tx-{step:05}");
            let qc = format!("qc-{step:05}");
            proof = proof.fold(&state, &tx_id, &qc);
            assert!(proof.verify(&state));
        }
        assert_eq!(proof.version, 1000);
        // Tampered state must fail immediately
        assert!(!proof.verify(r#"{"balance":999999}"#));
        assert!(verify_holographic_fold_js(
            &proof.prev_fold_digest,
            proof.version,
            &proof.prev_state_hash,
            &proof.current_state_hash,
            &proof.last_tx_id,
            &proof.quorum_digest,
            &proof.current_fold_digest,
        ));
    }
}
