"""
Data Transfer Objects (DTOs) for the Trading Signals Bot.

All data passing between database, services, and handlers MUST use these
typed, immutable dataclass objects. No raw dicts or SQL tuples allowed.
"""
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Optional, List


class SignalAction(Enum):
    """Trading action types."""
    BUY = "BUY"
    SELL = "SELL"


class SignalStatus(Enum):
    """Signal lifecycle status."""
    PENDING = "pending"
    ACTIVE = "active"
    CLOSED = "closed"
    CANCELLED = "cancelled"


class TimeFrame(Enum):
    """Trading timeframes."""
    M1 = "1m"
    M5 = "5m"
    M15 = "15m"
    M30 = "30m"
    H1 = "1h"
    H4 = "4h"
    D1 = "1d"
    W1 = "1w"


@dataclass(frozen=True)
class RawSignal:
    """
    Raw signal received from TradingView webhook.
    Immutable representation of the incoming JSON payload.
    """
    symbol: str
    action: SignalAction
    price: float
    reason: str
    timeframe: TimeFrame
    timestamp: datetime = field(default_factory=datetime.utcnow)
    secret: Optional[str] = None  # For validation
    
    @classmethod
    def from_dict(cls, data: dict) -> "RawSignal":
        """Create RawSignal from dictionary (TradingView webhook payload)."""
        return cls(
            symbol=data.get("symbol", "").upper(),
            action=SignalAction(data.get("action", "BUY").upper()),
            price=float(data.get("price", 0)),
            reason=data.get("reason", ""),
            timeframe=TimeFrame(data.get("timeframe", "1h")),
            timestamp=datetime.fromtimestamp(
                float(data.get("timestamp", datetime.utcnow().timestamp()))
            ) if data.get("timestamp") else datetime.utcnow(),
            secret=data.get("secret")
        )


@dataclass(frozen=True)
class EnrichedSignal:
    """
    Signal enriched with AI analysis, risk calculations, and bilingual content.
    This is the final signal object sent to users.
    """
    id: Optional[int] = None
    symbol: str = ""
    action: SignalAction = SignalAction.BUY
    entry_price: float = 0.0
    stop_loss: float = 0.0
    take_profit_1: float = 0.0
    take_profit_2: float = 0.0
    risk_percent: float = 1.0
    reward_ratio: float = 2.0
    timeframe: TimeFrame = TimeFrame.H1
    reason: str = ""
    ai_analysis_ar: str = ""  # Arabic analysis
    ai_analysis_en: str = ""  # English analysis
    status: SignalStatus = SignalStatus.PENDING
    created_at: datetime = field(default_factory=datetime.utcnow)
    updated_at: datetime = field(default_factory=datetime.utcnow)
    
    @property
    def risk_amount_sar(self) -> float:
        """Calculate risk amount in SAR (assuming 10,000 SAR portfolio)."""
        return self.entry_price * (self.risk_percent / 100) * 1000
    
    @property
    def is_buy(self) -> bool:
        """Check if this is a buy signal."""
        return self.action == SignalAction.BUY
    
    @property
    def is_sell(self) -> bool:
        """Check if this is a sell signal."""
        return self.action == SignalAction.SELL


@dataclass(frozen=True)
class User:
    """User entity for subscription management."""
    id: Optional[int] = None
    telegram_id: int = 0
    username: Optional[str] = None
    first_name: Optional[str] = None
    is_subscribed: bool = True
    is_admin: bool = False
    created_at: datetime = field(default_factory=datetime.utcnow)
    updated_at: datetime = field(default_factory=datetime.utcnow)


@dataclass(frozen=True)
class SignalHistoryItem:
    """Historical signal record for user viewing."""
    id: int
    symbol: str
    action: SignalAction
    entry_price: float
    stop_loss: float
    take_profit_1: float
    status: SignalStatus
    created_at: datetime
    
    @classmethod
    def from_enriched_signal(cls, signal: EnrichedSignal) -> "SignalHistoryItem":
        """Create history item from enriched signal."""
        return cls(
            id=signal.id or 0,
            symbol=signal.symbol,
            action=signal.action,
            entry_price=signal.entry_price,
            stop_loss=signal.stop_loss,
            take_profit_1=signal.take_profit_1,
            status=signal.status,
            created_at=signal.created_at
        )


@dataclass(frozen=True)
class SystemHealth:
    """System health check result."""
    status: str  # "healthy", "degraded", "unhealthy"
    database_status: bool
    ai_service_status: bool
    uptime_seconds: float
    memory_usage_mb: float
    cpu_usage_percent: float
    active_users: int
    total_signals_today: int
    checked_at: datetime = field(default_factory=datetime.utcnow)
