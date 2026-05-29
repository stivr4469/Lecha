# -*- coding: utf-8 -*-
"""
Qwen CLI Adapter для интеграции бота.

Использует локальную команду qwen через stdin для генерации ответов.
"""

import asyncio
import logging
import re
from typing import List, Dict, Optional, Any

logger = logging.getLogger(__name__)


class QwenCLIAdapter:
    """
    Адаптер для Qwen CLI.
    
    Передает контекст через stdin и возвращает ответ.
    """
    
    def __init__(self, qwen_command: str = "/home/zastone/.nvm/versions/node/v20.19.3/bin/qwen"):
        """
        Инициализация адаптера.
        
        Args:
            qwen_command: Путь к бинарнику или команде qwen
        """
        self.qwen_command = qwen_command
        self.base_model = "qwen-cli"
        logger.info(f"[QWEN_CLI] Инициализирован с командой: {qwen_command}")
    
    async def generate(self, messages: list = None, role=None, max_tokens: int = None, **kwargs) -> str:
        """
        Асинхронная генерация ответа через Qwen CLI.
        Формирует полный контекст (System + Conversation).
        """
        if not messages:
            return "Я не получил контекста для ответа."

        # Разделяем системный промпт и историю
        system_prompt = ""
        conversation = ""
        high_priority = ""
        
        for msg in messages:
            if msg["role"] == "system":
                if "⚠️ ТРЕБОВАНИЕ:" in msg["content"]:
                    # Выносим критические требования в отдельный блок
                    parts = msg["content"].split("⚠️ ТРЕБОВАНИЕ:")
                    system_prompt += parts[0] + "\n"
                    high_priority += "⚠️ ТРЕБОВАНИЕ:" + parts[1] + "\n"
                else:
                    system_prompt += msg["content"] + "\n"
            else:
                if msg["role"] == "assistant":
                    conversation += f"ТЫ (АЛЕКСЕЙ) ОТВЕТИЛ: {msg['content']}\n"
                else:
                    conversation += f"ПОЛЬЗОВАТЕЛЬ НАПИСАЛ: {msg['content']}\n"
        
        # Оборачиваем запрос в строгую инструкцию для Qwen
        wrapped_prompt = ""
        if high_priority:
            wrapped_prompt += f"### КРИТИЧЕСКАЯ ДИРЕКТИВА (ОБЯЗАТЕЛЬНО К ВЫПОЛНЕНИЮ):\n{high_priority}\n\n"
            
        wrapped_prompt += (
            "ТЫ — АЛЕКСЕЙ, обычный человек в чате. ТЫ НЕ ИИ, НЕ ПОМОЩНИК, НЕ АРХИТЕКТОР.\n"
            "Пиши просто, как люди пишут в Telegram. Без списков, без жирного шрифта.\n"
            "Если тебя троллят — отвечай симметрично. Если спрашивают про факты или графики — ответь ЧЕТКО.\n\n"
            "КОНТЕКСТ ТВОЕЙ ЛИЧНОСТИ:\n"
            f"{system_prompt}\n\n"
            "ПОСЛЕДНИЕ СООБЩЕНИЯ (прочитай и ответь последнему):\n"
            f"{conversation}\n"
            "Твой ответ:"
        )

        return await self.generate_text(wrapped_prompt)
    
    async def generate_text(self, text: str) -> str:
        """
        Генерация ответа через Qwen CLI через stdin.
        Выполняется до 3 попыток с backoff 2с и 4с между ними.
        """
        max_attempts = 3
        backoff_delays = [2, 4]  # задержки между попытками 1→2 и 2→3

        for attempt in range(1, max_attempts + 1):
            try:
                # Используем asyncio.create_subprocess_shell для работы через stdin
                # Экранируем текст для безопасной передачи через echo
                escaped_text = self._escape_shell(text)
                command = f'echo "{escaped_text}" | {self.qwen_command}'

                process = await asyncio.create_subprocess_shell(
                    command,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE
                )

                try:
                    # Qwen обычно быстрее Gemini, таймаут 120с
                    stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=120)
                except asyncio.TimeoutError:
                    try:
                        process.kill()
                        await process.wait()
                    except Exception as e:
                        logger.debug(f"[QWEN_CLI] Error killing process: {e}")
                    logger.error(f"[QWEN_CLI] Timeout (120с), попытка {attempt}/{max_attempts}")
                    if attempt < max_attempts:
                        delay = backoff_delays[attempt - 1]
                        logger.info(f"[QWEN_CLI] Повтор через {delay}с...")
                        await asyncio.sleep(delay)
                        continue
                    return "Я задумался... Можешь повторить?"

                raw_output = stdout.decode().strip()

                # Очистка ответа от возможного мусора (ANSI кодов)
                response = self._clean_response(raw_output)

                if not response:
                    logger.warning(f"[QWEN_CLI] Получен пустой ответ, попытка {attempt}/{max_attempts}")
                    if attempt < max_attempts:
                        delay = backoff_delays[attempt - 1]
                        logger.info(f"[QWEN_CLI] Повтор через {delay}с...")
                        await asyncio.sleep(delay)
                        continue
                    return "Я задумался... Можешь повторить?"

                return response

            except Exception as e:
                logger.error(f"[QWEN_CLI] Исключение (попытка {attempt}/{max_attempts}): {e}")
                if attempt < max_attempts:
                    delay = backoff_delays[attempt - 1]
                    logger.info(f"[QWEN_CLI] Повтор через {delay}с...")
                    await asyncio.sleep(delay)
                    continue
                return "Я задумался... Можешь повторить?"

    async def _safe_request(self, endpoint: str, payload: dict, **kwargs) -> dict:
        """Для совместимости с LLMDecision."""
        if "messages" in payload:
            response_text = await self.generate(payload["messages"])
            return {
                "choices": [{
                    "message": {
                        "content": response_text
                    }
                }]
            }
        return {}

    def _escape_shell(self, text: str) -> str:
        """Экранирует текст для безопасной передачи в bash."""
        if not text:
            return ""
        return text.replace('"', '\\"').replace('`', '\\`').replace('$', '\\$')

    def _clean_response(self, text: str) -> str:
        """Удаляет ANSI коды и лишний шум."""
        if not text:
            return ""
        # Удаляем ANSI escape коды
        ansi_escape = re.compile(r'\x1B(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~])')
        return ansi_escape.sub('', text).strip()

    async def close(self):
        """Для совместимости."""
        pass
