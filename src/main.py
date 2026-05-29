import time
import re
import logging
import asyncio
import os
from typing import Optional, Dict, Any, List
from datetime import datetime

from src.core.config import Config
from src.core.llm_client import LLMAdapter
from src.core.social import SocialLogic
from src.memory.database import UserProfileManager, ShortTermMemory, EpisodicMemory, WorldContextManager, SocialJournalManager, RelationshipGraphManager, AgentStatePersistence
from src.memory.wiki_manager import WikiManager
from src.core.prompt_builder import PromptBuilder
from src.cognitive.cognitive_core import CognitiveCore
from src.intelligence.response_decider import ResponseDecider
from src.memory.marketing import MarketingManager
from src.intelligence.tools import ToolManager
from src.core.metrics import MetricsManager
from src.intelligence.mood import MoodManager, MoodState
from src.cognitive.knowledge_guard import KnowledgeGuard
from src.core.response_engine import ResponseEngine
from src.cognitive.context_filter import ContextFilter
from src.cognitive.social_filter import SocialFilter

# Импорт модулей эволюции
from src.intelligence.identity import Identity
from src.intelligence.personality import PersonalityEngine
from src.learning.reflection import Reflection
from src.intelligence.inner_voice import InnerDialogue
from src.intelligence.trend_watcher import TrendWatcher
from src.intelligence.motivation import MotivationSystem
from src.intelligence.relationship import RelationshipAnalyzer
from src.cognitive.knowledge_guard import GuardMode
from src.core.logging_setup import setup_logging

setup_logging()
logger = logging.getLogger(__name__)

_THINK_TAG_RE = re.compile(
    r'<(?:think|thought|inner).*?>.*?</(?:think|thought|inner)>',
    flags=re.DOTALL | re.IGNORECASE,
)


def _strip_think_tags(text: str) -> str:
    return _THINK_TAG_RE.sub('', text).strip()


def _fire_and_log(coro) -> asyncio.Task:
    task = asyncio.create_task(coro)
    task.add_done_callback(
        lambda t: logger.error(f"[TASK] Background task error: {t.exception()!r}")
        if not t.cancelled() and t.exception() is not None else None
    )
    return task


class PersonaAgent:
    """
    Social Persona Agent (v3.3) — HARDENED ORCHESTRATOR.
    """

    @property
    def current_date(self):
        return datetime.now().strftime("%d.%m.%Y %H:%M (%A)")

    def __init__(self, persona_name="Алексей", persona_file="persona.md", force_llm=None):
        # BEACON: B06_AGENT_INIT
        # BEACON: B31_META_LEARNING_FULL_LOOP
        # BEACON: B32_PERSONALITY_FEEDBACK_INTEGRATION
        self.persona_name = persona_name
        self.persona_file = persona_file
        self.config = Config()
        
        # Выбор LLM (Task 46: Arena Support)
        llm_type = force_llm or ("qwen" if self.config.USE_QWEN_CLI else "gemini" if self.config.USE_GEMINI_CLI else "openrouter")
        
        if llm_type == "qwen":
            from src.core.qwen_cli_adapter import QwenCLIAdapter
            self.llm = QwenCLIAdapter(self.config.QWEN_COMMAND)
        elif llm_type == "gemini":
            from src.core.gemini_cli_adapter import GeminiCLIAdapter
            self.llm = GeminiCLIAdapter(self.config.GEMINI_COMMAND)
        else:
            self.llm = LLMAdapter(self.config.OPENROUTER_API_KEY, self.config.MODEL)

        self.persona_profile = self._load_persona_profile()
        self.prompt_engine = PromptBuilder(self.persona_profile)

        # Модульные движки
        self.cognitive = CognitiveCore(self.llm)
        self.decider = ResponseDecider()
        self.marketing = MarketingManager()
        self.metrics = MetricsManager()
        self.social_journal = SocialJournalManager()
        self.mood = MoodManager()
        self.knowledge_guard = KnowledgeGuard()
        self.response_engine = ResponseEngine(self.llm, self.knowledge_guard)
        self.context_filter = ContextFilter()
        self.social_filter = SocialFilter()

        # Модули интеллекта и эволюции
        self.identity = Identity(self.llm)
        self.personality = PersonalityEngine()
        self.reflective_layer = Reflection(self.llm)

        self.memory_users = UserProfileManager()
        self.world_context = WorldContextManager()
        self.relationships_graph = RelationshipGraphManager()
        self.wiki = WikiManager()
        self.tools = ToolManager(self.llm, self.world_context)
        self.inner_voice = InnerDialogue(self.llm)
        self.motivation = MotivationSystem()
        self.trend_watcher = TrendWatcher(self.tools)
        self.persistence = AgentStatePersistence()
        self._relationship_analyzer = RelationshipAnalyzer(self.llm)
        self._db_initialized = False
        self._db_init_lock = asyncio.Lock()
        self._message_count = 0

        self.chat_memories_short = {}
        # BEACON: B07_CHAT_CONTEXT_MGR
        self.chat_memories_episodic = {}
        self.chat_socials = {}

    async def _ensure_db_initialized(self):
        if self._db_initialized:
            return
        async with self._db_init_lock:
            if self._db_initialized:
                return
            try:
                await self.memory_users.init_async()
                await self.metrics.init_async()
                await self.wiki.init_async()
                await self.social_journal.init_async()
                await self.persistence.init_async()
                await self.world_context.init_async()
                await self.relationships_graph.init_async()
                await self.mood.load_state(self.persistence)
                await self.personality.load_state(self.persistence)
                await self.identity.load_state(self.persistence)
                logger.info("[INIT] Состояние личности загружено из SQLite")
                self._db_initialized = True
            except Exception as e:
                logger.error(f"[INIT] Ошибка БД: {e}")

    def _load_persona_profile(self) -> str:
        path = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'config', self.persona_file)
        try:
            with open(path, 'r', encoding='utf-8') as f:
                return f.read()
        except OSError:
            return f"{self.persona_name}, IT-специалист."

    def _get_chat_context(self, chat_id: str):
        cid = str(chat_id)
        if cid not in self.chat_memories_short:
            self.chat_memories_episodic[cid] = EpisodicMemory()
            self.chat_memories_short[cid] = ShortTermMemory(chat_id=cid, llm_adapter=self.llm)
            self.chat_socials[cid] = SocialLogic()
        return self.chat_memories_short[cid], self.chat_memories_episodic[cid], self.chat_socials[cid]

    # BEACON: B09_ON_MESSAGE_CORE
    # BEACON: B44_FULL_PIPELINE
    # BEACON: B63_FAST_TRACK
    async def on_message(self, user_id, text, chat_id, user_name=None, mentioned=False, message=None, image_url=None, platform="telegram"):
        """ФИНАЛЬНЫЙ КОНВЕЙЕР V45: Orchestrator Pattern."""
        start_time = time.time()
        await self._ensure_db_initialized()

        # === ШАГ 1: Подготовка данных ===
        memory_short, memory_episodic, social = self._get_chat_context(chat_id)
        user_profile = await self.memory_users.get_user_profile_async(user_id)
        if user_name and user_name != user_profile.get('name'):
            await self.memory_users.update_user_async(user_id, name=user_name)
        history = await memory_short.get(limit=15)
        history_text = self._build_history_text(history)

        # === ШАГ 2: Анализ (LLM #1) ===
        # BEACON: B08_COGNITIVE_ANALYSIS
        analysis = await self.cognitive.analyze(
            text=text, history_text=history_text, persona_name="Алексей",
            mood_state=self.mood.get_state().value, emotion_state=self.mood.get_description(),
            current_date=self.current_date,
        )
        vibe_delta = analysis.get("vibe_delta", 0)
        user_state = analysis.get("user_state", "Chill")
        topic = analysis.get("topic_category", "general")
        active_name = user_name or user_profile.get('name') or "собеседник"

        # Task 34.3: Shadow Topic Guard
        if self.social_filter.evaluate_shadow_risk(analysis):
            shadow_topic = analysis.get("shadow_topic", "unknown")
            logger.info(f"[SHADOW_EXIT] Тема '{shadow_topic}' сброшена для {active_name}")
            _fire_and_log(self.social_journal.add_event(str(chat_id), user_id, "shadow_exit", f"Тема: {shadow_topic}"))
            await memory_short.add("user", f"{active_name}: {text}")
            deflection = "Слушай, давай не будем об этом — тема так себе, как код без тестов."
            await memory_short.add("assistant", deflection)
            return {"response": deflection, "should_react": False, "correction": None}

        # Task 47.1: Перехват напоминаний ДО основного пайплайна
        # BEACON: B11_TOOL_EXECUTION
        # BEACON: B36_PROACTIVE_SEMANTIC_SEARCH
        if "напомн" in text.lower() or "будильник" in text.lower():
            try:
                reminder_result = self.tools.execute_sync("reminders", text)
                if reminder_result and reminder_result.startswith("REMINDER_TEMPLATE:"):
                    parts = reminder_result.split(":")
                    try:
                        delay = int(parts[1])
                    except (ValueError, IndexError):
                        logger.warning(f"[REMINDER] Malformed LLM output: {reminder_result!r}")
                        delay = 0
                    remind_msg = ":".join(parts[2:])
                    self.tools.tools['reminders'].add_reminder(user_id, str(chat_id), remind_msg, delay)
                    if delay >= 3600:
                        display_time = f"{delay // 3600} ч"
                    elif delay >= 60:
                        display_time = f"{delay // 60} мин"
                    else:
                        display_time = f"{delay} сек"
                    await memory_short.add("user", f"{active_name}: {text}")
                    response = f"⏰ Ок, напомню через {display_time}: «{remind_msg}»"
                    await memory_short.add("assistant", response)
                    logger.info(f"[REMINDER] Создано: '{remind_msg}' через {delay}с для {active_name}")
                    _fire_and_log(self.social_journal.add_event(str(chat_id), user_id, "reminder", f"{remind_msg} через {delay}с"))
                    return {"response": response, "should_react": False, "correction": None}
            except Exception as e:
                logger.error(f"[REMINDER INTERCEPT ERROR] {e}")

        # === ШАГ 3: Социальное обновление ===
        social.update_atmosphere(vibe_delta)
        self.mood.update_circadian_rhythms()
        self.mood.apply_decay()
        self.mood.update(0.0, vibe_delta)
        social.set_emotional_state(self.mood.get_state().value)
        vibe_score = await self.memory_users.get_vibe_score(user_id)
        interaction_count = user_profile.get("interaction_count", 0)
        actual_trust_score = social.calculate_trust_score(vibe_score, interaction_count)
        self.personality.update_role({"market_data_required": topic in ["finance", "crypto"], "user_vibe": vibe_score})
        self.motivation.update_motivations(user_vibe=vibe_score, chat_active=True, last_response_quality=0.5)

        # === ШАГ 4: Решение об ответе ===
        # BEACON: B10_DECISION_LOGIC
        is_about_me = bool(re.search(r"\b(алексей|лех[аеу]|лёх[аеу]|бот|робот|ии|нейронка)\b", text.lower()))
        should_reply, _ = self.decider.decide_with_social(
            social_logic=social, mentioned=mentioned, vibe_score=vibe_score,
            trust_score=actual_trust_score, interaction_count=interaction_count,
            has_forced_trigger=is_about_me or analysis.get("search_required", False),
            cognitive_thoughts=analysis
        )
        if not should_reply and not mentioned and not is_about_me:
            return {"response": None, "should_react": False, "correction": None}

        # === ШАГ 5: Сборка промпта ===
        prompt, response_strategy = await self._assemble_prompt(
            text=text, history=history, history_text=history_text, social=social,
            user_profile=user_profile, memory_episodic=memory_episodic, memory_short=memory_short,
            user_id=user_id, chat_id=str(chat_id), active_name=active_name,
            actual_trust_score=actual_trust_score, topic=topic, user_state=user_state,
            vibe_delta=vibe_delta, analysis=analysis, platform=platform,
        )

        # === ШАГ 6: Генерация и Рефлексия ===
        # BEACON: B13_REFLECTION_LAYER
        # BEACON: B14_LEARNING_LOOP
        strict_topics = ["finance", "crypto", "news", "facts"]
        self.knowledge_guard.set_mode(GuardMode.STRICT if topic in strict_topics else GuardMode.CASUAL)
        response, correction = await self._generate_with_retry(prompt, history, topic, history_text, response_strategy)

        # === ШАГ 7: Финализация ===
        await self._handle_post_response(
            response=response, text=text, active_name=active_name, user_id=user_id,
            vibe_delta=vibe_delta, topic=topic, platform=platform, analysis=analysis,
            memory_short=memory_short, memory_episodic=memory_episodic, social=social,
            history=history, start_time=start_time,
        )
        return {"response": response, "should_react": False, "correction": correction}

    async def _assemble_prompt(
        self,
        text: str,
        history: List,
        history_text: str,
        social,
        user_profile: Dict,
        memory_episodic,
        memory_short,
        user_id: str,
        chat_id: str,
        active_name: str,
        actual_trust_score: int,
        topic: str,
        user_state: str,
        vibe_delta: int,
        analysis: Dict,
        platform: str,
    ) -> tuple:
        """Builds the system prompt and selects the inner-voice response strategy."""
        # BEACON: B12_SYSTEM_PROMPT_CONSTRUCTION
        memory_layer = await self._get_memory_layer(text, memory_episodic, user_id, active_name)
        alliance_layer = await self._get_alliance_layer(memory_short)
        empathy_layer = self._get_empathy_layer(vibe_delta)
        if self.mood.is_sleepy():
            empathy_layer += "\n😴 РЕЖИМ УСТАЛОСТИ: Отвечай коротко, лениво, можешь сказать что засыпаешь. Не развивай тему."

        rel_rank = self._relationship_analyzer.get_relationship_rank(actual_trust_score)

        self.context_filter.increment_counter(chat_id)
        location_context = ""
        if self.context_filter.should_use_context(chat_id, "location", text):
            location_context = "Ты живешь в Валенсии. Можешь упомянуть это, если реально к месту."

        wiki_dossier = ""
        try:
            wiki_dossier = await self.wiki.read_user_dossier(active_name) or ""
        except Exception:
            pass
        user_dossier = f"Факты: {user_profile.get('notes', 'нет')}"
        if wiki_dossier:
            user_dossier += f"\nДосье:\n{wiki_dossier}"
        belief_ctx = self.identity.get_belief_system()
        opinion_ctx = self.identity.get_opinion_context()
        if belief_ctx:
            user_dossier += f"\nТвои убеждения: {belief_ctx}"
        if opinion_ctx:
            user_dossier += f"\nТвои мнения: {opinion_ctx}"
        motivation_desc = self.motivation.get_dominant_goal_description()
        if motivation_desc and motivation_desc != "Нет активной цели":
            user_dossier += f"\nТвоя текущая мотивация: {motivation_desc}"
        if location_context:
            user_dossier += f"\n{location_context}"

        marketing_injection = ""
        sales_info = await self.memory_users.get_sales_state_async(user_id)
        if sales_info.get("state") == "warming_up":
            product = self.marketing.get_product_by_id(sales_info.get("product_id"))
            if product and actual_trust_score >= product.get("trust_required", 50):
                marketing_injection = f"Нативно поделись опытом: '{product['personal_experience']}'. Дай ссылку: {product.get('url', '')}"
        elif sales_info.get("state") == "idle":
            matched = self.marketing.find_matched_product(text, topic)
            if matched and actual_trust_score >= matched.get("trust_required", 50):
                await self.memory_users.set_sales_state_async(user_id, "warming_up", str(matched.get("id", "")))
                marketing_injection = f"Тебе знакома эта тема. Скажи: '{matched.get('warmup_phrase', '')}'"
                logger.info(f"[MARKETING] Воронка: {active_name} -> warming_up, продукт: {matched['product_name']}")
                _fire_and_log(self.social_journal.add_event(chat_id, user_id, "marketing", f"Продукт: {matched['product_name']}"))

        prompt = self.prompt_engine.build(
            text=text, history_text=history_text, current_date=self.current_date,
            atmosphere=social.get_atmosphere_metrics(), user_name=active_name,
            memory_context=memory_layer, user_dossier=user_dossier,
            alliance_layer=alliance_layer, empathy_mode=empathy_layer,
            social_rank=rel_rank, user_state=user_state, platform=platform,
            marketing_injection=marketing_injection
        )

        response_strategy = "ответить"
        try:
            inner = await asyncio.wait_for(
                self.inner_voice.think(history, self.identity.get_belief_system(),
                                       self.mood.get_description(), user_profile),
                timeout=8.0
            )
            chosen = inner.get("chosen", "")
            tone = inner.get("response_tone", "")
            if chosen:
                response_strategy = chosen
            if tone:
                prompt += f"\n\nТОН ОТВЕТА: {tone}."
        except asyncio.TimeoutError:
            logger.debug("[INNER_VOICE] Timeout — using default strategy")
        except Exception as e:
            logger.debug(f"[INNER_VOICE] Error: {e}")

        return prompt, response_strategy

    async def _handle_post_response(
        self,
        response: Optional[str],
        text: str,
        active_name: str,
        user_id: str,
        vibe_delta: int,
        topic: str,
        platform: str,
        analysis: Dict,
        memory_short,
        memory_episodic,
        social,
        history: List,
        start_time: float,
    ) -> None:
        """Saves memories, fires background tasks, and logs pipeline metrics."""
        elapsed = time.time() - start_time
        if response:
            await memory_short.add("user", f"{active_name}: {text}")
            await memory_short.add("assistant", response)
            social.mark_agent_spoke()
            _fire_and_log(self._add_episode(memory_episodic, active_name, text, response, topic))
            self.motivation.record_action("positive_response", True)
            new_info = self._extract_info(analysis)
            if new_info:
                await self.memory_users.update_user_async(user_id=user_id, vibe_delta=vibe_delta, notes=new_info)
                _fire_and_log(self._compile_user_wiki(active_name, new_info))
                if analysis.get("goals"):
                    _fire_and_log(self._research_topic_background(analysis["goals"]))
            # BEACON: B15_PROACTIVE_TICK
            _fire_and_log(self.memory_users.record_emotional_impact(
                user_id=user_id, mood_state=self.mood.get_state().value,
                valence=self.mood.valence, energy=self.mood.energy, vibe_delta=vibe_delta
            ))
            _fire_and_log(self._background_learning(text, response, history, user_id, analysis))
            _fire_and_log(self.metrics.log("pipeline", "response_sent", 1, {"platform": platform, "topic": topic}))
            _fire_and_log(self.metrics.log("pipeline", "latency_ms", int(elapsed * 1000), {"platform": platform}))
        else:
            self.motivation.record_action("poor_response", False)
            _fire_and_log(self.metrics.log("pipeline", "response_skipped", 1, {"platform": platform}))

        self._message_count += 1
        if self._message_count % 50 == 0:
            _fire_and_log(self._save_agent_state())
        logger.info(f"[CORE_V45] {active_name} on {platform} -> {elapsed:.2f}s")

    def _build_history_text(self, history):
        now = time.time()
        parts = []
        for m in history:
            diff = now - m.get('timestamp', 0)
            tag = "только что" if diff < 60 else f"{int(diff//60)}м назад"
            if m['role'] == 'assistant':
                parts.append(f'<message from="Алексей" time="{tag}">{m["content"]}</message>')
            else:
                # content уже содержит "Имя: текст" — разделяем
                content = m['content']
                if ': ' in content:
                    name, msg = content.split(': ', 1)
                    parts.append(f'<message from="{name}" time="{tag}">{msg}</message>')
                else:
                    parts.append(f'<message from="Собеседник" time="{tag}">{content}</message>')
        return '\n'.join(parts)

    async def _get_memory_layer(self, text, memory_episodic, user_id, active_name):
        res = ""
        sem = await memory_episodic.semantic_search(text, top_k=1)
        if sem: res = f"Из памяти: {sem[0]['summary']}\n"
        last_emo = await self.memory_users.get_last_emotional_memory(user_id)
        if last_emo:
            res += f"Твой прошлый опыт с {active_name}: {last_emo['mood_state']}."
        return res

    async def _get_alliance_layer(self, memory_short):
        try:
            msgs = await memory_short.get(limit=15)
            vibe = await self._relationship_analyzer.analyze_group_dynamics(msgs)
            return f"ГРУППОВОЙ ВАЙБ: {vibe}"
        except Exception:
            return ""

    # BEACON: B80_EMPATHY_MODE
    def _get_empathy_layer(self, vibe_delta):
        if vibe_delta <= -5:
            try:
                path = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'skills', 'empathy_response.md')
                with open(path, 'r', encoding='utf-8') as f:
                    return f"\n🚨 РЕЖИМ ЭМПАТИИ (АКТИВИРОВАН):\n{f.read()}\n"
            except OSError:
                pass
        return ""

    async def _generate_with_retry(self, prompt, history, topic, history_text, goal="ответить"):
        """BEACON: B13_REFLECTION_LAYER, B14_LEARNING_LOOP"""
        response = await self.response_engine.generate(
            context=history, memory="", personality=self.persona_profile,
            goal=goal, system_prompt=prompt, topic_category=topic, short_history=history
        )
        if not response:
            return None, None

        response = _strip_think_tags(response)

        # Проверка бот-маркеров сразу после генерации
        is_clean, _ = self.social_filter.check_response(response)
        if not is_clean:
            logger.info("[SOCIAL_FILTER] Бот-маркер в ответе — перегенерация")

        eval_res = await self.reflective_layer.evaluate(response, history_text)

        # Попытка 2: full LLM evaluate (не evaluate_fast)
        if self.reflective_layer.should_regenerate(eval_res) or not is_clean:
            logger.info(f"[RETRY-1] quality={eval_res.get('quality')}, issues={eval_res.get('issues')}")
            response2 = await self.response_engine.generate(
                context=history, memory="", personality=self.persona_profile,
                goal="ответить короче и точнее, говори только как живой человек",
                system_prompt=prompt, topic_category=topic, short_history=history
            )
            if response2:
                response2 = _strip_think_tags(response2)
                eval_res2 = await self.reflective_layer.evaluate(response2, history_text)
                if eval_res2.get("quality", 0) >= eval_res.get("quality", 0):
                    response, eval_res = response2, eval_res2

        # Попытка 3 с жёсткой директивой
        if self.reflective_layer.should_regenerate(eval_res):
            logger.info(f"[RETRY-2] quality={eval_res.get('quality')}, issues={eval_res.get('issues')}")
            response3 = await self.response_engine.generate(
                context=history, memory="", personality=self.persona_profile,
                goal="одно короткое неформальное предложение, ты Алексей — живой человек, никакого ИИ",
                system_prompt=prompt, topic_category=topic, short_history=history
            )
            if response3:
                response3 = _strip_think_tags(response3)
                eval_res3 = self.reflective_layer.evaluate_fast(response3)
                if eval_res3.get("quality", 0) >= eval_res.get("quality", 0):
                    response, eval_res = response3, eval_res3

        # Terminal refusal если все три попытки провалились
        if not eval_res.get("passed", True) and eval_res.get("quality", 1.0) < 0.3:
            logger.warning("[TERMINAL_REFUSAL] Все попытки провалились — in-character отказ")
            response = eval_res.get("correction_hint", "Чёт завис, напиши ещё раз")
            return response, None

        # Correction при серьёзных проблемах (quality < 0.4 или identity_loss)
        correction = None
        if not eval_res.get("passed", True):
            issues = eval_res.get("issues", [])
            quality = eval_res.get("quality", 0.5)
            if quality < 0.4 or "identity_loss" in issues:
                correction = eval_res.get("correction_hint", "Чёт я загнул, забей.")

        return response, correction

    async def _save_agent_state(self) -> None:
        """Сохраняет mood, personality, identity в SQLite."""
        try:
            await self.mood.save_state(self.persistence)
            await self.personality.save_state(self.persistence)
            await self.identity.save_state(self.persistence)
            logger.debug("[STATE] Состояние личности сохранено")
        except Exception as e:
            logger.error(f"[STATE] Ошибка сохранения: {e}")

    async def _add_episode(self, memory_episodic, user_name: str, user_text: str, response: str, topic: str):
        """Фиксирует обмен в эпизодической памяти."""
        try:
            summary = f"{user_name} спросил про {topic}: «{user_text[:80]}». Алексей: «{response[:80]}»"
            await memory_episodic.add_episode(summary, importance=5)
        except Exception as e:
            logger.debug(f"[EPISODE] Error: {e}")

    def _extract_info(self, analysis):
        facts = analysis.get("facts")
        goals = analysis.get("goals")
        parts = []
        if facts and str(facts).lower() not in ["none", "null"]: parts.append(f"ФАКТЫ: {facts}")
        if goals and str(goals).lower() not in ["none", "null"]: parts.append(f"ЦЕЛИ: {goals}")
        return "\n".join(parts) if parts else None

    # BEACON: B76_WIKI_COMPILE
    async def _compile_user_wiki(self, user_name: str, new_facts: str):
        """Task 47.1: Обновление Wiki-досье без мета-комментариев."""
        try:
            old_dossier = await self.wiki.read_user_dossier(user_name)
            prompt = f"Ты архивариус. Обнови Markdown-досье '{user_name}'.\nСТАРОЕ: {old_dossier if old_dossier else 'Пока пусто'}\nНОВЫЕ ФАКТЫ: {new_facts}\nПРАВИЛА: 1) Вплетай органично. 2) При противоречии - обнови. 3) Верни ТОЛЬКО чистый Markdown, без вводных слов."
            new_dossier = await self.llm.generate([{"role": "user", "content": prompt}], max_tokens=1024)
            new_dossier = _strip_think_tags(new_dossier)
            new_dossier = re.sub(r'```markdown|```', '', new_dossier).strip()
            if len(new_dossier) > 10:
                await self.wiki.write_user_dossier(user_name, new_dossier)
                logger.info(f"[WIKI_COMPILE] Досье {user_name} обновлено.")
        except Exception as e:
            logger.error(f"[WIKI] Error: {e}")

    async def _research_topic_background(self, goals_text: str):
        try:
            prompt = f"Извлеки главную тему из текста. Ответь 1-2 словами на русском, без точек и кавычек: '{goals_text}'"
            topic_name = _strip_think_tags(
                await self.llm.generate([{"role": "user", "content": prompt}])
            )
            topic_name = topic_name.replace(".", "").replace('"', '').replace("'", "").strip()
            if not topic_name or len(topic_name) > 50:
                return
            logger.info(f"[LORE_RESEARCH] Исследую тему: '{topic_name}'")
            if await self.wiki.read_topic_info(topic_name):
                logger.info(f"[LORE_RESEARCH] Тема '{topic_name}' уже изучена, пропуск.")
                return
            info = await self.tools.execute("web_search", f"{topic_name} 2026")
            if info:
                summary = _strip_think_tags(
                    await self.llm.generate([{"role": "user", "content": f"Сделай краткую выжимку (3-5 предложений) про тему '{topic_name}' на основе: {info[:2000]}"}], max_tokens=512)
                )
                if summary and len(summary) > 20:
                    await self.wiki.write_topic_info(topic_name, summary)
                    logger.info(f"[LORE_RESEARCH] Тема '{topic_name}' записана в Wiki.")
            else:
                logger.info(f"[LORE_RESEARCH] Поиск по '{topic_name}' не дал результатов.")
        except Exception as e:
            logger.error(f"[LORE_RESEARCH] Error: {e}")

    # BEACON: B66_DREAM_PHASE
    async def _run_dream_phase(self) -> str:
        logger.info("[DREAM_PHASE] Starting night maintenance...")
        try:
            deleted = await self.world_context.clear_old_context(days=3)
            v_drift = await self.memory_users.apply_vibe_drift(days=7)
            r_drift = await self.relationships_graph.apply_relationship_drift(days=14)
            # Task 48.4: Эволюция убеждений на основе событий мира
            recent_news = await self.world_context.get_recent_context(count=3, hours=24)
            beliefs_changed = 0
            for event in recent_news:
                try:
                    result = await self.identity.process_global_event(event)
                    if result.get("drift_applied"):
                        beliefs_changed += 1
                except Exception:
                    pass
            # Task 48.13: Перезагрузка продуктов
            self.marketing.refresh()
            # Обновление трендов для следующего дня
            await self.trend_watcher.check_trends(force=True)
            trends_count = len(self.trend_watcher.trends)
            # Сохраняем состояние личности на ночь
            await self._save_agent_state()
            return f"🌙 НОЧЬ: Удалено новостей: {deleted}, Остыло вайбов: {v_drift}, Отношений: {r_drift}, Убеждений обновлено: {beliefs_changed}, Трендов: {trends_count}"
        except Exception as e:
            return f"❌ Ошибка: {e}"

    # BEACON: B78_SHADOW_EXIT
    async def handle_silence(self, chat_id) -> Optional[str]:
        """Проактивное сообщение в тишине (v5.0 — антиспам)."""
        memory_short, _, social = self._get_chat_context(chat_id)

        # 1. Ночной режим — молчим с 00:00 до 06:00
        if self.mood.is_night_time():
            return None

        # Task 48.9: Поздний вечер (22:00-00:00) — сонная фраза вместо генерации
        if datetime.now().hour >= 22:
            phrase = self.mood.get_tired_phrase()
            if phrase:
                await memory_short.add("assistant", phrase)
                social.mark_agent_spoke()
                return phrase

        # 2. Кулдаун: 20 минут между проактивными сообщениями
        if time.time() - social.last_agent_time < 1200:
            return None

        history = await memory_short.get(limit=5)
        if not history:
            return None

        # 3. Если последнее сообщение от бота — МОЛЧИМ (антиспам: не говорим сами с собой)
        if history[-1]['role'] == 'assistant':
            return None

        # 4. Берём последнее сообщение юзера для привязки к теме
        last_user_msg = next((m['content'] for m in reversed(history) if m['role'] == 'user'), "")
        if not last_user_msg:
            return None

        try:
            # Извлекаем имя и текст из формата "Имя: текст"
            if ': ' in last_user_msg:
                speaker_name, speaker_text = last_user_msg.split(': ', 1)
            else:
                speaker_name, speaker_text = "Собеседник", last_user_msg

            # Тренды для проактивной темы
            trend_hint = ""
            if self.trend_watcher.has_fresh_trends():
                top = self.trend_watcher.get_top_trend()
                if top:
                    trend_hint = f" Если к месту, можешь упомянуть: «{top[:100]}»."

            prompt = (
                f"Ты Алексей — живой человек в чате. В чате тишина. "
                f"{speaker_name} написал: «{speaker_text}». Никто не ответил. "
                f"Продолжи ИМЕННО ЭТУ тему — задай вопрос или прокомментируй то, что сказал {speaker_name}. "
                f"НЕ ВЫДУМЫВАЙ новую тему. НЕ ной про работу и зумы.{trend_hint} "
                f"1-2 предложения, как в мессенджере."
            )
            llm_res = await self.llm.generate([{"role": "user", "content": prompt}])
            if not llm_res:
                return None
            cleaned = _strip_think_tags(llm_res)
            if cleaned and len(cleaned) > 5:
                is_clean, _ = self.social_filter.check_response(cleaned)
                if is_clean:
                    await memory_short.add("assistant", cleaned)
                    social.mark_agent_spoke()
                    return cleaned
        except Exception as e:
            logger.error(f"[SILENCE] Error: {e}")
        return None

    async def _background_learning(self, text, response, history, user_id, analysis=None):
        """Фоновая эволюция: рефлексия + адаптация личности + мнения."""
        try:
            eval_res = await self.reflective_layer.evaluate(response, "")
            vibe = await self.memory_users.get_vibe_score(user_id)
            self.personality.adjust_traits(eval_res, vibe, len(history))
            # Task 48.10: Сохранение фидбека
            self.personality.record_feedback(
                feedback_type="reflection",
                value=eval_res.get("quality", 0.5),
                context=text[:100]
            )
            # Task 48.6: Формирование мнений (тема — из CognitiveCore, не наивный split)
            if eval_res.get("passed", False) and len(text) > 20 and analysis:
                # Приоритет: topic_category → facts → None
                topic_key = None
                topic_cat = analysis.get("topic_category", "general")
                if topic_cat and topic_cat not in ["general", "greeting", "other", "small_talk"]:
                    topic_key = topic_cat.lower().strip()
                elif analysis.get("facts") and str(analysis["facts"]).lower() not in ["none", "null", "нет"]:
                    # Берём первое значимое существительное из facts
                    facts_text = str(analysis["facts"])[:100]
                    topic_key = facts_text.lower().strip()[:50]

                if topic_key and not self.identity.has_opinion(topic_key):
                    await self.identity.form_opinion(topic_key, text[:200])
                    logger.info(f"[OPINION] Сформировано мнение по теме: '{topic_key}'")
        except Exception as e:
            logger.debug(f"[BG_LEARNING] Error: {e}")

    async def close(self):
        # Graceful shutdown: ждём фоновые задачи max 3 секунды
        pending = [t for t in asyncio.all_tasks() if t is not asyncio.current_task() and not t.done()]
        if pending:
            logger.info(f"[SHUTDOWN] Ожидание {len(pending)} фоновых задач (max 3s)...")
            for t in pending:
                t.cancel()
            await asyncio.gather(*pending, return_exceptions=True)
            logger.info("[SHUTDOWN] Фоновые задачи отменены.")
        # Сохраняем состояние личности перед закрытием
        await self._save_agent_state()
        # Закрываем ВСЕ async-соединения
        try:
            self.marketing.close()
        except Exception:
            pass
        closers = [
            self.llm.close(),
            self.memory_users.close_async(),
            self.world_context.close_async(),
            self.relationships_graph.close_async(),
            self.social_journal.close_async(),
            self.persistence.close_async(),
            self.wiki.close_async(),
            self.metrics.close(),
        ]
        await asyncio.gather(*closers, return_exceptions=True)
        for m in list(self.chat_memories_short.values()):
            try:
                await m.close_async()
            except Exception:
                pass
        for m in list(self.chat_memories_episodic.values()):
            try:
                await m.close_async()
            except Exception:
                pass
        logger.info("[SHUTDOWN] Все соединения закрыты.")
