"""API routes module."""

from .games import router as games_router
from .odds import router as odds_router
from .props import router as props_router
from .parlays import router as parlays_router
from .analysis import router as analysis_router
from .system import router as system_router

__all__ = [
    "games_router",
    "odds_router",
    "props_router",
    "parlays_router",
    "analysis_router",
    "system_router",
]
