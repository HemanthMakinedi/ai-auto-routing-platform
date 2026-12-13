"""Routing registry mapping RouterStrategy identifiers to concrete BaseRouters."""

from app.models.enums import RouterStrategy
from app.routing.base import BaseRouter
from app.routing.hybrid import HybridRouter
from app.routing.rule_based import RuleBasedRouter
from app.routing.scoring import ScoringRouter


class RouterRegistry:
    """Holds available routing strategies."""

    def __init__(self) -> None:
        self._routers: dict[str, BaseRouter] = {
            RouterStrategy.RULE_BASED.value: RuleBasedRouter(),
            RouterStrategy.SCORING.value: ScoringRouter(),
            RouterStrategy.HYBRID.value: HybridRouter(),
        }

    def get(self, strategy: str) -> BaseRouter:
        """Return router for the requested strategy identifier."""
        router = self._routers.get(strategy)
        if router is None:
            raise KeyError(f"Unknown router strategy '{strategy}'.")
        return router
