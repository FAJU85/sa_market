"""
User handlers module for the Trading Signals Bot.

Contains aiogram routers for user-facing commands:
- /start - Welcome message and bot introduction
- /subscribe - Subscribe to signals
- /unsubscribe - Unsubscribe from signals
- /signals - View recent signal history
- /help - Help information
"""
from aiogram import Router, F, types
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup

from core.database import db_manager
from core.dtos import SignalHistoryItem, SignalAction, SignalStatus
from utils.logger import get_logger
from utils.decorators import subscribed_only, rate_limit

logger = get_logger(__name__)

# Create router for user handlers
user_router = Router(name="user_handlers")


def create_signal_keyboard() -> InlineKeyboardMarkup:
    """Create inline keyboard for signal actions."""
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📊 View All Signals", callback_data="signals_all")],
        [InlineKeyboardButton(text="🔔 Subscribe", callback_data="subscribe")],
        [InlineKeyboardButton(text="🔕 Unsubscribe", callback_data="unsubscribe")],
    ])
    return keyboard


@user_router.message(Command("start"))
@rate_limit(max_calls=5, period=60)
async def cmd_start(message: Message):
    """Handle /start command - Welcome message and bot introduction."""
    user = message.from_user
    
    # Register or update user in database
    await db_manager.insert_user(
        telegram_id=user.id,
        username=user.username,
        first_name=user.first_name
    )
    
    welcome_text = (
        f"👋 مرحباً {user.first_name or 'عزيزي'}!\n\n"
        f"🤖 Welcome to Tadawul Trend Signals Bot!\n\n"
        f"📈 هذا البوت يقدم إشارات تداول احترافية لأسهم السوق السعودي (تداول)\n"
        f"مدعومة بالذكاء الاصطناعي مع إدارة مخاطر دقيقة.\n\n"
        f"📊 This bot provides professional trading signals for Saudi stocks (Tadawul)\n"
        f"powered by AI with precise risk management.\n\n"
        f"✨ المميزات | Features:\n"
        f"• 🤖 تحليل ذكي بالذكاء الاصطناعي | AI-powered analysis\n"
        f"• 📊 إشارات شراء وبيع | Buy & Sell signals\n"
        f"• 🎯 أهداف ربح ووقف خسارة واضحة | Clear TP & SL levels\n"
        f"• 📱 تحديثات فورية | Real-time updates\n"
        f"• 🇸🇦🇬🇧 ثنائي اللغة | Bilingual (Arabic/English)\n\n"
        f"⚠️ تنبيه هام | Important Disclaimer:\n"
        f"التداول ينطوي على مخاطر عالية. هذه الإشارات لأغراض تعليمية فقط وليست نصيحة مالية.\n"
        f"Trading involves high risk. These signals are for educational purposes only, not financial advice.\n\n"
        f"استخدم الأوامر التالية | Use these commands:\n"
        f"/subscribe - للاشتراك في الإشارات | Subscribe to signals\n"
        f"/signals - لعرض آخر الإشارات | View recent signals\n"
        f"/help - للمساعدة | Help"
    )
    
    await message.answer(
        text=welcome_text,
        reply_markup=create_signal_keyboard()
    )
    
    # Log interaction
    await db_manager.log_interaction(
        telegram_id=user.id,
        command="/start",
        message_id=message.message_id
    )
    
    logger.info(f"User {user.id} started the bot")


@user_router.message(Command("subscribe"))
@rate_limit(max_calls=3, period=60)
async def cmd_subscribe(message: Message):
    """Handle /subscribe command - Subscribe to signals."""
    user = message.from_user
    
    # Update subscription status
    await db_manager.update_subscription(user.id, is_subscribed=True)
    
    response_text = (
        "✅ تم اشتراكك بنجاح في إشارات التداول!\n\n"
        "✅ You have successfully subscribed to trading signals!\n\n"
        "📊 ستصلك الآن جميع الإشارات فور صدورها.\n"
        "📊 You will now receive all signals as they are generated.\n\n"
        "⚠️ تذكير | Reminder:\n"
        f"إدارة المخاطر مهمة! لا تخاطر بأكثر من 1-2% من محفظتك في كل صفقة.\n"
        f"Risk management is crucial! Never risk more than 1-2% of your portfolio per trade."
    )
    
    await message.answer(response_text)
    
    # Log interaction
    await db_manager.log_interaction(
        telegram_id=user.id,
        command="/subscribe",
        message_id=message.message_id
    )
    
    logger.info(f"User {user.id} subscribed")


@user_router.message(Command("unsubscribe"))
@rate_limit(max_calls=3, period=60)
async def cmd_unsubscribe(message: Message):
    """Handle /unsubscribe command - Unsubscribe from signals."""
    user = message.from_user
    
    # Update subscription status
    await db_manager.update_subscription(user.id, is_subscribed=False)
    
    response_text = (
        "❌ تم إلغاء اشتراكك من إشارات التداول.\n\n"
        "❌ You have been unsubscribed from trading signals.\n\n"
        "🔔 يمكنك العودة للاشتراك في أي وقت باستخدام /subscribe\n"
        "🔔 You can resubscribe anytime using /subscribe"
    )
    
    await message.answer(response_text)
    
    # Log interaction
    await db_manager.log_interaction(
        telegram_id=user.id,
        command="/unsubscribe",
        message_id=message.message_id
    )
    
    logger.info(f"User {user.id} unsubscribed")


@user_router.message(Command("signals"))
@subscribed_only
@rate_limit(max_calls=10, period=60)
async def cmd_signals(message: Message):
    """Handle /signals command - View recent signal history."""
    user = message.from_user
    
    # Get recent signals from database
    signals = await db_manager.get_recent_signals(limit=10)
    
    if not signals:
        await message.answer(
            "📭 لا توجد إشارات حديثة.\n\n"
            "📭 No recent signals available.\n\n"
            "سيتم إرسال الإشارات الجديدة فور توفرها.\n"
            "New signals will be sent as they become available."
        )
        return
    
    # Format signals for display
    signals_text = f"📊 آخر الإشارات | Recent Signals ({len(signals)}):\n\n"
    
    for i, signal in enumerate(signals[:5], 1):
        action_emoji = "📈" if signal["action"] == "BUY" else "📉"
        action_ar = "شراء" if signal["action"] == "BUY" else "بيع"
        action_en = "Buy" if signal["action"] == "BUY" else "Sell"
        
        signals_text += (
            f"{i}. {action_emoji} {signal['symbol']} - {action_ar}/{action_en}\n"
            f"   💰 Entry: {signal['entry_price']} SAR\n"
            f"   🛑 SL: {signal['stop_loss']} | 🎯 TP: {signal['take_profit_1']}\n"
            f"   ⏱️ {signal['timeframe']} | 📊 {signal['status']}\n\n"
        )
    
    signals_text += (
        "⚠️ إخلاء مسؤولية:\n"
        "هذه الإشارات لأغراض تعليمية فقط وليست نصيحة مالية.\n"
        "التداول ينطوي على مخاطر عالية.\n\n"
        "⚠️ Disclaimer:\n"
        "These signals are for educational purposes only, not financial advice.\n"
        "Trading involves high risk."
    )
    
    await message.answer(signals_text)
    
    # Log interaction
    await db_manager.log_interaction(
        telegram_id=user.id,
        command="/signals",
        message_id=message.message_id
    )
    
    logger.info(f"User {user.id} viewed signals")


@user_router.message(Command("help"))
@rate_limit(max_calls=5, period=60)
async def cmd_help(message: Message):
    """Handle /help command - Display help information."""
    user = message.from_user
    
    help_text = (
        "❓ المساعدة | Help\n\n"
        "📋 الأوامر المتاحة | Available Commands:\n\n"
        "/start - بدء البوت والتعرف على الميزات\n"
        "       Start the bot and learn about features\n\n"
        "/subscribe - الاشتراك في إشارات التداول\n"
        "           Subscribe to trading signals\n\n"
        "/unsubscribe - إلغاء الاشتراك\n"
        "             Unsubscribe from signals\n\n"
        "/signals - عرض آخر 5 إشارات\n"
        "         View last 5 signals\n\n"
        "/help - عرض هذه الرسالة\n"
        "      Show this help message\n\n"
        "📞 للتواصل | Contact:\n"
        "@TadawulSignalsSupport\n\n"
        "⚠️ إخلاء مسؤولية مهم | Important Disclaimer:\n"
        "جميع الإشارات المقدمة هي لأغراض تعليمية فقط ولا تعتبر نصيحة مالية.\n"
        "سوق الأسهم ينطوي على مخاطر وقد تخسر رأس مالك.\n"
        "Always do your own research and never invest more than you can afford to lose."
    )
    
    await message.answer(help_text)
    
    # Log interaction
    await db_manager.log_interaction(
        telegram_id=user.id,
        command="/help",
        message_id=message.message_id
    )
    
    logger.info(f"User {user.id} requested help")


@user_router.callback_query(F.data == "subscribe")
async def callback_subscribe(callback: CallbackQuery):
    """Handle subscribe button callback."""
    user = callback.from_user
    
    await db_manager.update_subscription(user.id, is_subscribed=True)
    
    await callback.answer("✅ تم الاشتراك بنجاح!", show_alert=True)
    
    logger.info(f"User {user.id} subscribed via callback")


@user_router.callback_query(F.data == "unsubscribe")
async def callback_unsubscribe(callback: CallbackQuery):
    """Handle unsubscribe button callback."""
    user = callback.from_user
    
    await db_manager.update_subscription(user.id, is_subscribed=False)
    
    await callback.answer("❌ تم إلغاء الاشتراك.", show_alert=True)
    
    logger.info(f"User {user.id} unsubscribed via callback")


@user_router.callback_query(F.data == "signals_all")
async def callback_signals_all(callback: CallbackQuery):
    """Handle view all signals callback."""
    # Redirect to /signals command logic
    await callback.answer("📊 جاري تحميل الإشارات...", show_alert=False)
    
    # Send a new message with signals
    signals = await db_manager.get_recent_signals(limit=10)
    
    if not signals:
        await callback.message.answer(
            "📭 لا توجد إشارات حديثة.\n📭 No recent signals available."
        )
        return
    
    signals_text = f"📊 جميع الإشارات | All Signals ({len(signals)}):\n\n"
    
    for signal in signals[:10]:
        action_emoji = "📈" if signal["action"] == "BUY" else "📉"
        signals_text += (
            f"{action_emoji} {signal['symbol']} @ {signal['entry_price']} SAR | "
            f"SL: {signal['stop_loss']} | TP: {signal['take_profit_1']}\n"
        )
    
    await callback.message.answer(signals_text)
    
    logger.info(f"User {callback.from_user.id} viewed all signals via callback")
