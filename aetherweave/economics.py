"""
Aetheron (ATN) — Negentropic Manifold Currency & Post-Bitcoin Economics Engine.

Transcends Bitcoin's structural economic flaws:
1. Replaces wasteful PoW mining with Proof of Useful Negentropy (PoUN) rewards.
2. Replaces rigid 21M deflationary hoarding trap with Thermodynamic Elastic Equilibrium.
3. Replaces Bitcoin's Security Budget Cliff & 4M lost-coin deadweight with
   Zero-Confiscation Dormancy Demurrage (idle entropy smoothly recycles into the
   Commons Witness Security Pool).
4. Replaces fee-auction congestion with Hyperbolic Micro-Payment Free Quota.
5. Replaces plutocratic PoS / mining cartels with Quadratic Witness Meritocracy
   + Poison-Pill Total Slashing (making 51% attack EV strictly negative).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, List


@dataclass
class EconomicParameters:
    """Protocol-level thermodynamic economic constants for Aetheron (ATN)."""

    initial_genesis_supply: float = 100_000_000.0   # 100M ATN initial base
    target_velocity: float = 4.0                     # Target annual monetary velocity V*
    max_annual_expansion: float = 0.05               # Hard cap: <= 5%/yr negentropy minting
    dormancy_grace_epochs: int = 30                  # Active accounts pay 0% demurrage!
    annual_dormancy_decay_rate: float = 0.015        # 1.5%/yr gentle decay ONLY on dormant balances
    epochs_per_year: int = 365                       # 1 epoch = 1 day
    free_micro_quota_per_epoch: int = 20             # 20 zero-fee micro-txs/epoch per active identity
    base_fee_atn: float = 0.0001                     # Base fee beyond free quota


@dataclass
class AccountEconomicState:
    account_id: str
    balance: float
    last_active_epoch: int = 0
    tx_count_this_epoch: int = 0
    merit_score: float = 0.0                         # Useful negentropy witness contribution
    quarantined: bool = False


class AetheronEconomicsEngine:
    """
    Executable monetary policy & thermodynamic equilibrium simulator/engine
    for Aetheron (ATN) running natively on AetherWeave.
    """

    def __init__(self, params: EconomicParameters | None = None):
        self.params = params or EconomicParameters()
        self.current_epoch: int = 0
        self.total_supply: float = 0.0
        self.commons_security_pool: float = 0.0
        self.cumulative_demurrage_recycled: float = 0.0
        self.cumulative_negentropy_minted: float = 0.0
        self.accounts: Dict[str, AccountEconomicState] = {}
        self.epoch_volume: float = 0.0
        self.history: List[Dict[str, float]] = []

    def mint_genesis_account(self, account_id: str, amount: float) -> AccountEconomicState:
        if amount < 0:
            raise ValueError("Genesis amount must be non-negative")
        acc = AccountEconomicState(
            account_id=account_id,
            balance=round(amount, 8),
            last_active_epoch=self.current_epoch,
        )
        self.accounts[account_id] = acc
        self.total_supply = round(self.total_supply + amount, 8)
        return acc

    def calculate_hyperbolic_fee(self, account_id: str, amount: float, local_load_ratio: float = 0.1) -> float:
        """
        Hyperbolic Fee Formula:
        - First `free_micro_quota_per_epoch` transactions per epoch are ZERO-FEE (0 ATN).
        - Beyond free quota, fee grows smoothly with local strand load without global auction spikes.
        """
        acc = self.accounts.get(account_id)
        if acc is not None and acc.tx_count_this_epoch < self.params.free_micro_quota_per_epoch:
            return 0.0
        load_clamped = min(max(local_load_ratio, 0.0), 0.99)
        surge_factor = 1.0 / (1.0 - load_clamped)
        return round(self.params.base_fee_atn * surge_factor * (1.0 + math.log1p(amount) * 0.01), 8)

    def record_transfer(
        self,
        sender_id: str,
        receiver_id: str,
        amount: float,
        local_load_ratio: float = 0.1,
    ) -> Dict[str, float]:
        sender = self.accounts[sender_id]
        receiver = self.accounts[receiver_id]
        if sender.quarantined or receiver.quarantined:
            raise RuntimeError("Quarantined account cannot transact")
        fee = self.calculate_hyperbolic_fee(sender_id, amount, local_load_ratio)
        if sender.balance < amount + fee:
            raise ValueError(f"Insufficient ATN balance: {sender.balance} < {amount + fee}")

        sender.balance = round(sender.balance - amount - fee, 8)
        receiver.balance = round(receiver.balance + amount, 8)
        sender.last_active_epoch = self.current_epoch
        receiver.last_active_epoch = self.current_epoch
        sender.tx_count_this_epoch += 1
        self.commons_security_pool = round(self.commons_security_pool + fee, 8)
        self.epoch_volume = round(self.epoch_volume + amount, 8)
        return {"amount": amount, "fee": fee, "sender_balance": sender.balance, "receiver_balance": receiver.balance}

    def record_witness_negentropy(self, witness_id: str, verified_ops: int) -> None:
        """Credit a witness node for verified causal attestations & holographic folding."""
        acc = self.accounts.get(witness_id)
        if acc is None:
            acc = self.mint_genesis_account(witness_id, 0.0)
        if not acc.quarantined:
            acc.merit_score += float(verified_ops)
            acc.last_active_epoch = self.current_epoch

    def slash_equivocator(self, attacker_id: str) -> float:
        """
        Poison-Pill Total Slashing:
        Zeroes witness merit and confiscates attacker's quarantine bond into Commons Pool.
        """
        acc = self.accounts.get(attacker_id)
        if acc is None:
            return 0.0
        acc.quarantined = True
        acc.merit_score = 0.0
        slashed = acc.balance
        acc.balance = 0.0
        self.commons_security_pool = round(self.commons_security_pool + slashed, 8)
        return slashed

    def quadratic_witness_weight(self, account_id: str) -> float:
        """
        Anti-Whale Quadratic Meritocracy:
        Voting/reward weight scales with sqrt(merit_score), preventing capital/hardware monopoly.
        """
        acc = self.accounts.get(account_id)
        if acc is None or acc.quarantined or acc.merit_score <= 0:
            return 0.0
        return math.sqrt(acc.merit_score)

    def advance_epoch(self) -> Dict[str, float]:
        """
        Execute end-of-epoch Thermodynamic Monetary Equilibrium:
        1. Apply gentle dormancy demurrage ONLY to accounts idle > grace_epochs
           (0% decay for active users), recycling dormant entropy into Commons Pool.
        2. Compute annualized monetary velocity V = (epoch_volume * epochs_per_year) / total_supply.
        3. Compute elastic negentropy emission:
           - If V > target_velocity (growing real economy), smoothly mint bounded PoUN rewards.
           - If V <= target_velocity (stagnant/hoarding), mint 0 new coins; security is funded
             perpetually by recycled dormancy entropy + fees!
        4. Distribute Commons Security Pool to honest witnesses via Quadratic Meritocracy.
        """
        self.current_epoch += 1
        daily_decay = self.params.annual_dormancy_decay_rate / self.params.epochs_per_year
        recycled_this_epoch = 0.0

        # 1. Zero-Confiscation Dormancy Demurrage (active accounts untouched!)
        for acc in self.accounts.values():
            acc.tx_count_this_epoch = 0
            if acc.quarantined or acc.balance <= 0:
                continue
            idle_epochs = self.current_epoch - acc.last_active_epoch
            if idle_epochs > self.params.dormancy_grace_epochs:
                decay = round(acc.balance * daily_decay, 8)
                if decay > 0:
                    acc.balance = round(acc.balance - decay, 8)
                    recycled_this_epoch = round(recycled_this_epoch + decay, 8)

        self.commons_security_pool = round(self.commons_security_pool + recycled_this_epoch, 8)
        self.cumulative_demurrage_recycled = round(self.cumulative_demurrage_recycled + recycled_this_epoch, 8)

        # 2. Annualized Monetary Velocity & Elastic Negentropy Minting
        annualized_velocity = (
            (self.epoch_volume * self.params.epochs_per_year) / self.total_supply
            if self.total_supply > 0
            else 0.0
        )
        minted_this_epoch = 0.0
        if annualized_velocity > self.params.target_velocity and self.total_supply > 0:
            excess_ratio = (annualized_velocity - self.params.target_velocity) / self.params.target_velocity
            annual_rate = min(self.params.max_annual_expansion, 0.01 * math.tanh(excess_ratio) * 5.0)
            minted_this_epoch = round(self.total_supply * (annual_rate / self.params.epochs_per_year), 8)
            self.total_supply = round(self.total_supply + minted_this_epoch, 8)
            self.commons_security_pool = round(self.commons_security_pool + minted_this_epoch, 8)
            self.cumulative_negentropy_minted = round(self.cumulative_negentropy_minted + minted_this_epoch, 8)

        # 3. Distribute 50% of Commons Security Pool to active honest witnesses (Quadratic Weight)
        total_q_weight = sum(self.quadratic_witness_weight(aid) for aid in self.accounts)
        distributed_rewards = 0.0
        if total_q_weight > 0 and self.commons_security_pool > 0:
            payout_budget = round(self.commons_security_pool * 0.5, 8)
            for aid, acc in self.accounts.items():
                w = self.quadratic_witness_weight(aid)
                if w > 0:
                    reward = round(payout_budget * (w / total_q_weight), 8)
                    acc.balance = round(acc.balance + reward, 8)
                    distributed_rewards = round(distributed_rewards + reward, 8)
                    acc.merit_score *= 0.8  # exponential decay of stale merit
            self.commons_security_pool = round(self.commons_security_pool - distributed_rewards, 8)

        snapshot = {
            "epoch": float(self.current_epoch),
            "total_supply": self.total_supply,
            "epoch_volume": self.epoch_volume,
            "annualized_velocity": round(annualized_velocity, 4),
            "demurrage_recycled": recycled_this_epoch,
            "negentropy_minted": minted_this_epoch,
            "witness_rewards_paid": distributed_rewards,
            "commons_pool_reserve": self.commons_security_pool,
        }
        self.history.append(snapshot)
        self.epoch_volume = 0.0
        return snapshot

    def summary(self) -> Dict[str, float]:
        return {
            "current_epoch": float(self.current_epoch),
            "total_supply_atn": self.total_supply,
            "commons_security_pool_atn": self.commons_security_pool,
            "cumulative_demurrage_recycled_atn": self.cumulative_demurrage_recycled,
            "cumulative_negentropy_minted_atn": self.cumulative_negentropy_minted,
            "active_accounts": float(sum(1 for a in self.accounts.values() if not a.quarantined)),
            "quarantined_accounts": float(sum(1 for a in self.accounts.values() if a.quarantined)),
        }
