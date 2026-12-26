"""Goldfish simulator: how often a combo plan is ready on time (docs/TASK-2.md, docs/TASK-3.md)."""
from .game import GameResult, run_game
from .mana import can_pay, mana_value, pay
from .model import AGGRESSIVE, MODERATE, MulliganRule, SimCard, Step
from .simulate import simulate

__all__ = [
    "AGGRESSIVE", "MODERATE", "GameResult", "MulliganRule", "SimCard", "Step",
    "can_pay", "mana_value", "pay", "run_game", "simulate",
]
