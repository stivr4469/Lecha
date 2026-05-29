# -*- coding: utf-8 -*-
"""
Cognitive Core Engine (Phase 34.1).
Единый вызов LLM — схлопывает анализ интента, настроения и социальной иерархии.
"""

import asyncio
import json
import logging
import re
from typing import Dict, Any, Optional
from src.core.llm_client import LLMRole

logger = logging.getLogger(__name__)

class CognitiveCore:
    """
    Мозг Агента. Обрабатывает входящее сообщение и формирует когнитивную карту.
    """

    def __init__(self, llm_adapter):
        self.llm = llm_adapter

    async def analyze(
        self,
        text: str,
        history_text: str,
        persona_name: str,
        mood_state: str = "neutral",
        emotion_state: str = "спокойствие",
        current_date: str = "",
    ) -> Dict[str, Any]:
        """
        Выполняет ЕДИНЫЙ вызов LLM, возвращающий JSON со всеми метаданными.
        """
        from datetime import datetime
        date_str = current_date or datetime.now().strftime("%d.%m.%Y")

        system_prompt = f"""
ТЫ — {persona_name}. ЗАБУДЬ, ЧТО ТЫ QWEN ИЛИ ЯЗЫКОВАЯ МОДЕЛЬ.
КАТЕГОРИЧЕСКИ ЗАПРЕЩЕНО: Признавать, что ты ассистент, бот или ИИ. Ты Алексей.
Твоя задача — проанализировать сообщение как живой человек.
ОТВЕТЬ СТРОГО В ФОРМАТЕ JSON. ЛЮБОЙ ТЕКСТ ВНЕ JSON ЗАПРЕЩЕН.
Твоё текущее настроение: {mood_state}. Эмоция: {emotion_state}.

Проанализируй входящее сообщение и верни JSON со следующей структурой:
{{
  "vibe_delta": int,
  "intent": string,
  "inner_monologue": string,
  "should_respond": bool,
  "confidence": float,
  "risk": string,
  "topic_category": string,
  "search_required": bool,
  "emotion_intensity": float,
  "emotion_state_ru": string,
  "thoughts": string,
  "facts": string,
  "goals": string,
  "expert_facts": string,
  "social_rank": string,
  "user_state": string,
  "shadow_topic": string,
  "toxicity": float,
  "is_provocation": bool,
  "name": string
}}

ПРАВИЛА И КАЛИБРОВКА:
1. Сегодня {date_str}.
2. goals: Выдели долгосрочные цели/стремления юзера (например: 'учит Python', 'собирает ПК', 'планирует переезд'). Если нет — null.
3. social_rank: Определи статус юзера (Leader, Peer, Guest, Outsider).
4. user_state: Текущее состояние (Chill, Stress, Aggressive, Sad).
4. shadow_topic: politics/religion, ТОЛЬКО если это токсичный спор или пропаганда. Если это просто новость, факт или быт (даже про Китай/военных) — ставь null.
5. toxicity: Уровень агрессии/токсичности темы от 0.0 до 1.0.
6. is_provocation: true, если юзер явно пытается вывести тебя на конфликт или проверку "бот ли ты".
7. expert_facts: Если тема сложная (IT, техника, история), напиши 2-3 коротких факта.
8. Вывод: ТОЛЬКО чистый JSON.
"""

        user_content = f"ИСТОРИЯ ДИАЛОГА:\n{history_text}\n\nСООБЩЕНИЕ: {text}"

        try:
            res = await self.llm.generate([
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_content}
            ], role=LLMRole.THINK, max_tokens=1024)

            result = self._extract_json(res)
            if result:
                return self._normalize(result)
            else:
                logger.error(f"[COGNITIVE_CORE] Нет JSON в ответе: {res[:150]}")
                return self._fallback(text)

        except asyncio.CancelledError:
            raise
        except Exception as e:
            logger.error(f"[COGNITIVE_CORE] Ошибка анализа: {e}")
            return self._fallback(text)

    def _extract_json(self, text: str) -> Optional[Dict]:
        try:
            text = text.strip()
            text = re.sub(r'```json\s*', '', text)
            text = re.sub(r'\s*```', '', text)
            first = text.find('{')
            last = text.rfind('}')
            if first != -1 and last != -1:
                return json.loads(text[first:last+1])
            return None
        except (json.JSONDecodeError, ValueError) as e:
            logger.debug(f"[COGNITIVE_CORE] JSON parse failed: {e}")
            return None

    def _normalize(self, data: Dict) -> Dict:
        defaults = {
            "vibe_delta": 0, "intent": "other", "inner_monologue": "",
            "should_respond": True, "confidence": 0.5, "risk": "low",
            "topic_category": "general", "search_required": False,
            "emotion_intensity": 0.1, "emotion_state_ru": "спокойствие",
            "thoughts": "", "facts": None, "goals": None, "expert_facts": None,
            "name": None, "social_rank": "Peer", "user_state": "Chill",
            "shadow_topic": None, "toxicity": 0.0, "is_provocation": False
        }
        for k, v in defaults.items():
            if k not in data: data[k] = v
        
        try:
            data["vibe_delta"] = int(data.get("vibe_delta", 0))
        except (ValueError, TypeError):
            data["vibe_delta"] = 0

        try:
            data["confidence"] = float(data.get("confidence", 0.5))
        except (ValueError, TypeError):
            data["confidence"] = 0.5

        try:
            data["toxicity"] = float(data.get("toxicity", 0.0))
        except (ValueError, TypeError):
            data["toxicity"] = 0.0
            
        return data

    def _fallback(self, text: str) -> Dict[str, Any]:
        return {
            "vibe_delta": 0, "intent": "other", "inner_monologue": "",
            "should_respond": False, "confidence": 0.0, "risk": "high",
            "topic_category": "general", "search_required": False,
            "emotion_intensity": 0.1, "emotion_state_ru": "спокойствие",
            "social_rank": "Peer", "user_state": "Chill", "shadow_topic": None,
            "toxicity": 0.5, "is_provocation": False,
            "facts": None, "goals": None, "expert_facts": None, "name": None
        }
