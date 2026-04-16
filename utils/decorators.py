"""
Utility decorators for the Trading Signals Bot.

Includes admin-only access control and other common decorators.
"""
from functools import wraps
from typing import Callable, Any

from aiogram.types import Message, CallbackQuery
from config.settings import get_settings
from utils.logger import get_logger

logger = get_logger(__name__)


def admin_only(func: Callable) -> Callable:
    """
    Decorator to restrict handler access to admin users only.
    
    Usage:
        @admin_only
        async def admin_command_handler(message: Message):
            ...
    """
    @wraps(func)
    async def wrapper(message: Message, *args, **kwargs) -> Any:
        settings = get_settings()
        user_id = message.from_user.id
        
        if user_id not in settings.admin_ids:
            logger.warning(f"Unauthorized admin access attempt by user {user_id}")
            await message.answer(
                "❌ هذا الأمر متاح للمشرفين فقط.\n"
                "❌ This command is for administrators only."
            )
            return None
        
        logger.info(f"Admin command executed by user {user_id}")
        return await func(message, *args, **kwargs)
    
    return wrapper


def admin_only_callback(func: Callable) -> Callable:
    """
    Decorator to restrict callback query handlers to admin users only.
    
    Usage:
        @admin_only_callback
        async def admin_callback_handler(callback: CallbackQuery):
            ...
    """
    @wraps(func)
    async def wrapper(callback: CallbackQuery, *args, **kwargs) -> Any:
        settings = get_settings()
        user_id = callback.from_user.id
        
        if user_id not in settings.admin_ids:
            logger.warning(f"Unauthorized admin callback attempt by user {user_id}")
            await callback.answer(
                "❌ هذا الأمر متاح للمشرفين فقط.",
                show_alert=True
            )
            return None
        
        logger.info(f"Admin callback executed by user {user_id}")
        return await func(callback, *args, **kwargs)
    
    return wrapper


def subscribed_only(func: Callable) -> Callable:
    """
    Decorator to restrict handler access to subscribed users only.
    
    This decorator should be used with a database service to check
    subscription status. For simplicity, it assumes all users are
    subscribed unless explicitly unsubscribed.
    
    Usage:
        @subscribed_only
        async def user_command_handler(message: Message, db_service):
            ...
    """
    @wraps(func)
    async def wrapper(message: Message, *args, **kwargs) -> Any:
        # Get database service from kwargs or args
        db_service = kwargs.get("db") or (args[1] if len(args) > 1 else None)
        
        if db_service:
            user_id = message.from_user.id
            user = await db_service.get_user(user_id)
            
            if user and not user.get("is_subscribed", True):
                logger.info(f"Unsubscribed user {user_id} attempted access")
                await message.answer(
                    "⚠️ أنت غير مشترك حالياً.\n"
                    "استخدم /subscribe للاشتراك مرة أخرى.\n\n"
                    "⚠️ You are currently unsubscribed.\n"
                    "Use /subscribe to subscribe again."
                )
                return None
        
        return await func(message, *args, **kwargs)
    
    return wrapper


def rate_limit(max_calls: int = 10, period: int = 60):
    """
    Rate limiting decorator to prevent abuse.
    
    Args:
        max_calls: Maximum number of calls allowed in the period
        period: Time period in seconds
    
    Usage:
        @rate_limit(max_calls=5, period=60)
        async def limited_handler(message: Message):
            ...
    """
    from collections import defaultdict
    import time
    
    call_history = defaultdict(list)
    
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def wrapper(message: Message, *args, **kwargs) -> Any:
            user_id = message.from_user.id
            current_time = time.time()
            
            # Clean old entries
            call_history[user_id] = [
                t for t in call_history[user_id]
                if current_time - t < period
            ]
            
            # Check rate limit
            if len(call_history[user_id]) >= max_calls:
                logger.warning(f"Rate limit exceeded for user {user_id}")
                await message.answer(
                    "⏳ لقد تجاوزت الحد المسموح من المحاولات.\n"
                    f"يرجى الانتظار {period} ثانية.\n\n"
                    "⏳ Rate limit exceeded.\n"
                    f"Please wait {period} seconds."
                )
                return None
            
            # Record this call
            call_history[user_id].append(current_time)
            
            return await func(message, *args, **kwargs)
        
        return wrapper
    return decorator
