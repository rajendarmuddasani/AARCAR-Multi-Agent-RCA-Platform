"""Base Agent class for AARCAR."""

from __future__ import annotations

from abc import ABC, abstractmethod

from ..schemas.case import CaseState
from ..utils.logger import get_logger


class BaseAgent(ABC):
    name: str = "BaseAgent"

    def __init__(self) -> None:
        self.log = get_logger(f"agent.{self.name}")

    def __call__(self, state: CaseState) -> CaseState:
        self.log.info("running")
        try:
            return self.run(state)
        except Exception as e:
            self.log.exception("agent failed: %s", e)
            state.errors.append(f"{self.name}: {e}")
            return state

    @abstractmethod
    def run(self, state: CaseState) -> CaseState:
        raise NotImplementedError
