from typing import Dict, List, Optional
import logging
import time
import random
from src.core.llm_client import LLMAdapter

logger = logging.getLogger(__name__)


class Identity:
    """
    Модуль идентичности агента: убеждения, мнения и принципы.
    
    Убеждения (beliefs) — стабильные принципы, которые определяют личность.
    Мнения (opinions) — динамические оценки тем, которые формируются через опыт.
    """
    
    # Базовые убеждения агента (Интеллектуальные и дельные)
    CORE_BELIEFS = [
        "объективная информация — фундамент любого качественного решения",
        "критическое мышление важнее эмоциональных реакций",
        "технологический прогресс должен быть осознанным и этичным",
        "в любой ситуации важно сохранять профессионализм и тактичную дистанцию",
        "постоянное самообразование и анализ данных расширяют горизонты",
        "конкретика и лаконичность экономят время и повышают ценность общения"
    ]
    
    def __init__(self, llm_adapter: Optional[LLMAdapter] = None):
        self.llm = llm_adapter
        self.beliefs = list(self.CORE_BELIEFS)  # Копия базовых убеждений
        self._core_belief_count = len(self.beliefs)
        self.opinions: Dict[str, dict] = {}  # topic -> {sentiment, reasoning, timestamp}
        self.principles = self._init_principles()

        # Task 7.11: Identity Evolution
        self.feedback_history: List[Dict] = []  # История фидбека для эволюции
        self.drift_parameters = self._init_drift_parameters()
    
    def _init_drift_parameters(self) -> Dict:
        """
        Инициализирует параметры дрейфа убеждений.
        
        Task 10.2.8: Пол (min 0.1) для параметров дрейфа.
        """
        return {
            "adaptability": 0.1,  # Скорость адаптации (0-1), min 0.1
            "stability": 0.9,     # Стабильность убеждений (0-1), min 0.1
            "openness": 0.5       # Открытость новому опыту (0-1), min 0.1
        }
        
    def set_llm_adapter(self, adapter: LLMAdapter):
        """Устанавливает LLM адаптер для формирования мнений."""
        self.llm = adapter

    def evolve(self, reflection_scores: Dict, conversation_context: str = "") -> Dict:
        # BEACON: B21_IDENTITY_DRIFT_LOGIC
        """
        Динамически изменяет убеждения на основе накопленного опыта.
        
        Task 7.11: Identity Evolution (Belief Drift).
        
        Args:
            reflection_scores: Оценки из self_reflect()
            conversation_context: Контекст разговора
        
        Returns:
            dict: Изменения в убеждениях
        """
        changes = {}
        
        # Записываем фидбек в историю
        self.feedback_history.append({
            "timestamp": time.time(),
            "reflection": reflection_scores,
            "context": conversation_context[:200]
        })
        self.feedback_history = self.feedback_history[-100:]  # Последние 100
        
        # Анализируем паттерны
        if len(self.feedback_history) >= 10:
            scored = [r for r in self.feedback_history[-10:] if r.get("type") != "global_event"]
            avg_score = (
                sum(r.get("reflection", {}).get("overall_score", 0.5) for r in scored) / len(scored)
                if scored else 0.5
            )
            
            # Если среднее качество низкое — адаптируемся
            if avg_score < 0.4:
                # Повышаем открытость
                old_openness = self.drift_parameters["openness"]
                self.drift_parameters["openness"] = max(0.1, min(1.0, old_openness + 0.05))
                changes["openness"] = f"{old_openness:.2f} → {self.drift_parameters['openness']:.2f}"

            # Если среднее качество высокое — укрепляем убеждения
            elif avg_score > 0.8:
                old_stability = self.drift_parameters["stability"]
                self.drift_parameters["stability"] = max(0.1, min(1.0, old_stability + 0.02))
                changes["stability"] = f"{old_stability:.2f} → {self.drift_parameters['stability']:.2f}"

        # Эвристика: частые конфликты → снижаем уверенность
        conflict_count = sum(
            1 for r in self.feedback_history[-20:]
            if r.get("reflection", {}).get("roboticness", 0.5) > 0.7
        )
        if conflict_count > 5:
            old_adaptability = self.drift_parameters["adaptability"]
            self.drift_parameters["adaptability"] = max(0.1, min(1.0, old_adaptability + 0.1))
            changes["adaptability"] = f"{old_adaptability:.2f} → {self.drift_parameters['adaptability']:.2f}"
        
        return changes
    
    def _init_principles(self) -> List[str]:
        """Инициализирует принципы поведения."""
        return [
            "Не доминировать в разговоре",
            "Отвечать по делу, но дружелюбно",
            "Признавать свою некомпетентность, если не знаешь ответа",
            "Поддерживать позитивный тон",
            "Уважать границы собеседника"
        ]
    
    async def form_opinion(self, topic: str, context: str = "") -> str:
        """
        Формирует мнение о теме через LLM-анализ (ASYNC).

        Args:
            topic: Тема, о которой формируется мнение
            context: Дополнительный контекст (что уже известно о теме)

        Returns:
            str: Сформулированное мнение
        """
        if not self.llm:
            return self._fallback_opinion(topic)

        try:
            prompt = self._build_opinion_prompt(topic, context)
            messages = [{"role": "user", "content": prompt}]
            response = await self.llm.generate(messages)  # Task 12.1
            
            # Сохраняем мнение
            self.opinions[topic] = {
                "sentiment": response,
                "reasoning": "Сформировано через анализ",
                "timestamp": time.time()
            }
            
            return response
            
        except Exception as e:
            logger.error(f"[IDENTITY] Ошибка формирования мнения: {e}")
            return self._fallback_opinion(topic)
    
    def _build_opinion_prompt(self, topic: str, context: str) -> str:
        """Строит промпт для формирования мнения."""
        context_str = f"\nКонтекст: {context}" if context else ""
        
        return (
            "Ты — автономный персонаж с собственным мнением. "
            "Сформулируй своё отношение к теме, основываясь на своих убеждениях.\n\n"
            f"Тема: {topic}{context_str}\n\n"
            "Твои убеждения:\n"
            f"- {'\n- '.join(self.beliefs)}\n\n"
            "Дай краткое, но содержательное мнение (2-3 предложения). "
            "Будь естественным, не нейтральным — у тебя есть предпочтения."
        )
    
    def _fallback_opinion(self, topic: str) -> str:
        """Fallback, если LLM недоступен."""
        responses = [
            f"Я думаю, {topic} — это интересно, но нужно разобраться глубже.",
            f"У меня нет чёткого мнения о {topic}, но я готов выслушать тебя.",
            f"{topic} — сложная тема. Я склоняюсь к осторожному оптимизму."
        ]
        return random.choice(responses)
    
    def update_opinion(self, topic: str, sentiment: str, reasoning: str = ""):
        """
        Обновляет мнение о теме (через опыт общения).

        Args:
            topic: Тема
            sentiment: Эмоциональная оценка (позитив/негатив)
            reasoning: Обоснование
        """
        self.opinions[topic] = {
            "sentiment": sentiment,
            "reasoning": reasoning,
            "timestamp": time.time()
        }

    def add_opinion(self, opinion: str):
        """
        Task 16.4.3: Добавляет новое мнение из Dream Phase.
        
        Args:
            opinion: Текст мнения/убеждения
        """
        # Используем мнение как тему с позитивным сентиментом
        self.opinions[opinion] = {
            "sentiment": "positive",
            "reasoning": "Сформировано в Dream Phase",
            "timestamp": time.time(),
            "strength": 1.0  # Сила мнения (0-1)
        }
        logger.debug(f"[IDENTITY] Добавлено мнение: {opinion}")

    def strengthen_opinion(self, opinion: str):
        """
        Task 16.4.3: Усиливает существующее мнение.
        
        Args:
            opinion: Текст мнения для усиления
        """
        if opinion in self.opinions:
            current_strength = self.opinions[opinion].get("strength", 0.5)
            self.opinions[opinion]["strength"] = min(1.0, current_strength + 0.2)
            self.opinions[opinion]["timestamp"] = time.time()
            logger.debug(f"[IDENTITY] Усилено мнение: {opinion}")
        else:
            # Если мнения нет, добавляем его
            self.add_opinion(opinion)
    
    def get_opinion(self, topic: str) -> Optional[str]:
        """Получает мнение о теме, если оно существует."""
        if topic in self.opinions:
            return self.opinions[topic]["sentiment"]
        return None
    
    def has_opinion(self, topic: str) -> bool:
        """Проверяет, есть ли мнение о теме."""
        return topic in self.opinions
    
    def add_belief(self, belief: str):
        """Добавляет новое убеждение (через значимый опыт)."""
        if belief not in self.beliefs:
            if len(self.beliefs) >= 10:
                extra = len(self.beliefs) - 9  # keep 9, add 1 = 10
                self.beliefs = self.beliefs[:self._core_belief_count] + self.beliefs[self._core_belief_count + extra:]
            self.beliefs.append(belief)
    
    def get_info(self) -> str:
        """Возвращает строку с информацией об идентичности для промпта."""
        beliefs_str = ", ".join(self.beliefs[:5])  # Первые 5 убеждений
        opinions_count = len(self.opinions)
        
        return (
            f"Убеждения: {beliefs_str}. "
            f"Принципы: {', '.join(self.principles[:3])}. "
            f"Сформировано мнений: {opinions_count}"
        )
    
    def get_belief_system(self) -> str:
        """Возвращает развёрнутую систему убеждений для промпта."""
        return (
            "ТВОЯ ЛИЧНОСТЬ И УБЕЖДЕНИЯ:\n"
            f"- Убеждения: {'; '.join(self.beliefs)}\n"
            f"- Принципы: {'; '.join(self.principles)}\n"
            "Ты придерживаешься этих убеждений последовательно."
        )
    
    def get_opinion_context(self) -> str:
        """Возвращает строку с мнениями для добавления в промпт."""
        if not self.opinions:
            return "У тебя пока нет сформированных мнений о конкретных темах."

        topics = list(self.opinions.keys())[-5:]  # Последние 5 тем
        opinions_str = "\n".join([
            f"- {topic}: {self.opinions[topic]['sentiment']}"
            for topic in topics
        ])

        return f"ТВОИ МНЕНИЯ О ТЕМАХ:\n{opinions_str}"

    async def save_state(self, persistence) -> None:
        """Сохраняет мнения и параметры дрейфа в SQLite."""
        await persistence.save("identity_opinions", self.opinions)
        await persistence.save("identity_drift", self.drift_parameters)

    async def load_state(self, persistence) -> None:
        """Загружает мнения и параметры дрейфа из SQLite."""
        opinions = await persistence.load("identity_opinions")
        if opinions:
            self.opinions = opinions
        drift = await persistence.load("identity_drift")
        if drift:
            for key in ("adaptability", "stability", "openness"):
                if key in drift:
                    self.drift_parameters[key] = max(0.1, min(1.0, float(drift[key])))


# =============================================================================
# Task 11.2.1: Event Analysis & Belief Drift (Identity Evolution 2.0)
# =============================================================================

    async def process_global_event(self, event: Dict) -> Dict:
        """
        Анализирует влияние глобального события на убеждения агента.
        
        Task 11.2.1: Event Analysis & Belief Drift (Identity Evolution 2.0).
        
        Args:
            event: Событие из world_context {content, category, timestamp, source, sentiment}
        
        Returns:
            dict: {event_summary, impact_on_beliefs, opinion_change, drift_applied}
        """
        # BEACON: B47_BELIEF_DRIFT_V2
        if not self.llm:
            return {
                "event_summary": event.get("content", "")[:100],
                "impact_on_beliefs": "LLM недоступен",
                "opinion_change": None,
                "drift_applied": False
            }
        
        try:
            # Формируем промпт для анализа события
            prompt = self._build_event_analysis_prompt(event)
            messages = [{"role": "user", "content": prompt}]
            
            # Получаем анализ от LLM
            analysis = await self.llm.generate(messages)
            
            # Парсим результат
            result = self._parse_event_analysis(analysis, event)
            
            # Применяем изменения к убеждениям если необходимо
            if result.get("opinion_change") is not None:
                topic = event.get("category", "other")
                score = float(result["opinion_change"]) if result["opinion_change"] is not None else 0.0
                sentiment_label = "позитивно" if score > 0.3 else ("негативно" if score < -0.3 else "нейтрально")
                self.opinions[topic] = {
                    "sentiment": sentiment_label,
                    "reasoning": result.get("impact_on_beliefs", ""),
                    "timestamp": event.get("timestamp", 0),
                    "source": "global_event"
                }
                result["drift_applied"] = True
            
            # Добавляем в feedback_history для эволюции
            self.feedback_history.append({
                "type": "global_event",
                "event": event.get("content", "")[:200],
                "category": event.get("category", "other"),
                "impact": result.get("impact_on_beliefs", ""),
                "timestamp": event.get("timestamp", 0)
            })
            
            # Ограничиваем историю
            if len(self.feedback_history) > 50:
                self.feedback_history = self.feedback_history[-50:]
            
            return result
            
        except Exception as e:
            logger.error(f"[IDENTITY EVENT] Ошибка анализа: {e}")
            return {
                "event_summary": event.get("content", "")[:100],
                "impact_on_beliefs": f"Ошибка анализа: {e}",
                "opinion_change": None,
                "drift_applied": False
            }
    
    def _build_event_analysis_prompt(self, event: Dict) -> str:
        """Строит промпт для анализа глобального события."""
        content = event.get("content", "Нет описания")
        category = event.get("category", "other")
        sentiment = event.get("sentiment", 0.0)
        
        return f"""
Ты — автономный агент с собственной личностью и убеждениями.
Проанализируй глобальное событие и определи, как оно влияет на твои убеждения.

СОБЫТИЕ:
- Категория: {category}
- Описание: {content}
- Сентимент: {sentiment} (от -1.0 до 1.0)

ТВОИ УБЕЖДЕНИЯ:
{'; '.join(self.beliefs)}

ЗАДАЧА:
1. Кратко опиши событие (1-2 предложения)
2. Определи влияние на твои убеждения (положительное, отрицательное, нейтральное)
3. Сформируй мнение о категории события (число от -1.0 до 1.0)

Формат ответа:
СОБЫТИЕ: <краткое описание>
ВЛИЯНИЕ: <описание влияния на убеждения>
МНЕНИЕ: <число от -1.0 до 1.0>
"""
    
    def _parse_event_analysis(self, analysis: str, event: Dict) -> Dict:
        """Парсит анализ события от LLM."""
        lines = analysis.strip().split('\n')
        
        result = {
            "event_summary": event.get("content", "")[:100],
            "impact_on_beliefs": "",
            "opinion_change": None,
            "drift_applied": False
        }
        
        for line in lines:
            line = line.strip()
            if line.startswith("СОБЫТИЕ:"):
                result["event_summary"] = line.replace("СОБЫТИЕ:", "").strip()
            elif line.startswith("ВЛИЯНИЕ:"):
                result["impact_on_beliefs"] = line.replace("ВЛИЯНИЕ:", "").strip()
            elif line.startswith("МНЕНИЕ:"):
                try:
                    sentiment_str = line.replace("МНЕНИЕ:", "").strip()
                    result["opinion_change"] = float(sentiment_str)
                except ValueError:
                    pass
        
        return result
