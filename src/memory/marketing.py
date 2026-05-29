import json
import sqlite3
import logging
import os
from typing import Optional, Dict, List

logger = logging.getLogger(__name__)

# BEACON: B52_MARKETING_VAULT
# BEACON: B58_INFLUENCER_COOLDOWN
# BEACON: B59_SITUATION_TRIGGERS
# BEACON: B65_FUNNEL_ANALYTICS

class MarketingManager:
    """
    Marketing Manager (Phase 28 — Production).
    Загрузка из JSON + SQLite БД с UNIQUE(product_name) constraint.
    """

    def __init__(self, products_path: str = "data/products.json", db_path: str = "persona.db"):
        self.products_path = products_path
        self.db_path = db_path
        self.products = self._load_products_from_json()
        self._init_db()
        self._sync_json_to_db()

    def _load_products_from_json(self) -> List[Dict]:
        """
        Task 28.1.2: Загрузка продуктов из data/products.json.
        Проверяет UNIQUE constraint на product_name — дубликаты отбрасываются.
        """
        if not os.path.exists(self.products_path):
            logger.warning(f"[MARKETING] Файл {self.products_path} не найден.")
            return []
        try:
            with open(self.products_path, "r", encoding="utf-8") as f:
                raw_data = json.load(f)

            products_list = raw_data.get("products", raw_data) if isinstance(raw_data, dict) else raw_data

            # Task 28.1.2: UNIQUE constraint на product_name
            seen_names = set()
            unique_products = []
            for p in products_list:
                name = p.get("product_name", "")
                if name and name not in seen_names:
                    seen_names.add(name)
                    unique_products.append(p)
                else:
                    logger.warning(f"[MARKETING] Дубликат product_name '{name}' — отброшен")

            logger.info(f"[MARKETING] Загружено {len(unique_products)} уникальных продуктов из {self.products_path}")
            return unique_products

        except Exception as e:
            logger.error(f"[MARKETING] Ошибка загрузки продуктов: {e}")
            return []

    def _init_db(self):
        """Инициализация SQLite таблицы с UNIQUE(product_name)."""
        self.conn = sqlite3.connect(self.db_path, check_same_thread=False, timeout=20)
        self.conn.execute("""
        CREATE TABLE IF NOT EXISTS marketing_products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            topic TEXT NOT NULL,
            product_name TEXT NOT NULL UNIQUE,
            url TEXT,
            price_range TEXT,
            description TEXT,
            personal_experience TEXT,
            warmup_phrase TEXT,
            situations TEXT,
            trust_required INTEGER DEFAULT 50,
            tags TEXT,
            created_at REAL
        )
        """)
        self.conn.commit()
        logger.debug("[MARKETING] БД marketing_products инициализирована с UNIQUE(product_name)")

    def _sync_json_to_db(self):
        """Синхронизация JSON продуктов в БД (с защитой от дублей через UNIQUE)."""
        for p in self.products:
            try:
                self.conn.execute("""
                INSERT OR IGNORE INTO marketing_products
                (topic, product_name, url, price_range, description, personal_experience, warmup_phrase, situations, trust_required, tags, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    p.get("topic", ""),
                    p.get("product_name", ""),
                    p.get("url", ""),
                    json.dumps(p.get("price_range", {})),
                    p.get("description", ""),
                    p.get("personal_experience", ""),
                    p.get("warmup_phrase", ""),
                    json.dumps(p.get("situations", [])),
                    p.get("trust_required", 50),
                    json.dumps(p.get("tags", [])),
                    p.get("created_at", 0) or 0
                ))
            except sqlite3.IntegrityError:
                logger.debug(f"[MARKETING] Пропуск дубликата: {p.get('product_name')}")
        self.conn.commit()

    def find_matched_product(self, text: str, topic: str, tags: List[str] = None) -> Optional[Dict]:
        """
        Weighted scoring: побеждает продукт с наибольшим числом совпадений (min 2).
        """
        text_lower = text.lower()
        topic_lower = topic.lower()
        tags_lower = [t.lower() for t in tags] if tags else []

        best_product = None
        best_score = 0

        for p in self.products:
            score = 0
            situations = p.get("situations", [])

            # Считаем совпадения ключевых слов
            for s in situations:
                if s in text_lower:
                    score += 1

            # Бонус за совпадение темы от LLM
            if p["topic"].lower() == topic_lower:
                score += 2

            # Бонус за совпадение тегов
            for t in tags_lower:
                if t in p.get("topic", "").lower() or t in [s.lower() for s in situations]:
                    score += 1

            if score > best_score:
                best_score = score
                best_product = p

        # Минимум 2 совпадения для срабатывания
        if best_score >= 2 and best_product:
            logger.info(f"[MARKETING] Match: {best_product['product_name']} (score={best_score}) for '{text_lower[:30]}...'")
            return best_product

        return None

    def get_product_by_id(self, product_id: int) -> Optional[Dict]:
        """Получает продукт по ID для 2 шага воронки (Task 32.7.1)."""
        cur = self.conn.execute(
            "SELECT id, topic, product_name, url, price_range, description, personal_experience, warmup_phrase, situations, trust_required, tags FROM marketing_products WHERE id=?", 
            (product_id,)
        )
        row = cur.fetchone()
        if row:
            return {
                "id": row[0], "topic": row[1], "product_name": row[2],
                "url": row[3], "price_range": json.loads(row[4]) if row[4] else None,
                "description": row[5], "personal_experience": row[6],
                "warmup_phrase": row[7], "situations": json.loads(row[8]) if row[8] else None,
                "trust_required": row[9], "tags": json.loads(row[10]) if row[10] else None
            }
        return None

    def refresh(self):
        """Обновление списка продуктов без перезапуска."""
        self.products = self._load_products_from_json()
        self._sync_json_to_db()
        logger.info(f"[MARKETING] База продуктов обновлена ({len(self.products)} шт.)")

    def close(self) -> None:
        """Закрывает SQLite соединение."""
        try:
            self.conn.close()
        except Exception:
            pass
