# src/platforms/discord_bot.py
import asyncio
import logging
import random
from typing import Dict, Optional
from dataclasses import dataclass, field
from datetime import datetime

import discord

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
    """Адаптивная склейка сообщений для Discord."""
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
            buf = self.buffers.pop(key, None)
            if buf and buf.messages:
                combined_text = "\n".join(buf.messages)
                await callback(combined_text)
        except asyncio.CancelledError:
            pass
        except Exception as e:
            logger.error(f"[DEBOUNCER ERROR] {e}")


class DiscordBot(discord.Client):
    def __init__(self):
        intents = discord.Intents.default()
        intents.message_content = True
        super().__init__(intents=intents)

        self.config = Config()
        self.agent = PersonaAgent()
        self.debouncer = MessageDebouncer(delay=2.0)
        self.active_channels = set()

    async def on_ready(self):
        logger.info(f"=== БОТ АЛЕКСЕЙ ВЫХОДИТ В DISCORD ({self.user}) ===")
        asyncio.create_task(run_dashboard(self.agent, host="127.0.0.1", port=19998))
        asyncio.create_task(self._on_tick_task())
        asyncio.create_task(self._dream_phase_task())

    async def on_message(self, message: discord.Message):
        if message.author == self.user or message.author.bot:
            return
        if not message.content:
            return

        channel_id = str(message.channel.id)
        user_id = str(message.author.id)
        full_name = message.author.display_name

        self.active_channels.add(channel_id)

        is_mentioned = (
            self.user in message.mentions
            or "алексей" in message.content.lower()
            or isinstance(message.channel, discord.DMChannel)
        )

        async def process_callback(combined_text: str):
            async with message.channel.typing():
                try:
                    result = await self.agent.on_message(
                        user_id=user_id, text=combined_text, chat_id=channel_id,
                        user_name=full_name, mentioned=is_mentioned, message=message,
                        platform="discord"
                    )

                    if result and isinstance(result, dict):
                        response_text = result.get("response")
                        correction = result.get("correction")

                        if not response_text and result.get("should_react", False):
                            try:
                                await message.add_reaction("😂")
                            except Exception:
                                pass

                        if response_text:
                            # Discord лимит 2000 символов
                            for chunk in self._split_message(response_text):
                                await message.channel.send(chunk)

                        if correction:
                            await asyncio.sleep(random.uniform(1.0, 2.0))
                            await message.channel.send(correction)

                except Exception as e:
                    logger.error(f"[DISCORD ERROR] {e}")

        await self.debouncer.add_message(channel_id, user_id, message.content, process_callback)

    @staticmethod
    def _split_message(text: str, limit: int = 2000) -> list:
        """Разбивает длинное сообщение на части по лимиту Discord."""
        if len(text) <= limit:
            return [text]
        chunks = []
        while text:
            if len(text) <= limit:
                chunks.append(text)
                break
            # Ищем последний перенос строки или пробел в пределах лимита
            cut = text.rfind('\n', 0, limit)
            if cut == -1:
                cut = text.rfind(' ', 0, limit)
            if cut == -1:
                cut = limit
            chunks.append(text[:cut])
            text = text[cut:].lstrip()
        return chunks

    async def _on_tick_task(self):
        """Проактивность."""
        await self.wait_until_ready()
        while not self.is_closed():
            await asyncio.sleep(random.randint(60, 120))
            for channel_id in list(self.active_channels):
                try:
                    response = await self.agent.handle_silence(channel_id)
                    if response:
                        channel = self.get_channel(int(channel_id))
                        if channel:
                            await channel.send(response)
                except Exception as e:
                    logger.debug(f"[DISCORD TICK] {e}")

    async def _dream_phase_task(self):
        """Ночная фаза — 04:00."""
        await self.wait_until_ready()
        while not self.is_closed():
            now = datetime.now()
            if now.hour == 4 and now.minute < 5:
                try:
                    report = await self.agent._run_dream_phase()
                    logger.info(f"[DREAM] {report}")
                    await asyncio.sleep(3600)
                except Exception as e:
                    logger.error(f"[DREAM ERROR] {e}")
            await asyncio.sleep(60)

    async def close(self):
        await self.agent.close()
        await super().close()


if __name__ == "__main__":
    config = Config()
    if not config.DISCORD_BOT_TOKEN:
        print("❌ DISCORD_BOT_TOKEN не найден в .env!")
        print("   Добавь: DISCORD_BOT_TOKEN=твой_токен")
    else:
        bot = DiscordBot()
        bot.run(config.DISCORD_BOT_TOKEN, log_handler=None)
