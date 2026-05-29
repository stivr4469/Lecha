import random
import time
from datetime import datetime
from enum import Enum
from typing import Dict, Optional

# BEACON: B32_MOOD_ENGINE
# BEACON: B64_CIRCADIAN_RHYTHMS


class MoodState(Enum):
    EXCITED = "возбужденное/восторженное"
    JOYFUL = "радостное/позитивное"
    SAD = "грустное/печальное"
    IRRITABLE = "раздраженное/недовольное"
    LONELY = "одинокое/задумчивое"
    NEUTRAL = "нейтральное/спокойное"
    SLEEPY = "сонное/усталое"  # Task 16.3: Новое состояние для ночного режима


class MoodManager:
    """
    Управляет эмоциональным фоном (настроением) агента.
    Использует упрощенную модель Valence-Energy (Arousal).
    
    Task 16.3: Circadian Rhythms — энергия привязана к времени суток.
    """
    def __init__(self):
        # Valence: -1.0 (негативно) до 1.0 (позитивно). Нейтрально: 0.0
        self.valence = 0.0
        # Energy: 0.0 (низкая) до 1.0 (высокая). Нейтрально: 0.5
        self.energy = 0.5
        # Task 16.3.1: Циркадная энергия (рассчитывается от времени)
        self.circadian_energy = 0.5

        self.inertia = 0.2  # Коэффициент инерции (насколько медленно меняется настроение)
        self.decay_rate = 0.05  # Насколько сильно настроение возвращается к нейтрали за шаг
        
        # Task 16.3.2: Ночной режим
        self.night_mode = False
        self.night_start = 0  # 00:00
        self.night_end = 6    # 06:00
        
    def update(self, emotion_intensity: float, feedback_score: float):
        """
        Обновляет настроение на основе входящей эмоции и фидбека.
        
        Args:
            emotion_intensity: Интенсивность эмоции пользователя (-1.0 до 1.0)
            feedback_score: Оценка взаимодействия (vibe_delta, -10 до 10 -> нормируем)
        """
        # Принудительное приведение к float для защиты от ошибок типов
        try:
            f_score = float(feedback_score)
        except (ValueError, TypeError):
            f_score = 0.0
            
        # Нормируем f_score из (-10..10) в (-1.0..1.0)
        norm_feedback = max(-1.0, min(1.0, f_score / 10.0))
        
        # Влияние на Valence: смесь интенсивности эмоции и фидбека
        target_valence = (emotion_intensity + norm_feedback) / 2.0
        self.valence = self.valence * (1 - self.inertia) + target_valence * self.inertia
        
        # Влияние на Energy: абсолютная интенсивность изменений повышает энергию
        target_energy = (abs(emotion_intensity) + abs(norm_feedback)) / 2.0
        # Энергия стремится к уровню возбуждения, но с инерцией
        # Смещаем энергию: если много активности, она растет
        self.energy = self.energy * (1 - self.inertia) + target_energy * self.inertia
        
        # Ограничиваем значения
        self.valence = max(-1.0, min(1.0, self.valence))
        self.energy = max(0.0, min(1.0, self.energy))

    def apply_decay(self):
        """
        Постепенное возвращение к нейтральному состоянию (0.0, 0.5).
        Вызывается в on_tick.
        """
        # Возврат Valence к 0.0
        if self.valence > 0:
            self.valence = max(0.0, self.valence - self.decay_rate)
        elif self.valence < 0:
            self.valence = min(0.0, self.valence + self.decay_rate)
            
        # Возврат Energy к 0.5
        if self.energy > 0.5:
            self.energy = max(0.5, self.energy - self.decay_rate)
        elif self.energy < 0.5:
            self.energy = min(0.5, self.energy + self.decay_rate)

    def get_state(self) -> MoodState:
        """Определяет категорию настроения на основе Valence и Energy."""
        # Task 16.3.2: Ночной режим — добавляем состояние SLEEPY
        if self.night_mode and self.circadian_energy < 0.3:
            return MoodState.SLEEPY
            
        if self.valence > 0.4:
            return MoodState.EXCITED if self.energy > 0.7 else MoodState.JOYFUL
        elif self.valence < -0.4:
            return MoodState.IRRITABLE if self.energy > 0.7 else MoodState.SAD
        else:
            if self.energy < 0.3:
                return MoodState.LONELY
            return MoodState.NEUTRAL

    def get_description(self) -> str:
        """Возвращает текстовое описание настроения."""
        state = self.get_state()
        return f"{state.value} (V: {self.valence:.2f}, E: {self.energy:.2f}, CE: {self.circadian_energy:.2f})"

    # Task 16.3: Circadian Rhythms methods
    def get_circadian_energy(self, hour: Optional[int] = None) -> float:
        """
        Task 16.3.1: Расчет циркадной энергии на основе времени суток.
        
        Args:
            hour: Час суток (0-23). Если None — используется текущее время.
            
        Returns:
            float: Уровень энергии (0.0-1.0)
        """
        if hour is None:
            hour = datetime.now().hour
        
        # Циркадный ритм: пик энергии днем (12:00-18:00), спад ночью (00:00-06:00)
        if 0 <= hour < 6:
            # Ночь: очень низкая энергия
            return 0.2 + (hour / 6) * 0.1  # 0.2-0.3
        elif 6 <= hour < 9:
            # Утро: подъем энергии
            return 0.3 + ((hour - 6) / 3) * 0.4  # 0.3-0.7
        elif 9 <= hour < 12:
            # Позднее утро: высокая энергия
            return 0.7 + ((hour - 9) / 3) * 0.2  # 0.7-0.9
        elif 12 <= hour < 18:
            # День: пик энергии
            return 0.9
        elif 18 <= hour < 22:
            # Вечер: спад энергии
            return 0.9 - ((hour - 18) / 4) * 0.5  # 0.9-0.4
        else:  # 22-24
            # Поздний вечер: подготовка ко сну
            return 0.4 - ((hour - 22) / 2) * 0.2  # 0.4-0.2

    def update_circadian_rhythms(self, hour: Optional[int] = None):
        """
        Task 16.3.2: Обновление циркадных ритмов и ночного режима.
        
        Args:
            hour: Час суток (0-23). Если None — используется текущее время.
        """
        if hour is None:
            hour = datetime.now().hour
        
        self.circadian_energy = self.get_circadian_energy(hour)
        
        # Task 16.3.2: Ночной режим (00:00-06:00)
        self.night_mode = (self.night_start <= hour < self.night_end)
        
        # В ночном режиме снижаем общую энергию
        if self.night_mode:
            self.energy = min(self.energy, self.circadian_energy + 0.2)

    def is_night_time(self) -> bool:
        """
        Task 16.3.2: Проверка, ночное ли сейчас время.
        Проверяет текущий час напрямую, не полагаясь на кэш.

        Returns:
            bool: True если ночной режим активен (00:00-06:00)
        """
        hour = datetime.now().hour
        return self.night_start <= hour < self.night_end

    def is_sleepy(self) -> bool:
        """
        Task 16.3.3: Проверка, хочет ли агент спать.
        
        Returns:
            bool: True если агент сонный
        """
        return self.night_mode and self.circadian_energy < 0.3

    def get_tired_phrase(self) -> str:
        """
        Task 16.3.3: Возвращает фразу усталости для ночного режима.

        Returns:
            str: Фраза о усталости или пустая строка
        """
        if not self.night_mode:
            return ""

        phrases = [
            "Слушай, я уже одним глазом сплю, давай завтра обсудим?",
            "Ночь на дворе, мне бы поспать… но ладно, что стряслось?",
            "Ты не в курсе сколько времени? Я уже валюсь с ног.",
            "Дружище, сейчас бы в кровать, но я тебя слушаю.",
            "Утро вечера мудренее, но раз спрашиваешь — отвечу."
        ]

        return random.choice(phrases)

    async def save_state(self, persistence) -> None:
        """Сохраняет valence и energy в SQLite."""
        await persistence.save("mood", {
            "valence": round(self.valence, 4),
            "energy": round(self.energy, 4),
        })

    async def load_state(self, persistence) -> None:
        """Загружает valence и energy из SQLite."""
        data = await persistence.load("mood")
        if data:
            self.valence = max(-1.0, min(1.0, float(data.get("valence", 0.0))))
            self.energy = max(0.0, min(1.0, float(data.get("energy", 0.5))))
