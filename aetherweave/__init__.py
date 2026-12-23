"""
AetherWeave: Post-Quantum Causal Holographic Consensus Protocol
with Zero-Knowledge Privacy Folding, Aetheron (ATN) Negentropic Economics,
and Real Multi-Process TCP P2P Networking.
"""

from .crypto import (
    domain_hash,
    PQIdentity,
    PQSignature,
    HolographicProof,
    HolographicFolder,
)
from .causal import (
    VectorClock,
    CausalStateObject,
    CausalTransition,
    EntanglementIntent,
    CausalStrandStore,
)
from .consensus import (
    EquivocationPoisonPill,
    WitnessVote,
    QuorumCertificate,
    WitnessCommittee,
    ConsensusEngine,
)
from .network import AetherNode, AetherNetwork
from .zk_folding import (
    pedersen_commit,
    pedersen_add,
    pedersen_sub,
    BitProof,
    ZKRangeProof,
    ZKConfidentialTransferProof,
    ZKHolographicEngine,
)
from .economics import (
    EconomicParameters,
    AccountEconomicState,
    AetheronEconomicsEngine,
)
from .p2p import P2PClient, P2PNodeServer
from .storage import SQLiteLedgerStore
from .v2_upgrades import (
    StatelessPQSignature,
    StatelessPQIdentity,
    PQHashCommitment,
    CommutativeShardedVault,
    VDFAdmissionProof,
    AntiSybilGate,
    PQFrameCipher,
)
from .paywall import (
    PaymentRequiredError,
    aether_paywall,
    create_payment_header,
    verify_payment_header,
)
from .agent_adapters import (
    get_openai_tools,
    dispatch_agent_tool,
    AetherAutoPayAgent,
)

__all__ = [
    "domain_hash",
    "PQIdentity",
    "PQSignature",
    "HolographicProof",
    "HolographicFolder",
    "VectorClock",
    "CausalStateObject",
    "CausalTransition",
    "EntanglementIntent",
    "CausalStrandStore",
    "EquivocationPoisonPill",
    "WitnessVote",
    "QuorumCertificate",
    "WitnessCommittee",
    "ConsensusEngine",
    "AetherNode",
    "AetherNetwork",
    "pedersen_commit",
    "pedersen_add",
    "pedersen_sub",
    "BitProof",
    "ZKRangeProof",
    "ZKConfidentialTransferProof",
    "ZKHolographicEngine",
    "EconomicParameters",
    "AccountEconomicState",
    "AetheronEconomicsEngine",
    "P2PClient",
    "P2PNodeServer",
]
