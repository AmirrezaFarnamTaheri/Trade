"""Shared futures-blind quote inputs and marketable paper fills for the study."""

from dataclasses import dataclass

import numpy as np
from market_tape import STEP, SYMBOLS


@dataclass(frozen=True)
class Friction:
    fee: float
    depth: float
    arrival: int


PRIMARY = Friction(0.0013, 0.10, 1)
STRESS = Friction(0.0020, 0.05, 2)
EXIT_START = 900 // STEP
EXIT_DEADLINE = 3600 // STEP


def round_down(quantity, lot):
    return np.floor(np.maximum(quantity, 0) / lot + 1e-8) * lot


def marketable(book, quantity, rules, fraction, cash=np.inf):
    """Return gross units and quote value for immediate execution on one recorded side."""
    lot, minimum, minimum_quote = rules.T
    price, displayed = np.moveaxis(book, -1, 0)
    desired = round_down(quantity, lot)
    desired = np.where(
        (desired >= minimum) & (desired * price[:, 0] >= minimum_quote), desired, 0
    )
    executed = np.zeros_like(desired)
    gross = np.zeros_like(desired)
    for level in range(price.shape[1]):
        quote = price[:, level]
        affordable = (cash - gross) / np.where(quote > 0, quote, 1)
        fill = round_down(
            np.minimum.reduce(
                (desired - executed, displayed[:, level] * fraction, affordable)
            ),
            lot,
        )
        executed += fill
        gross += fill * quote
    return executed, gross


class Tape:
    def __init__(self, path):
        with np.load(path, allow_pickle=False) as data:
            self.time = data["ticks"]
            self.levels = data["levels"]
            self.age = data["age"]
            self.ids = data["ids"]
            self.rules = data["rules"]
        self.observed = self.levels[:, :, 0]
        self.mid = self.observed[:, :, :, 0, 0].mean(axis=-1)
        self.valid = self.ids[:, :, 0] > 0

    def slots(self, spacing):
        indices = np.flatnonzero(
            (self.time % spacing == 0)
            & (self.time >= self.time[0] + 3600)
            & (self.time < self.time[-1] + STEP - 3600)
        )
        markets, indices = np.meshgrid(np.arange(len(SYMBOLS)), indices, indexing="ij")
        markets, indices = markets.ravel(), indices.ravel()
        keep = self.valid[markets, indices] & (self.rules[markets, indices, 0] > 0)
        return markets[keep], indices[keep]

    def examples(self, spacing):
        markets, indices = self.slots(spacing)
        # Sixteen one-minute observations, all at or before the order decision.
        history = indices[:, None] - np.arange(15, -1, -1) * (60 // STEP)
        valid = self.valid[markets[:, None], history]
        keep = valid.sum(axis=1) >= 12
        markets, indices, history, valid = (
            markets[keep],
            indices[keep],
            history[keep],
            valid[keep],
        )
        pairs = (markets[:, None], history)
        book = self.observed[pairs]
        mid = self.mid[pairs]
        previous = self.mid[markets[:, None], history - (60 // STEP)]
        change = np.where(
            (previous > 0) & valid, mid / np.maximum(previous, 1e-12) - 1, 0
        )
        best_bid, best_ask = book[:, :, :, 0, 0].transpose(2, 0, 1)
        spread = (best_ask - best_bid) / np.maximum(mid, 1e-12)
        bid_qty, ask_qty = book[..., 1].sum(axis=-1).transpose(2, 0, 1)
        imbalance = (bid_qty - ask_qty) / np.maximum(bid_qty + ask_qty, 1e-12)
        age = np.where(valid, self.age[markets[:, None], history, 0], 12)
        features = [
            change * 1e4,
            spread * 1e4,
            imbalance,
            np.log1p(bid_qty * mid),
            np.log1p(ask_qty * mid),
            age,
            valid.astype(float),
        ]
        identities = np.broadcast_to(
            np.eye(len(SYMBOLS))[markets, None], (*valid.shape, len(SYMBOLS))
        )
        return (
            markets,
            indices,
            np.concatenate((np.stack(features, -1), identities), -1).astype(np.float32),
        )

    def trade(self, markets, indices, amount, friction=PRIMARY):
        entry = self.levels[markets, indices, friction.arrival, 1]
        requested = amount / self.observed[markets, indices, 1, 0, 0]
        rules = self.rules[markets, indices]
        bought, paid = marketable(entry, requested, rules, friction.depth, cash=amount)
        inventory = bought * (1 - friction.fee)
        entry_mid = self.levels[markets, indices, friction.arrival, :, 0, 0].mean(
            axis=-1
        )
        spread_and_depth = paid - bought * entry_mid
        sold = np.zeros_like(bought)
        proceeds = np.zeros_like(paid)
        last_consumed = np.zeros_like(entry)
        bid_mark = self.levels[markets, indices, friction.arrival, 0, 0, 0].copy()
        mark_idx = indices.copy()
        release = indices + EXIT_DEADLINE
        settled = bought <= 0
        release[settled] = indices[settled]
        for offset in range(EXIT_START, EXIT_DEADLINE + 1):
            bid = self.levels[markets, indices + offset, friction.arrival, 0]
            mark_available = (~settled) & (bid[:, 0, 0] > 0)
            bid_mark[mark_available] = bid[mark_available, 0, 0]
            mark_idx[mark_available] = indices[mark_available] + offset
            changed = np.any(bid != last_consumed, axis=(1, 2))
            quantity, gross = marketable(
                bid,
                np.where(changed & ~settled, inventory - sold, 0),
                rules,
                friction.depth,
            )
            sold += quantity
            proceeds += gross
            exit_mid = self.levels[
                markets, indices + offset, friction.arrival, :, 0, 0
            ].mean(axis=-1)
            spread_and_depth += quantity * exit_mid - gross
            last_consumed[quantity > 0] = bid[quantity > 0]
            unfilled = np.maximum(0, inventory - sold)
            completed = (
                ~settled
                & (bid_mark > 0)
                & ((unfilled * bid_mark < rules[:, 2]) | (unfilled < rules[:, 1]))
                & (sold > 0)
            )
            release[completed] = indices[completed] + offset
            settled |= completed
            if settled.all():
                break
        residual_units = np.maximum(0, inventory - sold)
        residual_tradeable = (bought > 0) & ~settled
        residual_mark = np.where(
            residual_tradeable, residual_units * bid_mark * (1 - friction.fee), 0
        )
        cash_pnl = proceeds * (1 - friction.fee) - paid
        return {
            "pnl": cash_pnl + residual_mark,
            "cash_pnl": cash_pnl,
            "entry_cost": paid,
            "entry_partial": (bought > 0) & (bought + rules[:, 0] < requested),
            "closed": (bought > 0) & ~residual_tradeable,
            "fees": (paid + proceeds) * friction.fee,
            "spread_and_depth": spread_and_depth,
            "unresolved": residual_tradeable,
            "residual_mark": residual_mark,
            "mark_age_seconds": (release - mark_idx) * STEP,
            "release": release,
        }


def available_entries(markets, indices, signal, trade):
    """Block new entry if a previous position is still held in that instrument."""
    blocked_until = np.zeros(len(SYMBOLS), dtype=np.int64)
    entries = np.zeros(len(signal), dtype=bool)
    for k in np.flatnonzero(signal):
        market = markets[k]
        if indices[k] < blocked_until[market]:
            continue
        entries[k] = True
        blocked_until[market] = (
            np.iinfo(np.int64).max
            if trade["unresolved"][k]
            else trade["release"][k] + 1
        )
    return entries
