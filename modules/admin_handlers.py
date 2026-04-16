"""
Admin handlers module for the Trading Signals Bot.

Contains aiogram routers for admin-only commands:
- /broadcast - Send message to all subscribers
- /stats - View bot statistics
- /health - System health check
- /signals_admin - Admin signal management
"""
from aiogram import Router, F, types
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery

from core.database import db_manager
from utils.logger import get_logger
from utils.decorators import admin_only, rate_limit
from utils.logger import check_system_health

logger = get_logger(__name__)

# Create router for admin handlers
admin_router = Router(name="admin_handlers")


@admin_router.message(Command("broadcast"))
@admin_only
@rate_limit(max_calls=2, period=300)
async def cmd_broadcast(message: Message):
    """
    Handle /broadcast command - Send message to all subscribers.
    
    Usage: Reply to a message with /broadcast to send it to all subscribers.
    """
    # Check if this is a reply to another message
    if not message.reply_to_message:
        await message.answer(
            "❌ استخدام خاطئ!\n\n"
            "❌ Incorrect usage!\n\n"
            "يرجى الرد على رسالة ما ثم كتابة /broadcast لإرسالها للمشتركين.\n"
            "Please reply to a message and then type /broadcast to send it to subscribers."
        )
        return
    
    # Get the message to broadcast
    message_to_send = message.reply_to_message
    
    # Get all subscribed users
    subscribers = await db_manager.get_subscribed_users()
    
    if not subscribers:
        await message.answer("⚠️ لا يوجد مشتركون حاليًا.\n⚠️ No subscribers currently.")
        return
    
    success_count = 0
    failed_count = 0
    
    # Forward or copy the message to all subscribers
    for subscriber in subscribers:
        try:
            telegram_id = subscriber["telegram_id"]
            
            # Skip the admin who sent the broadcast
            if telegram_id == message.from_user.id:
                continue
            
            # Copy message to subscriber
            await message_to_send.copy(chat_id=telegram_id)
            success_count += 1
            
        except Exception as e:
            logger.error(f"Failed to send broadcast to user {subscriber['telegram_id']}: {e}")
            failed_count += 1
    
    # Report results
    report_text = (
        f"📊 نتائج البث | Broadcast Results:\n\n"
        f"✅ نجح: {success_count}\n"
        f"❌ فشل: {failed_count}\n"
        f"📋 المجموع: {len(subscribers)}\n\n"
        f"الرسالة المرسلة:\n"
        f"{message_to_send.text[:200] if message_to_send.text else '[Media/Other content]'}"
    )
    
    await message.answer(report_text)
    
    logger.info(
        f"Broadcast sent by admin {message.from_user.id}: "
        f"{success_count} succeeded, {failed_count} failed"
    )


@admin_router.message(Command("stats"))
@admin_only
@rate_limit(max_calls=5, period=60)
async def cmd_stats(message: Message):
    """Handle /stats command - View bot statistics."""
    # Get statistics from database
    total_users = await db_manager.get_total_users()
    active_subscribers = await db_manager.get_active_subscribers()
    signals_today = await db_manager.get_signals_today()
    recent_signals = await db_manager.get_recent_signals(limit=100)
    
    # Calculate signal stats
    buy_signals = sum(1 for s in recent_signals if s["action"] == "BUY")
    sell_signals = sum(1 for s in recent_signals if s["action"] == "SELL")
    
    stats_text = (
        f"📊 إحصائيات البوت | Bot Statistics\n\n"
        f"👥 المستخدمين | Users:\n"
        f"  • المجموع | Total: {total_users}\n"
        f"  • المشتركون النشطون | Active: {active_subscribers}\n"
        f"  • نسبة التحويل | Conversion: {(active_subscribers/total_users*100) if total_users > 0 else 0:.1f}%\n\n"
        f"📈 الإشارات | Signals:\n"
        f"  • اليوم | Today: {signals_today}\n"
        f"  • آخر 100 إشارة | Last 100: {len(recent_signals)}\n"
        f"  • شراء | Buy: {buy_signals}\n"
        f"  • بيع | Sell: {sell_signals}\n\n"
        f"🤖 حالة البوت | Bot Status: Running\n"
        f"📅 التاريخ | Date: {message.date.strftime('%Y-%m-%d %H:%M')}"
    )
    
    await message.answer(stats_text)
    
    logger.info(f"Admin {message.from_user.id} viewed stats")


@admin_router.message(Command("health"))
@admin_only
@rate_limit(max_calls=10, period=60)
async def cmd_health(message: Message):
    """Handle /health command - System health check."""
    # Get system health
    system_health = check_system_health()
    
    # Get database health
    db_healthy = await db_manager.health_check()
    
    # Build health report
    status_emoji = "✅" if system_health["status"] == "healthy" and db_healthy else "⚠️"
    
    health_text = (
        f"{status_emoji} صحة النظام | System Health\n\n"
        f"🖥️ حالة النظام | System Status: {system_health['status'].upper()}\n\n"
        f"💾 قاعدة البيانات | Database:\n"
        f"  • الحالة | Status: {'✅ Working' if db_healthy else '❌ Error'}\n\n"
        f"📊 موارد النظام | System Resources:\n"
        f"  • الذاكرة | Memory: {system_health.get('process_memory_mb', 'N/A')} MB\n"
        f"  • المعالج | CPU: {system_health.get('process_cpu_percent', 'N/A')}%\n"
        f"  • ذاكرة النظام | System RAM: {system_health.get('system_memory_percent', 'N/A')}%\n"
        f"  • التخزين | Disk: {system_health.get('disk_usage_percent', 'N/A')}%\n\n"
        f"⏱️ وقت التشغيل | Uptime: {system_health.get('uptime_seconds', 0) / 3600:.2f} hours\n\n"
        f"🕐 آخر تحديث | Last Update: {system_health.get('timestamp', 'N/A')}"
    )
    
    await message.answer(health_text)
    
    logger.info(f"Admin {message.from_user.id} performed health check")


@admin_router.message(Command("signals_admin"))
@admin_only
@rate_limit(max_calls=10, period=60)
async def cmd_signals_admin(message: Message):
    """Handle /signals_admin command - Admin view of all signals."""
    # Get recent signals
    signals = await db_manager.get_recent_signals(limit=20)
    
    if not signals:
        await message.answer("📭 لا توجد إشارات.\n📭 No signals available.")
        return
    
    signals_text = f"📊 إدارة الإشارات | Signal Management ({len(signals)} signals):\n\n"
    
    for i, signal in enumerate(signals[:10], 1):
        action_emoji = "📈" if signal["action"] == "BUY" else "📉"
        signals_text += (
            f"{i}. {action_emoji} #{signal['id']} {signal['symbol']}\n"
            f"   Entry: {signal['entry_price']} | SL: {signal['stop_loss']} | TP: {signal['take_profit_1']}\n"
            f"   Risk: {signal['risk_percent']}% | R:R: {signal['reward_ratio']}\n"
            f"   Status: {signal['status']} | TF: {signal['timeframe']}\n\n"
        )
    
    await message.answer(signals_text)
    
    logger.info(f"Admin {message.from_user.id} viewed signals admin")


@admin_router.message(Command("users"))
@admin_only
@rate_limit(max_calls=5, period=60)
async def cmd_users(message: Message):
    """Handle /users command - View list of users."""
    # Get all users (limited for performance)
    subscribers = await db_manager.get_subscribed_users()
    
    if not subscribers:
        await message.answer("📭 لا يوجد مشتركون.\n📭 No subscribers.")
        return
    
    users_text = f"👥 المشتركين | Subscribers ({len(subscribers)}):\n\n"
    
    for i, user in enumerate(subscribers[:20], 1):
        username = user.get("username", "N/A")
        first_name = user.get("first_name", "Unknown")
        users_text += f"{i}. {first_name} (@{username}) - ID: {user['telegram_id']}\n"
    
    if len(subscribers) > 20:
        users_text += f"\n... و {len(subscribers) - 20} مشتركين آخرين\n... and {len(subscribers) - 20} more subscribers"
    
    await message.answer(users_text)
    
    logger.info(f"Admin {message.from_user.id} viewed users list")
