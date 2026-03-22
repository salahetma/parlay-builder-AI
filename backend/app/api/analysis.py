"""AI Analysis API endpoints."""

import re
import logging
import asyncio
from typing import List, Optional, Dict, Any
from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.llm import get_llm_provider, LLMResponse
from app.llm.prompts import (
    SGP_CORRELATION_SYSTEM_PROMPT,
    SGP_ANALYSIS_PROMPT,
    PLAYER_PROP_ANALYSIS_PROMPT,
    AUTO_SGP_PROMPT,
    MASTER_SGP_SYSTEM_PROMPT,
)
from app.services import NBADataService, NFLDataService, OddsAPIService
from app.services.consensus_service import get_consensus_service
from app.database.connection import get_db
from app.database.models import Game, PlayerProp, Parlay, ParlayLeg

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/analysis", tags=["analysis"])


@router.get("/game-context/{game_id}")
async def get_game_context(
    game_id: str,
    db: AsyncSession = Depends(get_db),
):
    """Get comprehensive game context including team stats, matchups, and player data.
    
    This endpoint provides all the data used for SGP generation in a structured format
    for frontend display.
    """
    # Get game info
    game_result = await db.execute(select(Game).where(Game.id == game_id))
    game = game_result.scalar_one_or_none()
    
    if not game:
        raise HTTPException(status_code=404, detail="Game not found")
    
    # Determine sport
    is_nba = "nba" in game.sport_key.lower() or "basketball" in game.sport_key.lower()
    
    try:
        if is_nba:
            nba_service = NBADataService()
            
            # Get game context
            game_context = await nba_service.get_game_context(game.home_team, game.away_team)
            
            # Get player props for this game
            props_result = await db.execute(
                select(PlayerProp).where(PlayerProp.game_id == game_id)
            )
            props = props_result.scalars().all()
            
            # Get top players by prop count
            props_by_player = {}
            for prop in props:
                if prop.player_name not in props_by_player:
                    props_by_player[prop.player_name] = []
                props_by_player[prop.player_name].append(prop)
            
            # Get detailed context for top 8 players
            player_contexts = []
            top_players = sorted(props_by_player.keys(), key=lambda p: len(props_by_player[p]), reverse=True)[:8]
            
            for player_name in top_players:
                try:
                    first_prop = props_by_player[player_name][0]
                    ctx = await nba_service.get_player_prop_context(
                        player_name,
                        first_prop.market,
                        first_prop.line
                    )
                    if "error" not in ctx:
                        player_contexts.append(ctx)
                except Exception as e:
                    logger.debug(f"Could not get context for {player_name}: {e}")
            
            nba_service.close()
            
            return {
                "game_id": game_id,
                "home_team": game.home_team,
                "away_team": game.away_team,
                "commence_time": game.commence_time.isoformat(),
                "game_context": game_context,
                "player_contexts": player_contexts,
            }
        else:
            # NFL
            nfl_service = NFLDataService()
            game_context = await nfl_service.get_game_context(game.home_team, game.away_team)
            nfl_service.close()
            
            return {
                "game_id": game_id,
                "home_team": game.home_team,
                "away_team": game.away_team,
                "commence_time": game.commence_time.isoformat(),
                "game_context": game_context,
                "player_contexts": [],
            }
    except Exception as e:
        logger.error(f"Failed to get game context: {e}")
        raise HTTPException(status_code=500, detail=str(e))


def calculate_parlay_odds(american_odds_list: List[int]) -> int:
    """Calculate combined parlay odds from a list of American odds.
    
    Converts each American odds to decimal, multiplies them together,
    then converts back to American odds.
    """
    if not american_odds_list:
        return 0
    
    # Convert each American odds to decimal
    decimal_odds = []
    for odds in american_odds_list:
        if odds > 0:
            decimal_odds.append((odds / 100) + 1)
        elif odds < 0:
            decimal_odds.append((100 / abs(odds)) + 1)
        else:
            decimal_odds.append(1.0)  # Even odds
    
    # Multiply all decimal odds together
    total_decimal = 1.0
    for dec in decimal_odds:
        total_decimal *= dec
    
    # Convert back to American odds
    if total_decimal >= 2:
        return round((total_decimal - 1) * 100)
    elif total_decimal > 1:
        return round(-100 / (total_decimal - 1))
    else:
        return 0


def lookup_prop_odds(props_by_player: Dict[str, List[dict]], player_name: str, market: str, line: float, side: str) -> int:
    """Look up the odds for a specific prop from our database.
    
    This handles the math that LLMs shouldn't waste tokens on.
    Returns -110 as default if prop not found (standard juice).
    """
    # Normalize market name for matching
    market_normalized = market.lower().replace("player_", "").replace("_", " ").replace(" ", "_")
    
    # Try exact player name match first
    player_props = None
    for name, pprops in props_by_player.items():
        if name.lower() == player_name.lower():
            player_props = pprops
            break
        # Fuzzy match: check if player name contains the searched name
        if player_name.lower() in name.lower() or name.lower() in player_name.lower():
            player_props = pprops
            break
    
    if not player_props:
        logger.debug(f"⚠️ Player '{player_name}' not found in props, using default odds")
        return -110
    
    # Find matching prop
    for prop in player_props:
        prop_market = prop['market_key'].lower().replace("player_", "").replace("_", " ").replace(" ", "_")
        # Check if markets match (handle variations like "points" vs "player_points")
        if market_normalized in prop_market or prop_market in market_normalized:
            if abs(prop['line'] - line) < 0.1:  # Match within 0.1
                if side == "over":
                    return prop['over_price']
                else:
                    return prop['under_price']
    
    logger.debug(f"⚠️ Prop '{market}' @ {line} for '{player_name}' not found, using default odds")
    return -110


class PropAnalysisRequest(BaseModel):
    """Request for prop analysis."""
    player_name: str
    team: str
    opponent: str
    prop_type: str  # e.g., "player_points"
    line: float
    over_under: str  # "over" or "under"
    odds: int
    sport: str = "nba"


class SGPLeg(BaseModel):
    """Single leg in SGP analysis."""
    bet_type: str
    selection: str
    odds: int
    player_name: Optional[str] = None
    prop_type: Optional[str] = None
    line: Optional[float] = None


class SGPAnalysisRequest(BaseModel):
    """Request for SGP correlation analysis."""
    home_team: str
    away_team: str
    commence_time: str
    legs: List[SGPLeg]
    sport: str = "nba"


class AnalysisResponse(BaseModel):
    """AI analysis response."""
    analysis: str
    probability: Optional[float] = None
    recommendation: Optional[str] = None
    model_used: str
    latency_ms: float


# Auto-Generate SGP Models
class AutoSGPRequest(BaseModel):
    """Request for auto-generating SGP suggestions."""
    game_id: str
    target_odds: int = 400  # +400 default (not used by LLM, kept for filtering)
    num_legs: int = 3  # Number of legs per parlay
    num_parlays: int = 3  # Number of parlays to generate
    risk_tolerance: str = "moderate"  # conservative, moderate, aggressive
    auto_sync_props: bool = True  # Auto-fetch props if none exist
    use_consensus: bool = False  # Use multi-model consensus (slow mode)


class SuggestedLeg(BaseModel):
    """A suggested leg for the SGP."""
    player_name: str
    market: str
    side: str  # over or under
    line: float
    odds: int


class SGPSuggestion(BaseModel):
    """A complete SGP suggestion."""
    id: Optional[int] = None  # Parlay ID after saving
    name: str
    risk_level: str
    legs: List[SuggestedLeg]
    combined_odds: int
    win_probability: float
    reasoning: str
    # Consensus metadata (only present in consensus mode)
    vote_count: Optional[int] = None
    models_agreed: Optional[List[str]] = None
    confidence: Optional[float] = None


class AutoSGPResponse(BaseModel):
    """Response with multiple SGP suggestions."""
    suggestions: List[SGPSuggestion]
    game_info: dict
    props_available: int
    model_used: str
    latency_ms: float
    saved_count: int = 0  # Number of SGPs saved to database
    # Consensus metadata
    consensus_mode: bool = False
    models_queried: Optional[int] = None
    models_succeeded: Optional[int] = None
    consensus_threshold: Optional[int] = None


@router.post("/prop", response_model=AnalysisResponse)
async def analyze_player_prop(
    request: PropAnalysisRequest,
):
    """Analyze a player prop bet using AI.
    
    Fetches player's recent performance and uses DeepSeek to analyze.
    """
    # Get player context
    try:
        if request.sport == "nba":
            service = NBADataService()
            context = await service.get_player_prop_context(
                request.player_name,
                request.prop_type,
                request.line,
            )
            service.close()
        else:
            service = NFLDataService()
            context = await service.get_player_prop_context(
                request.player_name,
                request.prop_type,
                request.line,
            )
            service.close()
    except Exception as e:
        context = {"error": str(e)}
    
    # Format recent stats
    recent_stats = "No recent data available"
    season_averages = "No averages available"
    
    if "error" not in context:
        recent_values = context.get("recent_values", [])
        if recent_values:
            recent_stats = f"Last {len(recent_values)} games: {recent_values}\nHit rate: {context.get('hit_rate', 0)*100:.0f}%"
        
        avgs = context.get("season_averages", {})
        if avgs and isinstance(avgs, dict):
            season_averages = ", ".join(f"{k}: {v:.1f}" for k, v in avgs.items() if isinstance(v, (int, float)))
    
    # Build prompt
    prompt = PLAYER_PROP_ANALYSIS_PROMPT.format(
        player_name=request.player_name,
        team=request.team,
        opponent=request.opponent,
        prop_type=request.prop_type,
        line=request.line,
        over_under=request.over_under,
        odds=request.odds,
        recent_stats=recent_stats,
        season_averages=season_averages,
        matchup_context="Analyze based on available data.",
    )
    
    # Get AI analysis
    try:
        llm = get_llm_provider()
        response = await llm.generate(
            prompt=prompt,
            system_prompt="You are an expert sports betting analyst. Provide concise, data-driven analysis.",
            temperature=0.7,
        )
        
        return AnalysisResponse(
            analysis=response.content,
            model_used=f"{response.provider}/{response.model}",
            latency_ms=response.latency_ms or 0,
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"LLM error: {str(e)}")


@router.post("/sgp", response_model=AnalysisResponse)
async def analyze_sgp(
    request: SGPAnalysisRequest,
):
    """Analyze Same Game Parlay for correlations.
    
    Uses DeepSeek to analyze how parlay legs correlate with each other.
    """
    # Build legs description
    legs_description = ""
    for i, leg in enumerate(request.legs, 1):
        legs_description += f"{i}. {leg.selection} ({leg.odds})\n"
        if leg.player_name and leg.prop_type:
            legs_description += f"   Player: {leg.player_name}, Market: {leg.prop_type}\n"
    
    # Gather context for each prop leg
    context_parts = []
    for leg in request.legs:
        if leg.player_name and leg.prop_type and leg.line:
            try:
                if request.sport == "nba":
                    service = NBADataService()
                    ctx = await service.get_player_prop_context(
                        leg.player_name,
                        leg.prop_type,
                        leg.line,
                    )
                    service.close()
                else:
                    service = NFLDataService()
                    ctx = await service.get_player_prop_context(
                        leg.player_name,
                        leg.prop_type,
                        leg.line,
                    )
                    service.close()
                
                if "error" not in ctx:
                    recent = ctx.get("recent_values", [])
                    hit_rate = ctx.get("hit_rate", 0) * 100
                    context_parts.append(
                        f"{leg.player_name} ({leg.prop_type} {leg.line}): "
                        f"Recent: {recent[:5]}, Hit rate: {hit_rate:.0f}%"
                    )
            except Exception:
                pass
    
    context = "\n".join(context_parts) if context_parts else "Limited player data available."
    
    # Build prompt
    prompt = SGP_ANALYSIS_PROMPT.format(
        home_team=request.home_team,
        away_team=request.away_team,
        commence_time=request.commence_time,
        legs_description=legs_description,
        context=context,
    )
    
    # Get AI analysis
    try:
        llm = get_llm_provider()
        response = await llm.generate(
            prompt=prompt,
            system_prompt=SGP_CORRELATION_SYSTEM_PROMPT,
            temperature=0.7,
        )
        
        return AnalysisResponse(
            analysis=response.content,
            model_used=f"{response.provider}/{response.model}",
            latency_ms=response.latency_ms or 0,
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"LLM error: {str(e)}")


@router.post("/quick")
async def quick_analysis(
    question: str,
    context: Optional[str] = None,
):
    """Quick AI question about sports betting.
    
    General purpose endpoint for any betting-related question.
    """
    prompt = question
    if context:
        prompt = f"Context: {context}\n\nQuestion: {question}"
    
    try:
        llm = get_llm_provider()
        response = await llm.generate(
            prompt=prompt,
            system_prompt="You are an expert sports betting analyst. Be concise and helpful.",
            temperature=0.7,
        )
        
        return {
            "analysis": response.content,
            "model_used": f"{response.provider}/{response.model}",
            "latency_ms": response.latency_ms,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"LLM error: {str(e)}")


@router.post("/generate-sgp", response_model=AutoSGPResponse)
async def generate_sgp(
    request: AutoSGPRequest,
    db: AsyncSession = Depends(get_db),
):
    """Auto-generate SGP suggestions for a game using AI.
    
    Returns 3 SGP suggestions with varying risk profiles:
    - Conservative: Lower odds, higher probability
    - Moderate: Balanced risk/reward
    - Aggressive: Higher odds, lower probability
    """
    logger.info(f"🎰 Generating SGP for game {request.game_id}")
    
    # Get game info
    game_result = await db.execute(select(Game).where(Game.id == request.game_id))
    game = game_result.scalar_one_or_none()
    
    if not game:
        raise HTTPException(status_code=404, detail="Game not found")
    
    # Get available props for this game
    props_result = await db.execute(
        select(PlayerProp).where(PlayerProp.game_id == request.game_id)
    )
    props = props_result.scalars().all()
    
    # Auto-sync props if none exist and requested
    if len(props) == 0 and request.auto_sync_props:
        logger.info(f"📥 No props found, auto-syncing for game {request.game_id}")
        try:
            odds_service = OddsAPIService()
            # Use short sport key (nba/nfl) for PLAYER_PROP_MARKETS lookup
            sport = "nba" if "nba" in game.sport_key.lower() or "basketball" in game.sport_key.lower() else "nfl"
            await odds_service.sync_player_props(db, sport, request.game_id)
            await odds_service.close()
            
            # Re-fetch props
            props_result = await db.execute(
                select(PlayerProp).where(PlayerProp.game_id == request.game_id)
            )
            props = props_result.scalars().all()
            logger.info(f"✅ Synced {len(props)} props")
        except Exception as e:
            logger.error(f"❌ Failed to sync props: {e}")
    
    if len(props) == 0:
        raise HTTPException(
            status_code=400, 
            detail="No player props available for this game. Props are typically available 1-2 days before the game. Try syncing props manually or select a different game."
        )
    
    # Need at least 2 props to build an SGP
    if len(props) < 2:
        raise HTTPException(
            status_code=400,
            detail=f"Only {len(props)} prop(s) available for this game. Need at least 2 props to build an SGP. Props may not be fully available yet from sportsbooks."
        )
    
    # Build props list string for prompt - group by player
    props_by_player = {}
    for prop in props:
        if prop.player_name not in props_by_player:
            props_by_player[prop.player_name] = []
        market_display = prop.market.replace("player_", "").replace("_", " ").title()
        props_by_player[prop.player_name].append({
            "market": market_display,
            "market_key": prop.market,
            "line": prop.line,
            "over_price": prop.over_price,
            "under_price": prop.under_price,
        })
    
    # Build props list string for prompt - limit to top 15 players to avoid token limits
    props_list = ""
    sorted_players = sorted(props_by_player.keys(), key=lambda p: len(props_by_player[p]), reverse=True)[:15]
    for player in sorted_players:
        player_props = props_by_player[player]
        props_list += f"\n{player}:\n"
        # Limit to 4 props per player
        for p in player_props[:4]:
            props_list += f"  - {p['market']}: O {p['line']} ({p['over_price']:+d}) / U ({p['under_price']:+d})\n"
    
    # Determine sport and get comprehensive context
    sport_display = "NBA" if "nba" in game.sport_key.lower() else "NFL"
    is_nba = "nba" in game.sport_key.lower()
    
    # Gather team stats, matchup context, and player performance in parallel
    logger.info(f"📊 Gathering comprehensive data for {game.home_team} vs {game.away_team}")
    
    home_team_stats = "Stats not available"
    away_team_stats = "Stats not available"
    matchup_analysis = "Matchup analysis not available"
    player_context = "Player context not available"
    
    try:
        if is_nba:
            nba_service = NBADataService()
            
            # Get game context (includes team stats, recent form, matchup factors)
            game_context = await nba_service.get_game_context(game.home_team, game.away_team)
            
            # Format home team stats
            home_data = game_context.get("home_team", {})
            home_season = home_data.get("season_stats", {})
            home_form = home_data.get("recent_form", {})
            
            if "error" not in home_season:
                home_team_stats = f"""Record: {home_season.get('wins', 0)}-{home_season.get('losses', 0)} | PPG: {home_season.get('points_per_game', 0):.1f}
ORtg: {home_season.get('offensive_rating', 0):.1f} | DRtg: {home_season.get('defensive_rating', 0):.1f} | Pace: {home_season.get('pace', 0):.1f}
3PT%: {home_season.get('three_point_pct', 0)*100:.1f}% | L10: {home_form.get('wins', 0)}-{home_form.get('losses', 0)}"""

            # Format away team stats
            away_data = game_context.get("away_team", {})
            away_season = away_data.get("season_stats", {})
            away_form = away_data.get("recent_form", {})
            
            if "error" not in away_season:
                away_team_stats = f"""Record: {away_season.get('wins', 0)}-{away_season.get('losses', 0)} | PPG: {away_season.get('points_per_game', 0):.1f}
ORtg: {away_season.get('offensive_rating', 0):.1f} | DRtg: {away_season.get('defensive_rating', 0):.1f} | Pace: {away_season.get('pace', 0):.1f}
3PT%: {away_season.get('three_point_pct', 0)*100:.1f}% | L10: {away_form.get('wins', 0)}-{away_form.get('losses', 0)}"""

            # Condensed matchup factors
            factors = game_context.get("matchup_factors", {})
            matchup_analysis = f"""Pace: {factors.get('expected_pace', 100):.1f} | Total: {factors.get('expected_total', 0):.1f}
Home DRtg: {factors.get('home_def_rating', 110):.1f} | Away DRtg: {factors.get('away_def_rating', 110):.1f}"""

            # Get player context for key players (limit to top 5 to reduce payload size)
            player_contexts = []
            top_players = sorted(props_by_player.keys(), key=lambda p: len(props_by_player[p]), reverse=True)[:5]
            
            for player_name in top_players:
                player_props_list = props_by_player[player_name]
                try:
                    # Get context for first prop type
                    first_prop = player_props_list[0]
                    ctx = await nba_service.get_player_prop_context(
                        player_name,
                        f"player_{first_prop['market_key'].replace('player_', '')}",
                        first_prop['line']
                    )
                    if "error" not in ctx:
                        avgs = ctx.get("season_averages", {})
                        last_5 = ctx.get("last_5_games", [])
                        
                        # Format last 5 games
                        last_5_str = ""
                        if last_5:
                            games_str = ", ".join([
                                f"{g['pts']}pts vs {g['opponent']}" for g in last_5[:3]
                            ])
                            last_5_str = f" | Last 3: {games_str}"
                        
                        # Home/away splits
                        home_avg = ctx.get("home_average", 0)
                        away_avg = ctx.get("away_average", 0)
                        
                        # Condensed player context to reduce tokens
                        player_contexts.append(
                            f"• {player_name}: {avgs.get('points', 0):.1f}pts/{avgs.get('rebounds', 0):.1f}reb/{avgs.get('assists', 0):.1f}ast, "
                            f"{ctx.get('minutes_avg_last_5', 0):.0f}min, hit rate: {ctx.get('hit_rate', 0)*100:.0f}%"
                        )
                except Exception as e:
                    logger.debug(f"Could not get context for {player_name}: {e}")
            
            player_context = "\n".join(player_contexts) if player_contexts else "Player stats being analyzed..."
            nba_service.close()
        else:
            # NFL
            nfl_service = NFLDataService()
            
            # Get game context
            game_context = await nfl_service.get_game_context(game.home_team, game.away_team)
            
            # Format team stats
            home_data = game_context.get("home_team", {})
            home_defense = home_data.get("defense", {})
            home_injuries = home_data.get("injuries", [])
            
            home_team_stats = f"""Points Allowed Per Game: {home_defense.get('points_allowed_per_game', 0):.1f}
Games Played: {home_defense.get('games_played', 0)}
Key Injuries: {', '.join([f"{i['player_name']} ({i['report_status']})" for i in home_injuries[:3]]) or 'None reported'}"""

            away_data = game_context.get("away_team", {})
            away_defense = away_data.get("defense", {})
            away_injuries = away_data.get("injuries", [])
            
            away_team_stats = f"""Points Allowed Per Game: {away_defense.get('points_allowed_per_game', 0):.1f}
Games Played: {away_defense.get('games_played', 0)}
Key Injuries: {', '.join([f"{i['player_name']} ({i['report_status']})" for i in away_injuries[:3]]) or 'None reported'}"""

            factors = game_context.get("matchup_factors", {})
            matchup_analysis = f"""Home Defense Allows: {factors.get('home_points_allowed_avg', 0):.1f} PPG
Away Defense Allows: {factors.get('away_points_allowed_avg', 0):.1f} PPG
{factors.get('home_advantage', 'Home field advantage applies')}"""

            # Get player context for NFL
            player_contexts = []
            top_players = sorted(props_by_player.keys(), key=lambda p: len(props_by_player[p]), reverse=True)[:5]
            
            for player_name in top_players:
                player_props_list = props_by_player[player_name]
                try:
                    ctx = await nfl_service.get_player_prop_context(
                        player_name,
                        player_props_list[0]['market_key'],
                        player_props_list[0]['line']
                    )
                    if "error" not in ctx:
                        avgs = ctx.get("season_averages", {})
                        position = ctx.get("position", "")
                        if position == "QB":
                            player_contexts.append(
                                f"• {player_name} (QB): Avg {avgs.get('passing_yards', 0):.1f} Pass Yds, "
                                f"{avgs.get('passing_tds', 0):.1f} TDs"
                            )
                        else:
                            player_contexts.append(
                                f"• {player_name}: Avg {avgs.get('receiving_yards', 0):.1f} Rec Yds, "
                                f"{avgs.get('receptions', 0):.1f} Rec"
                            )
                except Exception as e:
                    logger.debug(f"Could not get context for {player_name}: {e}")
            
            player_context = "\n".join(player_contexts) if player_contexts else "Player stats being analyzed..."
            nfl_service.close()
    except Exception as e:
        logger.warning(f"⚠️ Could not gather full context: {e}")
    
    # Determine number of parlays to generate (default 3)
    num_parlays = request.num_parlays if hasattr(request, 'num_parlays') and request.num_parlays else 3
    
    # Build the enhanced prompt - LLM only does analysis, code handles math
    prompt = AUTO_SGP_PROMPT.format(
        away_team=game.away_team,
        home_team=game.home_team,
        game_date=game.commence_time.strftime("%Y-%m-%d %H:%M"),
        sport=sport_display,
        home_team_stats=home_team_stats,
        away_team_stats=away_team_stats,
        matchup_analysis=matchup_analysis,
        player_context=player_context,
        props_list=props_list,
        num_parlays=num_parlays,
        num_legs=request.num_legs,
        risk_tolerance=request.risk_tolerance.capitalize(),
    )
    
    # Log what data is being fed to LLM
    logger.info(f"📝 Prompt config: {num_parlays} parlays, {request.num_legs} legs, {request.risk_tolerance} risk")
    logger.info(f"📝 Prompt sections:")
    logger.info(f"  - Home team stats: {len(home_team_stats)} chars")
    logger.info(f"  - Away team stats: {len(away_team_stats)} chars")
    logger.info(f"  - Matchup analysis: {len(matchup_analysis)} chars")
    logger.info(f"  - Player context: {len(player_context)} chars")
    logger.info(f"  - Props list: {len(props_list)} chars")
    logger.info(f"  - Total prompt: {len(prompt)} chars")
    
    # Debug: Log actual data being sent (first time only)
    if logger.level <= 10:  # DEBUG level
        logger.debug(f"Home Stats:\n{home_team_stats}")
        logger.debug(f"Away Stats:\n{away_team_stats}")
        logger.debug(f"Matchup:\n{matchup_analysis}")
        logger.debug(f"Players:\n{player_context}")
    
    try:
        import time
        start_time = time.time()
        
        # Use consensus service if requested
        if request.use_consensus:
            logger.info("🔄 Using multi-model consensus mode")
            consensus_service = get_consensus_service()
            consensus_sgps, consensus_metadata = await consensus_service.generate_consensus_sgps(
                MASTER_SGP_SYSTEM_PROMPT,
                prompt,
                use_consensus=True
            )
            
            # Convert consensus SGPs to our format
            suggestions = []
            for consensus_sgp in consensus_sgps:
                # Lookup odds for each leg
                legs = []
                for parsed_leg in consensus_sgp.sgp.legs:
                    odds = lookup_prop_odds(
                        props_by_player,
                        parsed_leg.player,
                        parsed_leg.market,
                        parsed_leg.line,
                        parsed_leg.side
                    )
                    legs.append(SuggestedLeg(
                        player_name=parsed_leg.player,
                        market=parsed_leg.market,
                        side=parsed_leg.side,
                        line=parsed_leg.line,
                        odds=odds,
                    ))
                
                # Calculate combined odds
                combined_odds = calculate_parlay_odds([leg.odds for leg in legs])
                implied_prob = (abs(combined_odds) / (abs(combined_odds) + 100)) if combined_odds < 0 else (100 / (combined_odds + 100))
                
                suggestions.append(SGPSuggestion(
                    name=consensus_sgp.sgp.name,
                    risk_level=consensus_sgp.sgp.risk_level,
                    legs=legs,
                    combined_odds=combined_odds,
                    win_probability=implied_prob,
                    reasoning=consensus_sgp.sgp.reasoning,
                    vote_count=consensus_sgp.vote_count,
                    models_agreed=consensus_sgp.models_agreed,
                    confidence=consensus_sgp.confidence,
                ))
            
            latency_ms = (time.time() - start_time) * 1000
            model_used = f"consensus/{consensus_metadata.get('models_queried', 5)}models"
            
        else:
            # Fast mode: single model
            logger.info("⚡ Using fast mode (single model)")
            llm = get_llm_provider()
            response = await llm.generate(
                prompt=prompt,
                system_prompt=MASTER_SGP_SYSTEM_PROMPT,
                temperature=0.7,
            )
            
            logger.info(f"✅ LLM response received, parsing suggestions")
            
            # DeepSeek-R1 includes <think>...</think> reasoning - extract the actual content after it
            content = response.content
            latency_ms = response.latency_ms or 0
            model_used = f"{response.provider}/{response.model}"
            consensus_metadata = {"mode": "fast"}
            
            # Log raw response for debugging
            logger.info(f"📝 Raw response length: {len(content)} chars")
            
            # Remove <think>...</think> blocks from DeepSeek-R1 responses
            content = re.sub(r'<think>.*?</think>', '', content, flags=re.DOTALL)
            
            # Log cleaned response 
            logger.info(f"📝 Cleaned response (first 500 chars): {content[:500]}")
            
            # Parse the response into structured suggestions
            suggestions = []
            
            # Try multiple patterns for SGP blocks (model may use different delimiters)
            sgp_blocks = re.findall(r'---SGP_START---(.*?)---SGP_END---', content, re.DOTALL)
            
            if len(sgp_blocks) == 0:
                # Try markdown bold format: **SGP_START** ... **SGP_END**
                sgp_blocks = re.findall(r'\*\*SGP_START\*\*(.*?)\*\*SGP_END\*\*', content, re.DOTALL)
            
            if len(sgp_blocks) == 0:
                # Try with just SGP_START/SGP_END markers
                sgp_blocks = re.findall(r'SGP_START(.*?)SGP_END', content, re.DOTALL)
            
            logger.info(f"🔍 Found {len(sgp_blocks)} SGP blocks to parse")
            
            if len(sgp_blocks) == 0:
                logger.error(f"❌ No SGP blocks found in response. First 1000 chars: {content[:1000]}")
            
            for block in sgp_blocks:
                try:
                    logger.debug(f"📦 Parsing SGP block: {block[:200]}...")
                    
                    # Parse each field
                    name_match = re.search(r'Name:\s*(.+?)(?:\n|$)', block)
                    risk_match = re.search(r'Risk Level:\s*(.+?)(?:\n|$)', block)
                    
                    # Improved reasoning extraction - capture everything after "Reasoning:" until end of block
                    reasoning_match = re.search(r'Reasoning:\s*(.+?)(?:---|SGP_END|$)', block, re.DOTALL | re.IGNORECASE)
                    if not reasoning_match:
                        # Fallback: just grab everything after Reasoning: to end
                        reasoning_match = re.search(r'Reasoning:\s*(.+)', block, re.DOTALL)
                    
                    reasoning_text = ""
                    if reasoning_match:
                        reasoning_text = reasoning_match.group(1).strip()
                        # Clean up any trailing markers
                        reasoning_text = re.sub(r'\s*(---|\*\*|SGP_END).*$', '', reasoning_text, flags=re.DOTALL).strip()
                        logger.info(f"📝 Extracted reasoning: {reasoning_text[:100]}...")
                    else:
                        logger.warning(f"⚠️ No reasoning found in block")
                    
                    # Parse legs - NEW FORMAT: - Player Name | Market | Over/Under | Line (no odds from LLM)
                    legs = []
                    
                    # Pattern 1: - Player | Market | Over/Under | Line (no odds) - more flexible
                    leg_pattern_no_odds = r'-\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|\s*(Over|Under)\s*\|\s*([\d.]+)'
                    for leg_match in re.finditer(leg_pattern_no_odds, block, re.IGNORECASE):
                        player_name = leg_match.group(1).strip()
                        market_raw = leg_match.group(2).strip().lower().replace(" ", "_")
                        side = leg_match.group(3).lower()
                        line = float(leg_match.group(4))
                        
                        # Skip if this looks like it has odds after the line (will be caught by fallback)
                        # Check if there's a pipe followed by a number after the line
                        remaining = block[leg_match.end():]
                        if remaining.strip().startswith('|'):
                            continue
                        
                        # Look up odds from our props data
                        odds = lookup_prop_odds(props_by_player, player_name, market_raw, line, side)
                        
                        legs.append(SuggestedLeg(
                            player_name=player_name,
                            market=market_raw,
                            side=side,
                            line=line,
                            odds=odds,
                        ))
                    
                    logger.info(f"  Found {len(legs)} legs with no-odds pattern")
                    
                    # Fallback: old pattern with odds (in case LLM still includes them)
                    if len(legs) == 0:
                        logger.warning(f"⚠️ No legs found with no-odds pattern, trying fallback with odds pattern")
                        leg_pattern_with_odds = r'-\s*([^|]+)\|\s*([^|]+)\|\s*(Over|Under)\s*\|\s*([\d.]+)\s*\|\s*([+-]?\d+)'
                        for leg_match in re.finditer(leg_pattern_with_odds, block, re.IGNORECASE):
                            player_name = leg_match.group(1).strip()
                            market_raw = leg_match.group(2).strip().lower().replace(" ", "_")
                            side = leg_match.group(3).lower()
                            line = float(leg_match.group(4))
                            
                            # Look up odds from our props data (ignore LLM's odds)
                            odds = lookup_prop_odds(props_by_player, player_name, market_raw, line, side)
                            
                            legs.append(SuggestedLeg(
                                player_name=player_name,
                                market=market_raw,
                                side=side,
                                line=line,
                                odds=odds,
                            ))
                        logger.debug(f"  Found {len(legs)} legs with old pattern (with odds)")
                    
                    if len(legs) == 0:
                        logger.error(f"❌ No legs parsed from block. Block content: {block[:500]}")
                    
                    if name_match and len(legs) > 0:
                        # Calculate combined odds from legs IN CODE
                        combined_odds = calculate_parlay_odds([leg.odds for leg in legs])
                        
                        # Calculate implied probability from combined odds IN CODE
                        if combined_odds > 0:
                            implied_prob = 100 / (combined_odds + 100)
                        else:
                            implied_prob = abs(combined_odds) / (abs(combined_odds) + 100)
                        
                        suggestions.append(SGPSuggestion(
                            name=name_match.group(1).strip(),
                            risk_level=risk_match.group(1).strip() if risk_match else "Moderate",
                            legs=legs,
                            combined_odds=combined_odds,
                            win_probability=implied_prob,
                            reasoning=reasoning_text,
                        ))
                        logger.info(f"✅ Added SGP: {name_match.group(1).strip()} with {len(legs)} legs @ {combined_odds:+d}, reasoning: {reasoning_text[:50] if reasoning_text else 'EMPTY'}...")
                except Exception as parse_error:
                    logger.warning(f"Failed to parse SGP block: {parse_error}")
                    continue
            
            logger.info(f"✅ Parsed {len(suggestions)} SGP suggestions")
        
        # Save each SGP suggestion to the database
        saved_count = 0
        for i, suggestion in enumerate(suggestions):
            try:
                # Create the parlay
                parlay = Parlay(
                    name=f"AI SGP: {suggestion.name}",
                    total_odds=suggestion.combined_odds,
                    ai_probability=suggestion.win_probability,
                    ai_analysis=suggestion.reasoning,
                    status="pending",
                )
                db.add(parlay)
                await db.flush()  # Get parlay ID
                
                # Create legs
                for leg in suggestion.legs:
                    parlay_leg = ParlayLeg(
                        parlay_id=parlay.id,
                        game_id=game.id,
                        bet_type="prop",
                        selection=f"{leg.player_name} {leg.side.title()} {leg.line} {leg.market}",
                        odds=leg.odds,
                        player_name=leg.player_name,
                        prop_market=leg.market,
                        prop_line=leg.line,
                        prop_side=leg.side,
                        status="pending",
                    )
                    db.add(parlay_leg)
                
                # Update suggestion with saved parlay ID and preserve consensus metadata
                suggestions[i] = SGPSuggestion(
                    id=parlay.id,
                    name=suggestion.name,
                    risk_level=suggestion.risk_level,
                    legs=suggestion.legs,
                    combined_odds=suggestion.combined_odds,
                    win_probability=suggestion.win_probability,
                    reasoning=suggestion.reasoning,
                    vote_count=suggestion.vote_count,
                    models_agreed=suggestion.models_agreed,
                    confidence=suggestion.confidence,
                )
                saved_count += 1
                logger.info(f"💾 Saved SGP '{suggestion.name}' as parlay ID {parlay.id}")
                
            except Exception as save_error:
                logger.error(f"❌ Failed to save SGP '{suggestion.name}': {save_error}")
        
        await db.commit()
        logger.info(f"✅ Saved {saved_count}/{len(suggestions)} SGP suggestions to database")
        
        return AutoSGPResponse(
            suggestions=suggestions,
            game_info={
                "id": game.id,
                "home_team": game.home_team,
                "away_team": game.away_team,
                "commence_time": game.commence_time.isoformat(),
                "sport": sport_display,
            },
            props_available=len(props),
            model_used=model_used,
            latency_ms=latency_ms,
            saved_count=saved_count,
            consensus_mode=request.use_consensus,
            models_queried=int(consensus_metadata["models_queried"]) if consensus_metadata.get("models_queried") is not None else None,
            models_succeeded=int(consensus_metadata["models_succeeded"]) if consensus_metadata.get("models_succeeded") is not None else None,
            consensus_threshold=int(consensus_metadata["consensus_threshold"]) if consensus_metadata.get("consensus_threshold") is not None else None,
        )
        
    except Exception as e:
        logger.error(f"❌ LLM error: {e}")
        raise HTTPException(status_code=500, detail=f"LLM error: {str(e)}")