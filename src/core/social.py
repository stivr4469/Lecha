import time
from collections import deque
from typing import Optional
from src.core.config import Config


class SocialLogic:
    """
    Социальная логика агента: отслеживание активности чата и turn-taking.

    Turn-taking — чувство такта, чтобы не перебивать и отвечать уместно.
    """

    def __init__(self):
        self.activity_events = []  # (user_id, timestamp)
        self.last_message_time = time.time()
        self.last_agent_time = 0
        self.last_trigger_time = 0
        self.last_proactive_time = 0  # Время последней проактивности
        self.config = Config()

        # BEACON: B48_GROUP_ATMOSPHERE
        self.vibe_history = deque(maxlen=10)  # Последние 10 vibe_delta
        self.chaos_score = 0.0

        # Отслеживание последовательности сообщений для turn-taking
        self.last_message_role: Optional[str] = None  # 'user' или 'assistant'
        self.consecutive_agent_messages = 0  # Счётчик подряд идущих сообщений агента
        self.mentioned_users = set()  # Пользователи, упомянувшие агента
        
        # Для динамического порога тишины
        self.current_emotional_state = "neutral"  # Текущее эмоциональное состояние

    def update_atmosphere(self, vibe_delta: float):
        """
        Обновляет историю атмосферы чата.
        
        Args:
            vibe_delta: Изменение настроения сообщения (-10 до 10)
        """
        try:
            val = float(vibe_delta)
        except (ValueError, TypeError):
            val = 0.0
            
        self.vibe_history.append(val)
            
        # Расчет хаоса (частота сообщений за последние 30 сек)
        recent_count = sum(1 for _, t in self.activity_events if time.time() - t < 30)
        self.chaos_score = min(1.0, recent_count / 10.0)

    def get_atmosphere_metrics(self) -> dict:
        """
        Возвращает метрики атмосферы группы.
        
        Returns:
            dict: {tension, friendliness, chaos} (все 0.0-1.0)
        """
        if not self.vibe_history:
            return {"tension": 0.0, "friendliness": 0.5, "chaos": 0.0}
            
        try:
            avg_vibe = sum(float(v) for v in self.vibe_history) / len(self.vibe_history)
        except (ValueError, TypeError):
            avg_vibe = 0.0
        
        # Tension: чем ниже средний vibe, тем выше напряжение
        tension = max(0.0, -avg_vibe / 10.0)
        
        # Friendliness: чем выше средний vibe, тем выше дружелюбие
        friendliness = max(0.0, (avg_vibe + 10) / 20.0)
        
        return {
            "tension": round(tension, 2),
            "friendliness": round(friendliness, 2),
            "chaos": round(self.chaos_score, 2)
        }

    def set_emotional_state(self, state: str):
        """
        Устанавливает текущее эмоциональное состояние для динамического порога тишины.
        
        Args:
            state: Эмоциональное состояние (neutral, excited, sad, annoyed)
        """
        self.current_emotional_state = state

    def get_dynamic_silence_threshold(self) -> int:
        """
        Динамический расчет порога тишины в зависимости от настроения.
        
        Returns:
            int: Порог тишины в секундах
        """
        base_threshold = self.config.SILENCE_THRESHOLD  # Базовый порог (90 сек)
        
        # Модификаторы в зависимости от эмоционального состояния (MoodState.value)
        modifiers = {
            "возбужденное/восторженное": 0.6,    # Пишет чаще
            "радостное/позитивное": 0.8,        # Пишет чуть чаще
            "нейтральное/спокойное": 1.0,       # Базовый порог
            "грустное/печальное": 1.5,          # Пишет реже
            "раздраженное/недовольное": 2.5,     # Пишет значительно реже (Annoyed)
            "одинокое/задумчивое": 1.2,
            "сонное/усталое": 3.0,              # Ночью почти не инициирует
        }
        
        modifier = modifiers.get(self.current_emotional_state, 1.0)
        dynamic_threshold = int(base_threshold * modifier)
        
        # Ограничиваем от 45 секунд до 10 минут
        return max(45, min(600, dynamic_threshold))

    def is_silence(self) -> bool:
        """
        Проверяет, давно ли было последнее сообщение.
        Использует динамический порог в зависимости от настроения.
        """
        dynamic_threshold = self.get_dynamic_silence_threshold()
        return time.time() - self.last_message_time > dynamic_threshold

    def mark_proactive_trigger(self):
        """Отмечает момент проактивной инициативы агента."""
        self.last_proactive_time = time.time()

    def track_activity(self, user_id: str, role: str = "user"):
        """
        Отслеживает активность в чате.
        
        Args:
            user_id: Идентификатор отправителя
            role: Роль отправителя ('user' или 'assistant')
        """
        self.activity_events.append((user_id, time.time()))
        self.activity_events = self.activity_events[-50:]
        self.last_message_time = time.time()
        
        # Обновляем последнюю роль
        if role == "assistant":
            self.consecutive_agent_messages += 1
        else:
            self.consecutive_agent_messages = 0
        
        self.last_message_role = role

    def add_mention(self, user_id: str):
        """Добавляет пользователя в список упомянувших агента."""
        self.mentioned_users.add(user_id)

    def clear_mention(self, user_id: str):
        """Убирает упоминание после обработки."""
        self.mentioned_users.discard(user_id)

    def is_mentioned(self, user_id: str) -> bool:
        """Проверяет, упоминал ли пользователь агента."""
        return user_id in self.mentioned_users

    def is_chat_active(self) -> bool:
        """Проверяет, активен ли чат (более 2 участников за минуту)."""
        recent_users = set(u for u, t in self.activity_events if time.time() - t < 60)
        return len(recent_users) > 2

    def is_active_group_chat(self, window_seconds: int = 60) -> bool:
        """
        Task 39.3: Определяет, идёт ли активная групповая дискуссия.
        Возвращает True если >3 сообщений от разных людей за минуту.
        """
        cutoff = time.time() - window_seconds
        recent_events = [(u, t) for u, t in self.activity_events if t > cutoff]
        recent_users = set(u for u, t in recent_events)
        return len(recent_events) > 3 and len(recent_users) >= 2

    def can_speak(self) -> bool:
        """Проверяет, прошло ли время cooldown с последнего ответа агента."""
        return time.time() - self.last_agent_time > self.config.COOLDOWN

    def should_respond_with_penalty(self) -> float:
        """
        Возвращает штраф за повторный ответ.
        
        Returns:
            float: Множитель вероятности ответа (0.2 если агент только что писал, 1.0 иначе)
        """
        if self.last_message_role == "assistant":
            # Агент только что отвечал — снижаем шанс ещё одного ответа на 80%
            return 0.2
        return 1.0

    def get_turn_priority(self, mentioned: bool) -> float:
        """
        Вычисляет приоритет ответа на основе turn-taking.
        
        Args:
            mentioned: Был ли агент упомянут
        
        Returns:
            float: Приоритет от 0 до 1
        """
        priority = 0.5  # Базовый приоритет
        
        # Если агент только что писал — сильно снижаем приоритет
        if self.last_message_role == "assistant":
            priority -= 0.4  # -80% от базового
        
        # Если агент упомянут — повышаем приоритет
        if mentioned:
            priority += 0.5  # Упоминание всегда приоритетно
        
        # Если много пользователей пишут одновременно — снижаем приоритет
        recent_users = set(u for u, t in self.activity_events if time.time() - t < 30)
        if len(recent_users) > 3:
            priority -= 0.2  # Не перебивать живую беседу
        
        return max(0.0, min(1.0, priority))

    def mark_agent_spoke(self):
        """Отмечает, что агент ответил."""
        self.last_agent_time = time.time()
        self.last_message_role = "assistant"
        self.consecutive_agent_messages += 1

    def mark_user_spoke(self, user_id: str):
        """Отмечает, что пользователь написал."""
        self.last_message_time = time.time()
        self.last_message_role = "user"
        self.consecutive_agent_messages = 0
        self.track_activity(user_id, "user")

    def get_active_users_count(self, minutes: int = 5) -> int:
        """
        Task 16.6: Получение количества активных пользователей за N минут.
        
        Args:
            minutes: Период активности в минутах
            
        Returns:
            int: Количество уникальных пользователей
        """
        cutoff = time.time() - (minutes * 60)
        recent_users = set(u for u, t in self.activity_events if t > cutoff)
        return len(recent_users)

    # BEACON: B53_TRUST_SCORE
    def calculate_trust_score(self, vibe_score: int, interaction_count: int, 
                               positive_interactions: int = 0) -> int:
        """
        Task 13.2.2: Вычисляет Trust Score пользователя (0-100).
        
        Trust Score основан на:
        - vibe_score: отношение бота к пользователю (-100 до 100)
        - interaction_count: количество взаимодействий
        - positive_interactions: количество позитивных взаимодействий
        
        Args:
            vibe_score: Отношение бота (-100 до 100)
            interaction_count: Количество сообщений
            positive_interactions: Количество позитивных взаимодействий
        
        Returns:
            int: Trust Score (0-100)
        """
        # Базовый score из vibe_score (0-50 баллов)
        # vibe_score -100..100 → 0..50
        base_score = max(0, (vibe_score + 100) / 4)
        
        # Бонус за количество взаимодействий (0-30 баллов)
        # 100+ взаимодействий = 30 баллов
        interaction_bonus = min(30, interaction_count / 100 * 30)
        
        # Бонус за позитивные взаимодействия (0-20 баллов)
        positive_bonus = min(20, positive_interactions / 50 * 20)
        
        # Итоговый score
        trust_score = int(base_score + interaction_bonus + positive_bonus)
        
        # Ограничиваем 0-100
        return max(0, min(100, trust_score))
