import logging
import random
import re
from typing import Tuple, Optional
from enum import Enum

logger = logging.getLogger(__name__)

# BEACON: B40_KNOWLEDGE_GUARD
# BEACON: B55_KNOWLEDGE_GUARD_V2


class GuardMode(Enum):
    """
    Task 15.2: Режимы работы KnowledgeGuard.
    
    STRICT — для фактов, финансов, новостей. Любая неуверенность = блокировка.
    CASUAL — для обычных разговоров, мнений, шуток. Мягкая проверка.
    """
    STRICT = "strict"
    CASUAL = "casual"


class KnowledgeGuard:
    """
    Слой защиты от галлюцинаций и бреда (Knowledge vs Assumption).

    Блокирует или смягчает утверждения, которые не подтверждены данными поиска.
    Специальная защита от финансовых галлюцинаций (цены, уровни).
    
    Task 15.2: Добавлены режимы STRICT/CASUAL для гибкой проверки.
    """

    def __init__(self):
        """Инициализация KnowledgeGuard с режимом по умолчанию."""
        self.mode = GuardMode.CASUAL  # По умолчанию мягкий режим

    def validate(self, text: str, tool_context: str = "", topic_category: str = "general") -> Tuple[bool, str]:
        """
        Проверяет текст на галлюцинации и уверенные ложные утверждения.
        
        Task 15.2: Авто-переключение режима на основе topic_category.
        
        Args:
            text: Текст ответа
            tool_context: Контекст из инструментов поиска
            topic_category: Категория темы (facts, finance, news, market, sports, general)
        
        Returns:
            Tuple[bool, str]: (пройдена ли проверка, причина)
        """
        if not text:
            return True, "ok"
        
        # Task 15.2.3: Авто-переключение режима (локальная переменная, не мутируем self.mode)
        strict_topics = ["facts", "finance", "news", "market"]
        effective_mode = GuardMode.STRICT if topic_category in strict_topics else GuardMode.CASUAL

        logger.debug(f"[KNOWLEDGE_GUARD] Режим: {effective_mode.value} (topic={topic_category})")

        # Patch 5: Проверка на запрет уверенных утверждений
        if not self.strict_filter(text, effective_mode):
            logger.warning(f"[KNOWLEDGE_GUARD] Блокировка уверенного утверждения: {text[:50]}...")
            return False, "overconfident"

        text_lower = text.lower()
        tool_lower = tool_context.lower() if tool_context else ""

        # Task 15.2.2: STRICT-режим — мгновенная блокировка при неуверенности
        if effective_mode == GuardMode.STRICT:
            strict_result = self._strict_mode_check(text, text_lower, tool_lower, topic_category)
            if not strict_result[0]:
                return strict_result

        # 1. Защита от финансовых галлюцинаций (Цены, уровни, $)
        # Если в тексте есть цифры с $, но их нет в контексте поиска — это бан.
        financial_patterns = [r"\d+\.\d+\$", r"\d+\$", r"уровень \d+", r"цель \d+"]
        for pattern in financial_patterns:
            matches = re.findall(pattern, text_lower)
            for match in matches:
                # Проверяем, есть ли эта цифра в результатах поиска
                if tool_lower.find(match.replace("$", "")) == -1:
                    logger.warning(f"[KNOWLEDGE_GUARD] Блокировка галлюцинации: {match}")
                    return False, "financial_hallucination"

        # 2. Проверка на соответствие погодных данных и локации
        weather_keywords = ["погод", "градус", "температ", "дожд", "снег", "солн"]
        if any(w in text_lower for w in weather_keywords) and tool_lower:
            # Проверка на цифры (если в поиске есть цифры, а в ответе нет)
            if any(char.isdigit() for char in tool_lower) and not any(char.isdigit() for char in text_lower):
                # Исключаем простые ответы типа "не знаю"
                if len(text) > 40:
                    logger.warning("[KNOWLEDGE_GUARD] Бот говорит о погоде без цифр, хотя в поиске они есть.")
                    return False, "missing_weather_data"

            # Проверка на подмену локации (простая эвристика)
            # Если в поиске есть "Москва", а в ответе "Питер" и нет "Москва" - это подозрительно
            cities = ["москва", "питер", "санкт-петербург", "лондон", "париж", "нью-йорк", "токио", "дубай"]
            for city in cities:
                if city in tool_lower and city not in text_lower:
                    # Если бот упомянул ДРУГОЙ город из списка
                    other_cities = [c for c in cities if c != city]
                    if any(oc in text_lower for oc in other_cities):
                        logger.warning(f"[KNOWLEDGE_GUARD] Бот подменил локацию с {city} на другую.")
                        return False, "location_mismatch"

        # 3. Проверка на стоп-фразы самоидентификации ИИ
        hallucination_markers = [
            "я как искусственный интеллект",
            "мои алгоритмы",
            "база данных на 2021 год",
            "как языковая модель"
        ]

        for marker in hallucination_markers:
            if marker in text_lower:
                return False, "ai_self_identification"

        # 4. Детекция чрезмерной уверенности без источников
        strong_claims = ["точно", "безусловно", "гарантирую", "100%", "железно"]
        for claim in strong_claims:
            if f" {claim} " in f" {text_lower} " and len(tool_lower) < 50:
                return True, "warning_claim"

        return True, "ok"

    def _strict_mode_check(self, text: str, text_lower: str, tool_lower: str, topic_category: str) -> Tuple[bool, str]:
        """
        Task 15.2.2: Проверка в STRICT-режиме.
        Task 30.4.1: Если tool_context пуст — разрешаем внутренние знания без блокировки.
        """
        # Task 30.4.1: Если поиск не вызывался (tool_context пуст) — разрешаем модели использовать свои знания
        if not tool_lower or len(tool_lower.strip()) < 10:
            logger.debug(f"[KNOWLEDGE_GUARD STRICT] tool_context пуст — пропускаю strict_number_mismatch")
            # Пропускаем проверку цифр, но остальные проверки остаются
            # Только проверяем на самоуверенность в фактах
            pass
        else:
            # 1. Проверка цифр: если в тексте есть цифры, они ДОЛЖНЫ быть в tool_context
            numbers_in_text = re.findall(r'\d+(?:[.,]\d+)?%?', text_lower)
            for num in numbers_in_text:
                # Игнорируем годы и проценты в общих фразах
                if len(num) <= 2 and num.isdigit():
                    continue
                if tool_lower and num.replace(',', '.') not in tool_lower:
                    logger.warning(f"[KNOWLEDGE_GUARD STRICT] Цифра '{num}' не найдена в контексте поиска")
                    return False, "strict_number_mismatch"

            # 2. Проверка локаций: если тема finance/market — локация должна совпадать
            if topic_category in ["finance", "market"]:
                location_patterns = [
                    r"в\s+(\w+(?:-\w+)?)",  # "в Москве", "в Лондоне"
                    r"на\s+(\w+(?:-\w+)?)",  # "на бирже"
                ]
                for pattern in location_patterns:
                    matches = re.findall(pattern, text_lower)
                    for match in matches:
                        if match not in tool_lower and len(match) > 3:
                            logger.warning(f"[KNOWLEDGE_GUARD STRICT] Локация '{match}' не найдена в контексте")
                            return False, "strict_location_mismatch"

        # 3. Проверка на неуверенные формулировки в STRICT-режиме
        # Если бот говорит о фактах, но использует "возможно", "кажется" — это подозрительно
        uncertainty_markers = ["возможно", "кажется", "наверное", "может быть", "предположительно"]
        has_uncertainty = any(m in text_lower for m in uncertainty_markers)
        has_factual_claim = any(char.isdigit() for char in text_lower) or len(tool_lower) > 100
        
        if has_uncertainty and has_factual_claim:
            logger.warning(f"[KNOWLEDGE_GUARD STRICT] Неуверенность в фактах: {text[:50]}...")
            return False, "strict_uncertainty"
        
        # 4. Детектор "Правдоподобной лжи" (Plausible Lie Catcher)
        # СМЯГЧЕНИЕ (Task 33.5.2): Для общей категории не блокируем за "умные фразы"
        if topic_category == "general":
            return True, "ok"

        if not tool_lower or len(tool_lower.strip()) < 15:
            smart_bs_markers = [
                "обычно", "согласно статистике", "как правило", 
                "известно, что", "стандартно", "в большинстве случаев",
                "в теории", "считается, что"
            ]
            if any(marker in text_lower for marker in smart_bs_markers):
                logger.warning(f"[KNOWLEDGE_GUARD STRICT] Блокировка умной лжи без пруфов: {text[:60]}...")
                return False, "plausible_lie"

        # Все проверки пройдены
        return True, "ok"

    def strict_filter(self, text: str, effective_mode: "GuardMode | None" = None) -> bool:
        """
        Patch 5 + Task 22.2: Запрет уверенных утверждений.

        Проверяет текст на запрещённые фразы чрезмерной уверенности.
        Task 22.2.1: Если mode == CASUAL, фильтр НЕ блокирует слова "точно", "100%".
        Task 22.2.2: Алексей — уверенный аналитик для market (мнения), но не finance (пруфы).
        """
        mode = effective_mode if effective_mode is not None else self.mode
        # Task 22.2.1: CASUAL режим не блокирует уверенные слова
        if mode == GuardMode.CASUAL:
            return True  # Разрешаем всё в разговорном режиме

        # В STRICT-режиме оставляем только критичные блокировки
        forbidden = [
            "гарантированно",
            "без сомнений",
            "абсолютно точно",
            "железно"
        ]
        # Task 22.2.2: Убрали "это точно" и "100%" — Алексей может быть уверен как аналитик

        text_lower = text.lower()

        for f in forbidden:
            if f in text_lower:
                return False

        return True

    def add_hedging(self, text: str) -> str:
        """Добавляет смягчающие фразы к утверждениям."""
        if not text:
            return text

        # Если текст уже начинается с хеджирования, не добавляем
        prefixes = ["судя по всему", "насколько я знаю", "вероятно", "похоже"]
        for p in prefixes:
            if text.lower().startswith(p):
                return text

        hedging_phrases = [
            "Насколько я знаю, ",
            "По имеющимся данным, ",
            "Вероятно, "
        ]
        return random.choice(hedging_phrases) + text[0].lower() + text[1:]

    def set_mode(self, mode: GuardMode) -> None:
        """
        Task 15.2: Ручное переключение режима.
        
        Args:
            mode: GuardMode.STRICT или GuardMode.CASUAL
        """
        self.mode = mode
        logger.info(f"[KNOWLEDGE_GUARD] Режим переключен на {mode.value}")
