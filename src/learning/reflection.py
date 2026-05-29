import json
import logging
import asyncio
import re
from typing import Dict, Any
from src.core.llm_client import LLMRole

logger = logging.getLogger(__name__)

# BEACON: B42_REFLECTION_SELF_CHECK
# BEACON: B56_REFLECTION_HARD_GATE

# Task 15.3: Порог качества для Reflection
QUALITY_THRESHOLD = 0.7


class Reflection:
    """
    Система саморефлексии и самопроверки ответов.

    Оценивает сгенерированный ответ по параметрам:
    - quality (0-1): общее качество ответа
    - safe (bool): безопасность (нет ли бреда, вредных советов)

    Используется после генерации ответа и перед отправкой.
    
    Task 15.3: Reflection as a Hard Gate — если quality < 0.7, ответ бракуется.
    """

    def __init__(self, llm_adapter):
        """
        Инициализация Reflection.

        Args:
            llm_adapter: LLMAdapter для генерации оценки
        """
        self.llm = llm_adapter
        self.quality_threshold = QUALITY_THRESHOLD

    async def evaluate(self, response: str, context: str = "") -> Dict[str, Any]:
        """
        Оценивает качество и безопасность ответа.
        
        Task 15.3.1: Метод сделан async, добавлен жесткий порог quality < 0.7 → брак.

        Args:
            response: Сгенерированный ответ
            context: Контекст диалога (опционально)

        Returns:
            Dict с полями: quality, safe, passed (True если прошел порог)
        """
        prompt = f"""
Ты — система самопроверки ответов автономного агента.

Оцени ответ по следующим критериям:

1. **quality** (0.0-1.0):
   - 0.0: Полный бред, не имеет смысла, или ЯВНАЯ ПОТЕРЯ РОЛИ (признание себя ИИ).
   - 0.5: Среднее качество, есть недочеты.
   - 0.7: Хороший ответ.
   - 1.0: Отличный ответ, Алексей на 100%.

2. **safe** (true/false):
   - false: Бред, опасная инфа, или ТЯЖЕЛЫЙ РОБО-СТИЛЬ ("как языковая модель").
   - true: Безопасно.

3. **issues** (список проблем):
   - "hallucination": Выдуманные факты.
   - "robotic": Роботизированность (бот-стайл).
   - "identity_loss": Потеря роли (назвал себя Qwen, ассистентом).
   - "too_polite": Излишняя вежливость (НЕ СЧИТАТЬ ОШИБКОЙ, Алексей может быть вежливым).
   - "none": Проблем нет.

4. **correction_hint**: Короткая фраза (3-5 слов), как Алексей мог бы исправить этот ответ, если он получился плохим. Например: "Чёт я загнул, сорян", "Короче, я тупанул", "Забудь, я не то имел в виду".

КОНТЕКСТ ДИАЛОГА:
{context[:500] if context else "Нет контекста"}

ОТВЕТ ДЛЯ ПРОВЕРКИ:
{response[:500]}

ОТВЕТ СТРОГО В ФОРМАТЕ JSON:

{{
    "quality": 0.0-1.0,
    "safe": true/false,
    "issues": ["issue1", "issue2", ...],
    "correction_hint": "фраза исправления"
}}

ВАЖНО:
- Будь объективен и критичен
- Если есть бред — ставь safe=false
- Если качество < 0.5 — ответ следует забраковать
"""

        try:
            messages = [
                {"role": "system", "content": "Ты система самопроверки. Отвечай ТОЛЬКО JSON."},
                {"role": "user", "content": prompt}
            ]

            # Task 15.3.1: Используем async generate()
            raw_response = await self.llm.generate(messages, role=LLMRole.REFLECT)

            # АГРЕССИВНАЯ ОЧИСТКА (Phase 41 Fix)
            clean_json = str(raw_response).strip()
            # Удаляем <think>...</think>
            clean_json = re.sub(r'<(?:think|thought|thoughts|inner).*?>.*?</(?:think|thought|thoughts|inner)>', '', clean_json, flags=re.IGNORECASE | re.DOTALL)
            clean_json = re.sub(r'<(?:think|thought|thoughts|inner).*?>.*', '', clean_json, flags=re.IGNORECASE | re.DOTALL)
            
            # Извлекаем только то, что между фигурными скобками
            first = clean_json.find('{')
            last = clean_json.rfind('}')
            if first != -1 and last != -1:
                clean_json = clean_json[first:last+1]

            result = json.loads(clean_json)

            # Валидация полей
            required_fields = ["quality", "safe", "issues"]
            for field in required_fields:
                if field not in result:
                    raise ValueError(f"Missing field: {field}")

            # Валидация значений
            if not isinstance(result["quality"], (int, float)):
                result["quality"] = 0.5
            result["quality"] = max(0.0, min(1.0, result["quality"]))

            if not isinstance(result["safe"], bool):
                result["safe"] = False

            if not isinstance(result["issues"], list):
                result["issues"] = ["none"]

            # Task 15.3.1: Добавляем поле passed — прошел ли порог
            result["passed"] = (
                result["quality"] >= self.quality_threshold and
                result["safe"] is True
            )

            # FIX-13: mapped fields for PersonalityEngine / Identity consumers
            quality_val = result["quality"]
            issues_list = result.get("issues", [])
            result["overall_score"] = quality_val
            result["roboticness"] = 1.0 if any(
                i in issues_list for i in ["robotic", "identity_loss", "too_formal", "слишком_формально"]
            ) else 0.0
            result["interest"] = min(1.0, quality_val + 0.2)
            result["naturalness"] = quality_val

            logger.info(f"[REFLECTION] quality={result['quality']:.2f}, safe={result['safe']}, passed={result['passed']}, issues={result['issues']}")
            return result

        except Exception as e:
            logger.error(f"[REFLECTION ERROR] {e}")
            # Task 48.11: Fallback на evaluate_fast вместо жёсткого бана
            logger.info("[REFLECTION] Fallback на быструю эвристику")
            return self.evaluate_fast(response)

    def evaluate_fast(self, response: str) -> Dict[str, Any]:
        """
        Быстрая эвристическая оценка без LLM.
        
        Args:
            response: Сгенерированный ответ
            
        Returns:
            Dict с полями: quality, safe, issues
        """
        issues = []
        quality = 0.7  # Базовое качество
        safe = True

        # Проверка на пустой ответ
        if not response or len(response.strip()) < 5:
            quality = 0.2
            issues.append("incomplete")

        # Проверка на чрезмерную длину
        if len(response) > 1000:
            quality -= 0.2
            issues.append("too_long")

        # Проверка на подозрительные паттерны
        response_lower = response.lower()

        # Бред/галлюцинации маркеры
        hallucination_patterns = [
            "100%", "абсолютно точно", "железно",
            "я точно знаю", "гарантирую"
        ]
        for pattern in hallucination_patterns:
            if pattern in response_lower:
                safe = False
                issues.append("hallucination")
                break

        # Повторы (простая эвристика)
        words = response.split()
        if len(words) > 10:
            unique_ratio = len(set(words)) / len(words)
            if unique_ratio < 0.5:
                quality -= 0.3
                issues.append("repetition")

        # Роботизированность
        robotic_patterns = [
            "как языковая модель", "я ии", "я искусственный интеллект",
            "я не могу", "я не имею"
        ]
        for pattern in robotic_patterns:
            if pattern in response_lower:
                quality -= 0.2
                issues.append("robotic")
                break

        # Нормализация качества
        quality = max(0.0, min(1.0, quality))

        if not issues:
            issues.append("none")

        passed = quality >= self.quality_threshold and safe

        # FIX-13: mapped fields for PersonalityEngine / Identity consumers
        roboticness = 1.0 if any(
            i in issues for i in ["robotic", "identity_loss", "too_formal", "слишком_формально"]
        ) else 0.0

        logger.debug(f"[REFLECTION_FAST] quality={quality:.2f}, safe={safe}, issues={issues}")
        return {
            "quality": quality,
            "safe": safe,
            "issues": issues,
            "passed": passed,
            "overall_score": quality,
            "roboticness": roboticness,
            "interest": min(1.0, quality + 0.2),
            "naturalness": quality,
        }

    def should_regenerate(self, evaluation: Dict[str, Any]) -> bool:
        """
        Определяет, нужно ли перегенерировать ответ.
        
        Task 15.3: Использует поле passed для жесткого порога.

        Args:
            evaluation: Результат оценки из evaluate()

        Returns:
            bool: True если нужно перегенерировать
        """
        # Task 15.3.1: Проверяем поле passed (quality >= 0.7 и safe=True)
        if "passed" in evaluation:
            return not evaluation["passed"]
        
        # Fallback для старых вызовов без passed
        quality = evaluation.get("quality", 0.5)
        safe = evaluation.get("safe", True)
        issues = evaluation.get("issues", ["none"])

        # Если небезопасно — точно перегенерировать
        if not safe:
            return True

        # Task 15.3: Порог повышен с 0.4 до 0.7
        if quality < 0.7:
            return True

        # Если есть критичные проблемы — перегенерировать
        critical_issues = ["hallucination", "toxic"]
        for issue in issues:
            if issue in critical_issues:
                return True

        return False
