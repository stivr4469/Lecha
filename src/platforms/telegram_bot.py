import asyncio
import logging
import random
import time
from datetime import datetime
from typing import Dict, Optional
from dataclasses import dataclass, field

from aiogram import Bot, Dispatcher, types
from aiogram.enums import ChatAction
from aiogram.filters import Command
from aiogram.types import ReactionTypeEmoji

from src.main import PersonaAgent
from src.core.config import Config
from src.platforms.dashboard import run_dashboard

logger = logging.getLogger(__name__)

REACTION_EMOJIS = {
    "funny": "😂", "like": "👍", "fire": "🔥", "sad": "😢",
    "love": "❤️", "thinking": "🤔"
}

@dataclass
class MessageBuffer:
    messages: list = field(default_factory=list)
    timer: Optional[asyncio.Task] = None

class MessageDebouncer:
    """Адаптивная склейка сообщений (БЕЗ УТЕЧЕК ПАМЯТИ)."""
    def __init__(self, delay: float = 2.0):
        self.delay = delay
        self.buffers: Dict[str, MessageBuffer] = {}

    async def add_message(self, chat_id: str, user_id: str, text: str, callback):
        key = f"{chat_id}:{user_id}"
        if key not in self.buffers:
            self.buffers[key] = MessageBuffer()

        buf = self.buffers[key]
        buf.messages.append(text)

        if buf.timer and not buf.timer.done():
            buf.timer.cancel()

        buf.timer = asyncio.create_task(self._wait_and_run(key, callback))

    async def _wait_and_run(self, key: str, callback):
        try:
            await asyncio.sleep(self.delay)
            buf = self.buffers.pop(key, None) # ФИКС: Удаляем буфер из памяти
            if buf and buf.messages:
                combined_text = "\n".join(buf.messages)
                await callback(combined_text)
        except asyncio.CancelledError: pass
        except Exception as e: logger.error(f"[DEBOUNCER ERROR] {e}")

# BEACON: B62_TELEGRAM_REACTIONS

class TelegramBot:
    def __init__(self):
        self.config = Config()
        self.agent = PersonaAgent()
        self.bot: Optional[Bot] = None
        self.dp = Dispatcher()
        self.bot_info = None
        self.debouncer = MessageDebouncer(delay=2.0)
        self.active_chats = set()

        self.dp.message.register(self._cmd_start, Command("start"))
        self.dp.message.register(self._cmd_status, Command("status"))
        self.dp.message.register(self._handle_message)

    async def _get_info(self) -> types.User:
        if not self.bot_info: self.bot_info = await self.bot.get_me()
        return self.bot_info

    async def _cmd_start(self, message: types.Message):
        await message.answer("Привет! Я Алексей. Пиши, пообщаемся.")

    async def _cmd_status(self, message: types.Message):
        if message.from_user.id != self.config.ADMIN_ID: return
        await message.answer(f"✅ Бот онлайн (PROD v4.0)\nАктивных чатов: {len(self.active_chats)}")

    async def _handle_message(self, message: types.Message):
        if not message.text: return
        chat_id, user_id = str(message.chat.id), str(message.from_user.id)
        
        info = await self._get_info()
        if int(user_id) == info.id: return
        self.active_chats.add(chat_id)

        is_mentioned = (message.chat.type == "private" or f"@{info.username}" in message.text or "алексей" in message.text.lower())
        full_name = message.from_user.full_name or message.from_user.username or user_id

        async def callback(combined_text: str):
            typing_task = asyncio.create_task(self._typing_loop(chat_id))
            try:
                result = await self.agent.on_message(
                    user_id=user_id, text=combined_text, chat_id=chat_id,
                    user_name=full_name, mentioned=is_mentioned, message=message
                )
                
                if result and isinstance(result, dict):
                    resp_text = result.get("response")
                    correction = result.get("correction") # Task 41.3
                    
                    # Ставим реакцию только если бот РЕШИЛ ПРОМОЛЧАТЬ, но сообщение было эмоциональным
                    if not resp_text and result.get("should_react", False):
                        await self._send_reaction(message, "funny")
                        
                    if resp_text:
                        await message.answer(resp_text)
                    
                    if correction:
                        await asyncio.sleep(random.uniform(1.0, 2.0))
                        await self.bot.send_chat_action(chat_id=chat_id, action=ChatAction.TYPING)
                        await asyncio.sleep(random.uniform(0.5, 1.5))
                        await message.answer(correction)

            except Exception as e:
                logger.error(f"[TG ERROR] {e}")
            finally:
                typing_task.cancel()

        await self.debouncer.add_message(chat_id, user_id, message.text, callback)

    async def _send_reaction(self, message: types.Message, emotion: str):
        try:
            emoji = REACTION_EMOJIS.get(emotion, "👍")
            await message.react(reaction=[ReactionTypeEmoji(emoji=emoji)])
        except Exception:
            pass

    async def _typing_loop(self, chat_id: str):
        try:
            while True:
                await self.bot.send_chat_action(chat_id=chat_id, action=ChatAction.TYPING)
                await asyncio.sleep(3.0)
        except asyncio.CancelledError: pass

    async def _on_tick_task(self):
        while True:
            await asyncio.sleep(random.randint(60, 120))
            for chat_id in list(self.active_chats):
                try:
                    response = await self.agent.handle_silence(chat_id)
                    if response:
                        await self.bot.send_message(chat_id, response)
                except Exception as e:
                    logger.error(f"[TICK] Error in chat {chat_id}: {e}")

    async def _dream_phase_task(self):
        """Dream Phase — 04:00 утра."""
        while True:
            now = datetime.now()
            if now.hour == 4 and now.minute < 5:
                try:
                    report = await self.agent._run_dream_phase()
                    if self.config.ADMIN_ID:
                        await self.bot.send_message(self.config.ADMIN_ID, report)
                    await asyncio.sleep(3600)
                except Exception as e:
                    logger.error(f"[DREAM_PHASE_TASK] Error: {e}")
            await asyncio.sleep(60)

    async def start(self):
        self.bot = Bot(token=self.config.TELEGRAM_BOT_TOKEN)
        asyncio.create_task(run_dashboard(self.agent, host="127.0.0.1", port=19999))
        asyncio.create_task(self._on_tick_task())
        asyncio.create_task(self._dream_phase_task())
        
        logger.info("=== БОТ АЛЕКСЕЙ ВЫХОДИТ В ОНЛАЙН (PROD v4.0) ===")
        try:
            await self.bot.delete_webhook(drop_pending_updates=True)
            await self.dp.start_polling(self.bot)
        finally:
            await self.agent.close()
            await self.bot.session.close()

if __name__ == "__main__":
    asyncio.run(TelegramBot().start())
