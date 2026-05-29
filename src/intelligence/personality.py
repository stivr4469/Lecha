import time
from typing import Dict, Optional, List
from src.intelligence.mood import MoodState


class PersonalityEngine:
    """
    Движок личности агента с динамической адаптацией черт.
    
    Task 7.5.2: Meta-learning & Self-Reflective Adaptation.
    """
    
    def __init__(self):
        self.style = "friendly, curious, slightly witty"
        self.talkativeness = 0.4  # Общительность
        self.initiative = 0.4     # Инициативность
        
        # Дополнительные черты для адаптации
        self.empathy = 0.5        # Эмпатия
        self.humor = 0.4          # Чувство юмора
        self.formality = 0.5      # Формальность
        
        # NEW: Система ролей
        self.current_role = "CASUAL"
        self.role_descriptions = {
            "CASUAL": "Дружелюбный и активный собеседник. Поддерживает любой движ в чате.",
            "PROFESSIONAL": "Деловой эксперт. Анализирует уровни, графики и факты. Максимальный фокус на теме.",
            "SUPPORTIVE": "Эмпатичный слушатель. Помогает разобраться в сложных моментах.",
            "DEFENSIVE": "Осторожный собеседник. Не дает собой манипулировать."
        }
        
        # История изменений для meta-learning
        self.trait_history: List[Dict] = []
        self.feedback_history: List[Dict] = []

    def update_role(self, context_data: Dict):
        """Обновляет роль на основе контекста (маркет, vibe, атмосфера)."""
        is_market = context_data.get("market_data_required", False)
        vibe = context_data.get("user_vibe", 0)
        
        old_role = self.current_role
        
        if is_market:
            self.current_role = "PROFESSIONAL"
        elif vibe < -40:
            self.current_role = "DEFENSIVE"
        elif vibe > 40 and not is_market:
            self.current_role = "CASUAL"
        
        if old_role != self.current_role:
            self.trait_history.append({
                "timestamp": time.time(),
                "trait": "role",
                "old_value": old_role,
                "new_value": self.current_role,
                "reason": "context_shift"
            })
        
    def evolve(self, feedback: int):
        """
        Базовая эволюция на основе фидбека.
        
        Args:
            feedback: +1 за хороший ответ, -1 за плохой
        """
        old_talkativeness = self.talkativeness
        self.talkativeness = max(0.1, min(1.0, self.talkativeness + (0.01 if feedback > 0 else -0.01)))
        
        # Записываем изменение
        if self.talkativeness != old_talkativeness:
            self.trait_history.append({
                "timestamp": time.time(),
                "trait": "talkativeness",
                "old_value": old_talkativeness,
                "new_value": self.talkativeness,
                "reason": f"feedback={feedback}"
            })
            self.trait_history = self.trait_history[-100:]
    
    def adjust_traits(self,
                      reflection_scores: Dict,
                      user_vibe: int = 0,
                      conversation_length: int = 0) -> Dict:
        # BEACON: B23_PERSONALITY_EVOLUTION
        # BEACON: B34_POSITIVE_FEEDBACK_REACTION
        """
        Динамически изменяет черты личности + реакция на позитивный фидбек.

        Task 7.5.2: Meta-learning & Self-Reflective Adaptation.
        Task 8.2.2: Реакция на позитивный фидбек.

        Args:
            reflection_scores: Оценки из self_reflect()
            user_vibe: Отношение пользователя (-100 до 100)
            conversation_length: Длина разговора

        Returns:
            dict: Изменения черт
        """
        changes = {}

        # 1. Реакция на высокую оценку (позитивный фидбек)
        overall = reflection_scores.get("overall_score", 0.5)
        if overall > 0.75:
            old_talkativeness = self.talkativeness
            self.talkativeness = min(1.0, self.talkativeness + 0.04)
            if self.talkativeness != old_talkativeness:
                changes["talkativeness"] = f"{old_talkativeness:.2f} → {self.talkativeness:.2f} (позитивный фидбек)"

            old_humor = self.humor
            self.humor = min(1.0, self.humor + 0.03)
            changes["humor"] = f"{old_humor:.2f} → {self.humor:.2f} (позитивный фидбек)"

        # 2. Адаптация на основе роботизированности
        roboticness = reflection_scores.get("roboticness", 0.5)
        if roboticness > 0.6:
            # Слишком роботизирован — повышаем юмор и эмпатию
            old_humor = self.humor
            self.humor = min(1.0, self.humor + 0.06)
            changes["humor"] = f"{old_humor:.2f} → {self.humor:.2f} (борьба с роботизированностью)"

            old_empathy = self.empathy
            self.empathy = min(1.0, self.empathy + 0.05)
            changes["empathy"] = f"{old_empathy:.2f} → {self.empathy:.2f}"

        # 3. Адаптация на основе интереса
        interest = reflection_scores.get("interest", 0.5)
        if interest < 0.4:
            # Скучно — повышаем инициативность
            old_initiative = self.initiative
            self.initiative = min(1.0, self.initiative + 0.05)
            changes["initiative"] = f"{old_initiative:.2f} → {self.initiative:.2f}"
        elif interest > 0.8:
            # Очень интересно — немного снижаем инициативу (не перебивать)
            old_initiative = self.initiative
            self.initiative = max(0.3, self.initiative - 0.04)
            changes["initiative"] = f"{old_initiative:.2f} → {self.initiative:.2f}"

        # 4. Адаптация на основе естественности
        naturalness = reflection_scores.get("naturalness", 0.5)
        if naturalness < 0.5:
            # Неестественно — снижаем формальность
            old_formality = self.formality
            self.formality = max(0.1, self.formality - 0.05)
            changes["formality"] = f"{old_formality:.2f} → {self.formality:.2f}"

        # 5. Адаптация на основе vibe пользователя
        if user_vibe > 60:
            # Пользователь позитивен — повышаем общительность
            old_talkativeness = self.talkativeness
            self.talkativeness = min(1.0, self.talkativeness + 0.035)
            changes["talkativeness"] = f"{old_talkativeness:.2f} → {self.talkativeness:.2f} (высокий vibe)"
        elif user_vibe < -50:
            # Пользователь негативен — снижаем общительность, повышаем эмпатию
            old_talkativeness = self.talkativeness
            self.talkativeness = max(0.2, self.talkativeness - 0.05)
            changes["talkativeness"] = f"{old_talkativeness:.2f} → {self.talkativeness:.2f}"

            old_empathy = self.empathy
            self.empathy = min(1.0, self.empathy + 0.05)
            changes["empathy"] = f"{old_empathy:.2f} → {self.empathy:.2f}"

        # 6. Адаптация на основе длины разговора
        if conversation_length > 20:
            # Долгий разговор — немного снижаем инициативу (не надоедать)
            old_initiative = self.initiative
            self.initiative = max(0.3, self.initiative - 0.02)
            changes["initiative"] = f"{old_initiative:.2f} → {self.initiative:.2f}"

        # Записываем изменения
        if changes:
            self.trait_history.append({
                "timestamp": time.time(),
                "changes": changes,
                "reflection_scores": reflection_scores,
                "user_vibe": user_vibe
            })
            self.trait_history = self.trait_history[-100:]

        return changes

    def record_feedback(self,
                        feedback_type: str,
                        value: float,
                        context: str = "") -> None:
        """
        Записывает фидбек для анализа паттернов.
        
        Args:
            feedback_type: Тип фидбека ("response_length", "topic_interest", etc.)
            value: Значение фидбека
            context: Контекст
        """
        self.feedback_history.append({
            "timestamp": time.time(),
            "type": feedback_type,
            "value": value,
            "context": context[:100]
        })
        self.feedback_history = self.feedback_history[-200:]
    
    def get_trait_summary(self, mood_state=None) -> str:
        """
        Возвращает краткую сводку черт для промпта с учетом настроения.
        
        Args:
            mood_state: Текущее состояние из MoodManager
        """
        # Базовые значения
        t = self.talkativeness
        h = self.humor
        e = self.empathy
        f = self.formality
        
        # Влияние настроения (Mood 2.0)
        if mood_state:
            if mood_state == MoodState.EXCITED:
                t = min(1.0, t + 0.2)
                h = min(1.0, h + 0.2)
            elif mood_state == MoodState.JOYFUL:
                h = min(1.0, h + 0.1)
                e = min(1.0, e + 0.1)
            elif mood_state == MoodState.SAD:
                t = max(0.1, t - 0.2)
                h = max(0.0, h - 0.2)
                e = min(1.0, e + 0.1)
            elif mood_state == MoodState.IRRITABLE:
                e = max(0.1, e - 0.2)
                f = min(1.0, f + 0.2)
            elif mood_state == MoodState.LONELY:
                t = min(1.0, t + 0.1)  # Пытается общаться больше
                e = min(1.0, e + 0.1)

        return (
            f"Личность: {self.style}. "
            f"Текущий стиль: {self.role_descriptions.get(self.current_role, self.current_role)}. "
            f"Общительность: {t:.2f}. "
            f"Инициативность: {self.initiative:.2f}. "
            f"Эмпатия: {e:.2f}. "
            f"Юмор: {h:.2f}. "
            f"Формальность: {f:.2f}."
        )
    
    def get_prompt(self, mood_state=None):
        """Возвращает промпт для совместимости."""
        return self.get_trait_summary(mood_state)

    async def save_state(self, persistence) -> None:
        """Сохраняет черты личности и текущую роль в SQLite."""
        await persistence.save("personality", {
            "talkativeness": round(self.talkativeness, 4),
            "initiative": round(self.initiative, 4),
            "empathy": round(self.empathy, 4),
            "humor": round(self.humor, 4),
            "formality": round(self.formality, 4),
            "current_role": self.current_role,
        })

    async def load_state(self, persistence) -> None:
        """Загружает черты личности и роль из SQLite."""
        data = await persistence.load("personality")
        if data:
            self.talkativeness = max(0.1, min(1.0, float(data.get("talkativeness", 0.4))))
            self.initiative = max(0.1, min(1.0, float(data.get("initiative", 0.4))))
            self.empathy = max(0.1, min(1.0, float(data.get("empathy", 0.5))))
            self.humor = max(0.0, min(1.0, float(data.get("humor", 0.4))))
            self.formality = max(0.1, min(1.0, float(data.get("formality", 0.5))))
            role = data.get("current_role", "CASUAL")
            if role in self.role_descriptions:
                self.current_role = role
    
    def get_stats(self) -> Dict:
        """Возвращает статистику черт."""
        return {
            "traits": {
                "talkativeness": self.talkativeness,
                "initiative": self.initiative,
                "empathy": self.empathy,
                "humor": self.humor,
                "formality": self.formality
            },
            "trait_changes_count": len(self.trait_history),
            "feedback_count": len(self.feedback_history),
            "last_changes": self.trait_history[-1] if self.trait_history else None
        }
