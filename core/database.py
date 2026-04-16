"""
Async SQLite database manager with WAL mode and connection pooling.

Provides async context managers for database connections and handles
schema migrations on startup.
"""
import aiosqlite
from pathlib import Path
from typing import Optional, AsyncIterator
from datetime import datetime

from config.settings import get_settings
from utils.logger import get_logger

logger = get_logger(__name__)


class DatabaseManager:
    """
    Async SQLite database manager with Write-Ahead Logging (WAL).
    
    Usage:
        db = DatabaseManager()
        await db.initialize()
        
        async with db.get_connection() as conn:
            async with conn.execute("SELECT * FROM users") as cursor:
                rows = await cursor.fetchall()
    """
    
    def __init__(self, db_path: Optional[str] = None):
        settings = get_settings()
        self.db_path = db_path or settings.database_path
        self._initialized = False
    
    async def initialize(self) -> None:
        """Initialize database connection and create tables if needed."""
        # Ensure data directory exists
        db_dir = Path(self.db_path).parent
        db_dir.mkdir(parents=True, exist_ok=True)
        
        # Enable WAL mode and create tables
        async with aiosqlite.connect(self.db_path) as db:
            # Enable WAL mode for better concurrent access
            await db.execute("PRAGMA journal_mode=WAL")
            await db.execute("PRAGMA synchronous=NORMAL")
            await db.execute("PRAGMA cache_size=10000")
            await db.execute("PRAGMA temp_store=MEMORY")
            
            # Create tables
            await self._create_tables(db)
            
            self._initialized = True
            logger.info(f"Database initialized at {self.db_path} with WAL mode enabled")
    
    async def _create_tables(self, db: aiosqlite.Connection) -> None:
        """Create all required tables if they don't exist."""
        
        # Users table
        await db.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                telegram_id INTEGER UNIQUE NOT NULL,
                username TEXT,
                first_name TEXT,
                is_subscribed BOOLEAN DEFAULT 1,
                is_admin BOOLEAN DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # Signals table
        await db.execute("""
            CREATE TABLE IF NOT EXISTS signals (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                symbol TEXT NOT NULL,
                action TEXT NOT NULL CHECK(action IN ('BUY', 'SELL')),
                entry_price REAL NOT NULL,
                stop_loss REAL NOT NULL,
                take_profit_1 REAL NOT NULL,
                take_profit_2 REAL,
                risk_percent REAL DEFAULT 1.0,
                reward_ratio REAL DEFAULT 2.0,
                timeframe TEXT NOT NULL,
                reason TEXT,
                ai_analysis_ar TEXT,
                ai_analysis_en TEXT,
                status TEXT DEFAULT 'pending' CHECK(status IN ('pending', 'active', 'closed', 'cancelled')),
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # Signal history/updates tracking
        await db.execute("""
            CREATE TABLE IF NOT EXISTS signal_updates (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                signal_id INTEGER NOT NULL,
                old_status TEXT,
                new_status TEXT NOT NULL,
                price_update REAL,
                notes TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (signal_id) REFERENCES signals(id) ON DELETE CASCADE
            )
        """)
        
        # User interactions log
        await db.execute("""
            CREATE TABLE IF NOT EXISTS user_interactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                telegram_id INTEGER NOT NULL,
                command TEXT NOT NULL,
                message_id INTEGER,
                response_message_id INTEGER,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (telegram_id) REFERENCES users(telegram_id)
            )
        """)
        
        # Create indexes for performance
        await db.execute("""
            CREATE INDEX IF NOT EXISTS idx_users_telegram_id ON users(telegram_id)
        """)
        await db.execute("""
            CREATE INDEX IF NOT EXISTS idx_users_subscribed ON users(is_subscribed)
        """)
        await db.execute("""
            CREATE INDEX IF NOT EXISTS idx_signals_status ON signals(status)
        """)
        await db.execute("""
            CREATE INDEX IF NOT EXISTS idx_signals_created_at ON signals(created_at DESC)
        """)
        await db.execute("""
            CREATE INDEX IF NOT EXISTS idx_signals_symbol ON signals(symbol)
        """)
        await db.execute("""
            CREATE INDEX IF NOT EXISTS idx_interactions_telegram_id ON user_interactions(telegram_id)
        """)
        await db.execute("""
            CREATE INDEX IF NOT EXISTS idx_interactions_created_at ON user_interactions(created_at DESC)
        """)
        
        logger.debug("Database tables and indexes created successfully")
    
    async def get_connection(self):
        """
        Get a database connection.
        
        Usage:
            conn = await db.get_connection()
            try:
                async with conn.execute(query) as cursor:
                    ...
            finally:
                await conn.close()
        """
        if not self._initialized:
            await self.initialize()
        
        conn = await aiosqlite.connect(self.db_path)
        conn.row_factory = aiosqlite.Row
        return conn
    
    async def execute_query(
        self,
        query: str,
        parameters: tuple = (),
        fetch: bool = False,
        fetch_all: bool = False
    ):
        """
        Execute a query with optional result fetching.
        
        Args:
            query: SQL query string
            parameters: Query parameters
            fetch: Fetch one result
            fetch_all: Fetch all results
        
        Returns:
            Query result if fetch or fetch_all is True, else None
        """
        async with self.get_connection() as conn:
            async with conn.execute(query, parameters) as cursor:
                if fetch:
                    return await cursor.fetchone()
                elif fetch_all:
                    return await cursor.fetchall()
                await conn.commit()
                return None
    
    async def insert_user(
        self,
        telegram_id: int,
        username: Optional[str] = None,
        first_name: Optional[str] = None,
        is_admin: bool = False
    ) -> int:
        """Insert or update a user and return their ID."""
        query = """
            INSERT INTO users (telegram_id, username, first_name, is_admin)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(telegram_id) DO UPDATE SET
                username = excluded.username,
                first_name = excluded.first_name,
                is_admin = excluded.is_admin,
                updated_at = CURRENT_TIMESTAMP
            RETURNING id
        """
        result = await self.execute_query(
            query,
            (telegram_id, username, first_name, is_admin),
            fetch=True
        )
        return result["id"] if result else 0
    
    async def get_user(self, telegram_id: int) -> Optional[dict]:
        """Get user by Telegram ID."""
        query = "SELECT * FROM users WHERE telegram_id = ?"
        result = await self.execute_query(query, (telegram_id,), fetch=True)
        return dict(result) if result else None
    
    async def get_subscribed_users(self) -> list:
        """Get all subscribed users."""
        query = "SELECT * FROM users WHERE is_subscribed = 1"
        results = await self.execute_query(query, fetch_all=True)
        return [dict(row) for row in results]
    
    async def update_subscription(self, telegram_id: int, is_subscribed: bool) -> None:
        """Update user subscription status."""
        query = """
            UPDATE users SET is_subscribed = ?, updated_at = CURRENT_TIMESTAMP
            WHERE telegram_id = ?
        """
        await self.execute_query(query, (is_subscribed, telegram_id))
    
    async def insert_signal(self, signal_data: dict) -> int:
        """Insert a new signal and return its ID."""
        query = """
            INSERT INTO signals (
                symbol, action, entry_price, stop_loss, take_profit_1,
                take_profit_2, risk_percent, reward_ratio, timeframe,
                reason, ai_analysis_ar, ai_analysis_en, status
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            RETURNING id
        """
        result = await self.execute_query(
            query,
            (
                signal_data["symbol"],
                signal_data["action"],
                signal_data["entry_price"],
                signal_data["stop_loss"],
                signal_data["take_profit_1"],
                signal_data.get("take_profit_2"),
                signal_data.get("risk_percent", 1.0),
                signal_data.get("reward_ratio", 2.0),
                signal_data["timeframe"],
                signal_data.get("reason"),
                signal_data.get("ai_analysis_ar"),
                signal_data.get("ai_analysis_en"),
                signal_data.get("status", "pending")
            ),
            fetch=True
        )
        return result["id"] if result else 0
    
    async def get_recent_signals(self, limit: int = 10) -> list:
        """Get recent signals."""
        query = """
            SELECT * FROM signals ORDER BY created_at DESC LIMIT ?
        """
        results = await self.execute_query(query, (limit,), fetch_all=True)
        return [dict(row) for row in results]
    
    async def get_signals_today(self) -> int:
        """Count signals created today."""
        query = """
            SELECT COUNT(*) as count FROM signals 
            WHERE DATE(created_at) = DATE('now')
        """
        result = await self.execute_query(query, fetch=True)
        return result["count"] if result else 0
    
    async def get_total_users(self) -> int:
        """Get total user count."""
        query = "SELECT COUNT(*) as count FROM users"
        result = await self.execute_query(query, fetch=True)
        return result["count"] if result else 0
    
    async def get_active_subscribers(self) -> int:
        """Get count of active subscribers."""
        query = "SELECT COUNT(*) as count FROM users WHERE is_subscribed = 1"
        result = await self.execute_query(query, fetch=True)
        return result["count"] if result else 0
    
    async def log_interaction(
        self,
        telegram_id: int,
        command: str,
        message_id: Optional[int] = None,
        response_message_id: Optional[int] = None
    ) -> None:
        """Log a user interaction."""
        query = """
            INSERT INTO user_interactions (telegram_id, command, message_id, response_message_id)
            VALUES (?, ?, ?, ?)
        """
        await self.execute_query(
            query,
            (telegram_id, command, message_id, response_message_id)
        )
    
    async def health_check(self) -> bool:
        """Perform a simple health check on the database."""
        try:
            await self.execute_query("SELECT 1")
            return True
        except Exception as e:
            logger.error(f"Database health check failed: {e}")
            return False


# Global database instance
db_manager = DatabaseManager()
