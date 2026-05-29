import aiosqlite
import time
import json
import asyncio
import logging
from typing import List, Dict, Optional, Any

# BEACON: B27_DATABASE_MIGRATIONS
# BEACON: B60_SALES_FUNNEL_STATE
# BEACON: B61_ASYNC_DATABASE
# BEACON: B67_INSIDE_JOKES

logger = logging.getLogger(__name__)

class UserProfileManager:
    """Менеджер профилей пользователей. # BEACON: B27_DATABASE_MIGRATIONS"""
    def __init__(self, db_path="persona.db"):
        self.db_path = db_path
        self.conn: Optional[aiosqlite.Connection] = None
        self._init_lock = asyncio.Lock()

    async def init_async(self):
        async with self._init_lock:
            if self.conn is None:
                self.conn = await aiosqlite.connect(self.db_path)
                self.conn.row_factory = aiosqlite.Row
                await self._init_table()

    async def _init_table(self):
        await self.conn.execute("PRAGMA journal_mode=WAL;")
        await self.conn.execute("""
        CREATE TABLE IF NOT EXISTS users (
            user_id TEXT PRIMARY KEY,
            name TEXT,
            vibe_score INTEGER DEFAULT 50,
            notes TEXT,
            interaction_count INTEGER DEFAULT 0,
            last_interaction REAL,
            sales_state TEXT DEFAULT 'idle',
            target_product_id TEXT
        )""")
        await self.conn.execute("""
        CREATE TABLE IF NOT EXISTS emotional_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id TEXT,
            mood_state TEXT,
            valence REAL,
            energy REAL,
            vibe_delta INTEGER,
            timestamp REAL
        )""")
        await self.conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_eh_user_ts ON emotional_history(user_id, timestamp)"
        )
        await self.conn.commit()

    async def record_emotional_impact(self, user_id: str, mood_state: str, valence: float, energy: float, vibe_delta: int):
        """Записывает, что Алексей чувствовал после общения с юзером."""
        await self.init_async()
        await self.conn.execute(
            "INSERT INTO emotional_history (user_id, mood_state, valence, energy, vibe_delta, timestamp) VALUES (?, ?, ?, ?, ?, ?)",
            (user_id, mood_state, valence, energy, vibe_delta, time.time())
        )
        await self.conn.commit()

    async def get_last_emotional_memory(self, user_id: str) -> Optional[Dict]:
        """Возвращает последнее эмоциональное воспоминание о пользователе."""
        await self.init_async()
        async with self.conn.execute(
            "SELECT mood_state, vibe_delta FROM emotional_history WHERE user_id = ? ORDER BY timestamp DESC LIMIT 1",
            (user_id,)
        ) as cursor:
            row = await cursor.fetchone()
            return dict(row) if row else None

    async def get_user_profile_async(self, user_id: str) -> Dict[str, Any]:
        await self.init_async()
        async with self.conn.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)) as cursor:
            row = await cursor.fetchone()
            if row: return dict(row)
            return {"user_id": user_id, "vibe_score": 50, "interaction_count": 0, "notes": ""}

    async def update_user_async(self, user_id: str, name: str = None, vibe_delta: int = 0, notes: str = None):
        await self.init_async()
        p = await self.get_user_profile_async(user_id)
        new_vibe = max(0, min(100, p.get("vibe_score", 50) + vibe_delta))
        await self.conn.execute("""
            INSERT INTO users (user_id, name, vibe_score, notes, interaction_count, last_interaction)
            VALUES (?, ?, ?, ?, 1, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                name = COALESCE(?, name),
                vibe_score = ?,
                notes = COALESCE(?, notes),
                interaction_count = interaction_count + 1,
                last_interaction = ?
        """, (user_id, name, new_vibe, notes, time.time(), name, new_vibe, notes, time.time()))
        await self.conn.commit()

    async def get_vibe_score(self, user_id: str) -> int:
        p = await self.get_user_profile_async(user_id)
        return p.get("vibe_score", 50)

    async def set_sales_state_async(self, user_id: str, state: str, product_id: str = None):
        await self.init_async()
        await self.conn.execute("UPDATE users SET sales_state = ?, target_product_id = ? WHERE user_id = ?", (state, product_id, user_id))
        await self.conn.commit()

    async def get_sales_state_async(self, user_id: str) -> Dict:
        await self.init_async()
        async with self.conn.execute("SELECT sales_state as state, target_product_id as product_id FROM users WHERE user_id = ?", (user_id,)) as cursor:
            row = await cursor.fetchone()
            return dict(row) if row else {"state": "idle", "product_id": None}

    async def apply_vibe_drift(self, days: int = 7) -> int:
        """
        Task 40.2: Дрейф Vibe Score к нейтральному значению (50).
        Если пользователь не писал более N дней, его балл медленно возвращается к 50.
        """
        await self.init_async()
        cutoff = time.time() - (days * 24 * 3600)
        try:
            # Сдвигаем vibe_score на 5 пунктов в сторону 50 для неактивных пользователей
            # Если > 50 -> уменьшаем, если < 50 -> увеличиваем
            async with self.conn.execute("""
                UPDATE users SET vibe_score =
                CASE
                    WHEN vibe_score > 55 THEN vibe_score - 5
                    WHEN vibe_score < 45 THEN vibe_score + 5
                    ELSE 50
                END
                WHERE (last_interaction IS NULL OR last_interaction < ?) AND vibe_score != 50
            """, (cutoff,)) as cur:
                count = cur.rowcount
            await self.conn.commit()
            return count
        except Exception as e:
            logger.error(f"[DATABASE] Ошибка дрейфа вайба: {e}")
            await self.conn.rollback()
            return 0

    async def close_async(self):
        if self.conn: await self.conn.close(); self.conn = None

class ShortTermMemory:
    """Краткосрочная память. # BEACON: B28_SHORT_TERM_CONTEXT # BEACON: B29_FAISS_VECTOR_INDEX"""
    def __init__(self, chat_id: str, db_path="persona.db", llm_adapter=None):
        self.chat_id = chat_id
        self.db_path = db_path
        self.conn: Optional[aiosqlite.Connection] = None
        self._init_lock = asyncio.Lock()

    async def init_async(self):
        async with self._init_lock:
            if self.conn is None:
                self.conn = await aiosqlite.connect(self.db_path)
                self.conn.row_factory = aiosqlite.Row
                await self._init_table()

    async def _init_table(self):
        await self.conn.execute("PRAGMA journal_mode=WAL;")
        await self.conn.execute("""
        CREATE TABLE IF NOT EXISTS short_term_memory (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            chat_id TEXT NOT NULL,
            role TEXT NOT NULL,
            content TEXT NOT NULL,
            timestamp REAL NOT NULL
        )""")
        await self.conn.execute("CREATE INDEX IF NOT EXISTS idx_stm_chat ON short_term_memory(chat_id)")
        await self.conn.commit()

    async def add(self, role: str, content: str):
        await self.init_async()
        await self.conn.execute("INSERT INTO short_term_memory (chat_id, role, content, timestamp) VALUES (?, ?, ?, ?)", (self.chat_id, role, content, time.time()))
        await self.conn.commit()

    async def get(self, limit: int = 20) -> List[Dict]:
        await self.init_async()
        async with self.conn.execute("SELECT role, content, timestamp FROM short_term_memory WHERE chat_id = ? ORDER BY timestamp DESC LIMIT ?", (self.chat_id, limit)) as cursor:
            rows = await cursor.fetchall()
        return [dict(row) for row in reversed(rows)]

    async def close_async(self):
        if self.conn: await self.conn.close(); self.conn = None

class EpisodicMemory:
    """Эпизодическая память. # BEACON: B26_EPISODIC_MEMORY_MGR"""
    def __init__(self, db_path="persona.db"):
        self.db_path = db_path
        self.conn: Optional[aiosqlite.Connection] = None
        self._init_lock = asyncio.Lock()

    async def init_async(self):
        async with self._init_lock:
            if self.conn is None:
                self.conn = await aiosqlite.connect(self.db_path)
                self.conn.row_factory = aiosqlite.Row
                await self._init_table()

    async def _init_table(self):
        await self.conn.execute("""CREATE TABLE IF NOT EXISTS episodic_memory (id INTEGER PRIMARY KEY AUTOINCREMENT, chat_id TEXT, summary TEXT, timestamp REAL, importance INTEGER DEFAULT 5)""")
        await self.conn.commit()

    async def add_episode(self, summary: str, importance: int = 5):
        await self.init_async()
        await self.conn.execute("INSERT INTO episodic_memory (chat_id, summary, timestamp, importance) VALUES (?, ?, ?, ?)", ("default", summary, time.time(), importance))
        await self.conn.commit()

    async def semantic_search(self, query: str, top_k: int = 3, min_score: float = 1.5) -> List[Dict]:
        """Task 47.2: Гибридный поиск — FAISS с текстовым фоллбэком."""
        await self.init_async()
        async with self.conn.execute("SELECT summary, timestamp FROM episodic_memory ORDER BY timestamp DESC LIMIT 50") as cursor:
            rows = await cursor.fetchall()
        if not rows: return []

        # Попытка FAISS-поиска
        try:
            faiss_res = await asyncio.to_thread(self._faiss_search, query, rows, top_k, min_score)
            if faiss_res: return faiss_res
        except Exception as e:
            logger.debug(f"[EPISODIC FAISS] Fallback на текст: {e}")

        # Текстовый фоллбэк
        query_words = set(query.lower().split())
        res = []
        for row in rows:
            summary = row["summary"].lower()
            matches = sum(1 for word in query_words if word in summary and len(word) > 3)
            if matches > 0:
                res.append({"summary": row["summary"], "semantic_score": float(matches)})
        res.sort(key=lambda x: x["semantic_score"], reverse=True)
        return res[:top_k]

    def _faiss_search(self, query: str, rows: list, top_k: int, min_score: float) -> List[Dict]:
        """FAISS-поиск с кэшированием модели."""
        try:
            from sentence_transformers import SentenceTransformer
            import faiss

            if not hasattr(self, '_encoder'):
                self._encoder = SentenceTransformer('all-MiniLM-L6-v2')
                self._faiss_index = None
                self._cached_texts = []

            texts = [row["summary"] for row in rows]

            if self._faiss_index is None or len(texts) != len(self._cached_texts):
                d_emb = self._encoder.encode(texts)
                faiss.normalize_L2(d_emb)
                new_index = faiss.IndexFlatIP(d_emb.shape[1])
                new_index.add(d_emb)
                self._faiss_index = new_index
                self._cached_texts = texts

            q_emb = self._encoder.encode([query])
            faiss.normalize_L2(q_emb)

            scores, indices = self._faiss_index.search(q_emb, min(top_k * 3, len(texts)))
            res = []
            for s, idx in zip(scores[0], indices[0]):
                if idx < len(rows) and s >= (min_score / 10):
                    res.append({"summary": rows[idx]["summary"], "semantic_score": float(s)})
            return res[:top_k]
        except ImportError:
            raise  # FAISS не установлен — фоллбэк на текст

    async def close_async(self):
        if self.conn: await self.conn.close(); self.conn = None

class WorldContextManager:
    """Менеджер новостей. # BEACON: B45_WORLD_CONTEXT"""
    def __init__(self, db_path="persona.db"):
        self.db_path = db_path
        self.conn: Optional[aiosqlite.Connection] = None
        self._init_lock = asyncio.Lock()

    async def init_async(self):
        async with self._init_lock:
            if self.conn is None:
                self.conn = await aiosqlite.connect(self.db_path)
                self.conn.row_factory = aiosqlite.Row
                await self._init_table()

    async def _init_table(self):
        await self.conn.execute("""
        CREATE TABLE IF NOT EXISTS world_context (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            content TEXT,
            category TEXT,
            source TEXT DEFAULT '',
            sentiment REAL DEFAULT 0.0,
            timestamp REAL
        )""")
        await self.conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_wc_cat_ts ON world_context(category, timestamp)"
        )
        await self.conn.commit()

    async def add_context(self, content: str, category: str = "general", source: str = "", sentiment: float = 0.0):
        await self.init_async()
        await self.conn.execute(
            "INSERT INTO world_context (content, category, source, sentiment, timestamp) VALUES (?, ?, ?, ?, ?)",
            (content, category, source, sentiment, time.time())
        )
        await self.conn.commit()

    async def get_recent_context(self, count: int = 5, hours: int = 24) -> List[Dict]:
        await self.init_async()
        cutoff = time.time() - (hours * 3600)
        async with self.conn.execute("SELECT content, category, timestamp FROM world_context WHERE timestamp > ? ORDER BY timestamp DESC LIMIT ?", (cutoff, count)) as cursor:
            rows = await cursor.fetchall()
        return [dict(row) for row in rows]

    async def has_recent_topic(self, topic: str, hours: int = 24) -> bool:
        """Task 37.1: Проверка — есть ли уже свежая новость по теме."""
        await self.init_async()
        cutoff = time.time() - (hours * 3600)
        async with self.conn.execute(
            "SELECT COUNT(*) FROM world_context WHERE category = ? AND timestamp > ?",
            (topic, cutoff)
        ) as cursor:
            row = await cursor.fetchone()
        return row[0] > 0 if row else False

    async def get_context_by_category(self, category: str, limit: int = 3, hours: int = 24) -> List[str]:
        """Task 37.1: ТОП-3 свежих новостей по категории."""
        await self.init_async()
        cutoff = time.time() - (hours * 3600)
        async with self.conn.execute(
            "SELECT content FROM world_context WHERE category = ? AND timestamp > ? ORDER BY timestamp DESC LIMIT ?",
            (category, cutoff, limit)
        ) as cursor:
            rows = await cursor.fetchall()
        return [row["content"] for row in rows]

    async def clear_old_context(self, days: int = 3) -> int:
        """
        Garbage Collection — удаляет новости старше N дней.
        Возвращает количество удалённых записей.
        """
        await self.init_async()
        cutoff = time.time() - (days * 24 * 3600)
        try:
            async with self.conn.execute(
                "DELETE FROM world_context WHERE timestamp < ?",
                (cutoff,)
            ) as cursor:
                deleted_count = cursor.rowcount
            await self.conn.commit()
            return deleted_count
        except Exception as e:
            logger.error(f"[WORLD_CONTEXT] Ошибка очистки: {e}")
            await self.conn.rollback()
            return 0

    async def close_async(self):
        if self.conn: await self.conn.close(); self.conn = None

class SearchCacheManager:
    """Кэш поиска. # BEACON: B30_SEMANTIC_MEMORY_SEARCH"""
    def __init__(self, db_path="persona.db"):
        self.db_path = db_path
        self.conn: Optional[aiosqlite.Connection] = None
        self._init_lock = asyncio.Lock()

    async def init_async(self):
        async with self._init_lock:
            if self.conn is None:
                self.conn = await aiosqlite.connect(self.db_path)
                self.conn.row_factory = aiosqlite.Row
                await self._init_table()

    async def _init_table(self):
        await self.conn.execute("CREATE TABLE IF NOT EXISTS search_cache (query TEXT PRIMARY KEY, response TEXT, timestamp REAL, is_static INTEGER DEFAULT 0)")
        await self.conn.commit()

    async def get_cached(self, query: str, ttl: int = 3600) -> Optional[str]:
        await self.init_async()
        async with self.conn.execute("SELECT response, timestamp, is_static FROM search_cache WHERE query = ?", (query,)) as cursor:
            row = await cursor.fetchone()
            if row:
                if row["is_static"] or (time.time() - row["timestamp"] < ttl): return row["response"]
        return None

    async def save_cached(self, query: str, response: str, is_static: bool = False):
        await self.init_async()
        await self.conn.execute("INSERT OR REPLACE INTO search_cache (query, response, timestamp, is_static) VALUES (?, ?, ?, ?)", (query, response, time.time(), 1 if is_static else 0))
        await self.conn.commit()

    async def close_async(self):
        if self.conn: await self.conn.close(); self.conn = None

class SocialJournalManager:
    """Журнал событий. # BEACON: B51_SOCIAL_JOURNAL"""
    def __init__(self, db_path="persona.db"):
        self.db_path = db_path
        self.conn: Optional[aiosqlite.Connection] = None
        self._init_lock = asyncio.Lock()

    async def init_async(self):
        async with self._init_lock:
            if self.conn is None:
                self.conn = await aiosqlite.connect(self.db_path)
                self.conn.row_factory = aiosqlite.Row
                await self._init_table()

    async def _init_table(self):
        await self.conn.execute("""
        CREATE TABLE IF NOT EXISTS social_journal (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            chat_id TEXT,
            user_id TEXT,
            event_type TEXT,
            content TEXT,
            timestamp REAL,
            importance INTEGER DEFAULT 5
        )""")
        await self.conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_sj_chat_user ON social_journal(chat_id, user_id)"
        )
        await self.conn.commit()

    async def add_event(self, chat_id: str, user_id: str, event_type: str, content: str, importance: int = 5):
        await self.init_async()
        await self.conn.execute("INSERT INTO social_journal (chat_id, user_id, event_type, content, timestamp, importance) VALUES (?, ?, ?, ?, ?, ?)", (chat_id, user_id, event_type, content, time.time(), importance))
        await self.conn.commit()

    async def close_async(self):
        if self.conn: await self.conn.close(); self.conn = None

class RelationshipGraphManager:
    """Отношения. # BEACON: B19_GRAPH_EXTRACTION"""
    def __init__(self, db_path="persona.db"):
        self.db_path = db_path
        self.conn: Optional[aiosqlite.Connection] = None
        self._init_lock = asyncio.Lock()

    async def init_async(self):
        async with self._init_lock:
            if self.conn is None:
                self.conn = await aiosqlite.connect(self.db_path)
                self.conn.row_factory = aiosqlite.Row
                await self._init_table()

    async def _init_table(self):
        await self.conn.execute("""
        CREATE TABLE IF NOT EXISTS relationships (
            user_id TEXT,
            topic TEXT,
            sentiment REAL,
            last_interaction REAL,
            interaction_count INTEGER,
            PRIMARY KEY (user_id, topic)
        )""")
        await self.conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_rel_last ON relationships(last_interaction)"
        )
        await self.conn.commit()

    async def update_relationship(self, user_id: str, topic: str, sentiment: float = 0.0):
        await self.init_async()
        await self.conn.execute("INSERT INTO relationships (user_id, topic, sentiment, last_interaction, interaction_count) VALUES (?, ?, ?, ?, 1) ON CONFLICT(user_id, topic) DO UPDATE SET sentiment = (sentiment + excluded.sentiment)/2, last_interaction = ?, interaction_count = interaction_count + 1", (user_id, topic, sentiment, time.time(), time.time()))
        await self.conn.commit()

    async def apply_relationship_drift(self, days: int = 14) -> int:
        """
        Task 40.2: Дрейф отношений (сентимента) к 0.0.
        Если тема не обсуждалась более 14 дней, сентимент медленно возвращается к 0.
        """
        await self.init_async()
        cutoff = time.time() - (days * 24 * 3600)
        try:
            # Сдвигаем sentiment на 0.1 в сторону 0.0
            async with self.conn.execute("""
                UPDATE relationships SET sentiment =
                CASE
                    WHEN sentiment > 0.1 THEN sentiment - 0.1
                    WHEN sentiment < -0.1 THEN sentiment + 0.1
                    ELSE 0.0
                END
                WHERE (last_interaction IS NULL OR last_interaction < ?)
            """, (cutoff,)) as cur:
                count = cur.rowcount
            await self.conn.commit()
            return count
        except Exception as e:
            logger.error(f"[DATABASE] Ошибка дрейфа отношений: {e}")
            await self.conn.rollback()
            return 0

    async def close_async(self):
        if self.conn: await self.conn.close(); self.conn = None

class KnowledgeGraphManager:
    """Legacy KG. # BEACON: B75_KNOWLEDGE_GRAPH"""
    def __init__(self, *args, **kwargs): pass
    async def init_async(self): pass
    async def close_async(self): pass


class AgentStatePersistence:
    # BEACON: B90_AGENT_STATE_PERSISTENCE
    """
    Хранит состояние модулей агента (mood, personality, identity) в SQLite.
    Ключ → JSON-блоб в таблице agent_state.
    """

    def __init__(self, db_path="persona.db"):
        self.db_path = db_path
        self.conn: Optional[aiosqlite.Connection] = None
        self._init_lock = asyncio.Lock()

    async def init_async(self):
        async with self._init_lock:
            if self.conn is None:
                self.conn = await aiosqlite.connect(self.db_path)
                await self.conn.execute("""
                    CREATE TABLE IF NOT EXISTS agent_state (
                        key   TEXT PRIMARY KEY,
                        value TEXT NOT NULL,
                        updated_at REAL NOT NULL
                    )
                """)
                await self.conn.commit()

    async def save(self, key: str, data: dict) -> None:
        await self.init_async()
        await self.conn.execute(
            "INSERT OR REPLACE INTO agent_state (key, value, updated_at) VALUES (?, ?, ?)",
            (key, json.dumps(data, ensure_ascii=False), time.time())
        )
        await self.conn.commit()

    async def load(self, key: str) -> dict:
        await self.init_async()
        async with self.conn.execute(
            "SELECT value FROM agent_state WHERE key = ?", (key,)
        ) as cursor:
            row = await cursor.fetchone()
        return json.loads(row[0]) if row else {}

    async def close_async(self):
        if self.conn:
            await self.conn.close()
            self.conn = None
