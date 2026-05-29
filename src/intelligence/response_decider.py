# -*- coding: utf-8 -*-
import random
import time
import logging
from typing import Tuple, Dict, Any, Optional
from dataclasses import dataclass

from src.intelligence.motivation import MotivationSystem

logger = logging.getLogger(__name__)

@dataclass
class DeciderState:
    should_reply: bool
    confidence: float
    reason: str
    trust_score: float
    vibe_score: int
    interaction_count: int

class ResponseDecider:
    """
    Упрощённый, но полностью сохраняющий логику класс принятия решения.
    Заменяет старый DecisionEngine + LLMDecision.
    Сохраняет ВСЕ веса, vibe, trust, turn-taking, forced triggers и т.д.
    """

    # BEACON: B17_DECISION_WEIGHTS
    def __init__(self, llm_adapter=None):
        self.motivation = MotivationSystem()

        # Все старые веса из DecisionEngine — полностью сохранены
        self.weights = {
            "mentioned": 15.0,
            "silence": 5.0,
            "active_chat": -5.0,
            "many_users": -8.0,
            "consecutive_msg": -15.0,
            "vibe": 0.1,
            "trust": 0.15,
            "interest": 10.0
        }
        self.last_decision_log = ""

    # BEACON: B33_PERSONAL_QUESTION_BONUS
    # BEACON: B57_MEMORY_DRIVEN_DECISION
    def decide(self,
               mentioned: bool,
               silence: bool,
               vibe_score: int = 0,
               interest_level: float = 0.5,
               turn_priority: float = 0.5,
               consecutive_agent_messages: int = 0,
               num_users: int = 1,
               trust_score: int = 50,
               interaction_count: int = 0,
               has_forced_trigger: bool = False,
               chat_active: bool = False,
               is_group_active: bool = False,
               cognitive_thoughts: Optional[Dict] = None) -> Tuple[bool, str]:

        cognitive_thoughts = cognitive_thoughts or {}

        # 🛑 АБСОЛЮТНОЕ ВЕТО (ФИКС 1): Если мозг не уверен или видит риск — социалка игнорируется
        conf = cognitive_thoughts.get("confidence", 0.5)
        risk = cognitive_thoughts.get("risk", "low")
        intent = str(cognitive_thoughts.get("intent", "")).lower()

        # 🛑 АБСОЛЮТНОЕ ВЕТО: Повышаем порог (Task 33.2.2)
        # Снижаем до 0.35, чтобы не молчать на простых вопросах (Task 33.6.4)
        is_safe_intent = intent in ["greeting", "small_talk", "social", "other"]
        threshold = 0.35 if is_safe_intent else 0.55
        
        if conf < threshold or risk == "high":
            if not has_forced_trigger:
                logger.info(f"[HARD VETO] Уверенность {conf:.2f} < {threshold} или риск {risk}. Блокирую социальные инстинкты.")
                return False, "HARD_VETO_LOW_CONFIDENCE"

        score = 0.0
        extra_score = 0.0

        # Базовые факторы
        if mentioned: score += self.weights["mentioned"]
        if silence: score += self.weights["silence"]
        if chat_active: score += self.weights["active_chat"]
        if num_users > 3: score += self.weights["many_users"]
        if consecutive_agent_messages > 0: score += self.weights["consecutive_msg"] * consecutive_agent_messages
        score += turn_priority * 10
        score += interest_level * self.weights["interest"]

        # Task 39.3: Группа в разгаре — бот снижает активность, чтобы не быть навязчивым
        if is_group_active:
            score -= 5
            logger.debug("[RESPONSE_DECIDER] Активная группа — снижаю навязчивость (-5)")

        # 🧠 ПАМЯТЬ ВЛИЯЕТ НА РЕШЕНИЕ (ФИКС 4):
        # Если юзер новичок или хейтер (trust < 20) - режем базовый скор
        # Порог снижен с 30 до 20 (Task 41 Fix)
        user_state = str(cognitive_thoughts.get("user_state", "Chill"))
        if trust_score < 20 and user_state != "Stress":
            if has_forced_trigger:
                logger.info("[RESPONSE_DECIDER] Отвечаем (Forced Trigger)")
            elif not mentioned:
                return False, "IGNORING_LOW_TRUST"
            else:
                score -= 15.0 # Пенальти за недоверие
        elif trust_score > 70:
            score += 10.0 # Бонус своим пацанам

        # Скор от вайба
        score += vibe_score * self.weights["vibe"]

        # Дополнительный скор от когнитивки
        intent = str(cognitive_thoughts.get("intent", "")).lower()
        topic = str(cognitive_thoughts.get("topic_category", "")).lower()
        
        if "question" in intent or "tech" in intent:
            extra_score += 5
            
        # Task 33.11: Экспертный интерес (Крипта, IT)
        _ct_search = " ".join([
            str(cognitive_thoughts.get("topic_category", "")),
            str(cognitive_thoughts.get("facts", "")),
            str(cognitive_thoughts.get("thoughts", "")),
        ])
        if topic in ["market", "crypto", "trading", "tech", "coding"] or any(t in _ct_search for t in ["рынок", "лонг", "шорт", "пробой", "сопротивлени"]):
            extra_score += 20.0 # Алексей не может пройти мимо битка по 70к
            logger.info("[RESPONSE_DECIDER] Тема рынка! Алексей включается в разговор.")
            
        extra_score += (conf - 0.5) * 10
        score += extra_score

        # Task 34.1.1: Outsider Penalty
        rank = str(cognitive_thoughts.get("social_rank", "Peer"))
        if rank == "Outsider":
            score -= 30.0
            logger.info("[RESPONSE_DECIDER] Собеседник - Outsider. Повышаю дистанцию.")
            
        # Определяем первичное состояние
        if has_forced_trigger:
            state = "ENGAGING" if mentioned or score > -10 else "OBSERVING"
        elif mentioned:
            state = "ENGAGING"
        elif score > 5:
            state = "ENGAGING"
        elif score > -10:
            state = "OBSERVING"
        else:
            state = "IGNORING"

        # Базовая вероятность ответа
        chance = max(0.01, min(0.99, (score + 25) / 50.0))

        if state == "IGNORING": chance = min(chance, 0.05)
        elif state == "OBSERVING": chance = min(chance, 0.3)
        if mentioned: chance = max(0.95 if vibe_score > -50 else 0.5, chance)

        # 🎯 МОТИВАЦИЯ РАБОТАЕТ (ФИКС 5): Умножаем шанс на цель
        current_goal = self.motivation.get_dynamic_goal().value
        if current_goal == "avoid":
            chance *= 0.1  # Режем шанс до 10%
            state = "IGNORING_DUE_TO_MOTIVATION"
        elif current_goal == "observe":
            chance *= 0.5  # Режем шанс вдвое
        elif current_goal == "engage":
            chance = min(0.99, chance * 1.5) # Бустим

        should_reply = random.random() < chance

        # Логирование (ТЕПЕРЬ ОНО РАБОТАЕТ)
        self.last_decision_log = (
            f"Score={score:.2f}, Goal={current_goal}, Chance={chance:.1%}, "
            f"Mentioned={mentioned}, Vibe={vibe_score}, Trust={trust_score}"
        )
        logger.debug(f"[RESPONSE_DECIDER] {self.last_decision_log}")

        return should_reply, state

    def decide_with_social(self, social_logic, mentioned: bool, **kwargs) -> Tuple[bool, str]:
        """Упрощённый вызов с социальной логикой. Task 39.3: добавлен is_group_active."""
        return self.decide(
            mentioned=mentioned,
            silence=social_logic.is_silence(),
            vibe_score=kwargs.get("vibe_score", 0),
            trust_score=kwargs.get("trust_score", 50),
            interaction_count=kwargs.get("interaction_count", 0),
            has_forced_trigger=kwargs.get("has_forced_trigger", False),
            chat_active=social_logic.is_chat_active(),
            is_group_active=social_logic.is_active_group_chat(),
            num_users=social_logic.get_active_users_count(),
            consecutive_agent_messages=social_logic.consecutive_agent_messages,
            turn_priority=social_logic.get_turn_priority(mentioned),
            cognitive_thoughts=kwargs.get("cognitive_thoughts")
        )
