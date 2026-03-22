"""The-Odds-API service for fetching betting odds and player props."""

import logging
from datetime import datetime
from typing import Optional, List, Dict, Any
import httpx
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.config import get_settings
from app.database.models import Game, Odds, PlayerProp

logger = logging.getLogger(__name__)


class OddsAPIService:
    """Service for fetching data from The-Odds-API."""
    
    BASE_URL = "https://api.the-odds-api.com/v4"
    
    # Sports we care about
    SPORTS = {
        "nfl": "americanfootball_nfl",
        "nba": "basketball_nba",
    }
    
    # Markets to fetch
    MARKETS = ["h2h", "spreads", "totals"]
    
    # Player prop markets
    PLAYER_PROP_MARKETS = {
        "nba": [
            "player_points",
            "player_rebounds", 
            "player_assists",
            "player_threes",
            "player_points_rebounds_assists",
        ],
        "nfl": [
            "player_pass_yds",
            "player_pass_tds",
            "player_rush_yds",
            "player_reception_yds",
            "player_receptions",
            "player_anytime_td",
        ],
    }
    
    def __init__(self, api_key: Optional[str] = None):
        settings = get_settings()
        self.api_key = api_key or settings.odds_api_key
        if not self.api_key:
            raise ValueError("Odds API key is required. Set ODDS_API_KEY in .env")
        
        self._client = httpx.AsyncClient(timeout=30.0)
        self._requests_remaining = None
        self._requests_used = None
    
    @property
    def requests_remaining(self) -> Optional[int]:
        """Get remaining API requests this month."""
        return self._requests_remaining
    
    def _update_quota(self, response: httpx.Response):
        """Update quota tracking from response headers."""
        self._requests_remaining = int(response.headers.get("x-requests-remaining", 0))
        self._requests_used = int(response.headers.get("x-requests-used", 0))
    
    async def get_sports(self) -> List[Dict[str, Any]]:
        """Get list of available sports (doesn't count against quota)."""
        response = await self._client.get(
            f"{self.BASE_URL}/sports",
            params={"apiKey": self.api_key}
        )
        response.raise_for_status()
        self._update_quota(response)
        return response.json()
    
    async def get_events(self, sport: str) -> List[Dict[str, Any]]:
        """Get upcoming events for a sport (doesn't count against quota)."""
        sport_key = self.SPORTS.get(sport, sport)
        logger.info(f"📅 Fetching events for {sport} ({sport_key})")
        
        try:
            response = await self._client.get(
                f"{self.BASE_URL}/sports/{sport_key}/events",
                params={"apiKey": self.api_key}
            )
            response.raise_for_status()
            self._update_quota(response)
            
            events = response.json()
            logger.info(f"✅ Fetched {len(events)} events for {sport} (Quota: {self._requests_remaining} remaining)")
            return events
        except httpx.HTTPError as e:
            logger.error(f"❌ Error fetching events for {sport}: {str(e)}")
            raise
    
    async def get_odds(
        self,
        sport: str,
        markets: Optional[List[str]] = None,
        bookmakers: Optional[List[str]] = None,
    ) -> List[Dict[str, Any]]:
        """Get odds for upcoming games.
        
        Cost: 1 per market per region
        """
        sport_key = self.SPORTS.get(sport, sport)
        markets = markets or self.MARKETS
        
        params = {
            "apiKey": self.api_key,
            "regions": "us",
            "markets": ",".join(markets),
            "oddsFormat": "american",
        }
        
        if bookmakers:
            params["bookmakers"] = ",".join(bookmakers)
        
        response = await self._client.get(
            f"{self.BASE_URL}/sports/{sport_key}/odds",
            params=params
        )
        response.raise_for_status()
        self._update_quota(response)
        return response.json()
    
    async def get_event_odds(
        self,
        sport: str,
        event_id: str,
        markets: List[str],
    ) -> Dict[str, Any]:
        """Get odds for a specific event including player props.
        
        Cost: 1 per unique market returned per region
        """
        sport_key = self.SPORTS.get(sport, sport)
        
        params = {
            "apiKey": self.api_key,
            "regions": "us",
            "markets": ",".join(markets),
            "oddsFormat": "american",
        }
        
        response = await self._client.get(
            f"{self.BASE_URL}/sports/{sport_key}/events/{event_id}/odds",
            params=params
        )
        response.raise_for_status()
        self._update_quota(response)
        return response.json()
    
    async def get_player_props(
        self,
        sport: str,
        event_id: str,
    ) -> Dict[str, Any]:
        """Get player props for a specific event.
        
        Cost: 1 per unique market returned per region
        """
        markets = self.PLAYER_PROP_MARKETS.get(sport, [])
        if not markets:
            return {}
        
        return await self.get_event_odds(sport, event_id, markets)
    
    async def sync_games_and_odds(
        self,
        db: AsyncSession,
        sport: str = "nba",
    ) -> Dict[str, int]:
        """Fetch and store games + odds in database.
        
        Returns dict with counts of games and odds saved.
        """
        odds_data = await self.get_odds(sport)
        
        games_saved = 0
        odds_saved = 0
        
        for event in odds_data:
            # Upsert game
            game = Game(
                id=event["id"],
                sport_key=event["sport_key"],
                sport_title=event["sport_title"],
                commence_time=datetime.fromisoformat(event["commence_time"].replace("Z", "+00:00")),
                home_team=event["home_team"],
                away_team=event["away_team"],
            )
            
            # Check if game exists
            existing = await db.execute(select(Game).where(Game.id == game.id))
            existing_game = existing.scalar_one_or_none()
            
            if existing_game:
                # Update existing
                existing_game.commence_time = game.commence_time
                existing_game.updated_at = datetime.utcnow()
            else:
                db.add(game)
                games_saved += 1
            
            # Process bookmaker odds
            for bookmaker in event.get("bookmakers", []):
                for market in bookmaker.get("markets", []):
                    odds_record = self._parse_odds(
                        game_id=event["id"],
                        bookmaker_key=bookmaker["key"],
                        market=market,
                        last_update=bookmaker.get("last_update"),
                    )
                    if odds_record:
                        db.add(odds_record)
                        odds_saved += 1
        
        await db.commit()
        return {"games": games_saved, "odds": odds_saved}
    
    def _parse_odds(
        self,
        game_id: str,
        bookmaker_key: str,
        market: Dict[str, Any],
        last_update: Optional[str],
    ) -> Optional[Odds]:
        """Parse market data into Odds model."""
        market_key = market.get("key")
        outcomes = market.get("outcomes", [])
        
        if not outcomes:
            return None
        
        last_update_dt = datetime.utcnow()
        if last_update:
            try:
                last_update_dt = datetime.fromisoformat(last_update.replace("Z", "+00:00"))
            except ValueError:
                pass
        
        odds = Odds(
            game_id=game_id,
            bookmaker=bookmaker_key,
            market=market_key,
            last_update=last_update_dt,
        )
        
        if market_key == "h2h":
            # Moneyline
            for outcome in outcomes:
                if outcome.get("name"):
                    # First outcome is usually home, second is away
                    if odds.home_price is None:
                        odds.home_price = outcome.get("price")
                    else:
                        odds.away_price = outcome.get("price")
        
        elif market_key == "spreads":
            for outcome in outcomes:
                point = outcome.get("point")
                price = outcome.get("price")
                if odds.home_spread is None:
                    odds.home_spread = point
                    odds.home_spread_price = price
                else:
                    odds.away_spread = point
                    odds.away_spread_price = price
        
        elif market_key == "totals":
            for outcome in outcomes:
                name = outcome.get("name", "").lower()
                if name == "over":
                    odds.total = outcome.get("point")
                    odds.over_price = outcome.get("price")
                elif name == "under":
                    odds.under_price = outcome.get("price")
        
        return odds
    
    async def sync_player_props(
        self,
        db: AsyncSession,
        sport: str,
        event_id: str,
    ) -> int:
        """Fetch and store player props for a specific event."""
        logger.info(f"📥 Fetching props for {sport} event {event_id}")
        
        try:
            props_data = await self.get_player_props(sport, event_id)
        except Exception as e:
            logger.error(f"❌ Failed to fetch props from API: {e}")
            return 0
        
        if not props_data:
            logger.warning(f"⚠️ No props data returned from API for event {event_id}")
            return 0
        
        bookmakers = props_data.get("bookmakers", [])
        logger.info(f"📊 Found {len(bookmakers)} bookmakers with props")
        
        props_saved = 0
        
        for bookmaker in bookmakers:
            for market in bookmaker.get("markets", []):
                market_key = market.get("key")
                last_update = market.get("last_update")
                
                last_update_dt = datetime.utcnow()
                if last_update:
                    try:
                        last_update_dt = datetime.fromisoformat(last_update.replace("Z", "+00:00"))
                    except ValueError:
                        pass
                
                for outcome in market.get("outcomes", []):
                    player_name = outcome.get("description")
                    if not player_name:
                        continue
                    
                    name = outcome.get("name", "").lower()
                    point = outcome.get("point")
                    price = outcome.get("price")
                    
                    if name == "over":
                        # Create prop record
                        prop = PlayerProp(
                            game_id=event_id,
                            player_name=player_name,
                            bookmaker=bookmaker["key"],
                            market=market_key,
                            line=point,
                            over_price=price,
                            under_price=0,  # Will be updated
                            last_update=last_update_dt,
                        )
                        db.add(prop)
                        props_saved += 1
        
        await db.commit()
        return props_saved
    
    async def close(self):
        """Close the HTTP client."""
        await self._client.aclose()
