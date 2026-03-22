"""Games API endpoints."""

from datetime import datetime, timezone
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from pydantic import BaseModel, field_serializer

from app.database.connection import get_db
from app.database.models import Game
from app.services import OddsAPIService

router = APIRouter(prefix="/games", tags=["games"])


class GameResponse(BaseModel):
    """Game response model."""
    id: str
    sport_key: str
    sport_title: str
    commence_time: datetime
    home_team: str
    away_team: str
    completed: bool
    home_score: Optional[int] = None
    away_score: Optional[int] = None
    
    @field_serializer('commence_time')
    def serialize_commence_time(self, dt: datetime) -> str:
        """Serialize datetime with UTC timezone."""
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.isoformat()
    
    class Config:
        from_attributes = True


class SyncResponse(BaseModel):
    """Response for sync operations."""
    games_synced: int
    odds_synced: int
    message: str


@router.get("/", response_model=List[GameResponse])
async def get_games(
    sport: Optional[str] = Query(None, description="Filter by sport (nba, nfl)"),
    upcoming_only: bool = Query(True, description="Only show upcoming games"),
    limit: int = Query(50, le=100),
    db: AsyncSession = Depends(get_db),
):
    """Get list of games from database."""
    query = select(Game)
    
    if sport:
        sport_key = f"basketball_{sport}" if sport == "nba" else f"americanfootball_{sport}"
        query = query.where(Game.sport_key == sport_key)
    
    if upcoming_only:
        query = query.where(Game.commence_time > datetime.utcnow())
        query = query.where(Game.completed == False)
    
    query = query.order_by(Game.commence_time).limit(limit)
    
    result = await db.execute(query)
    games = result.scalars().all()
    
    return games


@router.get("/{game_id}", response_model=GameResponse)
async def get_game(
    game_id: str,
    db: AsyncSession = Depends(get_db),
):
    """Get a specific game by ID."""
    result = await db.execute(select(Game).where(Game.id == game_id))
    game = result.scalar_one_or_none()
    
    if not game:
        raise HTTPException(status_code=404, detail="Game not found")
    
    return game


@router.post("/sync", response_model=SyncResponse)
async def sync_games(
    sport: str = Query("nba", description="Sport to sync (nba, nfl)"),
    db: AsyncSession = Depends(get_db),
):
    """Sync games and odds from The-Odds-API.
    
    Note: Uses API quota. Free tier: 500 requests/month.
    """
    try:
        odds_service = OddsAPIService()
        result = await odds_service.sync_games_and_odds(db, sport)
        await odds_service.close()
        
        return SyncResponse(
            games_synced=result["games"],
            odds_synced=result["odds"],
            message=f"Successfully synced {sport.upper()} games. Requests remaining: {odds_service.requests_remaining}",
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/live/nba")
async def get_live_nba_games():
    """Get today's NBA games from NBA API (no quota cost)."""
    from app.services import NBADataService
    
    try:
        nba_service = NBADataService()
        games = await nba_service.get_todays_games()
        nba_service.close()
        
        return games.to_dict(orient="records")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
