#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
🚀 SAFE LAUNCHER V5: Social Persona Agent (Telegram + Discord)
Гарантированное управление процессами, портами и БД.
Единственный скрипт для запуска ОБОИХ ботов.
"""

import os
import subprocess
import time
import signal
import psutil
import logging

# Константы проекта
TELEGRAM_MODULE = "src.platforms.telegram_bot"
DISCORD_MODULE = "src.platforms.discord_bot"
LOG_FILE_TG = "bot_turbo.log"
LOG_FILE_DC = "bot_discord.log"
PID_FILE_TG = "bot.pid"
PID_FILE_DC = "bot_discord.pid"
DASHBOARD_PORT_TG = 19999
DASHBOARD_PORT_DC = 19998

# Настройка логирования
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - [SAFE_LAUNCHER] - %(message)s'
)
logger = logging.getLogger("SafeLauncher")


def kill_by_port(port):
    """Находит и убивает процесс, занимающий порт."""
    for conn in psutil.net_connections():
        if conn.laddr.port == port and conn.status == 'LISTEN':
            try:
                pid = conn.pid
                if pid:
                    logger.info(f"🔥 Порт {port} занят PID {pid}. Ликвидирую...")
                    os.kill(pid, signal.SIGKILL)
            except Exception as e:
                logger.error(f"⚠️ Не удалось освободить порт {port}: {e}")


def kill_process_by_pid(pid_file):
    """Убивает процесс, записанный в PID-файле."""
    if os.path.exists(pid_file):
        try:
            with open(pid_file, "r") as f:
                pid = int(f.read().strip())

            if psutil.pid_exists(pid):
                logger.info(f"🎯 Завершаю процесс из {pid_file}: PID {pid}")
                os.kill(pid, signal.SIGKILL)
                time.sleep(0.5)

            os.remove(pid_file)
        except Exception as e:
            logger.error(f"⚠️ Ошибка PID-файла {pid_file}: {e}")


def cleanup_orphans():
    """Зачищает любые выжившие процессы ботов."""
    logger.info("🧹 Ищу 'осиротевшие' процессы...")
    current_pid = os.getpid()
    parent_pid = os.getppid()

    targets = ["telegram_bot", "discord_bot", "src.platforms.telegram_bot", "src.platforms.discord_bot"]
    killed_count = 0

    for proc in psutil.process_iter(['pid', 'cmdline']):
        try:
            pid = proc.info['pid']
            if pid == current_pid or pid == parent_pid:
                continue

            cmdline = " ".join(proc.info.get('cmdline') or []).lower()
            if any(t in cmdline for t in targets):
                if "safe_launcher" in cmdline:
                    continue
                logger.info(f"🛑 Убиваю: PID {pid}")
                os.kill(pid, signal.SIGKILL)
                killed_count += 1
        except Exception:
            continue

    if killed_count > 0:
        logger.info(f"✅ Зачищено процессов: {killed_count}")


def cleanup_db_locks():
    """Снимает блокировки SQLite перед стартом."""
    for f in ["persona.db-shm", "persona.db-wal"]:
        if os.path.exists(f):
            try:
                os.remove(f)
                logger.info(f"🧹 Удален файл блокировки: {f}")
            except:
                pass


def start_bot(module, log_file, pid_file, name):
    """Запускает бот-модуль и записывает PID."""
    env = os.environ.copy()
    env["PYTHONPATH"] = os.getcwd()

    with open(log_file, "a", encoding='utf-8') as log:
        log.write(f"\n\n--- [SAFE RESTART: {time.strftime('%Y-%m-%d %H:%M:%S')}] ---\n")

        try:
            process = subprocess.Popen(
                ["python3", "-u", "-m", module],
                stdout=log,
                stderr=log,
                env=env,
                start_new_session=True
            )

            with open(pid_file, "w") as f:
                f.write(str(process.pid))

            logger.info(f"✨ {name} запущен. PID: {process.pid}")
            return process.pid
        except Exception as e:
            logger.error(f"❌ Ошибка запуска {name}: {e}")
            return None


def has_discord_token():
    """Проверяет наличие Discord-токена."""
    from dotenv import load_dotenv
    load_dotenv(override=True)
    token = os.getenv("DISCORD_BOT_TOKEN", "")
    return bool(token and len(token) > 10)


def main():
    print("\n--- 🛡️ SOCIAL PERSONA AGENT: SAFE LAUNCHER V5 ---")
    print("    Telegram + Discord (Multi-Platform)")
    print()

    # Очистка
    kill_by_port(DASHBOARD_PORT_TG)
    kill_by_port(DASHBOARD_PORT_DC)
    kill_process_by_pid(PID_FILE_TG)
    kill_process_by_pid(PID_FILE_DC)
    cleanup_orphans()
    cleanup_db_locks()

    time.sleep(1)

    # Запуск Telegram
    tg_pid = start_bot(TELEGRAM_MODULE, LOG_FILE_TG, PID_FILE_TG, "Telegram Bot")

    # Запуск Discord (если есть токен)
    dc_pid = None
    if has_discord_token():
        dc_pid = start_bot(DISCORD_MODULE, LOG_FILE_DC, PID_FILE_DC, "Discord Bot")
    else:
        logger.info("⏭️ Discord: DISCORD_BOT_TOKEN не найден, пропускаю.")

    # Итоги
    print()
    if tg_pid:
        print(f"✅ TELEGRAM запущен (PID: {tg_pid}) → tail -f {LOG_FILE_TG}")
    else:
        print("❌ Telegram: ошибка запуска")

    if dc_pid:
        print(f"✅ DISCORD  запущен (PID: {dc_pid}) → tail -f {LOG_FILE_DC}")
    elif has_discord_token():
        print("❌ Discord: ошибка запуска")
    else:
        print("⏭️ Discord: пропущен (нет токена в .env)")

    print()


if __name__ == "__main__":
    main()
