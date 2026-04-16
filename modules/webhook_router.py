"""
Webhook router module for TradingView alerts.

Contains FastAPI router for receiving TradingView webhook signals
with secret token validation and signal processing.
"""
from typing import Any, Dict

from fastapi import APIRouter, Request, HTTPException, status
from fastapi.responses import JSONResponse

from services.signal_service import signal_service
from core.database import db_manager
from utils.logger import get_logger

logger = get_logger(__name__)

# Create FastAPI router for webhook endpoints
webhook_router = APIRouter(prefix="/webhook", tags=["TradingView Webhooks"])


@webhook_router.post("/tradingview")
async def tradingview_webhook(request: Request) -> JSONResponse:
    """
    Receive and process TradingView webhook alerts.
    
    Expected JSON payload from TradingView Pine Script:
    {
        "symbol": "ARAMCO",
        "action": "BUY",  // or "SELL"
        "price": 35.50,
        "reason": "RSI oversold + MACD crossover",
        "timeframe": "1h",
        "timestamp": 1234567890,
        "secret": "your_secret_token"
    }
    
    Returns:
        JSONResponse with processing result
    """
    try:
        # Parse JSON payload
        raw_data: Dict[str, Any] = await request.json()
        
        logger.info(f"Received TradingView webhook: {raw_data.get('symbol', 'UNKNOWN')}")
        
        # Validate required fields exist
        if not raw_data.get("symbol") or not raw_data.get("action") or not raw_data.get("price"):
            logger.warning(f"Invalid webhook payload missing required fields: {raw_data}")
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Missing required fields: symbol, action, price"
            )
        
        # Extract secret for validation
        secret = raw_data.get("secret", "")
        
        # Process the signal through the service layer
        enriched_signal = await signal_service.process_webhook_signal(raw_data, secret)
        
        if not enriched_signal:
            logger.warning("Signal processing failed - invalid secret or malformed data")
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid secret or signal data"
            )
        
        # Signal successfully processed and saved to database
        # In a production environment, you would now broadcast this signal
        # to Telegram subscribers via the bot
        
        logger.info(
            f"Signal processed successfully: ID={enriched_signal.id}, "
            f"Symbol={enriched_signal.symbol}, Action={enriched_signal.action.value}"
        )
        
        return JSONResponse(
            status_code=status.HTTP_200_OK,
            content={
                "status": "success",
                "message": "Signal processed successfully",
                "signal_id": enriched_signal.id,
                "symbol": enriched_signal.symbol,
                "action": enriched_signal.action.value,
                "entry_price": enriched_signal.entry_price,
                "stop_loss": enriched_signal.stop_loss,
                "take_profit_1": enriched_signal.take_profit_1,
                "timestamp": enriched_signal.created_at.isoformat()
            }
        )
    
    except HTTPException:
        raise
    
    except Exception as e:
        logger.error(f"Error processing TradingView webhook: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Internal server error: {str(e)}"
        )


@webhook_router.get("/health")
async def webhook_health_check() -> JSONResponse:
    """
    Health check endpoint for the webhook service.
    
    Used by monitoring systems to verify the webhook endpoint is operational.
    """
    db_healthy = await db_manager.health_check()
    
    return JSONResponse(
        status_code=status.HTTP_200_OK,
        content={
            "status": "healthy" if db_healthy else "degraded",
            "database": "connected" if db_healthy else "disconnected",
            "service": "webhook"
        }
    )


@webhook_router.post("/test")
async def test_webhook(request: Request) -> JSONResponse:
    """
    Test endpoint for validating webhook connectivity.
    
    Accepts any JSON payload and echoes it back.
    Useful for testing TradingView alert configuration.
    """
    try:
        raw_data: Dict[str, Any] = await request.json()
        
        logger.info(f"Test webhook received: {raw_data}")
        
        return JSONResponse(
            status_code=status.HTTP_200_OK,
            content={
                "status": "success",
                "message": "Webhook endpoint is working",
                "received_data": raw_data,
                "timestamp": "2024-01-01T00:00:00Z"
            }
        )
    
    except Exception as e:
        logger.error(f"Test webhook error: {e}")
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={
                "status": "error",
                "message": str(e)
            }
        )
