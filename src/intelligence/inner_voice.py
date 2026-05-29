from typing import Optional, List, Dict, Any
from src.core.llm_client import LLMAdapter, LLMRole
import json
import re
import logging

logger = logging.getLogger(__name__)


class InnerDialogue:
    """
    Модуль внутреннего диалога агента (Task 12.1: Async).

    Анализирует контекст диалога с учётом:
    - Убеждений и идентичности агента
    - Эмоционального фона сообщения
    - Истории взаимодействий

    Возвращает структурированное JSON-рассуждение по 4 осям:
    1. Логика (что говорит пользователь)
    2. Эмоции (что чувствует пользователь)
    3. Социальность (контекст общения)
    4. Намерение (что хочет пользователь)
    """

    def __init__(self, adapter: LLMAdapter):
        self.adapter = adapter

    async def think(self,
              context: List[Dict],
              identity_info: str,
              emotional_context: Optional[str] = None,
              user_profile: Optional[Dict] = None) -> Dict[str, Any]:
        # BEACON: B22_INNER_REASONING_OPTIONS
        """
        Генерирует структурированное JSON-рассуждение агента (ASYNC).

        Args:
            context: Список сообщений диалога
            identity_info: Информация об убеждениях агента
            emotional_context: Эмоциональный контекст от EmotionEngine
            user_profile: Профиль пользователя (vibe_score, notes)

        Returns:
            dict: Структурированное рассуждение по 4 осям
        """
        # Формируем системный промпт
        system_content = (
            "Ты — внутренний голос автономного социального агента.\n"
            "Твоя задача — проанализировать диалог и выдать СТРОГО JSON по следующей схеме:\n\n"
            "{\n"
            '  "logic": "Что говорит пользователь? Краткий пересказ сути (1-2 предложения)",\n'
            '  "emotion": "Что чувствует пользователь? (радость, гнев, грусть, нейтрально и т.д.)",\n'
            '  "social": "Социальный контекст: формальное/неформальное общение, знакомы ли, есть ли история",\n'
            '  "intention": "Что хочет пользователь? (получить информацию, поддержку, просто поболтать)",\n'
            '  "response_tone": "Рекомендуемый тон ответа (дружеский, сдержанный, поддерживающий)",\n'
            '  "should_respond": true/false,\n'
            '  "confidence": 0.0-1.0 (уверенность в анализе),\n'
            '  "options": [\n'
            '    {"strategy": "краткий ответ", "rationale": "почему этот вариант"},\n'
            '    {"strategy": "развернутый ответ", "rationale": "почему этот вариант"},\n'
            '    {"strategy": "вопрос в ответ", "rationale": "почему этот вариант"}\n'
            '  ],\n'
            '  "chosen": "название выбранной стратегии из options"\n'
            "}\n\n"
            "ОТВЕЧАЙ ТОЛЬКО JSON. Без markdown, без пояснений.\n\n"
            f"Твои убеждения: {identity_info}.\n"
        )

        if emotional_context:
            system_content += f"Эмоциональный фон: {emotional_context}.\n"

        if user_profile:
            vibe = user_profile.get('vibe_score', 0)
            notes = user_profile.get('notes', '')
            system_content += f"Отношение к пользователю: vibe_score={vibe}.\n"
            if notes:
                system_content += f"Заметки о пользователе: {notes}.\n"

        # Формируем контекст из последних сообщений
        context_text = "\n".join([
            f"{m['role']}: {m['content']}"
            for m in context[-7:]  # Последние 7 сообщений для анализа
        ])

        messages = [
            {"role": "system", "content": system_content},
            {"role": "user", "content": f"Диалог:\n{context_text}"}
        ]

        # Получаем ответ от LLM с ролью THINK (Task 12.1: Async)
        raw_response = await self.adapter.generate(messages, role=LLMRole.THINK)

        # Парсим JSON
        return self._parse_json_response(raw_response)

    def _parse_json_response(self, raw_text: str) -> Dict[str, Any]:
        """
        Извлекает JSON из ответа LLM.
        
        Task 10.2.3: Улучшенный JSON-парсер через re.search.

        Args:
            raw_text: Сырой ответ от LLM

        Returns:
            dict: Распарсенное рассуждение или fallback
        """
        # Task 10.2.3: Улучшенная очистка и извлечение JSON
        text = str(raw_text).strip()
        
        # Сначала пробуем стандартную очистку
        text = re.sub(r'^```json\s*', '', text)
        text = re.sub(r'\s*```$', '', text)
        text = re.sub(r'^```\s*', '', text)
        text = re.sub(r'\s*```$', '', text)
        
        # Попытка найти JSON через re.search
        json_match = re.search(r'\{[\s\S]*\}', text)
        if json_match:
            text = json_match.group(0)
        else:
            # Если не нашли фигурные скобки, пробуем найти начало объекта
            json_start = text.find('{')
            if json_start != -1:
                text = text[json_start:]

        # Попытка парсинга
        try:
            data = json.loads(text)

            # Валидация полей
            required_fields = ['logic', 'emotion', 'social', 'intention', 'response_tone', 'should_respond', 'confidence', 'options', 'chosen']
            for field in required_fields:
                if field not in data:
                    data[field] = self._get_default_value(field)

            return data

        except json.JSONDecodeError as e:
            logger.warning(f"[INNER_VOICE] JSON decode error: {e}. Raw text length: {len(raw_text)}")
            # Пытаемся починить JSON более грубо
            try:
                # Удаляем все что после последней закрывающей скобки
                last_brace = text.rfind('}')
                if last_brace != -1:
                    repaired_text = text[:last_brace+1]
                    return json.loads(repaired_text)
            except Exception:
                pass
            
            # Fallback: пытаемся извлечь поля из текста
            return self._fallback_parse(raw_text)

    def _fallback_parse(self, text: str) -> Dict[str, Any]:
        """
        Пытается извлечь поля из не-JSON ответа.

        Args:
            text: Сырой ответ

        Returns:
            dict: Рассуждение с дефолтными значениями
        """
        return {
            'logic': text[:200] if len(text) > 200 else text,
            'emotion': 'нейтрально',
            'social': 'обычное общение',
            'intention': 'получить ответ',
            'response_tone': 'дружеский',
            'should_respond': True,
            'confidence': 0.5,
            'options': [
                {'strategy': 'ответ по существу', 'rationale': 'fallback вариант'}
            ],
            'chosen': 'ответ по существу'
        }

    def _get_default_value(self, field: str) -> Any:
        """Возвращает дефолтное значение для поля."""
        defaults = {
            'logic': 'Пользователь что-то написал',
            'emotion': 'нейтрально',
            'social': 'обычное общение',
            'intention': 'получить ответ',
            'response_tone': 'дружеский',
            'should_respond': True,
            'confidence': 0.5,
            'options': [{'strategy': 'ответ по существу', 'rationale': 'default'}],
            'chosen': 'ответ по существу'
        }
        return defaults.get(field, None)

    async def think_simple(self,
                     context: List[Dict],
                     identity_info: str,
                     emotional_context: Optional[str] = None) -> str:
        """
        Упрощённая версия для обратной совместимости (ASYNC).
        Возвращает строку вместо JSON.

        Args:
            context: Список сообщений диалога
            identity_info: Информация об убеждениях агента
            emotional_context: Эмоциональный контекст

        Returns:
            str: Текст внутреннего монолога
        """
        result = await self.think(context, identity_info, emotional_context)

        # Форматируем JSON в читаемый текст
        return (
            f"🧠 Логика: {result.get('logic', 'N/A')}\n"
            f"💭 Эмоция: {result.get('emotion', 'N/A')}\n"
            f"👥 Социальность: {result.get('social', 'N/A')}\n"
            f"🎯 Намерение: {result.get('intention', 'N/A')}\n"
            f"💬 Тон ответа: {result.get('response_tone', 'дружеский')}"
        )
