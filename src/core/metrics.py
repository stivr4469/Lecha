# src/core/metrics.py
import aiosqlite
import time
import json
import logging
import asyncio
from typing import Dict, Any, List

logger = logging.getLogger(__name__)

class MetricsManager:
    """
    Легковесный сборщик метрик для продакшена (Phase 29).
    Сохраняет данные для аналитики и дашборда.
    """
    def __init__(self, db_path="persona.db"):
        self.db_path = db_path
        self.conn = None
        self._init_lock = asyncio.Lock()

    async def init_async(self):
        async with self._init_lock:
            if self.conn is None:
                self.conn = await aiosqlite.connect(self.db_path)
                self.conn.row_factory = aiosqlite.Row
                await self._init_table()

    async def _init_table(self):
        # Временной ряд (Time-series) для метрик
        await self.conn.execute("""
        CREATE TABLE IF NOT EXISTS system_metrics (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp REAL NOT NULL,
            category TEXT NOT NULL,      -- system, ai, social, business
            metric_name TEXT NOT NULL,   -- llm_latency, kg_block, funnel_transition
            metric_value REAL NOT NULL,  -- числовое значение
            metadata TEXT                -- JSON с деталями
        )""")
        await self.conn.execute("CREATE INDEX IF NOT EXISTS idx_metrics_time ON system_metrics(timestamp)")
        await self.conn.execute("CREATE INDEX IF NOT EXISTS idx_metrics_name ON system_metrics(metric_name)")
        await self.conn.commit()

    async def log(self, category: str, name: str, value: float, metadata: Dict[str, Any] = None):
        """
        Асинхронно записывает метрику в БД.
        """
        try:
            await self.init_async()
            meta_str = json.dumps(metadata) if metadata else "{}"
            await self.conn.execute(
                "INSERT INTO system_metrics (timestamp, category, metric_name, metric_value, metadata) VALUES (?, ?, ?, ?, ?)",
                (time.time(), category, name, float(value), meta_str)
            )
            await self.conn.commit()
        except Exception as e:
            logger.error(f"[METRICS LOG ERROR] {e}")

    async def get_aggregates(self, hours: int = 24) -> Dict[str, Any]:
        """
        Собирает агрегированную статистику для Dashboard.
        """
        try:
            await self.init_async()
            cutoff = time.time() - (hours * 3600)
            
            stats = {
                "system": {"avg_latency_sec": 0},
                "ai": {"hallucinations_prevented": 0},
                "business": {"funnel_events": {}}
            }

            # Средняя задержка LLM
            async with self.conn.execute(
                "SELECT AVG(metric_value) FROM system_metrics WHERE metric_name='llm_latency' AND timestamp > ?", 
                (cutoff,)
            ) as cur:
                row = await cur.fetchone()
                if row and row[0]:
                    stats["system"]["avg_latency_sec"] = round(row[0], 2)

            # KnowledgeGuard блоки
            async with self.conn.execute(
                "SELECT COUNT(*) FROM system_metrics WHERE metric_name='kg_block' AND timestamp > ?", 
                (cutoff,)
            ) as cur:
                row = await cur.fetchone()
                if row:
                    stats["ai"]["hallucinations_prevented"] = row[0]

            # Воронка продаж
            async with self.conn.execute(
                "SELECT metadata, COUNT(*) FROM system_metrics WHERE metric_name='funnel_transition' AND timestamp > ? GROUP BY metadata", 
                (cutoff,)
            ) as cur:
                rows = await cur.fetchall()
                for r in rows:
                    meta = json.loads(r[0])
                    step = meta.get("step", "unknown")
                    stats["business"]["funnel_events"][step] = stats["business"]["funnel_events"].get(step, 0) + r[1]

            return stats
        except Exception as e:
            logger.error(f"[METRICS AGGREGATE ERROR] {e}")
            return {"error": str(e)}

    async def close(self):
        if self.conn:
            await self.conn.close()
            self.conn = None
