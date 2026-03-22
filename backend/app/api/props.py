"""Player props API endpoints."""

from datetime import datetime
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from pydantic import BaseModel

from app.database.connection import get_db
from app.database.models import PlayerProp, Game
from app.services import OddsAPIService, NBADataService, NFLDataService

router = APIRouter(prefix="/props", tags=["props"])


class PropResponse(BaseModel):
    """Player prop response model."""
    id: int
    game_id: str
    player_name: str
    bookmaker: str
    market: str
    line: float
    over_price: int
    under_price: int
    last_update: datetime
    
    class Config:
        from_attributes = True


class PropContextResponse(BaseModel):
    """Player prop with context for analysis."""
    prop: PropResponse
    player_context: dict
    recent_performance: dict


class PropSyncResponse(BaseModel):
    """Response for prop sync."""
    props_synced: int
    message: str


@router.get("/game/{game_id}", response_model=List[PropResponse])
async def get_game_props(
    game_id: str,
    player_name: Optional[str] = Query(None),
    market: Optional[str] = Query(None),
    bookmaker: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db),
):
    """Get player props for a specific game."""
    query = select(PlayerProp).where(PlayerProp.game_id == game_id)
    
    if player_name:
        query = query.where(PlayerProp.player_name.ilike(f"%{player_name}%"))
    
    if market:
        query = query.where(PlayerProp.market == market)
    
    if bookmaker:
        query = query.where(PlayerProp.bookmaker == bookmaker)
    
    result = await db.execute(query)
    props = result.scalars().all()
    
    return props


@router.post("/sync/{game_id}", response_model=PropSyncResponse)
async def sync_game_props(
    game_id: str,
    db: AsyncSession = Depends(get_db),
):
    """Sync player props for a specific game.
    
    Note: Uses API quota. Each market type costs 1 credit.
    """
    # Get game to determine sport
    game_result = await db.execute(select(Game).where(Game.id == game_id))
    game = game_result.scalar_one_or_none()
    
    if not game:
        raise HTTPException(status_code=404, detail="Game not found")
    
    # Determine sport
    sport = "nba" if "basketball" in game.sport_key else "nfl"
    
    try:
        odds_service = OddsAPIService()
        props_synced = await odds_service.sync_player_props(db, sport, game_id)
        await odds_service.close()
        
        return PropSyncResponse(
            props_synced=props_synced,
            message=f"Synced {props_synced} props for game. Remaining requests: {odds_service.requests_remaining}",
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/analyze")
async def analyze_prop(
    player_name: str = Query(..., description="Player name"),
    prop_type: str = Query(..., description="Prop market type"),
    line: float = Query(..., description="Prop line"),
    sport: str = Query("nba", description="Sport (nba or nfl)"),
):
    """Get analysis context for a player prop.
    
    Returns recent performance data to help analyze the prop.
    No API quota cost - uses free NBA/NFL data.
    """
    try:
        if sport == "nba":
            service = NBADataService()
            context = await service.get_player_prop_context(player_name, prop_type, line)
            service.close()
        else:
            service = NFLDataService()
            context = await service.get_player_prop_context(player_name, prop_type, line)
            service.close()
        
        if "error" in context:
            raise HTTPException(status_code=404, detail=context["error"])
        
        return context
    except ImportError as e:
        raise HTTPException(status_code=500, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/player/{player_name}/history")
async def get_player_prop_history(
    player_name: str,
    sport: str = Query("nba"),
    num_games: int = Query(10, le=20),
):
    """Get player's recent game history for prop analysis.
    
    No API quota cost - uses free NBA/NFL data.
    """
    try:
        if sport == "nba":
            service = NBADataService()
            player = await service.find_player(player_name)
            
            if not player:
                raise HTTPException(status_code=404, detail="Player not found")
            
            games = await service.get_recent_games(player["id"], num_games)
            averages = await service.get_player_averages(player["id"], num_games)
            service.close()
            
            return {
                "player": player,
                "recent_games": games.to_dict(orient="records"),
                "averages": averages,
            }
        else:
            service = NFLDataService()
            player = await service.find_player(player_name)
            
            if not player:
                raise HTTPException(status_code=404, detail="Player not found")
            
            games = await service.get_player_recent_games(player_name, num_games)
            averages = await service.get_player_averages(player_name, num_games)
            service.close()
            
            return {
                "player": player,
                "recent_games": games.to_dict(orient="records"),
                "averages": averages,
            }
    except ImportError as e:
        raise HTTPException(status_code=500, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
