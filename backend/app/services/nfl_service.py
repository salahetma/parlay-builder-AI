"""NFL data service using nfl_data_py package."""

import time
from datetime import datetime
from typing import Optional, List, Dict, Any, Tuple
import pandas as pd
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
import asyncio
from concurrent.futures import ThreadPoolExecutor
import logging

try:
    import nfl_data_py as nfl
    NFL_DATA_AVAILABLE = True
except ImportError:
    NFL_DATA_AVAILABLE = False

from app.database.models import Player, PlayerStats

logger = logging.getLogger(__name__)

# Cache TTL in seconds (6 hours for team stats, 1 hour for injuries)
CACHE_TTL = 6 * 60 * 60
INJURY_CACHE_TTL = 60 * 60


class NFLDataService:
    """Service for fetching NFL player and game data."""
    
    def __init__(self):
        if not NFL_DATA_AVAILABLE:
            raise ImportError("nfl_data_py is required. Install with: pip install nfl_data_py")
        self._executor = ThreadPoolExecutor(max_workers=3)
        self._cache: Dict[str, Tuple[Any, float]] = {}  # (value, timestamp)
    
    def _get_cached(self, key: str, ttl: int = CACHE_TTL) -> Optional[Any]:
        """Get value from cache if not expired."""
        if key in self._cache:
            value, timestamp = self._cache[key]
            if time.time() - timestamp < ttl:
                logger.debug(f"Cache hit: {key}")
                return value
            else:
                del self._cache[key]
        return None
    
    def _set_cached(self, key: str, value: Any):
        """Store value in cache with timestamp."""
        self._cache[key] = (value, time.time())
    
    def _run_sync(self, func, *args, **kwargs):
        """Run synchronous nfl_data_py calls in thread pool."""
        loop = asyncio.get_event_loop()
        return loop.run_in_executor(self._executor, lambda: func(*args, **kwargs))
    
    async def get_weekly_data(
        self,
        years: List[int] = None,
    ) -> pd.DataFrame:
        """Get weekly player statistics."""
        years = years or [2025]
        cache_key = f"weekly_{tuple(years)}"
        
        cached = self._get_cached(cache_key)
        if cached is not None:
            return cached
        
        data = await self._run_sync(nfl.import_weekly_data, years)
        self._set_cached(cache_key, data)
        return data
    
    async def get_seasonal_data(
        self,
        years: List[int] = None,
    ) -> pd.DataFrame:
        """Get seasonal player statistics."""
        years = years or [2025]
        cache_key = f"seasonal_{tuple(years)}"
        
        cached = self._get_cached(cache_key)
        if cached is not None:
            return cached
        
        data = await self._run_sync(nfl.import_seasonal_data, years)
        self._set_cached(cache_key, data)
        return data
    
    async def get_roster_data(
        self,
        years: List[int] = None,
    ) -> pd.DataFrame:
        """Get team roster data."""
        years = years or [2025]
        return await self._run_sync(nfl.import_rosters, years)
    
    async def get_schedule(
        self,
        years: List[int] = None,
    ) -> pd.DataFrame:
        """Get NFL schedule."""
        years = years or [2025]
        return await self._run_sync(nfl.import_schedules, years)
    
    async def find_player(
        self,
        name: str,
        position: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        """Find player by name."""
        rosters = await self.get_roster_data()
        
        # Search by name (case-insensitive)
        name_lower = name.lower()
        matches = rosters[
            rosters["player_name"].str.lower().str.contains(name_lower, na=False)
        ]
        
        if position:
            matches = matches[matches["position"] == position.upper()]
        
        if matches.empty:
            return None
        
        player = matches.iloc[0]
        return {
            "player_id": player.get("player_id"),
            "name": player.get("player_name"),
            "team": player.get("team"),
            "position": player.get("position"),
            "jersey_number": player.get("jersey_number"),
        }
    
    async def get_player_game_log(
        self,
        player_name: str,
        season: int = 2025,
    ) -> pd.DataFrame:
        """Get player's game-by-game stats for a season."""
        weekly = await self.get_weekly_data([season])
        
        # Filter by player name
        player_games = weekly[
            weekly["player_name"].str.lower() == player_name.lower()
        ].copy()
        
        return player_games.sort_values("week", ascending=False)
    
    async def get_player_recent_games(
        self,
        player_name: str,
        num_games: int = 5,
        season: int = 2025,
    ) -> pd.DataFrame:
        """Get player's most recent games."""
        gamelog = await self.get_player_game_log(player_name, season)
        return gamelog.head(num_games)
    
    async def get_player_averages(
        self,
        player_name: str,
        num_games: int = 5,
    ) -> Dict[str, float]:
        """Calculate player's averages over recent games."""
        games = await self.get_player_recent_games(player_name, num_games)
        
        if games.empty:
            return {}
        
        return {
            "passing_yards": games["passing_yards"].mean() if "passing_yards" in games else 0,
            "passing_tds": games["passing_tds"].mean() if "passing_tds" in games else 0,
            "interceptions": games["interceptions"].mean() if "interceptions" in games else 0,
            "rushing_yards": games["rushing_yards"].mean() if "rushing_yards" in games else 0,
            "rushing_tds": games["rushing_tds"].mean() if "rushing_tds" in games else 0,
            "receiving_yards": games["receiving_yards"].mean() if "receiving_yards" in games else 0,
            "receiving_tds": games["receiving_tds"].mean() if "receiving_tds" in games else 0,
            "receptions": games["receptions"].mean() if "receptions" in games else 0,
            "targets": games["targets"].mean() if "targets" in games else 0,
            "games_played": len(games),
        }
    
    async def get_player_prop_context(
        self,
        player_name: str,
        prop_type: str,
        line: float,
    ) -> Dict[str, Any]:
        """Get context for analyzing a player prop."""
        player = await self.find_player(player_name)
        if not player:
            return {"error": f"Player {player_name} not found"}
        
        recent_games = await self.get_player_recent_games(player_name, 5)
        averages = await self.get_player_averages(player_name, 5)
        
        if recent_games.empty:
            return {"error": "No recent games found"}
        
        # Map prop type to stat column
        prop_mapping = {
            "player_pass_yds": "passing_yards",
            "player_pass_tds": "passing_tds",
            "player_rush_yds": "rushing_yards",
            "player_reception_yds": "receiving_yards",
            "player_receptions": "receptions",
        }
        
        stat_col = prop_mapping.get(prop_type)
        
        if stat_col and stat_col in recent_games.columns:
            values = recent_games[stat_col].fillna(0).tolist()
            hits = sum(1 for v in values if v > line)
            hit_rate = hits / len(values) if values else 0
        else:
            values = []
            hit_rate = 0
            hits = 0
        
        return {
            "player_name": player["name"],
            "player_id": player["player_id"],
            "team": player["team"],
            "position": player["position"],
            "prop_type": prop_type,
            "line": line,
            "recent_values": values,
            "average": sum(values) / len(values) if values else 0,
            "hit_rate": hit_rate,
            "hits_last_5": hits,
            "season_averages": averages,
            "games_analyzed": len(values),
        }
    
    async def get_upcoming_games(self) -> pd.DataFrame:
        """Get upcoming NFL games."""
        schedule = await self.get_schedule()
        
        # Filter for games that haven't been played
        upcoming = schedule[schedule["result"].isna()].copy()
        return upcoming.sort_values("gameday")
    
    async def sync_player_to_db(
        self,
        db: AsyncSession,
        player_name: str,
    ) -> Optional[Player]:
        """Sync a player's info to database."""
        player_info = await self.find_player(player_name)
        
        if not player_info:
            return None
        
        player_id = player_info.get("player_id", player_name.replace(" ", "_"))
        
        # Check if player exists
        result = await db.execute(
            select(Player).where(Player.external_id == str(player_id))
        )
        existing = result.scalar_one_or_none()
        
        if existing:
            existing.name = player_info.get("name", existing.name)
            existing.team = player_info.get("team")
            existing.position = player_info.get("position")
            existing.updated_at = datetime.utcnow()
            return existing
        
        player = Player(
            external_id=str(player_id),
            name=player_info.get("name", player_name),
            team=player_info.get("team"),
            position=player_info.get("position"),
            sport="nfl",
            is_active=True,
        )
        db.add(player)
        await db.commit()
        return player
    
    async def sync_player_stats(
        self,
        db: AsyncSession,
        player_db_id: int,
        player_name: str,
        num_games: int = 10,
    ) -> int:
        """Sync player's recent game stats to database."""
        games = await self.get_player_recent_games(player_name, num_games)
        
        if games.empty:
            return 0
        
        stats_saved = 0
        for _, game in games.iterrows():
            week = game.get("week", 0)
            season = game.get("season", 2025)
            
            # Create a pseudo date from week number
            game_date = datetime(season, 9, 1) + pd.Timedelta(weeks=int(week))
            
            # Check if already exists
            result = await db.execute(
                select(PlayerStats).where(
                    PlayerStats.player_id == player_db_id,
                    PlayerStats.game_date == game_date,
                )
            )
            if result.scalar_one_or_none():
                continue
            
            opponent = game.get("opponent_team", game.get("recent_team", ""))
            
            stats = PlayerStats(
                player_id=player_db_id,
                game_date=game_date,
                opponent=opponent,
                passing_yards=int(game.get("passing_yards", 0) or 0),
                passing_tds=int(game.get("passing_tds", 0) or 0),
                interceptions=int(game.get("interceptions", 0) or 0),
                rushing_yards=int(game.get("rushing_yards", 0) or 0),
                rushing_tds=int(game.get("rushing_tds", 0) or 0),
                receiving_yards=int(game.get("receiving_yards", 0) or 0),
                receiving_tds=int(game.get("receiving_tds", 0) or 0),
                receptions=int(game.get("receptions", 0) or 0),
                raw_stats=game.to_dict(),
            )
            db.add(stats)
            stats_saved += 1
        
        await db.commit()
        return stats_saved
    
    async def get_team_defense_stats(self, years: List[int] = None) -> Dict[str, Dict[str, Any]]:
        """Get team defense statistics.
        
        Returns points allowed, yards allowed, turnovers forced, etc.
        """
        years = years or [2025]
        cache_key = f"team_defense_{tuple(years)}"
        
        cached = self._get_cached(cache_key)
        if cached is not None:
            return cached
        
        try:
            # Get weekly data and aggregate by opponent
            weekly = await self.get_weekly_data(years)
            schedule = await self.get_schedule(years)
            
            # Calculate points allowed per team from schedule
            team_defense = {}
            
            for _, game in schedule.iterrows():
                if pd.isna(game.get("result")):
                    continue  # Skip unplayed games
                
                home_team = game.get("home_team")
                away_team = game.get("away_team")
                home_score = game.get("home_score", 0)
                away_score = game.get("away_score", 0)
                
                if home_team and away_team:
                    # Home team allowed away_score points
                    if home_team not in team_defense:
                        team_defense[home_team] = {"points_allowed": [], "games": 0}
                    team_defense[home_team]["points_allowed"].append(away_score)
                    team_defense[home_team]["games"] += 1
                    
                    # Away team allowed home_score points
                    if away_team not in team_defense:
                        team_defense[away_team] = {"points_allowed": [], "games": 0}
                    team_defense[away_team]["points_allowed"].append(home_score)
                    team_defense[away_team]["games"] += 1
            
            # Calculate averages
            result = {}
            for team, data in team_defense.items():
                points = data["points_allowed"]
                result[team] = {
                    "games_played": data["games"],
                    "points_allowed_per_game": sum(points) / len(points) if points else 0,
                    "total_points_allowed": sum(points),
                    "min_allowed": min(points) if points else 0,
                    "max_allowed": max(points) if points else 0,
                }
            
            self._set_cached(cache_key, result)
            logger.info(f"Cached defense stats for {len(result)} NFL teams")
            return result
        except Exception as e:
            logger.error(f"Failed to get team defense stats: {e}")
            return {}
    
    async def get_injury_report(self, years: List[int] = None) -> pd.DataFrame:
        """Get current injury report.
        
        Uses nfl_data_py's import_injuries function.
        """
        years = years or [2025]
        cache_key = f"injuries_{tuple(years)}"
        
        cached = self._get_cached(cache_key, ttl=INJURY_CACHE_TTL)
        if cached is not None:
            return cached
        
        try:
            data = await self._run_sync(nfl.import_injuries, years)
            self._set_cached(cache_key, data)
            logger.info(f"Cached injury data: {len(data)} records")
            return data
        except Exception as e:
            logger.warning(f"Failed to get injury report: {e}")
            return pd.DataFrame()
    
    async def get_team_injuries(self, team: str) -> List[Dict[str, Any]]:
        """Get injuries for a specific team."""
        injuries = await self.get_injury_report()
        
        if injuries.empty:
            return []
        
        team_injuries = injuries[
            injuries["team"].str.upper() == team.upper()
        ]
        
        result = []
        for _, row in team_injuries.iterrows():
            result.append({
                "player_name": row.get("full_name", ""),
                "position": row.get("position", ""),
                "report_status": row.get("report_status", ""),
                "practice_status": row.get("practice_status", ""),
            })
        
        return result
    
    async def get_game_context(self, home_team: str, away_team: str) -> Dict[str, Any]:
        """Get comprehensive context for an NFL matchup.
        
        Includes team defense stats and injury reports.
        """
        # Gather data in parallel
        defense_task = asyncio.create_task(self.get_team_defense_stats())
        home_injuries_task = asyncio.create_task(self.get_team_injuries(home_team))
        away_injuries_task = asyncio.create_task(self.get_team_injuries(away_team))
        
        defense_stats, home_injuries, away_injuries = await asyncio.gather(
            defense_task, home_injuries_task, away_injuries_task
        )
        
        home_defense = defense_stats.get(home_team, {})
        away_defense = defense_stats.get(away_team, {})
        
        return {
            "home_team": {
                "name": home_team,
                "defense": home_defense,
                "injuries": home_injuries,
            },
            "away_team": {
                "name": away_team,
                "defense": away_defense,
                "injuries": away_injuries,
            },
            "matchup_factors": {
                "home_points_allowed_avg": home_defense.get("points_allowed_per_game", 0),
                "away_points_allowed_avg": away_defense.get("points_allowed_per_game", 0),
                "home_advantage": "Home field typically worth 2.5-3 points in NFL",
            }
        }
    
    def clear_cache(self):
        """Clear cached data."""
        self._cache.clear()
        logger.info("NFL cache cleared")
    
    def close(self):
        """Shutdown thread pool."""
        self._executor.shutdown(wait=False)
