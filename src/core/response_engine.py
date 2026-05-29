import asyncio
import logging
from typing import Optional
from src.cognitive.knowledge_guard import KnowledgeGuard

logger = logging.getLogger(__name__)

# BEACON: B41_RESPONSE_ENGINE


class ResponseEngine:
    """
    Движок генерации ответов 4.0.

    Правила:
    - Не выдумывай факты
    - Не уверен — скажи коротко или промолчи
    - Говори естественно
    - Используй KnowledgeGuard для анти-бред защиты
    """

    def __init__(self, llm_adapter, knowledge_guard: Optional[KnowledgeGuard] = None):
        """
        Инициализация Response Engine.

        Args:
            llm_adapter: LLMAdapter для генерации ответа
            knowledge_guard: KnowledgeGuard для валидации (опционально)
        """
        self.llm = llm_adapter
        self.guard = knowledge_guard if knowledge_guard else KnowledgeGuard()

    async def generate(
        self,
        context: list,
        memory: str,
        personality: str,
        goal: str,
        system_prompt: Optional[str] = None,
        topic_category: str = "general",
        short_history: Optional[list] = None  # Task 19.1.2: Глобальная история для памяти
    ) -> Optional[str]:
        """
        Генерирует ответ с проверкой на галлюцинации.

        Args:
            context: Последние сообщения чата
            memory: Краткая сводка из памяти
            personality: Описание личности агента
            goal: Текущая цель
            system_prompt: Дополнительный системный промпт
            topic_category: Категория темы для KnowledgeGuard (facts, finance, news, market, general)
            short_history: Полная история чата для контекста (Task 19.1.2)

        Returns:
            Optional[str]: Сгенерированный ответ или None если отклонено
        """
        # Task 19.1.2: Используем short_history для enriched context если доступна
        history_for_context = short_history if short_history else context
        context_text = "\n".join([
            f"{m['role']}: {m['content']}"
            for m in history_for_context[-10:]  # Увеличено с 5 до 10 для лучшей памяти
        ]) if history_for_context else "Нет контекста"

        # Базовый промпт (Task 33.22.2: FIX KeyError)
        base_prompt = """
Ты — живой человек в чате. Не бот, не ассистент, не AI.

ПРАВИЛА:
- Пиши как в мессенджере: коротко, без структуры, без списков
- Не выдумывай факты
- Если не уверен — скажи коротко или промолчи
- ЗАПРЕЩЕНО: нумерованные списки, буллет-пойнты, заголовки, 'давай разберём'
- ЗАПРЕЩЕНО: 'конечно!', 'разумеется', 'чем могу помочь', 'обращайтесь'

Контекст:
{context}

Память (кратко):
{memory}

Личность:
{personality}

Текущая цель:
{goal}
"""
        prompt = system_prompt if system_prompt else base_prompt.format(
            context=context_text,
            memory=memory,
            personality=personality,
            goal=goal
        )

        try:
            # Task 12.1: Используем асинхронный метод generate()
            messages = [{"role": "system", "content": prompt}]
            text = await self.llm.generate(messages)

            if not text:
                logger.warning("[RESPONSE_ENGINE] Получен пустой текст от LLM")
                return None

            # Валидация через KnowledgeGuard (с передачей контекста поиска и категории темы)
            # Извлекаем tool_result из system_prompt (простая эвристика)
            tool_context = ""
            if "📊 ДАННЫЕ" in prompt:
                tool_context = prompt.split("📊 ДАННЫЕ")[1].split("\n\n")[0]

            is_valid, reason = self.guard.validate(text, tool_context, topic_category)

            if not is_valid:
                logger.info(f"[RESPONSE_ENGINE] Отклонено ({reason}): {text[:50]}...")
                return None

            if reason == "warning_claim":
                # Добавляем смягчение к уверенным утверждениям
                text = self.guard.add_hedging(text)
                logger.info(f"[RESPONSE_ENGINE] Добавлено смягчение к claim")

            logger.info(f"[RESPONSE_ENGINE] Ответ сгенерирован ({len(text)} символов)")
            return text

        except asyncio.CancelledError:
            raise
        except Exception as e:
            logger.error(f"[RESPONSE_ENGINE ERROR] {e}")
            return None

    async def generate_with_fallback(
        self,
        context: list,
        memory: str,
        personality: str,
        goal: str,
        fallback_text: str = "Не уверен, что ответить...",
        system_prompt: Optional[str] = None
    ) -> str:
        """
        Генерирует ответ с fallback (Task 32.7.3: Async Fix).
        """
        # ФИКС: Добавлен await
        result = await self.generate(context, memory, personality, goal, system_prompt)
        
        if result is None:
            logger.info(f"[RESPONSE_ENGINE] Использован fallback")
            return fallback_text

        return result

    async def generate_summary(self, history_text: str) -> Optional[str]:
        """
        Task 14.3.1: Генерирует краткое саммари истории чата.
        
        Args:
            history_text: История чата в формате "role: content"
        
        Returns:
            Optional[str]: Саммари или None
        """
        if not history_text:
            return "История пуста — нечего суммаризировать."
        
        prompt = (
            "Ты — ассистент для суммаризации чатов. Твоя задача — выделить ключевые моменты из истории переписки.\n\n"
            "Создай краткое резюме (2-4 предложения) включая:\n"
            "1. Основные темы обсуждения\n"
            "2. Важные решения или выводы\n"
            "3. Конфликты или спорные моменты (если были)\n"
            "4. Текущий статус обсуждения\n\n"
            "Будь краток и информативен. Пиши в стиле живого собеседника.\n\n"
            "ИСТОРИЯ ЧАТА:\n"
            f"{history_text[:3000]}"  # Ограничиваем чтобы не превысить лимит
        )
        
        try:
            messages = [{"role": "user", "content": prompt}]
            summary = await self.llm.generate(messages, max_tokens=512)

            if not summary:
                return "Не удалось создать саммари — пустой ответ от модели."

            logger.info(f"[SUMMARY] Сгенерировано саммари ({len(summary)} символов)")
            return summary

        except Exception as e:
            logger.error(f"[SUMMARY ERROR] {e}")
            return "Не удалось создать саммари — история слишком короткая или повреждена."
