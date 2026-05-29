from typing import Dict, List, Optional
from enum import Enum
import time
import random

# BEACON: B43_MOTIVATION_LIVE


class MotivationType(Enum):
    """Типы мотиваций агента (Task 10.6: Motivation 2.0)."""
    # Task 10.6: Новые динамические цели
    ENGAGE = "engage"        # Вовлечение в диалог (активное общение)
    OBSERVE = "observe"      # Наблюдение (пассивное участие)
    AVOID = "avoid"          # Избегание (минимизация участия)
    
    # Legacy цели для совместимости
    ENGAGE_CHAT = "engage_chat"
    LEARN_USERS = "learn_users"
    AVOID_CONFLICT = "avoid_conflict"
    BE_HELPFUL = "be_helpful"
    MAINTAIN_MOOD = "maintain_mood"


class MotivationSystem:
    # BEACON: B18_MOTIVATION_LOGIC
    """
    Система мотиваций и внутренних целей агента.

    Task 7.4: Motivation System (Agent Inner Goals).
    Task 10.6: Motivation 2.0 (живое поведение с динамикой).

    Цели влияют на принятие решений через DecisionEngine.
    """

    # Базовые веса мотиваций (от 0 до 1) — Task 10.6
    BASE_WEIGHTS = {
        MotivationType.ENGAGE: 0.6,       # Базовое стремление к общению
        MotivationType.OBSERVE: 0.3,      # Базовое наблюдение
        MotivationType.AVOID: 0.1,        # Базовое избегание (низкое)
        # Legacy для совместимости
        MotivationType.ENGAGE_CHAT: 0.5,
        MotivationType.LEARN_USERS: 0.3,
        MotivationType.AVOID_CONFLICT: 0.4,
        MotivationType.BE_HELPFUL: 0.6,
        MotivationType.MAINTAIN_MOOD: 0.3
    }

    def __init__(self):
        self.current_weights: Dict[MotivationType, float] = dict(self.BASE_WEIGHTS)
        self.dominant_goal: Optional[MotivationType] = None
        self.goal_history: List[Dict] = []
        self.last_update: float = time.time()

        # Счётчики для динамической адаптации
        self.chat_count: int = 0
        self.conflicts_avoided: int = 0
        self.users_learned: int = 0

        # Task 7.12: Living Motivation
        self.noise_level: float = 0.05  # Уровень случайного "шума" (0-0.2)
        self.feedback_sensitivity: float = 0.5  # Чувствительность к фидбеку (0-1)
        
        # Task 10.6: Динамическая адаптация целей
        self.goal_decay: float = 0.1  # Скорость возврата к базовым значениям
        self.last_goal_change: float = time.time()
    
    def _clamp_weight(self, weight: float) -> float:
        """
        Task 10.2.4: Clamping весов в диапазон [0.0, 1.0].
        
        Args:
            weight: Исходный вес
            
        Returns:
            float: Обрезанный вес
        """
        return max(0.0, min(1.0, weight))
    
    def _set_weight(self, goal: MotivationType, value: float) -> None:
        """
        Task 10.2.4: Установка веса с автоматическим clamping.
        
        Args:
            goal: Цель мотивации
            value: Значение веса
        """
        self.current_weights[goal] = self._clamp_weight(value)
        
    def update_motivations(self, 
                           user_vibe: int = 0,
                           chat_active: bool = False,
                           last_response_quality: float = 0.5) -> None:
        """
        Обновляет веса мотиваций на основе контекста.
        
        Args:
            user_vibe: Отношение пользователя (-100 до 100)
            chat_active: Активен ли чат
            last_response_quality: Качество последнего ответа (0-1)
        """
        # Адаптация весов
        if user_vibe < -50:
            # Пользователь негативен — избегаем конфликта
            self._set_weight(MotivationType.AVOID_CONFLICT, 0.8)
            self._set_weight(MotivationType.ENGAGE_CHAT, 0.2)
        elif user_vibe > 50:
            # Пользователь позитивен — вовлекаемся
            self._set_weight(MotivationType.ENGAGE_CHAT, 0.8)
            self._set_weight(MotivationType.LEARN_USERS, 0.6)
        else:
            # Нейтрально — баланс
            for key in self.current_weights:
                self.current_weights[key] = self._clamp_weight(self.BASE_WEIGHTS[key])

        # Если последний ответ был плохим — стремимся быть полезнее
        if last_response_quality < 0.3:
            self._set_weight(MotivationType.BE_HELPFUL, 0.8)

        # Task 7.12.2: Усиленная реакция на фидбек (на основе чувствительности)
        if last_response_quality < 0.4:
            # Плохой ответ — повышаем BE_HELPFUL и ENGAGE_CHAT (хотим исправиться)
            boost = 0.2 * self.feedback_sensitivity
            self._set_weight(MotivationType.BE_HELPFUL,
                self.current_weights[MotivationType.BE_HELPFUL] + boost)
            self._set_weight(MotivationType.ENGAGE_CHAT,
                self.current_weights[MotivationType.ENGAGE_CHAT] + boost * 0.5)
        elif last_response_quality > 0.8:
            # Отличный ответ — укрепляем текущую стратегию
            self._set_weight(MotivationType.MAINTAIN_MOOD,
                self.current_weights[MotivationType.MAINTAIN_MOOD] + 0.1 * self.feedback_sensitivity)

        # Task 7.12.1: Добавляем случайный "шум" для имитации живого поведения
        for goal in self.current_weights:
            noise = random.uniform(-self.noise_level, self.noise_level)
            self._set_weight(goal, self.current_weights[goal] + noise)

        # Вычисляем доминирующую цель
        self._calculate_dominant_goal()
        
        self.last_update = time.time()
    
    def _calculate_dominant_goal(self) -> None:
        """Вычисляет доминирующую цель на основе весов."""
        if not self.current_weights:
            self.dominant_goal = None
            return
        
        max_weight = max(self.current_weights.values())
        dominant_goals = [
            goal for goal, weight in self.current_weights.items()
            if weight == max_weight
        ]
        
        # Если несколько равных — выбираем первую
        self.dominant_goal = dominant_goals[0] if dominant_goals else None
        
        # Записываем в историю
        self.goal_history.append({
            "timestamp": time.time(),
            "dominant_goal": self.dominant_goal.value if self.dominant_goal else None,
            "weights": {k.value: v for k, v in self.current_weights.items()}
        })
        
        # Храним последние 100 записей
        self.goal_history = self.goal_history[-100:]
    
    def get_goal_bonus(self, action_type: str) -> float:
        """
        Возвращает бонус к score для типа действия.
        
        Args:
            action_type: Тип действия (respond, search, learn, etc.)
        
        Returns:
            float: Бонус от -0.5 до +0.5
        """
        if not self.dominant_goal:
            return 0.0
        
        bonuses = {
            MotivationType.ENGAGE_CHAT: {
                "respond": 0.3,
                "initiate": 0.5,
                "silent": -0.3
            },
            MotivationType.LEARN_USERS: {
                "ask_question": 0.4,
                "learn_fact": 0.5,
                "respond": 0.1
            },
            MotivationType.AVOID_CONFLICT: {
                "respond": -0.2,
                "silent": 0.3,
                "agree": 0.4,
                "argue": -0.5
            },
            MotivationType.BE_HELPFUL: {
                "search": 0.4,
                "answer": 0.3,
                "help": 0.5
            },
            MotivationType.MAINTAIN_MOOD: {
                "positive_response": 0.3,
                "neutral_response": 0.1,
                "negative_response": -0.3
            }
        }
        
        goal_bonuses = bonuses.get(self.dominant_goal, {})
        return goal_bonuses.get(action_type, 0.0)
    
    def get_dominant_goal_description(self) -> str:
        """Возвращает описание доминирующей цели для промпта."""
        if not self.dominant_goal:
            return "Нет активной цели"
        
        descriptions = {
            MotivationType.ENGAGE_CHAT: "🗣️ Вовлечение в диалог (хочется общаться)",
            MotivationType.LEARN_USERS: "📚 Изучение собеседника (интересно узнать больше)",
            MotivationType.AVOID_CONFLICT: "🛡️ Избегание конфликта (лучше промолчать)",
            MotivationType.BE_HELPFUL: "🤝 Быть полезным (стремление помочь)",
            MotivationType.MAINTAIN_MOOD: "😊 Поддержание настроения (позитивный тон)"
        }
        
        return descriptions.get(self.dominant_goal, "Неизвестная цель")

    def get_dynamic_goal(self) -> MotivationType:
        """
        Возвращает текущую динамическую цель (Task 10.6).
        
        Returns:
            MotivationType: ENGAGE, OBSERVE или AVOID
        """
        # Сравниваем только новые цели
        new_goals = {
            MotivationType.ENGAGE: self.current_weights.get(MotivationType.ENGAGE, 0.5),
            MotivationType.OBSERVE: self.current_weights.get(MotivationType.OBSERVE, 0.3),
            MotivationType.AVOID: self.current_weights.get(MotivationType.AVOID, 0.1)
        }
        
        return max(new_goals, key=new_goals.get)

    def apply_goal_decay(self) -> None:
        """
        Применяет затухание целей к базовым значениям (Task 10.6).
        
        Вызывается периодически для возврата к нормальному состоянию.
        """
        current_time = time.time()
        time_since_change = current_time - self.last_goal_change
        
        # Затухание со временем
        if time_since_change > 60:  # Через 1 минуту начинаем затухание
            decay_factor = min(1.0, self.goal_decay * (time_since_change / 60))
            
            for goal in [MotivationType.ENGAGE, MotivationType.OBSERVE, MotivationType.AVOID]:
                base = self.BASE_WEIGHTS[goal]
                current = self.current_weights[goal]
                
                # Плавный возврат к базовому значению
                self.current_weights[goal] = current + (base - current) * decay_factor
                self.current_weights[goal] = max(0.1, min(1.0, self.current_weights[goal]))

    def record_action(self, action_type: str, success: bool = True) -> None:
        # BEACON: B35_ACTION_RECORDING
        """
        Записывает действие для адаптации мотиваций.
        Task 7.12: Living Motivation.
        Task 10.6: Motivation 2.0.

        Args:
            action_type: Тип действия
            success: Успешно ли выполнено
        """
        if action_type == "chat":
            self.chat_count += 1
        elif action_type == "conflict_avoided":
            self.conflicts_avoided += 1
        elif action_type == "user_learned":
            self.users_learned += 1

        # Task 10.6: Реакция на фидбек с новыми целями
        elif action_type == "positive_response":
            # Позитивный ответ — укрепляем ENGAGE
            self._set_weight(MotivationType.ENGAGE,
                self.current_weights[MotivationType.ENGAGE] + 0.12)
            self._set_weight(MotivationType.MAINTAIN_MOOD,
                self.current_weights[MotivationType.MAINTAIN_MOOD] + 0.08)
            if success:
                self._set_weight(MotivationType.BE_HELPFUL,
                    self.current_weights[MotivationType.BE_HELPFUL] + 0.05)
            self.last_goal_change = time.time()

        elif action_type == "poor_response":
            # Негативный ответ — повышаем AVOID или OBSERVE
            self._set_weight(MotivationType.AVOID,
                self.current_weights[MotivationType.AVOID] + 0.15)
            self._set_weight(MotivationType.OBSERVE,
                self.current_weights[MotivationType.OBSERVE] + 0.1)
            self.last_goal_change = time.time()

        # Адаптация на основе статистики — legacy + новые цели
        if self.chat_count > 10:
            # Много общался — снижаем стремление к общению
            self._set_weight(MotivationType.ENGAGE_CHAT,
                self.current_weights[MotivationType.ENGAGE_CHAT] * 0.8)
            self._set_weight(MotivationType.ENGAGE,
                self.current_weights[MotivationType.ENGAGE] * 0.85)

        if self.conflicts_avoided > 5:
            # Много конфликтов избежал — повышаем осторожность
            self._set_weight(MotivationType.AVOID_CONFLICT,
                self.current_weights[MotivationType.AVOID_CONFLICT] + 0.1)
            self._set_weight(MotivationType.AVOID,
                self.current_weights[MotivationType.AVOID] + 0.08)
    
    def get_stats(self) -> Dict:
        """Возвращает статистику мотиваций."""
        return {
            "dominant_goal": self.dominant_goal.value if self.dominant_goal else None,
            "weights": {k.value: v for k, v in self.current_weights.items()},
            "chat_count": self.chat_count,
            "conflicts_avoided": self.conflicts_avoided,
            "users_learned": self.users_learned
        }
    
    def reset(self) -> None:
        """Сбрасывает мотивации к базовым значениям."""
        self.current_weights = dict(self.BASE_WEIGHTS)
        self.dominant_goal = None
        self.chat_count = 0
        self.conflicts_avoided = 0
        self.users_learned = 0
