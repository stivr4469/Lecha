import os
import asyncio
import logging
from typing import Optional

logger = logging.getLogger(__name__)

class WikiManager:
    """
    Движок для работы с Markdown-памятью (Karpathy Memory).
    # BEACON: B75_WIKI_CORE
    """
    def __init__(self, base_dir="brain"):
        self.base_dir = base_dir
        self.users_dir = os.path.join(base_dir, "users")
        self.topics_dir = os.path.join(base_dir, "topics")
        
    async def init_async(self):
        """Создает необходимые директории."""
        for d in [self.base_dir, self.users_dir, self.topics_dir]:
            if not os.path.exists(d):
                os.makedirs(d, exist_ok=True)
                logger.info(f"[WIKI] Создана директория: {d}")

    def _safe_path(self, base_dir: str, filename: str) -> Optional[str]:
        """Validates that the resolved path stays within base_dir. Returns path or None."""
        resolved = os.path.normpath(os.path.abspath(os.path.join(base_dir, filename)))
        base = os.path.normpath(os.path.abspath(base_dir))
        if not resolved.startswith(base + os.sep) and resolved != base:
            logger.warning(f"[WIKI] Path traversal blocked: {filename!r}")
            return None
        return resolved

    async def read_user_dossier(self, user_name: str) -> str:
        """Читает MD-файл пользователя по имени."""
        safe = user_name.lower().replace(" ", "_").replace("/", "").replace("\\", "").replace("..", "").replace(".", "")
        path = self._safe_path(self.users_dir, f"{safe}.md")
        if path is None or not os.path.exists(path):
            return ""
        return await asyncio.to_thread(self._read_file, path)

    async def write_user_dossier(self, user_name: str, content: str):
        """Сохраняет MD-файл пользователя по имени."""
        safe = user_name.lower().replace(" ", "_").replace("/", "").replace("\\", "").replace("..", "").replace(".", "")
        path = self._safe_path(self.users_dir, f"{safe}.md")
        if path is None:
            return
        await asyncio.to_thread(self._write_file, path, content)

    async def read_topic_info(self, topic: str) -> str:
        """Читает MD-файл темы."""
        safe = topic.lower().replace(" ", "_").replace("/", "").replace("\\", "").replace("..", "").replace(".", "")
        path = self._safe_path(self.topics_dir, f"{safe}.md")
        if path is None or not os.path.exists(path):
            return ""
        return await asyncio.to_thread(self._read_file, path)

    async def write_topic_info(self, topic: str, content: str):
        """Сохраняет MD-файл темы."""
        safe = topic.lower().replace(" ", "_").replace("/", "").replace("\\", "").replace("..", "").replace(".", "")
        path = self._safe_path(self.topics_dir, f"{safe}.md")
        if path is None:
            return
        await asyncio.to_thread(self._write_file, path, content)

    def _read_file(self, path: str) -> str:
        try:
            with open(path, "r", encoding="utf-8") as f:
                return f.read()
        except Exception as e:
            logger.error(f"[WIKI] Ошибка чтения {path}: {e}")
            return ""

    def _write_file(self, path: str, content: str):
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write(content)
            logger.info(f"[WIKI] Записан файл: {path}")
        except Exception as e:
            logger.error(f"[WIKI] Ошибка записи {path}: {e}")

    async def close_async(self):
        """Заглушка для совместимости."""
        pass
