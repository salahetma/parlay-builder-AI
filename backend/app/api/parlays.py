"""Parlays API endpoints."""

from datetime import datetime
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from pydantic import BaseModel

from app.database.connection import get_db
from app.database.models import Parlay, ParlayLeg

router = APIRouter(prefix="/parlays", tags=["parlays"])


class ParlayLegCreate(BaseModel):
    """Create a parlay leg."""
    game_id: Optional[str] = None
    bet_type: str  # "moneyline", "spread", "total", "prop"
    selection: str  # e.g., "Lakers -5.5", "LeBron Over 25.5 pts"
    odds: int  # American odds
    player_name: Optional[str] = None
    prop_market: Optional[str] = None
    prop_line: Optional[float] = None
    prop_side: Optional[str] = None  # "over" or "under"


class ParlayCreate(BaseModel):
    """Create a parlay."""
    name: Optional[str] = None
    stake: Optional[float] = None
    legs: List[ParlayLegCreate]


class ParlayLegResponse(BaseModel):
    """Parlay leg response."""
    id: int
    bet_type: str
    selection: str
    odds: int
    player_name: Optional[str] = None
    prop_market: Optional[str] = None
    prop_line: Optional[float] = None
    prop_side: Optional[str] = None
    ai_probability: Optional[float] = None
    ai_reasoning: Optional[str] = None
    status: str
    
    class Config:
        from_attributes = True


class ParlayResponse(BaseModel):
    """Parlay response."""
    id: int
    name: Optional[str] = None
    stake: Optional[float] = None
    total_odds: float
    potential_payout: Optional[float] = None
    ai_probability: Optional[float] = None
    ai_analysis: Optional[str] = None
    correlation_score: Optional[float] = None
    expected_value: Optional[float] = None
    status: str
    legs: List[ParlayLegResponse]
    created_at: datetime
    
    class Config:
        from_attributes = True


def calculate_parlay_odds(legs: List[ParlayLegCreate]) -> float:
    """Calculate combined American odds for a parlay."""
    # Convert each leg to decimal odds, multiply, convert back
    decimal_product = 1.0
    
    for leg in legs:
        american = leg.odds
        if american > 0:
            decimal = (american / 100) + 1
        else:
            decimal = (100 / abs(american)) + 1
        decimal_product *= decimal
    
    # Convert back to American
    if decimal_product >= 2:
        return round((decimal_product - 1) * 100)
    else:
        return round(-100 / (decimal_product - 1))


def calculate_payout(stake: float, american_odds: float) -> float:
    """Calculate potential payout from stake and American odds."""
    if american_odds > 0:
        return stake * (american_odds / 100) + stake
    else:
        return stake * (100 / abs(american_odds)) + stake


@router.get("/", response_model=List[ParlayResponse])
async def get_parlays(
    status: Optional[str] = None,
    limit: int = 50,
    db: AsyncSession = Depends(get_db),
):
    """Get all saved parlays."""
    from sqlalchemy.orm import selectinload
    
    query = select(Parlay).options(selectinload(Parlay.legs))
    
    if status:
        query = query.where(Parlay.status == status)
    
    query = query.order_by(Parlay.created_at.desc()).limit(limit)
    
    result = await db.execute(query)
    parlays = result.scalars().all()
    
    return parlays


@router.get("/{parlay_id}", response_model=ParlayResponse)
async def get_parlay(
    parlay_id: int,
    db: AsyncSession = Depends(get_db),
):
    """Get a specific parlay."""
    from sqlalchemy.orm import selectinload
    
    result = await db.execute(
        select(Parlay)
        .options(selectinload(Parlay.legs))
        .where(Parlay.id == parlay_id)
    )
    parlay = result.scalar_one_or_none()
    
    if not parlay:
        raise HTTPException(status_code=404, detail="Parlay not found")
    
    return parlay


@router.post("/", response_model=ParlayResponse)
async def create_parlay(
    parlay_data: ParlayCreate,
    db: AsyncSession = Depends(get_db),
):
    """Create a new parlay."""
    if len(parlay_data.legs) < 2:
        raise HTTPException(status_code=400, detail="Parlay must have at least 2 legs")
    
    # Calculate combined odds
    total_odds = calculate_parlay_odds(parlay_data.legs)
    
    # Calculate potential payout if stake provided
    potential_payout = None
    if parlay_data.stake:
        potential_payout = calculate_payout(parlay_data.stake, total_odds)
    
    # Create parlay
    parlay = Parlay(
        name=parlay_data.name,
        stake=parlay_data.stake,
        total_odds=total_odds,
        potential_payout=potential_payout,
        status="pending",
    )
    db.add(parlay)
    await db.flush()  # Get parlay ID
    
    # Create legs
    for leg_data in parlay_data.legs:
        leg = ParlayLeg(
            parlay_id=parlay.id,
            game_id=leg_data.game_id,
            bet_type=leg_data.bet_type,
            selection=leg_data.selection,
            odds=leg_data.odds,
            player_name=leg_data.player_name,
            prop_market=leg_data.prop_market,
            prop_line=leg_data.prop_line,
            prop_side=leg_data.prop_side,
            status="pending",
        )
        db.add(leg)
    
    await db.commit()
    await db.refresh(parlay)
    
    return parlay


@router.put("/{parlay_id}/result")
async def update_parlay_result(
    parlay_id: int,
    status: str,  # "won", "lost", "push"
    db: AsyncSession = Depends(get_db),
):
    """Update parlay result after games complete."""
    result = await db.execute(select(Parlay).where(Parlay.id == parlay_id))
    parlay = result.scalar_one_or_none()
    
    if not parlay:
        raise HTTPException(status_code=404, detail="Parlay not found")
    
    if status not in ["won", "lost", "push"]:
        raise HTTPException(status_code=400, detail="Invalid status")
    
    parlay.status = status
    if status == "won" and parlay.stake and parlay.potential_payout:
        parlay.result_payout = parlay.potential_payout
    elif status == "push":
        parlay.result_payout = parlay.stake
    else:
        parlay.result_payout = 0
    
    await db.commit()
    
    return {"message": f"Parlay marked as {status}", "payout": parlay.result_payout}


@router.delete("/{parlay_id}")
async def delete_parlay(
    parlay_id: int,
    db: AsyncSession = Depends(get_db),
):
    """Delete a parlay."""
    result = await db.execute(select(Parlay).where(Parlay.id == parlay_id))
    parlay = result.scalar_one_or_none()
    
    if not parlay:
        raise HTTPException(status_code=404, detail="Parlay not found")
    
    await db.delete(parlay)
    await db.commit()
    
    return {"message": "Parlay deleted"}


@router.get("/stats/summary")
async def get_parlay_stats(
    db: AsyncSession = Depends(get_db),
):
    """Get betting statistics summary."""
    result = await db.execute(select(Parlay))
    parlays = result.scalars().all()
    
    total_parlays = len(parlays)
    won = sum(1 for p in parlays if p.status == "won")
    lost = sum(1 for p in parlays if p.status == "lost")
    pending = sum(1 for p in parlays if p.status == "pending")
    
    total_staked = sum(p.stake or 0 for p in parlays if p.stake)
    total_returned = sum(p.result_payout or 0 for p in parlays if p.result_payout)
    
    win_rate = won / (won + lost) if (won + lost) > 0 else 0
    roi = ((total_returned - total_staked) / total_staked * 100) if total_staked > 0 else 0
    
    return {
        "total_parlays": total_parlays,
        "won": won,
        "lost": lost,
        "pending": pending,
        "win_rate": round(win_rate * 100, 1),
        "total_staked": round(total_staked, 2),
        "total_returned": round(total_returned, 2),
        "profit": round(total_returned - total_staked, 2),
        "roi": round(roi, 1),
    }
