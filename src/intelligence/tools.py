import requests
import logging
import time
import json
import random
import base64
import subprocess
import asyncio
from typing import Optional, List, Dict
from src.core.config import Config
from src.core.llm_client import LLMRole
from src.memory.database import SearchCacheManager, EpisodicMemory, WorldContextManager

logger = logging.getLogger(__name__)

# BEACON: B25_TOOL_DETECTION_REGISTRY
# BEACON: B30_SEMANTIC_MEMORY_SEARCH
# BEACON: B39_DECISION_VALIDATOR
# BEACON: B46_WORLD_WATCHER
# BEACON: B54_HUMAN_PREAMBLES
# BEACON: B69_VISION_TOOL
# BEACON: B70_UTILITY_TOOLS


class HumanizedPreambles:
    """
    Task 11.8: Генератор очеловеченных вступлений для ответов с поиском.
    
    Содержит 30+ вариаций фраз для естественной интеграции информации.
    """
    
    # Категории преамбул
    HEARD = [  # "Слышал"
        "Слышал, что",
        "Народ говорит, что",
        "По слухам,",
        "Мне тут рассказали, что",
        "Вроде бы",
        "Как я слышал,",
        "По друзьям пошло, что",
        "Слышал от знакомых, что",
    ]
    
    READ = [  # "Читал"
        "Читал, что",
        "В новостях писали, что",
        "Натыкался на информацию, что",
        "Видел в ленте, что",
        "Попадалось мне, что",
        "Читал недавно, что",
        "В статьях встречал, что",
    ]
    
    RECORDED = [  # "Записано/данные"
        "Глянул сейчас — ",
        "Там такая тема: ",
        "В сети пишут, что ",
        "В общем, ",
        "Если верить источникам, ",
    ]
    
    CASUAL = [  # Разговорные
        "Кстати, там",
        "Между прочим,",
        "Если честно,",
        "На самом деле,",
        "Вообще-то,",
        "Знаешь, что там",
        "Прикинь,",
    ]

    # Task 18.2.1: Категория CHECKING для проверки фактов
    CHECKING = [  # "Сейчас проверю"
        "Погоди, гляну",
        "Слышал что-то такое, сейчас уточню",
        "Секунд, проверю",
        "Ща посмотрю",
        "Дай проверю",
        "Сейчас гляну",
        "Погоди, уточню",
    ]

    @classmethod
    def get_preamble(cls, category: str = None) -> str:
        """
        Возвращает случайную преамбулу.
        
        Args:
            category: Категория преамбулы (heard/read/recorded/casual) или None для случайной
        
        Returns:
            str: Преамбула
        """
        if category and category in dir(cls):
            phrases = getattr(cls, category.upper(), cls.CASUAL)
        else:
            # Случайная категория
            all_categories = [cls.HEARD, cls.READ, cls.RECORDED, cls.CASUAL]
            phrases = random.choice(all_categories)
        
        return random.choice(phrases)
    
    @classmethod
    def get_all_variations(cls) -> List[str]:
        """Возвращает все 30+ вариаций."""
        return cls.HEARD + cls.READ + cls.RECORDED + cls.CASUAL + cls.CHECKING


class SearchMemoryTool:
    # BEACON: B30_SEMANTIC_MEMORY_SEARCH
    """
    Улучшенный инструмент поиска по памяти с семантическим поиском (FAISS).
    """
    def __init__(self, llm_adapter):
        self.llm_adapter = llm_adapter

    def run(self, query: str, episodic_memory: EpisodicMemory) -> str:
        # Семантический поиск через FAISS
        results = episodic_memory.semantic_search(query, top_k=6)

        if not results:
            return "У меня пока нет воспоминаний по этой теме."

        # Формируем контекст из лучших совпадений
        context = "\n\n".join([
            f"Эпизод от {time.strftime('%d.%m %H:%M', time.localtime(r['time']))}:\n{r['summary']}"
            for r in results
        ])

        prompt = (
            f"Пользователь спрашивает: {query}\n\n"
            f"Вот релевантные воспоминания из нашей истории:\n{context}\n\n"
            "Используй эти воспоминания, чтобы дать точный и естественный ответ. "
            "Если информации недостаточно — честно скажи об этом."
        )

        try:
            messages = [{"role": "user", "content": prompt}]
            return self.llm_adapter.generate(messages, role=LLMRole.ACT)
        except Exception as e:
            logger.error(f"[MEMORY_SEARCH ERROR] {e}")
            return "Я вспомнил несколько моментов из нашего общения, но сейчас не могу точно сформулировать. Расскажи подробнее, что именно тебя интересует?"


class WebSearchTool:
    """
    Инструмент поиска через Serper API.
    
    Определяет статические запросы (факты) и динамические (новости, погода).
    Использует кэширование для оптимизации.
    """
    
    # Ключевые слова для определения статических запросов (факты, определения)
    STATIC_TRIGGERS = [
        "кто такой", "что такое", "кто это", "что это",
        "определение", "значение", "смысл",
        "как работает", "принцип работы",
        "история", "биография", "год рождения",
        "формула", "уравнение", "закон"
    ]
    
    # Ключевые слова для динамических запросов
    DYNAMIC_TRIGGERS = [
        "погода", "новости", "курс", "цена", "акции", "крипта", "биткоин",
        "сейчас", "сегодня", "текущий", "последний", "котировки",
        "прогноз", "событие", "матч", "результат", "ликвидность",
        "стакан", "ордерблок", "магнит", "fvg", "имбаланс", "дельта",
        "как там", "градусов", "дождь", "солнце", "бинанс", "график",
        "золото", "xau", "серебро", "нефть", "газ", "индекс", "s&p500",
        "посоветуй", "крем", "одежду", "сапоги", "зонт"
    ]
    
    def __init__(self, api_key: str):
        self.api_key = api_key
        self.url = "https://google.serper.dev/search"
        self.cache = SearchCacheManager()
        self.headers = {
            "X-API-KEY": self.api_key,
            "Content-Type": "application/json"
        }

    def _is_static_query(self, query: str) -> bool:
        """Определяет, является ли запрос статическим (факты)."""
        query_lower = query.lower()

        # Проверка на временные запросы (ПРИОРИТЕТ) — это НЕ статика!
        temporal_triggers = [
            "когда", "какая дата", "какое число", "начинается", "заканчивается",
            "сколько времени", "продолжительность", "дата", "время", "год",
            "сегодня", "сейчас", "текущий", "актуальный"
        ]
        if any(trigger in query_lower for trigger in temporal_triggers):
            return False  # Временные запросы — динамические!

        # Проверка на статические триггеры
        if any(trigger in query_lower for trigger in self.STATIC_TRIGGERS):
            return True

        # Проверка на динамические триггеры (приоритет)
        if any(trigger in query_lower for trigger in self.DYNAMIC_TRIGGERS):
            return False

        # По умолчанию считаем запрос статическим (факты реже меняются)
        return True

    def _format_results(self, data: dict) -> str:
        """Форматирует результаты поиска в читаемый текст."""
        results = []
        
        # Organic results
        if "organic" in data:
            for item in data["organic"][:3]:  # Берём топ-3
                title = item.get("title", "Без названия")
                snippet = item.get("snippet", "Нет описания")
                link = item.get("link", "")
                results.append(f"{title}: {snippet}")
        
        # Featured snippet (если есть)
        if "answerBox" in data:
            answer = data["answerBox"]
            if "answer" in answer:
                results.insert(0, f"Ответ: {answer['answer']}")
            elif "snippet" in answer:
                results.insert(0, f"Ответ: {answer['snippet']}")
        
        return "\n\n".join(results) if results else "Ничего не найдено"

    async def run(self, query: str) -> str:
        """
        Выполняет поисковый запрос с кэшированием (async).

        Args:
            query: Текст запроса

        Returns:
            str: Форматированные результаты поиска
        """
        is_static = self._is_static_query(query)

        # Добавляем текущий год ТОЛЬКО для статических запросов (факты, история)
        # Для динамических (погода, новости, цены) год мешает актуальности
        query_to_send = query
        if is_static:
            from datetime import datetime
            current_year = datetime.now().year
            if not query.endswith(str(current_year)):
                query_to_send = f"{query} {current_year}"

        # Проверяем кэш (async)
        cached = await self.cache.get_cached(query_to_send)
        if cached:
            logger.info(f"[КЭШ] Найдено для запроса: {query_to_send}")
            try:
                return self._format_results(json.loads(cached))
            except Exception:
                return cached

        # Выполняем запрос к Serper API (асинхронно)
        try:
            import aiohttp
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    self.url,
                    headers=self.headers,
                    json={"q": query_to_send},
                    timeout=aiohttp.ClientTimeout(total=15)
                ) as response:
                    if response.status == 200:
                        data = await response.json()
                        formatted = self._format_results(data)
                        
                        # Сохраняем в кэш (сериализуем dict в JSON-строку)
                        await self.cache.save_cached(query_to_send, json.dumps(data, ensure_ascii=False), is_static=is_static)
                        logger.info(f"[ПОИСК] Запрос: {query_to_send} (static={is_static})")
                        return formatted
                    elif response.status == 429:
                        logger.warning(f"[ПОИСК] Лимиты Serper исчерпаны (429)")
                        return "Ошибка поиска: лимит запросов исчерпан"
                    elif response.status in [401, 403]:
                        logger.error(f"[ПОИСК] Ошибка авторизации (API-ключ?): {response.status}")
                        return "Ошибка поиска: ошибка авторизации API"
                    else:
                        error_text = await response.text()
                        logger.error(f"[ПОИСК] HTTP ошибка {response.status}: {error_text}")
                        return f"Ошибка поиска: HTTP {response.status}"

        except asyncio.TimeoutError:
            logger.error(f"[ПОИСК] Timeout для запроса: {query}")
            return "Ошибка поиска: превышено время ожидания"

        except Exception as e:
            logger.error(f"[ПОИСК] Ошибка: {e}")
            return "Ошибка поиска"


class NewsSearchTool:
    """
    Инструмент поиска новостей через Serper API.
    """
    
    def __init__(self, api_key: str):
        self.api_key = api_key
        self.url = "https://google.serper.dev/news"
        self.cache = SearchCacheManager()
        self.headers = {
            "X-API-KEY": self.api_key,
            "Content-Type": "application/json"
        }

    def _format_results(self, data: dict) -> str:
        """
        Форматирует результаты поиска новостей в читаемый текст.
        Обрабатывает список новостей (title, link, snippet, date).
        """
        results = []
        
        if "news" in data:
            for item in data["news"][:5]:  # Берём топ-5 новостей
                title = item.get("title", "Без названия")
                link = item.get("link", "")
                snippet = item.get("snippet", "Нет описания")
                date = item.get("date", "Нет даты")
                results.append(f"[{date}] {title}\n{snippet}\nИсточник: {link}")
        
        return "\n\n".join(results) if results else "Новости не найдены"

    async def run(self, query: str) -> str:
        """
        Выполняет поиск новостей с кэшированием (async).
        """
        # Проверяем кэш (TTL 1 час по умолчанию в SearchCacheManager)
        cached = await self.cache.get_cached(query)
        if cached:
            logger.info(f"[КЭШ] Найдено для новости: {query}")
            try:
                return self._format_results(json.loads(cached))
            except Exception:
                return cached

        # Выполняем запрос к Serper API (асинхронно)
        try:
            import aiohttp
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    self.url,
                    headers=self.headers,
                    json={"q": query},
                    timeout=aiohttp.ClientTimeout(total=15)
                ) as response:
                    if response.status == 200:
                        data = await response.json()
                        formatted = self._format_results(data)
                        
                        # Сохраняем в кэш (сериализуем dict в JSON-строку)
                        await self.cache.save_cached(query, json.dumps(data, ensure_ascii=False), is_static=False)
                        logger.info(f"[НОВОСТИ] Запрос: {query}")
                        return formatted
                    else:
                        logger.error(f"[НОВОСТИ] HTTP ошибка {response.status}")
                        return f"Ошибка новостей: HTTP {response.status}"

        except Exception as e:
            logger.error(f"[НОВОСТИ] Ошибка: {e}")
            return "Ошибка при поиске новостей"


# =============================================================================
# Task 11.1.2: WorldWatcherTool
# =============================================================================

class WorldWatcherTool:
    """
    Инструмент для отслеживания мировых трендов и событий.
    
    Task 11.1.2: WorldWatcherTool для поиска глобальных трендов (Serper API).
    
    Использует Serper API для поиска:
    - Последних мировых новостей
    - Трендов в различных категориях (politics, science, tech, culture)
    - Значимых глобальных событий
    """
    
    # BEACON: B46_WORLD_WATCHER
    CATEGORIES = ["politics", "science", "technology", "culture", "business"]
    
    def __init__(self, api_key: str, world_context_manager=None):
        """
        Инициализация инструмента.
        
        Args:
            api_key: Serper API ключ
            world_context_manager: WorldContextManager для сохранения событий
        """
        self.api_key = api_key
        self.world_context = world_context_manager
        self.search_url = "https://google.serper.dev/search"
        self.news_url = "https://google.serper.dev/news"
        self.headers = {
            "X-API-KEY": self.api_key,
            "Content-Type": "application/json"
        }
    
    async def fetch_world_news(self, query: str = "мировые новости", count: int = 5) -> List[Dict]:
        """
        Получает последние мировые новости через Serper API.
        
        Args:
            query: Поисковый запрос
            count: Количество результатов
        
        Returns:
            list: Список новостей [{title, snippet, url, source, time}]
        """
        try:
            payload = {
                "q": query,
                "num": count,
                "gl": "us",
                "hl": "ru"
            }
            
            import aiohttp
            async with aiohttp.ClientSession() as session:
                async with session.post(self.news_url, headers=self.headers, json=payload) as response:
                    if response.status == 200:
                        data = await response.json()
                        results = []
                        
                        for item in data.get("news", [])[:count]:
                            results.append({
                                "title": item.get("title", ""),
                                "snippet": item.get("snippet", ""),
                                "url": item.get("link", ""),
                                "source": item.get("source", ""),
                                "time": item.get("date", "recent"),
                                "category": self._detect_category(item.get("title", "") + item.get("snippet", ""))
                            })
                        
                        return results
                    else:
                        logger.error(f"[WORLD_WATCHER] API Error: {response.status}")
                        return []
                        
        except Exception as e:
            logger.error(f"[WORLD_WATCHER] Fetch error: {e}")
            return []
    
    def _detect_category(self, text: str) -> str:
        """Определяет категорию новости по тексту."""
        text_lower = text.lower()
        
        category_keywords = {
            "politics": ["президент", "правительство", "политика", "выборы", "конгресс", "парламент"],
            "science": ["наука", "исследование", "ученые", "открытие", "эксперимент", "космос"],
            "technology": ["технологии", "ai", "искусственный интеллект", "гаджет", "смартфон", "компьютер"],
            "culture": ["культура", "искусство", "музыка", "кино", "выставка", "театр"],
            "business": ["бизнес", "экономика", "рынок", "акции", "инвестиции", "компания"],
            "sports_chess": ["шахматы", "chess", "fide", "фиде", "турнир", "матч", "претендент", "гроссмейстер", "непомнящий"]
        }
        
        for category, keywords in category_keywords.items():
            if any(kw in text_lower for kw in keywords):
                return category
        
        return "other"
    
    async def process_and_store_news(self, count: int = 5) -> int:
        """
        Получает новости и сохраняет их в WorldContextManager.
        
        Args:
            count: Количество новостей для обработки
        
        Returns:
            int: Количество сохранённых новостей
        """
        if not self.world_context:
            logger.warning("[WORLD_WATCHER] WorldContextManager не установлен")
            return 0
        
        news_items = await self.fetch_world_news(count=count)
        stored_count = 0
        
        for item in news_items:
            # Сохраняем только уникальные новости
            content = f"{item['title']}: {item['snippet']}"
            
            # Проверяем дубликаты (простая проверка по заголовку)
            existing = await self.world_context.get_recent_context(count=20, hours=2)
            is_duplicate = any(
                item['title'].lower() in existing_item['content'].lower() 
                for existing_item in existing
            )
            
            if not is_duplicate:
                await self.world_context.add_context(
                    content=content,
                    category=item['category'],
                    source=item['source'],
                    sentiment=0.0  # Можно добавить анализ сентимента
                )
                stored_count += 1
        
        return stored_count
    
    async def get_world_summary(self, hours: int = 24) -> str:
        """
        Получение асинхронной сводки мирового контекста.

        Args:
            hours: За сколько часов брать контекст

        Returns:
            str: Форматированная сводка
        """
        if not self.world_context:
            return "Мировой контекст недоступен."

        return await self.world_context.get_context_summary(hours=hours)

    async def run(self, query: str = "мировые новости") -> str:
        """
        Метод для совместимости с ToolManager.execute().
        Запускает поиск мировых новостей и возвращает сводку (Async Fix).
        """
        try:
            # ФИКС: Используем await (убираем new_event_loop)
            await self.fetch_world_news(query, count=5)
            return await self.get_world_summary(hours=24)
        except Exception as e:
            logger.error(f"[WORLD_WATCHER] Ошибка: {e}")
            return f"Ошибка WorldWatcher: {e}"


# Task 16.8.1: Vision Tool
# BEACON: B69_VISION_TOOL
class VisionTool:
    """
    Task 16.8.1: Анализ изображений через Vision API.
    
    Поддерживает:
    - Анализ мемов и скриншотов
    - Распознавание текста на изображениях
    - Описание содержимого фото
    """
    
    def __init__(self, llm_adapter=None):
        """
        Инициализация Vision Tool.
        
        Args:
            llm_adapter: LLM адаптер с поддержкой vision (gpt-4o-mini или llava)
        """
        self.llm = llm_adapter
    
    async def analyze_image(self, image_url: str = None, image_base64: str = None,
                      prompt: str = "Опиши, что на картинке. Это смешно?") -> str:
        """
        Task 33.1.1: Асинхронный анализ изображения.
        """
        if not self.llm:
            return "Vision модуль не инициализирован"

        try:
            # Формируем сообщение для vision-модели
            content = []

            if image_url:
                content.append({"type": "image_url", "image_url": {"url": image_url}})
            elif image_base64:
                content.append({"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{image_base64}"}})

            content.append({"type": "text", "text": prompt})

            messages = [{"role": "user", "content": content}]

            # Вызываем LLM с vision поддержкой — теперь await без new_event_loop
            response = await self.llm.generate(messages)

            logger.info(f"[VISION] Анализ изображения: {response[:100]}...")
            return response

        except Exception as e:
            logger.error(f"[VISION] Ошибка анализа: {e}")
            return f"Ошибка анализа изображения: {e}"


# Task 16.9: Utility Tools
# BEACON: B70_UTILITY_TOOLS

class FinanceTool:
    """
    Task 16.9.1: Real-time Finance API (CoinGecko для крипты).
    
    Поддерживает:
    - Цены криптовалют (BTC, ETH, etc.)
    - Изменения за 24h
    - Рыночная капитализация
    """
    
    def __init__(self):
        """Инициализация Finance Tool (CoinGecko API — бесплатный, без ключа)."""
        self.base_url = "https://api.coingecko.com/api/v3"
        self.cache = {}  # Кэш для rate limiting
        self.cache_ttl = 60  # 1 минута
    
    async def get_crypto_price(self, coin_id: str = "bitcoin", currency: str = "usd") -> Dict:
        """
        Получает цену криптовалюты.
        
        Args:
            coin_id: ID монеты (bitcoin, ethereum, etc.)
            currency: Валюта (usd, eur, rub)
            
        Returns:
            Dict: Цена, изменение 24h, market cap
        """
        cache_key = f"{coin_id}_{currency}"
        
        # Проверка кэша
        if cache_key in self.cache:
            cached_time, cached_data = self.cache[cache_key]
            if time.time() - cached_time < self.cache_ttl:
                return cached_data
        
        try:
            url = f"{self.base_url}/simple/price"
            params = {
                "ids": coin_id,
                "vs_currencies": currency,
                "include_24hr_change": "true",
                "include_market_cap": "true"
            }
            
            import aiohttp
            async with aiohttp.ClientSession() as session:
                async with session.get(url, params=params, timeout=aiohttp.ClientTimeout(total=10)) as response:
                    if response.status == 200:
                        data = await response.json()
                    else:
                        logger.error(f"[CRYPTO] HTTP ошибка {response.status}")
                        return {"error": f"Ошибка API: HTTP {response.status}"}
            
            if coin_id not in data:
                return {"error": f"Монета {coin_id} не найдена"}
            
            result = {
                "price": data[coin_id].get(currency, 0),
                "change_24h": data[coin_id].get(f"{currency}_24h_change", 0),
                "market_cap": data[coin_id].get(f"{currency}_market_cap", 0),
                "coin": coin_id,
                "currency": currency
            }
            
            # Кэшируем
            self.cache[cache_key] = (time.time(), result)
            
            logger.info(f"[FINANCE] {coin_id}: ${result['price']:,} ({result['change_24h']:+.2f}%)")
            return result
            
        except Exception as e:
            logger.error(f"[FINANCE] Ошибка: {e}")
            return {"error": str(e)}
    
    async def run(self, text: str) -> str:
        """
        Выполняет запрос к Finance API.
        
        Args:
            text: Запрос пользователя (например, "биткоин цена", "eth курс")
            
        Returns:
            str: Форматированный ответ
        """
        text_lower = text.lower()
        
        # Определяем монету
        coin_map = {
            "биткоин": "bitcoin", "btc": "bitcoin", "биток": "bitcoin",
            "эфириум": "ethereum", "eth": "ethereum", "эфир": "ethereum",
            "солана": "solana", "sol": "solana",
            "бинанс": "binancecoin", "bnb": "binancecoin",
            "рипл": "ripple", "xrp": "ripple",
            "кардано": "cardano", "ada": "cardano",
            "dogecoin": "dogecoin", "doge": "dogecoin", "дог": "dogecoin"
        }
        
        coin_id = "bitcoin"  # По умолчанию
        for key, value in coin_map.items():
            if key in text_lower:
                coin_id = value
                break
        
        # Получаем цену
        data = await self.get_crypto_price(coin_id)
        
        if "error" in data:
            return f"Ошибка получения данных: {data['error']}"
        
        change_emoji = "📈" if data["change_24h"] > 0 else "📉" if data["change_24h"] < 0 else "➡️"
        
        return (
            f"💰 {coin_id.capitalize()}:\n"
            f"Цена: ${data['price']:,.2f}\n"
            f"24h: {change_emoji} {data['change_24h']:+.2f}%\n"
            f"Market Cap: ${data['market_cap']:,.0f}"
        )


class RemindersTool:
    """
    Task 16.9.2: Reminders — напоминания пользователям.
    
    Поддерживает:
    - Напоминания через N минут/часов
    - Хранение в SQLite
    - Проверка в on_tick
    """
    
    def __init__(self, db_path="persona.db"):
        """Инициализация Reminders Tool."""
        import sqlite3
        self.conn = sqlite3.connect(db_path, check_same_thread=False, timeout=20)
        self._init_table()
    
    def _init_table(self):
        """Создаёт таблицу reminders."""
        self.conn.execute("""
        CREATE TABLE IF NOT EXISTS reminders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id TEXT NOT NULL,
            chat_id TEXT NOT NULL,
            message TEXT NOT NULL,
            execute_at REAL NOT NULL,
            executed INTEGER DEFAULT 0,
            created_at REAL NOT NULL
        )
        """)
        self.conn.execute("""
        CREATE INDEX IF NOT EXISTS idx_reminders_execute_at ON reminders(execute_at)
        """)
        self.conn.execute("""
        CREATE INDEX IF NOT EXISTS idx_reminders_user ON reminders(user_id)
        """)
        self.conn.commit()
    
    def add_reminder(self, user_id: str, chat_id: str, message: str, delay_seconds: int) -> int:
        """
        Добавляет напоминание.
        
        Args:
            user_id: ID пользователя
            chat_id: ID чата
            message: Текст напоминания
            delay_seconds: Задержка в секундах
            
        Returns:
            int: ID напоминания
        """
        execute_at = time.time() + delay_seconds
        
        cur = self.conn.execute("""
        INSERT INTO reminders (user_id, chat_id, message, execute_at, created_at)
        VALUES (?, ?, ?, ?, ?)
        """, (user_id, chat_id, message, execute_at, time.time()))
        self.conn.commit()
        
        logger.info(f"[REMINDER] Добавлено напоминание для {user_id} через {delay_seconds}s")
        return cur.lastrowid
    
    def get_due_reminders(self) -> List[Dict]:
        """
        Получает напоминания, которые нужно выполнить.
        
        Returns:
            List[Dict]: Список напоминаний
        """
        now = time.time()
        
        cur = self.conn.execute("""
        SELECT id, user_id, chat_id, message
        FROM reminders
        WHERE execute_at <= ? AND executed = 0
        ORDER BY execute_at ASC
        """, (now,))
        
        reminders = []
        for row in cur.fetchall():
            reminders.append({
                "id": row[0],
                "user_id": row[1],
                "chat_id": row[2],
                "message": row[3]
            })
        
        return reminders
    
    def mark_executed(self, reminder_id: int):
        """Отмечает напоминание как выполненное."""
        self.conn.execute("""
        UPDATE reminders SET executed = 1 WHERE id = ?
        """, (reminder_id,))
        self.conn.commit()
    
    def run(self, text: str) -> str:
        """
        Парсит запрос на создание напоминания.
        
        Args:
            text: Запрос пользователя (например, "напомни через час выключить духовку")
            
        Returns:
            str: Подтверждение или ошибка
        """
        import re
        
        text_lower = text.lower()
        
        # Паттерны для времени
        time_patterns = [
            (r"через\s+(\d+)\s*(минут[ы]|мин|м)", 60),  # минуты
            (r"через\s+(\d+)\s*(час[аов]|ч)", 3600),    # часы
            (r"через\s+(\d+)\s*(секунд[ы]|сек|с)", 1),  # секунды
        ]
        
        delay = None
        for pattern, multiplier in time_patterns:
            match = re.search(pattern, text_lower)
            if match:
                delay = int(match.group(1)) * multiplier
                break
        
        if delay is None:
            return "Не понял время. Пример: 'напомни через 30 минут выключить духовку'"
        
        # Извлекаем сообщение (всё после указания времени)
        message_match = re.search(r"напомни\s+.*?\s+(.+)", text, re.IGNORECASE)
        message = message_match.group(1) if message_match else "Напоминание"
        
        # Для add_reminder нужны user_id и chat_id — это будет вызываться из main.py
        # Здесь возвращаем шаблон
        return f"REMINDER_TEMPLATE:{delay}:{message}"


class TerminalTool:
    """
    Task 16.9.3: Terminal — выполнение безопасных bash-команд (для админов).
    
    Whitelist команд:
    - df -h (место на диске)
    - uptime (время работы)
    - top -n 1 (топ процессов)
    - git status (статус git)
    - free -h (память)
    """
    
    WHITELIST = [
        ["df", "-h"],
        ["uptime"],
        ["top", "-n", "1"],
        ["git", "status"],
        ["free", "-h"],
        ["uname", "-a"],
        ["whoami"],
        ["pwd"],
        ["ls", "-la"],
    ]
    
    def run(self, command: str, is_admin: bool = False) -> str:
        """
        Выполняет команду из whitelist.
        
        Args:
            command: Команда для выполнения
            is_admin: Флаг администратора
            
        Returns:
            str: Результат выполнения или ошибка
        """
        if not is_admin:
            return "❌ Доступ только для администраторов"
        
        # Парсим команду
        parts = command.strip().split()
        
        # Проверяем whitelist
        allowed = False
        for allowed_cmd in self.WHITELIST:
            if parts[:len(allowed_cmd)] == allowed_cmd:
                allowed = True
                break
        
        if not allowed:
            return f"❌ Команда не в whitelist. Разрешено: {', '.join([' '.join(c) for c in self.WHITELIST])}"
        
        try:
            result = subprocess.run(
                parts,
                capture_output=True,
                text=True,
                timeout=30
            )
            
            output = result.stdout or result.stderr or "Команда выполнена без вывода"
            logger.info(f"[TERMINAL] Выполнено: {command}")
            return f"```\n{output}\n```"
            
        except subprocess.TimeoutExpired:
            return "❌ Таймаут выполнения (30с)"
        except Exception as e:
            return f"❌ Ошибка: {e}"


class ToolManager:
    """Менеджер инструментов для агента."""

    def __init__(self, llm_adapter=None, world_context_manager: WorldContextManager = None):
        self.config = Config()
        self.world_context = world_context_manager

        self.tools = {
            "web_search": WebSearchTool(self.config.SERPER_API_KEY),
            "news_search": NewsSearchTool(self.config.SERPER_API_KEY),
            "memory_search": SearchMemoryTool(llm_adapter),
            "world_watcher": WorldWatcherTool(self.config.SERPER_API_KEY, world_context_manager),
            "vision": VisionTool(llm_adapter),  # Task 16.8.1: Vision Tool
            "finance": FinanceTool(),  # Task 16.9.1: Finance Tool
            "reminders": RemindersTool(),  # Task 16.9.2: Reminders Tool
            "terminal": TerminalTool()  # Task 16.9.3: Terminal Tool
        }

    def detect_tool(self, text: str) -> Optional[str]:
        # BEACON: B25_TOOL_DETECTION_REGISTRY
        """
        Определяет, требуется ли инструмент для запроса.

        Args:
            text: Текст запроса

        Returns:
            str: Название инструмента или None
        """
        text_lower = text.lower()

        # Приоритет поиска в памяти
        memory_triggers = ["помнишь", "обсуждали", "говорили", "вспоминал"]
        if any(t in text_lower for t in memory_triggers):
            return "memory_search"

        # Триггеры для мировых событий (Task 11.1.2)
        world_triggers = ["мировые новости", "что в мире", "тренды мира", "глобальные события", "мир сегодня"]
        if any(t in text_lower for t in world_triggers):
            return "world_watcher"

        # Триггеры для новостей
        news_triggers = ["новости", "что случилось", "происшествия", "события"]
        if any(t in text_lower for t in news_triggers):
            return "news_search"
        
        # Task 14.2.1: Триггеры для Catch-up (суммаризация)
        summarize_triggers = ["о чем терли", "о чем говорили", "кратко суть", "что пропустил",
                              "саммари", "резюме", "коротко", "в двух словах", "catch-up",
                              "что тут было", "какие новости в чате", "что я пропустил"]
        if any(t in text_lower for t in summarize_triggers):
            return "catchup_summary"

        # Task 16.8.1: Триггеры для Vision (анализ фото)
        vision_triggers = ["что на фото", "что на картинке", "что на изображении",
                          "анализируй фото", "опиши картинку", "это смешно",
                          "мем", "скриншот", "картинка", "фотография"]
        if any(t in text_lower for t in vision_triggers):
            return "vision"

        # Task 16.9.1: Триггеры для Finance (крипта)
        finance_triggers = ["биткоин цена", "btc курс", "eth цена", "эфириум курс",
                           "крипта", "криптовалюта", "binance", "coinbase"]
        if any(t in text_lower for t in finance_triggers):
            return "finance"

        # Task 16.9.2: Триггеры для Reminders (напоминания)
        reminder_triggers = ["напомни", "напоминание", "будильник"]
        if any(t in text_lower for t in reminder_triggers):
            return "reminders"

        # Task 16.9.3: Триггеры для Terminal (команды, только для админов)
        terminal_triggers = ["/terminal ", "/cmd ", "выполни команду", "bash "]
        if any(t in text_lower for t in terminal_triggers):
            return "terminal"

        # Триггеры для веб-поиска (расширенные для финансов, погоды и советов)
        web_triggers = [
            "найди", "поиск", "что сейчас", "кто такой", "узнай",
            "погода", "прогноз", "курс", "цена", "котировки",
            "золото", "xau", "серебро", "нефть", "газ", "индекс", "s&p500",
            "бензин", "топливо", "дизель", "солярка",
            "поподробнее", "подробнее", "детально", "разверни",
            "градусов", "дождь", "солнце", "как там",
            "ликвидность", "стакан", "ордерблок", "магнит", "fvg",
            "имбаланс", "дельта", "бинанс", "крипта", "биткоин",
            "посоветуй", "крем", "одежду", "сапоги", "зонт",
            "проверь", "это правда", "выдумки", "факт", "действительно",
            "на самом деле", "реально", "матч", "игра", "счет", "голл",
            # Task 11.7: Расширенные триггеры для фактов и событий
            "fide", "шахмат", "кубок", "чемпионат", "турнир",
            "результат", "победил", "выиграл", "соревнован",
            "рейтинг", "транш", "таблица", "ставка", "коэффициент"
        ]
        return "web_search" if any(t in text_lower for t in web_triggers) else None

    def execute_sync(self, tool_name: str, text: str) -> Optional[str]:
        """Синхронное выполнение инструмента (для напоминаний)."""
        if tool_name not in self.tools:
            return None
        tool = self.tools[tool_name]
        if hasattr(tool, 'run'):
            return tool.run(text)
        return None

    async def execute(self, tool_name: str, text: str, episodic_memory: EpisodicMemory = None,
                memory_short = None) -> Optional[str]:
        """
        Выполняет инструмент (async).

        Args:
            tool_name: Название инструмента
            text: Текст запроса
            episodic_memory: Эпизодическая память (для memory_search)
            memory_short: Краткосрочная память (для catchup_summary)

        Returns:
            str: Результат выполнения или None
        """
        if tool_name not in self.tools:
            # Task 14.2.1: Обработка catchup_summary
            if tool_name == "catchup_summary":
                if memory_short is None:
                    return "Ошибка: доступ к истории чата не предоставлен."
                # Возвращаем историю для последующей суммаризации
                return await memory_short.get_chat_history(limit=50)
            logger.warning(f"Инструмент {tool_name} не найден")
            return None

        if tool_name == "memory_search":
            if episodic_memory is None:
                return "Ошибка: доступ к памяти не предоставлен."
            return self.tools[tool_name].run(text, episodic_memory)

        # Task 16.8.1: Vision tool требует image_url или image_base64
        if tool_name == "vision":
            # Vision вызывается через telegram_bot.py при получении фото
            return await self.tools[tool_name].analyze_image(prompt=text)

        # Task 16.9.1: Finance Tool
        if tool_name == "finance":
            return await self.tools[tool_name].run(text)

        # Task 16.9.2: Reminders Tool
        if tool_name == "reminders":
            result = self.tools[tool_name].run(text)
            if result.startswith("REMINDER_TEMPLATE:"):
                # Парсинг шаблона для создания напоминания (требуется user_id, chat_id)
                parts = result.split(":")
                delay = int(parts[1])
                message = ":".join(parts[2:])
                return f"Напоминание: '{message}' через {delay//60} мин (требуется интеграция в main.py)"
            return result

        # Task 16.9.3: Terminal Tool (только для админов)
        if tool_name == "terminal":
            # is_admin проверяется в main.py
            return self.tools[tool_name].run(text.replace("/terminal ", "").replace("/cmd ", ""), is_admin=True)

        # Task 16.1.3: Async инструменты (web_search, news_search, world_watcher)
        return await self.tools[tool_name].run(text)
