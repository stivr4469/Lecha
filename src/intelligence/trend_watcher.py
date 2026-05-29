# -*- coding: utf-8 -*-
"""
Trend Watcher — мониторинг трендов раз в 6 часов.
Task 33.3.1: Запрос трендов через WebSearch.
"""

import json
import time
import logging
from typing import Optional, List, Dict

logger = logging.getLogger(__name__)


class TrendWatcher:
    """
    Мониторит тренды/новости каждые 6 часов для проактивных сообщений.
    """

    def __init__(self, tools=None, interval: int = 6 * 3600):
        self.tools = tools
        self.interval = interval
        self.last_check = 0
        self.trends: List[Dict] = []
        self._initialized = False

    async def check_trends(self, force: bool = False) -> List[Dict]:
        """
        Проверяет тренды. Если прошло < interval с последней проверки — пропускает.

        Returns:
            List[Dict]: Список трендов
        """
        now = time.time()
        if not force and (now - self.last_check) < self.interval:
            return self.trends

        logger.info("[TREND_WATCHER] Проверка трендов...")

        try:
            if self.tools:
                result = await self.tools.execute("web_search", "главные мировые тренды сегодня технологии")
                if result:
                    self.trends = self._parse_trends(result)
                    self.last_check = now
                    logger.info(f"[TREND_WATCHER] Найдено {len(self.trends)} трендов")
        except Exception as e:
            logger.warning(f"[TREND_WATCHER] Ошибка получения трендов: {e}")

        return self.trends

    def _parse_trends(self, raw: str) -> List[Dict]:
        """Простой парсинг трендов из сырого текста."""
        lines = [l.strip() for l in raw.split("\n") if l.strip() and len(l.strip()) > 20]
        return [{"content": line, "checked_at": self.last_check} for line in lines[:5]]

    def get_top_trend(self) -> Optional[str]:
        """Возвращает верхний тренд для handle_silence."""
        if self.trends:
            return self.trends[0].get("content", "")
        return None

    def has_fresh_trends(self) -> bool:
        """Есть ли свежие тренды (< 6 часов)."""
        return (time.time() - self.last_check) < self.interval and len(self.trends) > 0
