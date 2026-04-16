"""
Main entry point for the Trading Signals Bot.

Combines aiogram dispatcher for Telegram bot functionality
with FastAPI application for webhook endpoints.
"""
import asyncio
from contextlib import asynccontextmanager

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import uvicorn

from config.settings import get_settings
from core.database import db_manager
from core.loader import RouterLoader
from modules.webhook_router import webhook_router
from utils.logger import setup_logging, get_logger, check_system_health

# Initialize logger
logger = get_logger(__name__)
settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Application lifespan manager for startup and shutdown events.
    
    Handles:
    - Database initialization
    - Bot startup
    - Router discovery and registration
    - Graceful shutdown
    """
    # Startup
    logger.info("=" * 60)
    logger.info(f"Starting {settings.app_name} v{settings.app_version}")
    logger.info("=" * 60)
    
    # Initialize database
    logger.info("Initializing database...")
    await db_manager.initialize()
    logger.info("Database initialized successfully")
    
    # Initialize bot
    logger.info("Initializing Telegram bot...")
    bot = Bot(
        token=settings.telegram_bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML)
    )
    
    # Verify bot token
    try:
        bot_user = await bot.get_me()
        logger.info(f"Bot authenticated as @{bot_user.username}")
    except Exception as e:
        logger.error(f"Failed to authenticate bot: {e}")
        raise
    
    # Initialize dispatcher
    dp = Dispatcher()
    
    # Discover and load routers
    logger.info("Loading routers...")
    loader = RouterLoader()
    routers = loader.discover_routers()
    
    # Include routers in dispatcher
    for router in routers:
        dp.include_router(router)
        logger.info(f"Included router: {router.name}")
    
    # Store bot and dp in app state for access in routes
    app.state.bot = bot
    app.state.dp = dp
    
    # Log system health
    health = check_system_health()
    logger.info(f"System health: {health['status']} | Memory: {health['process_memory_mb']}MB")
    
    logger.info("=" * 60)
    logger.info("Application startup complete!")
    logger.info("=" * 60)
    
    yield
    
    # Shutdown
    logger.info("=" * 60)
    logger.info("Shutting down application...")
    
    # Close bot session
    await bot.session.close()
    logger.info("Bot session closed")
    
    logger.info("Application shutdown complete!")
    logger.info("=" * 60)


def create_fastapi_app() -> FastAPI:
    """
    Create and configure FastAPI application.
    
    Returns:
        Configured FastAPI instance
    """
    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description="Trading Signals Bot with AI-powered analysis for Saudi Stocks (Tadawul)",
        lifespan=lifespan
    )
    
    # Configure CORS
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],  # Configure appropriately for production
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    
    # Include webhook router
    app.include_router(webhook_router)
    
    return app


async def start_telegram_polling(bot: Bot, dp: Dispatcher):
    """
    Start Telegram bot polling in background task.
    
    Args:
        bot: Bot instance
        dp: Dispatcher instance
    """
    logger.info("Starting Telegram bot polling...")
    
    # Delete webhook if set (we're using polling)
    await bot.delete_webhook()
    
    # Start polling
    await dp.start_polling(bot)


def main():
    """
    Main application entry point.
    
    Runs FastAPI server with uvicorn and starts Telegram bot polling
    as a background task.
    """
    # Setup logging
    setup_logging()
    
    # Create FastAPI app
    app = create_fastapi_app()
    
    # Define background task for Telegram polling
    @app.on_event("startup")
    async def on_startup():
        """Start Telegram polling after FastAPI startup."""
        bot = app.state.bot
        dp = app.state.dp
        
        # Schedule polling as background task
        asyncio.create_task(start_telegram_polling(bot, dp))
        
        # Optionally set webhook URL if configured
        if settings.telegram_webhook_url:
            await bot.set_webhook(settings.telegram_webhook_url)
            logger.info(f"Telegram webhook set to: {settings.telegram_webhook_url}")
    
    # Run uvicorn server
    logger.info(
        f"Starting FastAPI server on {settings.tradingview_host}:"
        f"{settings.tradingview_port}"
    )
    
    uvicorn.run(
        app,
        host=settings.tradingview_host,
        port=settings.tradingview_port,
        log_level=settings.log_level.lower()
    )


if __name__ == "__main__":
    main()
