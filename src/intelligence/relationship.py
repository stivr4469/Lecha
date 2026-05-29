import json
import re
from enum import Enum
from typing import Optional, Tuple, List, Dict
import logging
import time
from src.core.llm_client import LLMAdapter
from src.memory.database import RelationshipGraphManager

logger = logging.getLogger(__name__)

# BEACON: B68_SOCIAL_ALLIANCES


class IntentType(Enum):
    """Типы намерений пользователя (Task 13.1)."""
    BUY = "buy"  # Покупка, заказ, приобретение
    LEARN = "learn"  # Обучение, вопрос, изучение
    SEARCH = "search"  # Поиск информации
    RECOMMENDATION = "recommendation"  # Запрос рекомендации
    CHAT = "chat"  # Просто общение
    SUPPORT = "support"  # Поддержка, жалоба
    OTHER = "other"  # Другое


class RelationshipAnalyzer:
    """
    Анализирует сообщения для обновления отношений с пользователем (Task 12.1: Async).

    Определяет:
    - Тон сообщения (позитивный/негативный) для vibe_score
    - Факты о пользователе для сохранения в notes
    - Темы разговора для графа отношений
    """

    def __init__(self, llm_adapter: LLMAdapter):
        self.llm = llm_adapter
        self.graph = RelationshipGraphManager()

    async def analyze_message(self, user_message: str, bot_response: Optional[str] = None) -> Tuple[int, Optional[str], Dict]:
        """
        Анализирует сообщение пользователя (ASYNC).

        Args:
            user_message: Сообщение пользователя
            bot_response: Ответ бота (опционально, для контекста)

        Returns:
            Tuple[int, str, Dict]: (vibe_delta, extracted_facts, intent_data)
                vibe_delta: Изменение отношения (-10 до 10)
                extracted_facts: Извлечённые факты о пользователе или None
                intent_data: {'type': IntentType, 'topic': str} — интент и тема
        """
        context = f"Сообщение пользователя: {user_message}"
        if bot_response:
            context += f"\nОтвет бота: {bot_response}"

        prompt = (
            "Проанализируй сообщение пользователя и определи:\n"
            "1. Эмоциональный тон (от -10 до +10, где 0 = нейтрально)\n"
            "2. Факты о пользователе (имя, предпочтения, интересы, факты из жизни)\n"
            "3. Социальная роль пользователя ОТНОСИТЕЛЬНО АЛЕКСЕЯ (например: 'защищает Алексея', 'троллит Алексея', 'гоняет Алексея как справочное бюро', 'поддерживает шутки')\n"
            "4. НАМЕРЕНИЕ (intent): buy/learn/search/recommendation/chat/support/other\n"
            "5. ТЕМУ (topic): ключевое слово или фраза (например: 'ноутбуки', 'погода', 'шахматы')\n\n"
            "Формат ответа СТРОГО:\n"
            "TONE: <число>\n"
            "FACTS: <факты>\n"
            "SOCIAL_ROLE: <описание роли>\n"
            "INTENT: <buy/learn/search/recommendation/chat/support/other>\n"
            "TOPIC: <тема>\n\n"
            f"{context}"
        )

        try:
            messages = [{"role": "user", "content": prompt}]
            response = await self.llm.generate(messages)

            tone = 0
            facts = ""
            role = ""
            intent = "other"
            topic = ""

            for line in response.split("\n"):
                line = line.strip()
                if line.startswith("TONE:"):
                    try:
                        tone = int(line.replace("TONE:", "").strip())
                    except Exception: tone = 0
                elif line.startswith("FACTS:"):
                    facts = line.replace("FACTS:", "").strip()
                elif line.startswith("SOCIAL_ROLE:"):
                    role = line.replace("SOCIAL_ROLE:", "").strip()
                elif line.startswith("INTENT:"):
                    intent = line.replace("INTENT:", "").strip().lower()
                elif line.startswith("TOPIC:"):
                    topic = line.replace("TOPIC:", "").strip()

            final_facts = f"{facts}. Роль: {role}" if role else facts
            
            # Task 13.1: Intent data
            intent_data = {
                "type": intent,
                "topic": topic
            }
            
            return tone, final_facts, intent_data

        except Exception as e:
            logger.error(f"[RELATIONSHIP] Ошибка анализа отношения: {e}")
            return 0, None, {"type": "other", "topic": ""}

    async def extract_name(self, user_message: str) -> Optional[str]:
        """
        Пытается извлечь имя пользователя из сообщения (ASYNC).

        Args:
            user_message: Сообщение пользователя

        Returns:
            str: Имя или None
        """
        prompt = (
            "Извлеки имя пользователя из сообщения, если оно есть. "
            "Если имя не найдено, верни NONE.\n\n"
            "Формат ответа: <имя> или NONE\n\n"
            f"Сообщение: {user_message}"
        )

        try:
            messages = [{"role": "user", "content": prompt}]
            response = await self.llm.generate(messages)  # Task 12.1
            response = response.strip()

            if response.upper() == "NONE":
                return None

            return response

        except Exception as e:
            logger.error(f"[RELATIONSHIP] Ошибка извлечения имени: {e}")
            return None

    async def update_graph(self, user_id: str, text: str) -> List[Dict]:
        # BEACON: B19_GRAPH_EXTRACTION
        """
        Извлекает темы из сообщения и обновляет граф отношений (ASYNC).

        Task 7.3.2: Graph Memory & Topic Relationships.

        Args:
            user_id: Идентификатор пользователя
            text: Текст сообщения

        Returns:
            list: Список обновлённых тем с сентиментом
        """
        # Извлекаем темы и сентимент через LLM
        topics = await self._extract_topics_and_sentiment(text)  # Task 12.1

        # Обновляем граф отношений
        for topic_data in topics:
            topic = topic_data.get("topic", "")
            sentiment = topic_data.get("sentiment", 0.0)

            if topic:
                self.graph.update_relationship(user_id, topic, sentiment)

        return topics

    async def _extract_topics_and_sentiment(self, text: str) -> List[Dict]:
        """
        Извлекает темы и сентимент из текста через LLM (ASYNC).

        Args:
            text: Текст сообщения

        Returns:
            list: Список словарей [{topic: str, sentiment: float}]
        """
        prompt = (
            "Извлеки ключевые темы из сообщения и определи сентимент для каждой.\n\n"
            "Темы — это конкретные предметы обсуждения (например: 'работа', 'погода', 'программирование', 'спорт').\n"
            "Сентимент — отношение к теме от -1.0 (негатив) до 1.0 (позитив).\n\n"
            "Формат ответа СТРОГО JSON массив:\n"
            "[\n"
            '  {"topic": "тема 1", "sentiment": 0.5},\n'
            '  {"topic": "тема 2", "sentiment": -0.3}\n'
            "]\n\n"
            "Если тем нет, верни пустой массив [].\n\n"
            f"Сообщение: {text}"
        )

        try:
            messages = [{"role": "user", "content": prompt}]
            response = await self.llm.generate(messages)  # Task 12.1

            # Парсим JSON
            # Извлекаем JSON-массив через re.search, чтобы не упасть на любом префиксе
            response = response.strip()
            match = re.search(r'\[[\s\S]*\]', response)
            if not match:
                return []
            data = json.loads(match.group(0))

            # Валидация
            if isinstance(data, list):
                validated = []
                for item in data:
                    if isinstance(item, dict) and "topic" in item:
                        validated.append({
                            "topic": str(item.get("topic", "")),
                            "sentiment": float(item.get("sentiment", 0.0))
                        })
                return validated

            return []

        except Exception as e:
            logger.error(f"[RELATIONSHIP] Ошибка извлечения тем: {e}")
            return []

    # BEACON: B49_GROUP_DYNAMICS
    async def get_group_summary(self, participants_data: List[Dict]) -> str:
        """
        Описывает динамику группы: кто лидер, кто аутсайдер, общие интересы.
        
        Args:
            participants_data: Список досье участников (vibe, notes, topics)
        """
        if not participants_data:
            return "Нет данных о группе."

        profiles_str = "\n".join([str(p) for p in participants_data])
        prompt = (
            "На основе досье участников чата опиши динамику группы ОДНИМ кратким предложением.\n"
            "Укажи, кто проявляет лидерские качества, кто в стороне, и есть ли общие интересы.\n"
            "Будь кратким, как живой наблюдатель.\n\n"
            f"Участники:\n{profiles_str}"
        )

        try:
            messages = [{"role": "user", "content": prompt}]
            response = await self.llm.generate(messages)
            return response.strip()
        except Exception as e:
            logger.error(f"Ошибка генерации сводки группы: {e}")
            return "Атмосфера обычная, участники общаются."

    # Task 16.6: Social Alliances methods
    # BEACON: B68_SOCIAL_ALLIANCES
    async def detect_conflict(self, user_a_id: str, user_b_id: str, recent_messages: List[Dict]) -> Optional[Dict]:
        """
        Task 16.6.2: Детектор конфликтов между пользователями.
        
        Args:
            user_a_id: ID первого пользователя
            user_b_id: ID второго пользователя
            recent_messages: Последние сообщения в чате
            
        Returns:
            Dict: Информация о конфликте или None
        """
        # Фильтруем сообщения между этими пользователями
        conflict_messages = [
            m for m in recent_messages 
            if m.get('user_id') in [user_a_id, user_b_id]
        ]
        
        if len(conflict_messages) < 3:
            return None  # Недостаточно данных
        
        # Формируем контекст для LLM
        messages_text = "\n".join([
            f"{m.get('user_id')}: {m.get('content', '')}"
            for m in conflict_messages[-10:]  # Последние 10
        ])
        
        prompt = f"""
Проанализируй диалог между двумя пользователями и определи, есть ли конфликт.

ДИАЛОГ:
{messages_text}

ОТВЕТ В ФОРМАТЕ JSON:
{{
    "is_conflict": true/false,
    "severity": "low/medium/high",
    "aggressor": "user_a/user_b/both",
    "topic": "тема конфликта",
    "recommendation": "stay_neutral/support_a/support_b/mediate"
}}
"""
        
        try:
            messages = [{"role": "user", "content": prompt}]
            response = await self.llm.generate(messages)
            
            json_match = re.search(r'\{[\s\S]*\}', response)
            if json_match:
                result = json.loads(json_match.group(0))
                
                if result.get("is_conflict", False):
                    logger.info(f"[SOCIAL_ALLIANCES] Конфликт обнаружен: {user_a_id} vs {user_b_id}, severity={result.get('severity')}")
                    return {
                        "user_a": user_a_id,
                        "user_b": user_b_id,
                        "severity": result.get("severity", "medium"),
                        "aggressor": result.get("aggressor", "both"),
                        "topic": result.get("topic", "unknown"),
                        "recommendation": result.get("recommendation", "stay_neutral")
                    }
        except Exception as e:
            logger.error(f"[SOCIAL_ALLIANCES] Ошибка детекции конфликта: {e}")
        
        return None

    async def get_alliance_recommendation(self, user_id: str, conflict_info: Dict, user_trust_scores: Dict) -> str:
        """
        Task 16.6.3: Механика выбора стороны (альянсы).
        """
        # ... (существующий код) ...
        return "stay_neutral"

    def get_relationship_rank(self, trust_score: int) -> str:
        """
        Task 44.1: Возвращает текстовый ранг отношений на основе Trust Score.
        Шкала:
        0-20: Stranger (Чужак)
        21-40: Acquaintance (Знакомый)
        41-60: Peer (Равный/Коллега) - default
        61-80: Friend (Друг)
        81-100: Confidant (Доверенное лицо)
        """
        if trust_score <= 20: return "Stranger"
        if trust_score <= 40: return "Acquaintance"
        if trust_score <= 60: return "Peer"
        if trust_score <= 80: return "Friend"
        return "Confidant"

    async def analyze_group_dynamics(self, recent_messages: List[Dict]) -> str:
        """
        Task 42.2: Анализ атмосферы МЕЖДУ участниками.
        Возвращает текстовое описание (например: "В чате назревает спор", "Все на чилле").
        """
        if len(recent_messages) < 5:
            return "Тихо, народа мало."

        # Формируем контекст для LLM
        history = "\n".join([f"{m.get('user_name', 'User')}: {m.get('content', '')}" for m in recent_messages[-15:]])
        
        prompt = f"""
Проанализируй атмосферу общения МЕЖДУ пользователями (игнорируй Алексея).
Кто с кем согласен? Кто конфликтует? Какой общий тон?

ДИАЛОГ:
{history}

Опиши ситуацию ОДНИМ коротким предложением от лица стороннего наблюдателя.
"""
        try:
            res = await self.llm.generate([{"role": "user", "content": prompt}])
            think_open = chr(60) + 'think' + chr(62)
            think_close = chr(60) + '/think' + chr(62)
            return re.sub(think_open + '.*?' + think_close, '', res, flags=re.DOTALL).strip()
        except Exception as e:
            logger.error(f"[DYNAMICS] Error: {e}")
            return "Обстановка обычная."
