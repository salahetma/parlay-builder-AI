"""SQLAlchemy database models for storing sports betting data."""

from datetime import datetime
from typing import Optional, List
from sqlalchemy import String, Integer, Float, DateTime, Boolean, ForeignKey, Text, JSON
from sqlalchemy.orm import Mapped, mapped_column, relationship, DeclarativeBase


class Base(DeclarativeBase):
    """Base class for all models."""
    pass


class Game(Base):
    """Represents a sports game/event."""
    __tablename__ = "games"
    
    id: Mapped[str] = mapped_column(String(64), primary_key=True)  # External API ID
    sport_key: Mapped[str] = mapped_column(String(50), index=True)  # e.g., "basketball_nba"
    sport_title: Mapped[str] = mapped_column(String(50))  # e.g., "NBA"
    commence_time: Mapped[datetime] = mapped_column(DateTime, index=True)
    home_team: Mapped[str] = mapped_column(String(100))
    away_team: Mapped[str] = mapped_column(String(100))
    completed: Mapped[bool] = mapped_column(Boolean, default=False)
    home_score: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    away_score: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    odds: Mapped[List["Odds"]] = relationship("Odds", back_populates="game", cascade="all, delete-orphan")
    player_props: Mapped[List["PlayerProp"]] = relationship("PlayerProp", back_populates="game", cascade="all, delete-orphan")


class Odds(Base):
    """Stores betting odds from various sportsbooks."""
    __tablename__ = "odds"
    
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    game_id: Mapped[str] = mapped_column(String(64), ForeignKey("games.id"), index=True)
    bookmaker: Mapped[str] = mapped_column(String(50), index=True)  # e.g., "fanduel", "draftkings"
    market: Mapped[str] = mapped_column(String(50))  # e.g., "h2h", "spreads", "totals"
    
    # For moneyline (h2h)
    home_price: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)  # American odds
    away_price: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    
    # For spreads
    home_spread: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    home_spread_price: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    away_spread: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    away_spread_price: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    
    # For totals
    total: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    over_price: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    under_price: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    
    last_update: Mapped[datetime] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    
    # Relationships
    game: Mapped["Game"] = relationship("Game", back_populates="odds")


class Player(Base):
    """Stores player information."""
    __tablename__ = "players"
    
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    external_id: Mapped[str] = mapped_column(String(50), unique=True, index=True)  # NBA/NFL player ID
    name: Mapped[str] = mapped_column(String(100), index=True)
    team: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    position: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    sport: Mapped[str] = mapped_column(String(20), index=True)  # "nba" or "nfl"
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    stats: Mapped[List["PlayerStats"]] = relationship("PlayerStats", back_populates="player", cascade="all, delete-orphan")
    props: Mapped[List["PlayerProp"]] = relationship("PlayerProp", back_populates="player", cascade="all, delete-orphan")


class PlayerStats(Base):
    """Stores player game statistics."""
    __tablename__ = "player_stats"
    
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    player_id: Mapped[int] = mapped_column(Integer, ForeignKey("players.id"), index=True)
    game_date: Mapped[datetime] = mapped_column(DateTime, index=True)
    opponent: Mapped[str] = mapped_column(String(100))
    
    # NBA stats
    points: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    rebounds: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    assists: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    steals: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    blocks: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    turnovers: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    minutes: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    three_pointers: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    
    # NFL stats
    passing_yards: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    passing_tds: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    interceptions: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    rushing_yards: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    rushing_tds: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    receiving_yards: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    receiving_tds: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    receptions: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    
    # Raw JSON for any additional stats
    raw_stats: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    
    # Relationships
    player: Mapped["Player"] = relationship("Player", back_populates="stats")


class PlayerProp(Base):
    """Stores player prop betting lines."""
    __tablename__ = "player_props"
    
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    game_id: Mapped[str] = mapped_column(String(64), ForeignKey("games.id"), index=True)
    player_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("players.id"), nullable=True, index=True)
    player_name: Mapped[str] = mapped_column(String(100))  # Store name directly too
    bookmaker: Mapped[str] = mapped_column(String(50))
    market: Mapped[str] = mapped_column(String(50))  # e.g., "player_points", "player_pass_yds"
    line: Mapped[float] = mapped_column(Float)  # e.g., 25.5
    over_price: Mapped[int] = mapped_column(Integer)  # American odds
    under_price: Mapped[int] = mapped_column(Integer)
    last_update: Mapped[datetime] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    
    # Relationships
    game: Mapped["Game"] = relationship("Game", back_populates="player_props")
    player: Mapped[Optional["Player"]] = relationship("Player", back_populates="props")


class Parlay(Base):
    """Stores user-created parlays."""
    __tablename__ = "parlays"
    
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    stake: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    total_odds: Mapped[float] = mapped_column(Float)  # Combined American odds
    potential_payout: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    
    # AI analysis
    ai_probability: Mapped[Optional[float]] = mapped_column(Float, nullable=True)  # 0-1
    ai_analysis: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    correlation_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)  # -1 to 1
    expected_value: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    
    # Status
    status: Mapped[str] = mapped_column(String(20), default="pending")  # pending, won, lost, push
    result_payout: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    legs: Mapped[List["ParlayLeg"]] = relationship("ParlayLeg", back_populates="parlay", cascade="all, delete-orphan")


class ParlayLeg(Base):
    """Individual leg/bet in a parlay."""
    __tablename__ = "parlay_legs"
    
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    parlay_id: Mapped[int] = mapped_column(Integer, ForeignKey("parlays.id"), index=True)
    game_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    
    # Bet details
    bet_type: Mapped[str] = mapped_column(String(50))  # "moneyline", "spread", "total", "prop"
    selection: Mapped[str] = mapped_column(String(200))  # e.g., "Lakers -5.5", "LeBron Over 25.5 pts"
    odds: Mapped[int] = mapped_column(Integer)  # American odds
    
    # For props
    player_name: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    prop_market: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    prop_line: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    prop_side: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)  # "over" or "under"
    
    # AI analysis for this leg
    ai_probability: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    ai_reasoning: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    
    # Result
    status: Mapped[str] = mapped_column(String(20), default="pending")  # pending, won, lost, push
    actual_result: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    
    # Relationships
    parlay: Mapped["Parlay"] = relationship("Parlay", back_populates="legs")
