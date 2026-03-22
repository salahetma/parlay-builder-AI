"""Odds API endpoints."""

from datetime import datetime
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from pydantic import BaseModel

from app.database.connection import get_db
from app.database.models import Odds, Game

router = APIRouter(prefix="/odds", tags=["odds"])


class OddsResponse(BaseModel):
    """Odds response model."""
    id: int
    game_id: str
    bookmaker: str
    market: str
    home_price: Optional[int] = None
    away_price: Optional[int] = None
    home_spread: Optional[float] = None
    home_spread_price: Optional[int] = None
    away_spread: Optional[float] = None
    away_spread_price: Optional[int] = None
    total: Optional[float] = None
    over_price: Optional[int] = None
    under_price: Optional[int] = None
    last_update: datetime
    
    class Config:
        from_attributes = True


class GameOddsResponse(BaseModel):
    """Game with all odds."""
    game_id: str
    home_team: str
    away_team: str
    commence_time: datetime
    sport: str
    odds_by_book: dict  # bookmaker -> markets


@router.get("/game/{game_id}", response_model=List[OddsResponse])
async def get_game_odds(
    game_id: str,
    bookmaker: Optional[str] = Query(None, description="Filter by bookmaker"),
    market: Optional[str] = Query(None, description="Filter by market type"),
    db: AsyncSession = Depends(get_db),
):
    """Get odds for a specific game."""
    query = select(Odds).where(Odds.game_id == game_id)
    
    if bookmaker:
        query = query.where(Odds.bookmaker == bookmaker)
    
    if market:
        query = query.where(Odds.market == market)
    
    result = await db.execute(query)
    odds = result.scalars().all()
    
    return odds


@router.get("/compare/{game_id}")
async def compare_odds(
    game_id: str,
    market: str = Query("h2h", description="Market to compare"),
    db: AsyncSession = Depends(get_db),
):
    """Compare odds across sportsbooks for a game."""
    # Get game info
    game_result = await db.execute(select(Game).where(Game.id == game_id))
    game = game_result.scalar_one_or_none()
    
    if not game:
        raise HTTPException(status_code=404, detail="Game not found")
    
    # Get odds for this market
    odds_result = await db.execute(
        select(Odds).where(Odds.game_id == game_id, Odds.market == market)
    )
    odds_list = odds_result.scalars().all()
    
    comparison = {
        "game": {
            "id": game.id,
            "home_team": game.home_team,
            "away_team": game.away_team,
            "commence_time": game.commence_time.isoformat(),
        },
        "market": market,
        "bookmakers": {},
        "best_odds": {
            "home": {"price": None, "book": None},
            "away": {"price": None, "book": None},
        }
    }
    
    for odds in odds_list:
        book_data = {}
        
        if market == "h2h":
            book_data = {
                "home": odds.home_price,
                "away": odds.away_price,
            }
            # Track best odds (highest positive or least negative)
            if odds.home_price:
                current_best = comparison["best_odds"]["home"]["price"]
                if current_best is None or odds.home_price > current_best:
                    comparison["best_odds"]["home"] = {"price": odds.home_price, "book": odds.bookmaker}
            if odds.away_price:
                current_best = comparison["best_odds"]["away"]["price"]
                if current_best is None or odds.away_price > current_best:
                    comparison["best_odds"]["away"] = {"price": odds.away_price, "book": odds.bookmaker}
        
        elif market == "spreads":
            book_data = {
                "home_spread": odds.home_spread,
                "home_price": odds.home_spread_price,
                "away_spread": odds.away_spread,
                "away_price": odds.away_spread_price,
            }
        
        elif market == "totals":
            book_data = {
                "total": odds.total,
                "over": odds.over_price,
                "under": odds.under_price,
            }
        
        book_data["last_update"] = odds.last_update.isoformat()
        comparison["bookmakers"][odds.bookmaker] = book_data
    
    return comparison


@router.get("/best")
async def get_best_odds(
    sport: Optional[str] = Query(None),
    market: str = Query("h2h"),
    db: AsyncSession = Depends(get_db),
):
    """Get best available odds across all upcoming games."""
    # Get upcoming games
    games_query = select(Game).where(
        Game.commence_time > datetime.utcnow(),
        Game.completed == False,
    )
    
    if sport:
        sport_key = f"basketball_{sport}" if sport == "nba" else f"americanfootball_{sport}"
        games_query = games_query.where(Game.sport_key == sport_key)
    
    games_result = await db.execute(games_query.limit(20))
    games = games_result.scalars().all()
    
    best_odds_list = []
    
    for game in games:
        odds_result = await db.execute(
            select(Odds).where(Odds.game_id == game.id, Odds.market == market)
        )
        odds_list = odds_result.scalars().all()
        
        if not odds_list:
            continue
        
        best_home = None
        best_away = None
        best_home_book = None
        best_away_book = None
        
        for odds in odds_list:
            if market == "h2h":
                if odds.home_price and (best_home is None or odds.home_price > best_home):
                    best_home = odds.home_price
                    best_home_book = odds.bookmaker
                if odds.away_price and (best_away is None or odds.away_price > best_away):
                    best_away = odds.away_price
                    best_away_book = odds.bookmaker
        
        best_odds_list.append({
            "game_id": game.id,
            "home_team": game.home_team,
            "away_team": game.away_team,
            "commence_time": game.commence_time.isoformat(),
            "best_home_odds": best_home,
            "best_home_book": best_home_book,
            "best_away_odds": best_away,
            "best_away_book": best_away_book,
        })
    
    return best_odds_list
