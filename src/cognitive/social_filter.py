# -*- coding: utf-8 -*-
"""
Social Filter (Task 33.3): Проверка на фразы-паразиты и «стелс-режим».

Блокирует:
- «Кстати, в Валенсии...»
- «Как в Валенсии обычно...»
- Любые навязчивые повторы контекста (город, хобби)
- Ответы, которые звучат неестественно-повторяюще
"""

import re
import logging
from typing import Set

logger = logging.getLogger(__name__)

# BEACON: B73_SOCIAL_FILTER
# BEACON: B74_STEALTH_MODE


class SocialFilter:
    """
    Фильтр «человечности» ответов.
    """

    # Фразы-паразиты, которые выдают «ботовость»
    PARASITE_PHRASES = [
        r"кстати,\s*(в|про|насчет)\s*валенс",
        r"как\s*(в|правило)\s*валенс",
        r"обычно\s*(в|тут)\s*валенс",
        r"здесь\s*в\s*валенс",
        r"к\s*слову,\s*(в|про)\s*валенс",
        r"между\s*прочим,\s*валенс",
        r"надо\s*сказать,\s*что\s*в\s*валенс",
        r"кстати\s*говоря",
    ]

    # Слова-маркеры «ботообразного» стиля
    # Task 33.25.4: Social Filter Upgrade — расширенные бот-клише
    BOT_STYLE_MARKERS = [
        "я как ии",
        "как языковая модель",
        "я — программа",
        "я не человек",
        "мои алгоритмы",
        "твоя задача",
        "пользователь просит",
        "нужно ответить",
        "в роли алексея",
        "в открытом доступе нет",
        "судя по имеющейся",
        "согласно имеющимся",
        "я не могу притворяться",
        "qwen",
        "ассистент",
        "не могу выполнить",
        "как искусственный интеллект",
        # Task 33.25.4: Новые бот-клише
        "конечно!",
        "разумеется",
        "я могу помочь",
        "чем могу помочь",
        "буду рад помочь",
        "обращайтесь",
        "задавайте любые вопросы",
        "как модель",
        "я обучен",
        "я запрограммирован",
    ]

    def __init__(self):
        self._compiled_patterns = [
            re.compile(p, re.IGNORECASE) for p in self.PARASITE_PHRASES
        ]

    def evaluate_shadow_risk(self, analysis: dict) -> bool:
        """
        Task 34.3: Интеллектуальная оценка риска 'Shadow Topic'.
        
        Returns:
            True, если тему НУЖНО сбросить (высокий риск).
            False, если тему можно обсуждать (быт, факты).
        """
        shadow_topic = analysis.get("shadow_topic")
        toxicity = analysis.get("toxicity", 0.0)
        is_provocation = analysis.get("is_provocation", False)
        
        # Если темы нет в списке 'теневых' — риск нулевой
        if not shadow_topic:
            return False
            
        # 1. Жесткий сброс при высокой токсичности (> 0.7)
        if toxicity > 0.7:
            logger.warning(f"[SOCIAL_FILTER] Сброс темы '{shadow_topic}': высокая токсичность {toxicity}")
            return True
            
        # 2. Сброс при явной провокации (даже при низкой токсичности)
        if is_provocation:
            logger.warning(f"[SOCIAL_FILTER] Сброс темы '{shadow_topic}': обнаружена провокация")
            return True
            
        # 3. Если токсичность низкая и это не провокация — разрешаем обсуждение
        logger.info(f"[SOCIAL_FILTER] Тема '{shadow_topic}' разрешена: токсичность {toxicity}")
        return False

    def check_response(self, response: str) -> tuple:
        """
        Проверяет ответ на «ботовость» и фразы-паразиты.

        Returns:
            (is_clean: bool, reason: str)
        """
        if not response:
            return True, "ok"

        resp_lower = response.lower()

        # 1. Проверка фраз-паразитов
        for pattern in self._compiled_patterns:
            match = pattern.search(resp_lower)
            if match:
                logger.warning(f"[SOCIAL_FILTER] Фраза-паразит: '{match.group()}'")
                return False, f"parasite_phrase: {match.group()}"

        # 2. Проверка на бот-стиль
        for marker in self.BOT_STYLE_MARKERS:
            if marker in resp_lower:
                logger.warning(f"[SOCIAL_FILTER] Бот-маркер: '{marker}'")
                return False, f"bot_style: {marker}"

        return True, "ok"

    def clean_parasites(self, text: str) -> str:
        """
        Удаляет фразы-паразиты из текста (мягкая очистка).
        """
        for pattern in self._compiled_patterns:
            text = pattern.sub("", text)
        # Убираем двойные пробелы и висячие запятые
        text = re.sub(r'\s{2,}', ' ', text).strip()
        text = re.sub(r',\s*,', ',', text)
        text = re.sub(r'\.\s*\.', '.', text)
        return text
