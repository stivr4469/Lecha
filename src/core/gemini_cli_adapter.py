# -*- coding: utf-8 -*-
"""
Gemini CLI Adapter для интеграции бота.

Использует локальную команду gemini-cli вместо API.
"""

import asyncio
import logging
import re
from typing import List, Dict, Optional, Any

logger = logging.getLogger(__name__)


class GeminiCLIAdapter:
    """
    Адаптер для Gemini CLI.
    
    Вызывает gemini-cli через subprocess и возвращает ответ.
    """
    
    def __init__(self, gemini_command: str = None):
        """
        Инициализация адаптера.
        
        Args:
            gemini_command: Команда для вызова Gemini CLI
        """
        if gemini_command is None:
            from src.core.config import Config
            gemini_command = Config().GEMINI_COMMAND or "gemini -p"
            
        self.gemini_command = gemini_command
        self.base_model = "gemini-cli"
        logger.info(f"[GEMINI_CLI] Инициализирован с командой: {gemini_command}")
    
    async def generate(self, messages: list = None, role=None, max_tokens: int = None, **kwargs) -> str:
        """
        Асинхронная генерация ответа через Gemini CLI.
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
        
        # Оборачиваем запрос в строгую инструкцию
        # Если есть высокий приоритет (маркет), ставим его ПЕРВЫМ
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
        Генерация ответа через Gemini CLI с использованием asyncio.
        Выполняется в ПОЛНОСТЬЮ изолированной директории /tmp.
        До 3 попыток с backoff 3с и 6с между ними.
        """
        import os
        work_dir = "/tmp/aleksey_brain"
        if not os.path.exists(work_dir):
            os.makedirs(work_dir, exist_ok=True)
            with open(os.path.join(work_dir, ".geminiignore"), "w") as f:
                f.write("*")

        max_attempts = 3
        backoff_delays = [3, 6]  # задержки между попытками 1→2 и 2→3

        for attempt in range(1, max_attempts + 1):
            try:
                # Экранируем текст
                escaped_text = self._escape_shell(text)

                # Вызываем Gemini CLI с явным игнорированием контекста
                command = f'cd {work_dir} && {self.gemini_command} "{escaped_text}"'

                process = await asyncio.create_subprocess_shell(
                    command,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE
                )

                try:
                    stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=180)
                except asyncio.TimeoutError:
                    # ГЛАВНОЕ: Убиваем зависший процесс
                    try:
                        process.kill()
                        await process.wait()
                    except Exception as e:
                        logger.debug(f"[GEMINI_CLI] Error killing process: {e}")
                    logger.error(f"[GEMINI_CLI] Timeout (180с) - процесс убит, попытка {attempt}/{max_attempts}")
                    if attempt < max_attempts:
                        delay = backoff_delays[attempt - 1]
                        logger.info(f"[GEMINI_CLI] Повтор через {delay}с...")
                        await asyncio.sleep(delay)
                        continue
                    return "Я задумался... Можешь повторить?"

                raw_output = stdout.decode().strip()
                raw_error = stderr.decode().strip()

                # Проверка на системные ошибки в выводе
                if "status: 429" in raw_output or "Too Many Requests" in raw_output or "error" in raw_output.lower():
                    logger.error("[GEMINI_CLI] Обнаружена ошибка API (429/Error) в выводе.")
                    return "Я немного перегружен мыслями, давай через минуту продолжим?"

                # Очистка ответа от системного шума
                response = self._clean_response(raw_output)

                if not response and raw_error:
                    logger.debug(f"[GEMINI_CLI] Пытаемся взять ответ из stderr...")
                    response = self._clean_response(raw_error)

                if not response or "Gemini CLI слишком долго думал" in response:
                    logger.warning(f"[GEMINI_CLI] Пустой или таймаут-ответ, попытка {attempt}/{max_attempts}")
                    if attempt < max_attempts:
                        delay = backoff_delays[attempt - 1]
                        logger.info(f"[GEMINI_CLI] Повтор через {delay}с...")
                        await asyncio.sleep(delay)
                        continue
                    return "Я задумался... Можешь повторить?"

                return response

            except asyncio.TimeoutError:
                logger.error(f"[GEMINI_CLI] Timeout (180с), попытка {attempt}/{max_attempts}")
                if attempt < max_attempts:
                    delay = backoff_delays[attempt - 1]
                    logger.info(f"[GEMINI_CLI] Повтор через {delay}с...")
                    await asyncio.sleep(delay)
                    continue
                return "Я задумался... Можешь повторить?"
            except Exception as e:
                logger.error(f"[GEMINI_CLI] Исключение (попытка {attempt}/{max_attempts}): {e}")
                if attempt < max_attempts:
                    delay = backoff_delays[attempt - 1]
                    logger.info(f"[GEMINI_CLI] Повтор через {delay}с...")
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
        """
        Экранирует текст для безопасной передачи в bash.
        Заменяет двойные кавычки и обратные кавычки.
        """
        if not text:
            return ""
        # Экранируем спецсимволы bash
        text = text.replace('"', '\\"').replace('`', '\\`').replace('$', '\\$')
        # Переносы строк внутри кавычек в bash обычно работают, но для надежности 
        # можно заменить их на пробелы, если это не критично для контекста.
        # Однако для Gemini переносы важны. Оставляем как есть, полагаясь на кавычки.
        return text

    def _clean_response(self, text: str) -> str:
        """Удаляет логи, предупреждения, ANSI-коды и артефакты Gemini CLI v0.35.3."""
        if not text:
            return ""
            
        # 1. Удаляем ANSI escape коды
        ansi_escape = re.compile(r'\x1B(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~])')
        text = ansi_escape.sub('', text)
        
        # 2. Список префиксов-шумов (CLI артефакты)
        noise_prefixes = ["✓", "ℹ", "╭", "│", "╰", "─", "▝", "▜", "▄", "▗", "▟", "▀", "✦"]
        
        noise_patterns = [
            r"Loaded cached credentials.*",
            r"Warning: Could not read directory.*",
            r"Attempt \d+ failed with status 429.*",
            r"Retrying with backoff.*",
            r"GaxiosError:.*",
            r"config: \{.*",
            r"response: \{.*",
            r"data: '\[\{.*",
            r"headers: \{.*",
            r"status: 429.*",
            r"statusText: 'Too Many Requests'.*",
            r"\[LocalAgentExecutor\].*",
            r"Error executing tool.*",
            r"Unauthorized tool call.*",
            r"Plan: Gemini Code Assist.*",
            r"Signed in with Google.*",
            r"We're making changes to Gemini CLI.*",
            r"What's Changing:.*",
            r"How it affects you:.*",
            r"Read more:.*",
            r"Positional arguments now default.*"
        ]
        
        lines = text.split('\n')
        clean_lines = []
        
        for line in lines:
            line_strip = line.strip()
            if not line_strip:
                continue
                
            # Игнорируем строки, начинающиеся со спецсимволов CLI (кроме ✦ если это часть JSON)
            # Но лучше ✦ тоже игнорировать как префикс, так как JSON начнется с {
            first_char = line_strip[0]
            if first_char in noise_prefixes:
                # Специальный случай: если строка начинается с ✦ и дальше идет {, 
                # то это полезный контент, но мы уберем ✦
                if first_char == "✦" and "{" in line_strip:
                    line_strip = line_strip.replace("✦", "").strip()
                else:
                    continue
                
            is_noise = False
            for pattern in noise_patterns:
                if re.match(pattern, line_strip, re.IGNORECASE):
                    is_noise = True
                    break
            
            if not is_noise:
                # Если мы убрали ✦, добавляем очищенную строку
                clean_lines.append(line_strip if "✦" not in line else line_strip)
        
        result = "\n".join(clean_lines).strip()
        
        # Финальная очистка: если в начале осталась звездочка или ✦
        result = re.sub(r'^[✦\*]\s*', '', result)
        
        return result

    async def close(self):
        """Для совместимости с LLMAdapter."""
        pass
