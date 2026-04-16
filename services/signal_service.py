"""
Signal processing service - the "Brain" of the application.

Handles TradingView signal validation, Qwen AI enrichment, risk calculations,
and signal formatting. This layer is completely unaware of Telegram and FastAPI.
"""
import json
from typing import Optional, Dict, Any
from datetime import datetime

from openai import AsyncOpenAI

from config.settings import get_settings
from core.dtos import RawSignal, EnrichedSignal, SignalAction, SignalStatus, TimeFrame
from core.circuit_breaker import qwen_circuit_breaker, CircuitOpenError
from core.database import db_manager
from utils.logger import get_logger

logger = get_logger(__name__)


class SignalProcessingService:
    """
    Core business logic for processing trading signals.
    
    Responsibilities:
    - Validate incoming TradingView signals
    - Call Qwen AI for analysis and bilingual content generation
    - Calculate risk management levels (Stop Loss, Take Profit)
    - Enrich signals with AI insights
    - Persist signals to database
    """
    
    def __init__(self):
        self.settings = get_settings()
        self.qwen_client = AsyncOpenAI(
            api_key=self.settings.qwen_api_key,
            base_url=self.settings.qwen_api_base
        )
    
    async def validate_signal(self, raw_data: Dict[str, Any]) -> Optional[RawSignal]:
        """
        Validate and parse incoming TradingView webhook payload.
        
        Args:
            raw_data: Raw JSON payload from TradingView
        
        Returns:
            Validated RawSignal or None if invalid
        """
        try:
            # Check required fields
            required_fields = ["symbol", "action", "price"]
            for field in required_fields:
                if field not in raw_data:
                    logger.warning(f"Missing required field: {field}")
                    return None
            
            # Validate action
            action = raw_data.get("action", "").upper()
            if action not in ["BUY", "SELL"]:
                logger.warning(f"Invalid action: {action}")
                return None
            
            # Validate price
            try:
                price = float(raw_data.get("price", 0))
                if price <= 0:
                    logger.warning(f"Invalid price: {price}")
                    return None
            except (ValueError, TypeError):
                logger.warning(f"Price is not a valid number: {raw_data.get('price')}")
                return None
            
            # Parse into RawSignal DTO
            raw_signal = RawSignal.from_dict(raw_data)
            logger.info(f"Validated signal: {raw_signal.symbol} {raw_signal.action.value}")
            
            return raw_signal
        
        except Exception as e:
            logger.error(f"Signal validation failed: {e}")
            return None
    
    async def enrich_with_ai(
        self,
        raw_signal: RawSignal,
        use_fallback: bool = True
    ) -> EnrichedSignal:
        """
        Enrich a raw signal with AI analysis, risk calculations, and bilingual content.
        
        Args:
            raw_signal: Validated raw signal from TradingView
            use_fallback: Use fallback analysis if AI service is unavailable
        
        Returns:
            EnrichedSignal with AI analysis and risk levels
        """
        try:
            # Build the prompt for Qwen AI
            prompt = self._build_ai_prompt(raw_signal)
            
            # Call Qwen AI with circuit breaker protection
            ai_response = await self._call_qwen_ai(prompt, use_fallback)
            
            # Parse AI response
            ai_data = self._parse_ai_response(ai_response, raw_signal)
            
            # Create enriched signal
            enriched = EnrichedSignal(
                symbol=raw_signal.symbol,
                action=raw_signal.action,
                entry_price=raw_signal.price,
                stop_loss=ai_data["stop_loss"],
                take_profit_1=ai_data["take_profit_1"],
                take_profit_2=ai_data["take_profit_2"],
                risk_percent=ai_data["risk_percent"],
                reward_ratio=ai_data["reward_ratio"],
                timeframe=raw_signal.timeframe,
                reason=raw_signal.reason,
                ai_analysis_ar=ai_data["analysis_ar"],
                ai_analysis_en=ai_data["analysis_en"],
                status=SignalStatus.ACTIVE
            )
            
            logger.info(
                f"Signal enriched: {enriched.symbol} | SL: {enriched.stop_loss} | "
                f"TP1: {enriched.take_profit_1} | TP2: {enriched.take_profit_2}"
            )
            
            return enriched
        
        except Exception as e:
            logger.error(f"AI enrichment failed: {e}")
            
            # Return fallback signal with basic risk calculations
            return self._create_fallback_signal(raw_signal)
    
    def _build_ai_prompt(self, raw_signal: RawSignal) -> str:
        """Build the prompt for Qwen AI analysis."""
        
        action_text = "شراء" if raw_signal.action == SignalAction.BUY else "بيع"
        action_emoji = "📈" if raw_signal.action == SignalAction.BUY else "📉"
        
        prompt = f"""
أنت محلل مالي خبير متخصص في سوق الأسهم السعودية (تداول). قم بتحليل إشارة التداول التالية وقدم توصية احترافية باللغتين العربية والإنجليزية.

📊 تفاصيل الإشارة:
{action_emoji} الإجراء: {action_text} ({raw_signal.action.value})
🏷️ الرمز: {raw_signal.symbol}
💰 سعر الدخول: {raw_signal.price} SAR
⏱️ الإطار الزمني: {raw_signal.timeframe.value}
📝 السبب: {raw_signal.reason}

المطلوب منك:
1. تحليل فني موجز للسهم بناءً على الإشارة
2. تحديد مستويات وقف الخسارة وجني الأرباح بدقة (بنسب مئوية)
3. تقديم نصيحة إدارة المخاطر (لا تخاطر بأكثر من 1-2% من محفظتك)
4. كتابة التحليل بالعربية والإنجليزية بشكل منفصل

استجب بصيغة JSON فقط بدون أي نص إضافي، وفق الهيكل التالي:
{{
    "stop_loss": <رقم - سعر وقف الخسارة>,
    "take_profit_1": <رقم - هدف الربح الأول>,
    "take_profit_2": <رقم - هدف الربح الثاني>,
    "risk_percent": <رقم - نسبة المخاطرة الموصى بها 1.0-2.0>,
    "reward_ratio": <رقم - نسبة العائد للمخاطرة، يجب أن تكون 2.0 أو أعلى>,
    "analysis_ar": "<نص عربي - التحليل والتوصية>",
    "analysis_en": "<English text - Analysis and recommendation>"
}}

تأكد من:
- وقف الخسارة يجب أن يكون منطقياً (2-5% تحت السعر للشراء، فوقه للبيع)
- نسبة العائد للمخاطرة يجب أن تكون 1:2 على الأقل
- التحليل должен يكون مهنياً وواضحاً
"""
        
        return prompt.strip()
    
    async def _call_qwen_ai(self, prompt: str, use_fallback: bool = True) -> str:
        """Call Qwen AI API with circuit breaker protection."""
        
        async def make_request():
            response = await self.qwen_client.chat.completions.create(
                model=self.settings.qwen_model,
                messages=[
                    {
                        "role": "system",
                        "content": "You are a professional financial analyst specializing in Saudi stock market (Tadawul). Always respond in valid JSON format."
                    },
                    {
                        "role": "user",
                        "content": prompt
                    }
                ],
                temperature=0.7,
                max_tokens=1000,
                response_format={"type": "json_object"}
            )
            return response.choices[0].message.content
        
        def fallback_response():
            # Fallback JSON response when AI is unavailable
            return json.dumps({
                "stop_loss": 0,
                "take_profit_1": 0,
                "take_profit_2": 0,
                "risk_percent": 1.0,
                "reward_ratio": 2.0,
                "analysis_ar": "تحليل غير متاح حالياً. يرجى اتباع إدارة المخاطر المناسبة.",
                "analysis_en": "Analysis temporarily unavailable. Please follow proper risk management."
            })
        
        try:
            result = await qwen_circuit_breaker.execute(
                make_request,
                fallback=fallback_response if use_fallback else None
            )
            return result
        
        except CircuitOpenError:
            logger.warning("Qwen AI circuit is OPEN, using fallback")
            return fallback_response()
    
    def _parse_ai_response(self, response: str, raw_signal: RawSignal) -> Dict[str, Any]:
        """Parse AI response and extract signal data."""
        try:
            ai_data = json.loads(response)
            
            # Validate and calculate missing values
            stop_loss = float(ai_data.get("stop_loss", 0))
            take_profit_1 = float(ai_data.get("take_profit_1", 0))
            take_profit_2 = float(ai_data.get("take_profit_2", 0))
            risk_percent = float(ai_data.get("risk_percent", 1.0))
            reward_ratio = float(ai_data.get("reward_ratio", 2.0))
            
            # If AI didn't provide valid levels, calculate them
            if stop_loss <= 0 or take_profit_1 <= 0:
                stop_loss, take_profit_1, take_profit_2 = self._calculate_risk_levels(
                    raw_signal.price,
                    raw_signal.action
                )
            
            # Ensure risk percent is within bounds
            risk_percent = max(0.5, min(2.0, risk_percent))
            
            # Ensure minimum reward ratio
            reward_ratio = max(2.0, reward_ratio)
            
            return {
                "stop_loss": stop_loss,
                "take_profit_1": take_profit_1,
                "take_profit_2": take_profit_2,
                "risk_percent": risk_percent,
                "reward_ratio": reward_ratio,
                "analysis_ar": ai_data.get("analysis_ar", ""),
                "analysis_en": ai_data.get("analysis_en", "")
            }
        
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse AI response JSON: {e}")
            raise
    
    def _calculate_risk_levels(
        self,
        price: float,
        action: SignalAction
    ) -> tuple:
        """
        Calculate Stop Loss and Take Profit levels based on price and action.
        
        Uses standard risk management principles:
        - Stop Loss: 3% away from entry
        - Take Profit 1: 6% away (1:2 ratio)
        - Take Profit 2: 9% away (1:3 ratio)
        """
        if action == SignalAction.BUY:
            stop_loss = price * 0.97  # 3% below
            take_profit_1 = price * 1.06  # 6% above
            take_profit_2 = price * 1.09  # 9% above
        else:  # SELL
            stop_loss = price * 1.03  # 3% above
            take_profit_1 = price * 0.94  # 6% below
            take_profit_2 = price * 0.91  # 9% below
        
        return round(stop_loss, 2), round(take_profit_1, 2), round(take_profit_2, 2)
    
    def _create_fallback_signal(self, raw_signal: RawSignal) -> EnrichedSignal:
        """Create a signal with basic risk calculations when AI is unavailable."""
        
        stop_loss, tp1, tp2 = self._calculate_risk_levels(
            raw_signal.price,
            raw_signal.action
        )
        
        action_word = "Buy" if raw_signal.action == SignalAction.BUY else "Sell"
        
        return EnrichedSignal(
            symbol=raw_signal.symbol,
            action=raw_signal.action,
            entry_price=raw_signal.price,
            stop_loss=stop_loss,
            take_profit_1=tp1,
            take_profit_2=tp2,
            risk_percent=1.0,
            reward_ratio=2.0,
            timeframe=raw_signal.timeframe,
            reason=raw_signal.reason,
            ai_analysis_ar=f"إشارة {action_word} على {raw_signal.symbol}. يرجى اتباع إدارة المخاطر.",
            ai_analysis_en=f"{action_word} signal on {raw_signal.symbol}. Follow proper risk management.",
            status=SignalStatus.ACTIVE
        )
    
    async def save_signal(self, enriched_signal: EnrichedSignal) -> int:
        """
        Save enriched signal to database.
        
        Args:
            enriched_signal: The signal to persist
        
        Returns:
            Database ID of the saved signal
        """
        signal_data = {
            "symbol": enriched_signal.symbol,
            "action": enriched_signal.action.value,
            "entry_price": enriched_signal.entry_price,
            "stop_loss": enriched_signal.stop_loss,
            "take_profit_1": enriched_signal.take_profit_1,
            "take_profit_2": enriched_signal.take_profit_2,
            "risk_percent": enriched_signal.risk_percent,
            "reward_ratio": enriched_signal.reward_ratio,
            "timeframe": enriched_signal.timeframe.value,
            "reason": enriched_signal.reason,
            "ai_analysis_ar": enriched_signal.ai_analysis_ar,
            "ai_analysis_en": enriched_signal.ai_analysis_en,
            "status": enriched_signal.status.value
        }
        
        signal_id = await db_manager.insert_signal(signal_data)
        logger.info(f"Signal saved to database with ID: {signal_id}")
        
        return signal_id
    
    async def process_webhook_signal(
        self,
        raw_data: Dict[str, Any],
        secret: str
    ) -> Optional[EnrichedSignal]:
        """
        Full pipeline: validate, enrich, and save a signal from TradingView webhook.
        
        Args:
            raw_data: Raw webhook payload
            secret: Secret token for validation
        
        Returns:
            EnrichedSignal if successful, None otherwise
        """
        # Validate secret
        if secret != self.settings.tradingview_secret:
            logger.warning(f"Invalid webhook secret received")
            return None
        
        # Validate signal
        raw_signal = await self.validate_signal(raw_data)
        if not raw_signal:
            return None
        
        # Enrich with AI
        enriched_signal = await self.enrich_with_ai(raw_signal)
        
        # Save to database
        signal_id = await self.save_signal(enriched_signal)
        
        # Update signal with ID
        enriched_signal = EnrichedSignal(
            id=signal_id,
            symbol=enriched_signal.symbol,
            action=enriched_signal.action,
            entry_price=enriched_signal.entry_price,
            stop_loss=enriched_signal.stop_loss,
            take_profit_1=enriched_signal.take_profit_1,
            take_profit_2=enriched_signal.take_profit_2,
            risk_percent=enriched_signal.risk_percent,
            reward_ratio=enriched_signal.reward_ratio,
            timeframe=enriched_signal.timeframe,
            reason=enriched_signal.reason,
            ai_analysis_ar=enriched_signal.ai_analysis_ar,
            ai_analysis_en=enriched_signal.ai_analysis_en,
            status=enriched_signal.status,
            created_at=enriched_signal.created_at
        )
        
        return enriched_signal


# Global service instance
signal_service = SignalProcessingService()
