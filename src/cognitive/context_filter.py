# -*- coding: utf-8 -*-
import logging
from typing import Dict

logger = logging.getLogger(__name__)

class ContextFilter:
    """
    Фильтр релевантности контекста (Изолирован по чатам).
    # BEACON: B71_CONTEXT_FILTER
    # BEACON: B72_COOLDOWN_TRACKER
    """
    CONTEXT_TRIGGERS = {
        "location": ["где", "куда", "погода", "город", "место", "прогул", "район", "пляж", "море", "испан", "валенс"],
        "date": ["какой день", "дата", "праздник", "выходной", "сегодня", "число"],
    }

    def __init__(self, cooldown_messages: int = 12):
        self.cooldown_messages = cooldown_messages
        # chat_id -> {context_key -> message_count}
        self._last_used: Dict[str, Dict[str, int]] = {}  
        # chat_id -> message_counter
        self._message_counters: Dict[str, int] = {}

    def increment_counter(self, chat_id: str):
        if chat_id not in self._message_counters:
            self._message_counters[chat_id] = 0
        self._message_counters[chat_id] += 1

    def should_use_context(self, chat_id: str, context_key: str, message_text: str) -> bool:
        chat_counter = self._message_counters.get(chat_id, 0)
        if chat_id not in self._last_used:
            self._last_used[chat_id] = {}

        last_used = self._last_used[chat_id].get(context_key, -999)
        diff = chat_counter - last_used

        if diff < self.cooldown_messages:
            return False

        msg_lower = message_text.lower()
        if not any(t in msg_lower for t in self.CONTEXT_TRIGGERS.get(context_key, [])):
            return False

        self._last_used[chat_id][context_key] = chat_counter
        logger.info(f"[CONTEXT_FILTER] {context_key} РАЗРЕШЁН для чата {chat_id}")
        return True

    def check_response_for_context_spam(self, response: str, context_key: str) -> bool:
        context_words = {
            "location": ["валенсия", "валенси", "испания", "испан"],
            "date": ["пасх", "праздник", "воскресень"],
        }
        words = context_words.get(context_key, [])
        if not words: return False

        resp_lower = response.lower()
        return sum(resp_lower.count(w) for w in words) >= 2

    def mark_context_used(self, chat_id: str, context_key: str):
        if chat_id not in self._last_used: self._last_used[chat_id] = {}
        self._last_used[chat_id][context_key] = self._message_counters.get(chat_id, 0)
