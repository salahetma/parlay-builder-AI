"""NBA data service using nba_api package."""

import time
from datetime import datetime, timedelta
from typing import Optional, List, Dict, Any, Tuple
import pandas as pd
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
import asyncio
from concurrent.futures import ThreadPoolExecutor
import logging

# nba_api imports (synchronous library)
from nba_api.stats.endpoints import (
    playergamelog,
    playercareerstats,
    commonplayerinfo,
    leaguegamefinder,
    scoreboardv2,
    leaguedashteamstats,
    teamestimatedmetrics,
    teamgamelog,
    playerdashboardbygeneralsplits,
    leaguedashptdefend,
)
from nba_api.stats.static import players as nba_players
from nba_api.stats.static import teams as nba_teams

from app.database.models import Player, PlayerStats

logger = logging.getLogger(__name__)

# Cache TTL in seconds (6 hours for team stats)
CACHE_TTL = 6 * 60 * 60
# Rate limit delay (0.6 seconds between nba_api calls)
API_RATE_DELAY = 0.6


class NBADataService:
    """Service for fetching NBA player and game data."""
    
    # Class-level cache shared across instances
    _cache: Dict[str, Tuple[Any, float]] = {}
    _last_api_call: float = 0
    
    def __init__(self):
        self._executor = ThreadPoolExecutor(max_workers=3)
    
    def _rate_limit(self):
        """Enforce rate limiting between API calls."""
        now = time.time()
        elapsed = now - NBADataService._last_api_call
        if elapsed < API_RATE_DELAY:
            time.sleep(API_RATE_DELAY - elapsed)
        NBADataService._last_api_call = time.time()
    
    def _get_cached(self, key: str) -> Optional[Any]:
        """Get value from cache if not expired."""
        if key in NBADataService._cache:
            value, timestamp = NBADataService._cache[key]
            if time.time() - timestamp < CACHE_TTL:
                logger.debug(f"Cache hit: {key}")
                return value
            else:
                del NBADataService._cache[key]
        return None
    
    def _set_cached(self, key: str, value: Any):
        """Store value in cache with timestamp."""
        NBADataService._cache[key] = (value, time.time())
    
    def _run_sync(self, func, *args, **kwargs):
        """Run synchronous nba_api calls in thread pool with rate limiting."""
        def rate_limited_call():
            self._rate_limit()
            return func(*args, **kwargs)
        loop = asyncio.get_event_loop()
        return loop.run_in_executor(self._executor, rate_limited_call)
    
    async def get_all_players(self) -> List[Dict[str, Any]]:
        """Get list of all NBA players."""
        return await self._run_sync(nba_players.get_players)
    
    async def get_active_players(self) -> List[Dict[str, Any]]:
        """Get list of active NBA players."""
        return await self._run_sync(nba_players.get_active_players)
    
    async def get_all_teams(self) -> List[Dict[str, Any]]:
        """Get list of all NBA teams."""
        return await self._run_sync(nba_teams.get_teams)
    
    async def find_player(self, name: str) -> Optional[Dict[str, Any]]:
        """Find player by name."""
        players = await self._run_sync(nba_players.find_players_by_full_name, name)
        return players[0] if players else None
    
    async def get_player_game_log(
        self,
        player_id: int,
        season: str = "2025-26",
        season_type: str = "Regular Season",
    ) -> pd.DataFrame:
        """Get player's game log for a season."""
        def fetch():
            gamelog = playergamelog.PlayerGameLog(
                player_id=player_id,
                season=season,
                season_type_all_star=season_type,
            )
            return gamelog.get_data_frames()[0]
        
        return await self._run_sync(fetch)
    
    async def get_player_career_stats(self, player_id: int) -> Dict[str, pd.DataFrame]:
        """Get player's career statistics."""
        def fetch():
            career = playercareerstats.PlayerCareerStats(player_id=player_id)
            return {
                "season_totals": career.season_totals_regular_season.get_data_frame(),
                "career_totals": career.career_totals_regular_season.get_data_frame(),
            }
        
        return await self._run_sync(fetch)
    
    async def get_player_info(self, player_id: int) -> pd.DataFrame:
        """Get player biographical info."""
        def fetch():
            info = commonplayerinfo.CommonPlayerInfo(player_id=player_id)
            return info.common_player_info.get_data_frame()
        
        return await self._run_sync(fetch)
    
    async def get_recent_games(
        self,
        player_id: int,
        num_games: int = 10,
    ) -> pd.DataFrame:
        """Get player's most recent games."""
        gamelog = await self.get_player_game_log(player_id)
        return gamelog.head(num_games)
    
    async def get_player_averages(
        self,
        player_id: int,
        num_games: int = 10,
    ) -> Dict[str, float]:
        """Calculate player's averages over recent games."""
        games = await self.get_recent_games(player_id, num_games)
        
        if games.empty:
            return {}
        
        return {
            "points": games["PTS"].mean(),
            "rebounds": games["REB"].mean(),
            "assists": games["AST"].mean(),
            "steals": games["STL"].mean(),
            "blocks": games["BLK"].mean(),
            "turnovers": games["TOV"].mean(),
            "minutes": games["MIN"].mean(),
            "three_pointers": games["FG3M"].mean(),
            "games_played": len(games),
        }
    
    async def get_todays_games(self) -> pd.DataFrame:
        """Get today's NBA games."""
        def fetch():
            scoreboard = scoreboardv2.ScoreboardV2()
            return scoreboard.game_header.get_data_frame()
        
        return await self._run_sync(fetch)
    
    async def sync_player_to_db(
        self,
        db: AsyncSession,
        player_id: int,
    ) -> Player:
        """Sync a player's info to database."""
        player_info = await self.get_player_info(player_id)
        
        if player_info.empty:
            raise ValueError(f"Player {player_id} not found")
        
        info = player_info.iloc[0]
        
        # Check if player exists
        result = await db.execute(
            select(Player).where(Player.external_id == str(player_id))
        )
        existing = result.scalar_one_or_none()
        
        if existing:
            existing.name = info.get("DISPLAY_FIRST_LAST", existing.name)
            existing.team = info.get("TEAM_NAME")
            existing.position = info.get("POSITION")
            existing.updated_at = datetime.utcnow()
            return existing
        
        player = Player(
            external_id=str(player_id),
            name=info.get("DISPLAY_FIRST_LAST", ""),
            team=info.get("TEAM_NAME"),
            position=info.get("POSITION"),
            sport="nba",
            is_active=True,
        )
        db.add(player)
        await db.commit()
        return player
    
    async def sync_player_stats(
        self,
        db: AsyncSession,
        player_db_id: int,
        player_nba_id: int,
        num_games: int = 20,
    ) -> int:
        """Sync player's recent game stats to database."""
        games = await self.get_recent_games(player_nba_id, num_games)
        
        stats_saved = 0
        for _, game in games.iterrows():
            game_date = datetime.strptime(game["GAME_DATE"], "%b %d, %Y")
            
            # Check if already exists
            result = await db.execute(
                select(PlayerStats).where(
                    PlayerStats.player_id == player_db_id,
                    PlayerStats.game_date == game_date,
                )
            )
            if result.scalar_one_or_none():
                continue
            
            # Parse opponent from matchup (e.g., "LAL vs. GSW" or "LAL @ GSW")
            matchup = game.get("MATCHUP", "")
            opponent = matchup.split(" ")[-1] if matchup else ""
            
            stats = PlayerStats(
                player_id=player_db_id,
                game_date=game_date,
                opponent=opponent,
                points=int(game.get("PTS", 0)),
                rebounds=int(game.get("REB", 0)),
                assists=int(game.get("AST", 0)),
                steals=int(game.get("STL", 0)),
                blocks=int(game.get("BLK", 0)),
                turnovers=int(game.get("TOV", 0)),
                minutes=float(game.get("MIN", 0)),
                three_pointers=int(game.get("FG3M", 0)),
                raw_stats=game.to_dict(),
            )
            db.add(stats)
            stats_saved += 1
        
        await db.commit()
        return stats_saved
    
    async def get_player_prop_context(
        self,
        player_name: str,
        prop_type: str,
        line: float,
    ) -> Dict[str, Any]:
        """Get comprehensive context for analyzing a player prop.
        
        Returns recent performance, home/away splits, vs opponent history,
        minutes trend, and other relevant data.
        """
        player = await self.find_player(player_name)
        if not player:
            return {"error": f"Player {player_name} not found"}
        
        player_id = player["id"]
        
        # Get recent games
        recent_games = await self.get_recent_games(player_id, 10)
        averages = await self.get_player_averages(player_id, 10)
        
        if recent_games.empty:
            return {"error": "No recent games found"}
        
        # Map prop type to stat column
        prop_mapping = {
            "player_points": "PTS",
            "player_rebounds": "REB",
            "player_assists": "AST",
            "player_threes": "FG3M",
            "player_points_rebounds_assists": ["PTS", "REB", "AST"],
            "player_steals": "STL",
            "player_blocks": "BLK",
            "player_turnovers": "TOV",
        }
        
        stat_col = prop_mapping.get(prop_type)
        
        if stat_col:
            if isinstance(stat_col, list):
                # Combined stat
                recent_games["combined"] = recent_games[stat_col].sum(axis=1)
                values = recent_games["combined"].tolist()
            else:
                values = recent_games[stat_col].tolist()
            
            hits = sum(1 for v in values if v > line)
            hit_rate = hits / len(values) if values else 0
        else:
            values = []
            hit_rate = 0
            hits = 0
        
        # Calculate home/away splits from recent games
        home_games = recent_games[recent_games["MATCHUP"].str.contains("vs", na=False)]
        away_games = recent_games[recent_games["MATCHUP"].str.contains("@", na=False)]
        
        home_avg = 0
        away_avg = 0
        if stat_col and not isinstance(stat_col, list):
            if not home_games.empty:
                home_avg = home_games[stat_col].mean()
            if not away_games.empty:
                away_avg = away_games[stat_col].mean()
        
        # Calculate minutes trend (last 5 vs previous 5)
        if len(recent_games) >= 5:
            recent_5_min = recent_games.head(5)["MIN"].mean()
            if len(recent_games) >= 10:
                prev_5_min = recent_games.iloc[5:10]["MIN"].mean()
                minutes_trend = recent_5_min - prev_5_min
            else:
                minutes_trend = 0
        else:
            recent_5_min = recent_games["MIN"].mean() if not recent_games.empty else 0
            minutes_trend = 0
        
        # Get last 5 games detailed breakdown
        last_5_details = []
        for _, game in recent_games.head(5).iterrows():
            matchup = game.get("MATCHUP", "")
            opponent = matchup.split(" ")[-1] if matchup else "UNK"
            is_home = "vs" in matchup
            
            game_detail = {
                "opponent": opponent,
                "home": is_home,
                "pts": int(game.get("PTS", 0)),
                "reb": int(game.get("REB", 0)),
                "ast": int(game.get("AST", 0)),
                "min": float(game.get("MIN", 0)),
                "fg3m": int(game.get("FG3M", 0)),
            }
            last_5_details.append(game_detail)
        
        return {
            "player_name": player["full_name"],
            "player_id": player_id,
            "prop_type": prop_type,
            "line": line,
            "recent_values": values,
            "average": sum(values) / len(values) if values else 0,
            "hit_rate": hit_rate,
            "hits_last_10": hits,
            "season_averages": averages,
            "games_analyzed": len(values),
            # New enhanced data
            "home_average": home_avg,
            "away_average": away_avg,
            "home_away_diff": home_avg - away_avg if home_avg and away_avg else 0,
            "minutes_avg_last_5": recent_5_min,
            "minutes_trend": minutes_trend,  # Positive = playing more minutes recently
            "last_5_games": last_5_details,
        }
    
    async def get_all_team_stats(self, season: str = "2025-26") -> Dict[str, Dict[str, Any]]:
        """Get comprehensive stats for all NBA teams with caching.
        
        Returns offensive/defensive ratings, pace, etc. for each team.
        """
        cache_key = f"team_stats_{season}"
        cached = self._get_cached(cache_key)
        if cached:
            return cached
        
        def fetch():
            # Get traditional team stats
            team_stats = leaguedashteamstats.LeagueDashTeamStats(
                season=season,
                measure_type_detailed_defense="Base",
                per_mode_detailed="PerGame"
            )
            df = team_stats.get_data_frames()[0]
            return df
        
        try:
            df = await self._run_sync(fetch)
            
            teams_data = {}
            for _, row in df.iterrows():
                team_name = row["TEAM_NAME"]
                teams_data[team_name] = {
                    "team_id": row["TEAM_ID"],
                    "games_played": row.get("GP", 0),
                    "wins": row.get("W", 0),
                    "losses": row.get("L", 0),
                    "win_pct": row.get("W_PCT", 0),
                    "points_per_game": row.get("PTS", 0),
                    "rebounds_per_game": row.get("REB", 0),
                    "assists_per_game": row.get("AST", 0),
                    "field_goal_pct": row.get("FG_PCT", 0),
                    "three_point_pct": row.get("FG3_PCT", 0),
                    "free_throw_pct": row.get("FT_PCT", 0),
                    "offensive_rebounds": row.get("OREB", 0),
                    "defensive_rebounds": row.get("DREB", 0),
                    "steals": row.get("STL", 0),
                    "blocks": row.get("BLK", 0),
                    "turnovers": row.get("TOV", 0),
                    "plus_minus": row.get("PLUS_MINUS", 0),
                }
            
            # Get advanced metrics (offensive/defensive rating, pace)
            try:
                metrics = await self._get_team_advanced_metrics(season)
                for team_name, team_data in teams_data.items():
                    if team_name in metrics:
                        team_data.update(metrics[team_name])
            except Exception as e:
                logger.warning(f"Failed to get advanced metrics: {e}")
            
            self._set_cached(cache_key, teams_data)
            logger.info(f"Cached stats for {len(teams_data)} NBA teams")
            return teams_data
        except Exception as e:
            logger.error(f"Failed to get team stats: {e}")
            return {}
    
    async def _get_team_advanced_metrics(self, season: str = "2025-26") -> Dict[str, Dict[str, Any]]:
        """Get advanced team metrics (offensive/defensive rating, pace)."""
        def fetch():
            metrics = teamestimatedmetrics.TeamEstimatedMetrics(season=season)
            return metrics.get_data_frames()[0]
        
        df = await self._run_sync(fetch)
        
        metrics_data = {}
        for _, row in df.iterrows():
            team_name = row["TEAM_NAME"]
            metrics_data[team_name] = {
                "offensive_rating": row.get("E_OFF_RATING", 0),
                "defensive_rating": row.get("E_DEF_RATING", 0),
                "net_rating": row.get("E_NET_RATING", 0),
                "pace": row.get("E_PACE", 0),
            }
        
        return metrics_data
    
    async def get_team_stats(self, team_name: str) -> Dict[str, Any]:
        """Get stats for a specific team."""
        all_stats = await self.get_all_team_stats()
        
        # Try exact match first
        if team_name in all_stats:
            return all_stats[team_name]
        
        # Try partial match (e.g., "Lakers" matches "Los Angeles Lakers")
        team_lower = team_name.lower()
        for name, stats in all_stats.items():
            if team_lower in name.lower():
                return stats
        
        return {"error": f"Team {team_name} not found"}
    
    async def get_team_recent_form(self, team_name: str, num_games: int = 10) -> Dict[str, Any]:
        """Get team's recent game results and form."""
        cache_key = f"team_form_{team_name}_{num_games}"
        cached = self._get_cached(cache_key)
        if cached:
            return cached
        
        # Find team ID
        teams = await self.get_all_teams()
        team_id = None
        for team in teams:
            if team_name.lower() in team["full_name"].lower() or team_name.lower() == team["abbreviation"].lower():
                team_id = team["id"]
                break
        
        if not team_id:
            return {"error": f"Team {team_name} not found"}
        
        def fetch():
            gamelog = teamgamelog.TeamGameLog(
                team_id=team_id,
                season="2025-26"
            )
            return gamelog.get_data_frames()[0]
        
        try:
            df = await self._run_sync(fetch)
            recent = df.head(num_games)
            
            wins = sum(1 for _, r in recent.iterrows() if r.get("WL") == "W")
            
            # Calculate avg margin safely (PLUS_MINUS might not exist)
            avg_margin = 0
            if "PLUS_MINUS" in recent.columns:
                avg_margin = recent["PLUS_MINUS"].mean()
            elif "PTS" in recent.columns:
                # Fallback: calculate from points if available
                try:
                    # This is an approximation - would need opponent scores
                    avg_margin = 0
                except:
                    pass
            
            form_data = {
                "team_name": team_name,
                "last_n_games": num_games,
                "wins": wins,
                "losses": num_games - wins,
                "avg_points_scored": recent["PTS"].mean() if "PTS" in recent.columns else 0,
                "avg_points_allowed": 0,  # Would need opponent data
                "avg_margin": avg_margin,
                "home_record": sum(1 for _, r in recent.iterrows() if "vs" in str(r.get("MATCHUP", ""))),
                "streak": self._calculate_streak(recent),
            }
            
            self._set_cached(cache_key, form_data)
            return form_data
        except Exception as e:
            logger.error(f"Failed to get team form: {e}")
            return {"error": str(e)}
    
    def _calculate_streak(self, df: pd.DataFrame) -> str:
        """Calculate current win/loss streak."""
        streak = 0
        streak_type = None
        for _, row in df.iterrows():
            result = row.get("WL")
            if streak_type is None:
                streak_type = result
                streak = 1
            elif result == streak_type:
                streak += 1
            else:
                break
        return f"{streak_type}{streak}" if streak_type else "N/A"
    
    async def get_team_defense_vs_position(self, season: str = "2025-26") -> Dict[str, Dict[str, float]]:
        """Get team defensive stats vs each position.
        
        Returns points allowed to guards, forwards, centers for each team.
        """
        cache_key = f"defense_vs_pos_{season}"
        cached = self._get_cached(cache_key)
        if cached:
            return cached
        
        try:
            def fetch():
                # Get defensive stats
                defense = leaguedashptdefend.LeagueDashPtDefend(
                    season=season,
                    defense_category="Overall",
                    per_mode_simple="PerGame"
                )
                return defense.get_data_frames()[0]
            
            df = await self._run_sync(fetch)
            
            # Aggregate by team
            team_defense = {}
            for _, row in df.iterrows():
                team = row.get("TEAM_NAME", "")
                if team not in team_defense:
                    team_defense[team] = {
                        "pts_allowed": row.get("D_FGA", 0) * row.get("D_FG_PCT", 0) * 2,
                        "defended_fgm": row.get("D_FGM", 0),
                        "defended_fga": row.get("D_FGA", 0),
                        "defended_fg_pct": row.get("D_FG_PCT", 0),
                    }
            
            self._set_cached(cache_key, team_defense)
            return team_defense
        except Exception as e:
            logger.warning(f"Could not get defense vs position stats: {e}")
            return {}
    
    async def get_game_context(self, home_team: str, away_team: str) -> Dict[str, Any]:
        """Get comprehensive context for a matchup between two teams.
        
        Includes team stats, recent form, defensive matchups, and prediction factors.
        """
        # Gather all data in parallel
        home_stats_task = asyncio.create_task(self.get_team_stats(home_team))
        away_stats_task = asyncio.create_task(self.get_team_stats(away_team))
        home_form_task = asyncio.create_task(self.get_team_recent_form(home_team, 10))
        away_form_task = asyncio.create_task(self.get_team_recent_form(away_team, 10))
        
        home_stats, away_stats, home_form, away_form = await asyncio.gather(
            home_stats_task, away_stats_task, home_form_task, away_form_task
        )
        
        # Calculate matchup factors
        context = {
            "home_team": {
                "name": home_team,
                "season_stats": home_stats,
                "recent_form": home_form,
            },
            "away_team": {
                "name": away_team,
                "season_stats": away_stats,
                "recent_form": away_form,
            },
            "matchup_factors": {},
        }
        
        # Add matchup analysis
        if "error" not in home_stats and "error" not in away_stats:
            # Pace comparison (affects total props)
            home_pace = home_stats.get("pace", 100)
            away_pace = away_stats.get("pace", 100)
            expected_pace = (home_pace + away_pace) / 2
            
            # Offensive/defensive matchup
            home_off = home_stats.get("offensive_rating", 110)
            away_def = away_stats.get("defensive_rating", 110)
            away_off = away_stats.get("offensive_rating", 110)
            home_def = home_stats.get("defensive_rating", 110)
            
            # Calculate expected points
            # Formula: (Off Rating - Def Rating) / 2 + League Avg (110) * Pace Factor
            pace_factor = expected_pace / 100
            home_expected_pts = ((home_off + (110 - away_def)) / 2) * pace_factor
            away_expected_pts = ((away_off + (110 - home_def)) / 2) * pace_factor
            
            context["matchup_factors"] = {
                "expected_pace": expected_pace,
                "pace_description": "Fast" if expected_pace > 102 else "Average" if expected_pace > 98 else "Slow",
                "home_expected_efficiency": (home_off - away_def) / 2 + 100,
                "away_expected_efficiency": (away_off - home_def) / 2 + 100,
                "home_expected_points": home_expected_pts,
                "away_expected_points": away_expected_pts,
                "expected_total": home_expected_pts + away_expected_pts,
                "home_advantage": "Home court typically worth 2-3 points",
                "home_net_rating": home_stats.get("net_rating", 0),
                "away_net_rating": away_stats.get("net_rating", 0),
                # Key defensive stats for prop analysis
                "home_def_rating": home_def,
                "away_def_rating": away_def,
                "home_opp_pts_allowed": home_stats.get("points_per_game", 0) - home_stats.get("plus_minus", 0),
                "away_opp_pts_allowed": away_stats.get("points_per_game", 0) - away_stats.get("plus_minus", 0),
                # Rebounding matchup
                "home_reb_per_game": home_stats.get("rebounds_per_game", 0),
                "away_reb_per_game": away_stats.get("rebounds_per_game", 0),
                # 3PT shooting
                "home_3pt_pct": home_stats.get("three_point_pct", 0),
                "away_3pt_pct": away_stats.get("three_point_pct", 0),
            }
        
        return context
    
    def clear_cache(self):
        """Clear all cached data."""
        NBADataService._cache.clear()
        logger.info("NBA cache cleared")
    
    def close(self):
        """Shutdown thread pool."""
        self._executor.shutdown(wait=False)
