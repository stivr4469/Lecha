import aiohttp
import asyncio
import logging
from typing import List, Dict, Optional
from enum import Enum

# BEACON: B01_CORE_LOGGING
logger = logging.getLogger(__name__)

class LLMRole(Enum):
    """Роли LLM для роутинга по моделям (Task 7.6)."""
    THINK = "think"    # Для глубокого анализа и рассуждений
    ACT = "act"        # Для генерации финального ответа
    REFLECT = "reflect" # Для самопроверки и рефлексии

class LLMAdapter:
    # BEACON: B04_ADAPTER_INIT
    def __init__(self, api_key: str, base_model: str,
                 model_think: str = None,
                 model_act: str = None,
                 model_reflect: str = None,
                 use_local: bool = False,
                 local_url: str = "http://localhost:1234/api/v1"):
        """
        Инициализация адаптера LLM (Task 12.1: Async aiohttp).
        
        Args:
            use_local: Если True, используется локальная модель вместо OpenRouter
            local_url: URL локального API (по умолчанию http://localhost:1234/api/v1)
        """
        self.api_key = api_key
        self.use_local = use_local
        self.base_url = local_url if use_local else "https://openrouter.ai/api/v1"
        self.base_model = base_model

        # Специализированные модели (Task 7.6)
        self.model_think = model_think or base_model
        self.model_act = model_act or base_model
        self.model_reflect = model_reflect or base_model

        # Для локальной модели не нужен Authorization заголовок
        if use_local:
            self.headers = {
                "Content-Type": "application/json"
            }
        else:
            self.headers = {
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
                "HTTP-Referer": "https://github.com/gemini-cli",
                "X-Title": "Social Persona Agent"
            }
        
        # Сессия будет инициализирована лениво
        self._session: Optional[aiohttp.ClientSession] = None

    async def _get_session(self) -> aiohttp.ClientSession:
        """Ленивая инициализация ClientSession."""
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession(headers=self.headers)
        return self._session

    async def close(self):
        """Закрытие сессии."""
        if self._session and not self._session.closed:
            await self._session.close()

    # BEACON: B02_SAFE_REQUEST_OPENAI
    async def _safe_request(self, endpoint: str, payload: Dict, max_retries: int = 3, timeout_seconds: int = 180) -> Dict:
        """
        Безопасное асинхронное выполнение запроса к API с экспоненциальной задержкой.
        
        Args:
            endpoint: Эндпоинт API
            payload: Данные запроса
            max_retries: Максимум попыток (по умолчанию 3)
            timeout_seconds: Таймаут одной попытки в секундах (по умолчанию 180с = 3 мин)
        """
        session = await self._get_session()

        # Для локального сервера используем /chat вместо /chat/completions
        # Локальный сервер: http://192.168.88.78:1234/api/v1/chat
        # OpenRouter: https://openrouter.ai/api/v1/chat/completions
        if self.use_local:
            url = f"{self.base_url}/chat"
            # Конвертируем messages в input для локального сервера
            if "messages" in payload:
                last_user_msg = ""
                for msg in reversed(payload["messages"]):
                    if msg.get("role") == "user":
                        last_user_msg = msg["content"]
                        break
                payload = {
                    "model": payload.get("model", self.base_model),
                    "input": last_user_msg
                }
        else:
            url = f"{self.base_url}/{endpoint}"

        for attempt in range(max_retries):
            try:
                async with session.post(url, json=payload, timeout=aiohttp.ClientTimeout(total=timeout_seconds)) as response:
                    if response.status == 429:
                        wait_time = (2 ** attempt) + 1
                        logger.warning(f"Rate limit (429). Ждем {wait_time}с...")
                        await asyncio.sleep(wait_time)
                        continue

                    if response.status != 200:
                        error_text = await response.text()
                        logger.error(f"API Error ({response.status}): {error_text}")
                        if attempt < max_retries - 1:
                            await asyncio.sleep(2)  # Увеличенная пауза между попытками
                            continue
                        response.raise_for_status()

                    return await response.json()

            except (aiohttp.ClientError, asyncio.TimeoutError) as e:
                logger.error(f"Network error on attempt {attempt+1}: {e}")
                if attempt < max_retries - 1:
                    await asyncio.sleep(5 * (attempt + 1))  # Увеличенная пауза: 5с, 10с, 15с
                else:
                    raise

        return {}

    # BEACON: B05_ADAPTER_GENERATE
    async def generate(self, messages: List[Dict], role: LLMRole = LLMRole.ACT, max_tokens: int = 500) -> str:
        """
        Асинхронная генерация ответа от LLM (Task 12.1).

        Args:
            messages: Список сообщений в формате OpenAI
            role: Роль LLM для роутинга на специализированную модель
            max_tokens: Лимит токенов (500 для чата, 2048 для анализа/рефлексии)
        """
        # Выбор модели на основе роли (Task 7.6)
        model = self.base_model
        if role == LLMRole.THINK:
            model = self.model_think
        elif role == LLMRole.ACT:
            model = self.model_act
        elif role == LLMRole.REFLECT:
            model = self.model_reflect

        payload = {
            "model": model,
            "messages": messages,
            "temperature": 0.7,
            "max_tokens": max_tokens,
        }

        data = await self._safe_request("chat/completions", payload)

        # Парсинг ответа (OpenAI-совместимый формат: LM Studio, Ollama, OpenRouter)
        try:
            return data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as e:
            logger.error(f"Invalid response format: {e}. Data: {data}")
            return "Я немного задумался... Можешь повторить?"

    # BEACON: B03_SAFE_REQUEST_GOOGLE
    async def generate_raw(self, prompt: str, model: str = None) -> str:
        """Упрощенная генерация по одной строке."""
        messages = [{"role": "user", "content": prompt}]
        return await self.generate(messages, role=LLMRole.ACT)
