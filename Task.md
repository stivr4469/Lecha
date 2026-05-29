# 🧠 ТЗ: Разработка автономного Social Persona Agent (v4.0 FINAL)

---

## ✅ ЗАВЕРШЕННЫЕ ЭТАПЫ (Archive):
- **Phase 1-46:** Foundation, Wiki, Emotions, Goals, Orchestrator Foundation, Stress Testing.

---

## 🏆 PHASE 47: PRODUCTION RELEASE v4.0 (FINAL POLISHING)

### 🔴 Task 47.1: TOTAL CORE RECONSTRUCTION (ORCHESTRATOR)
- **Файл:** `src/main.py`
- **Действие:** Полная замена `on_message` на структуру из архитектурного манифеста. 
- **Критерии:** Удалить дубликаты, внедрить `ContextFilter` (Валенсия), починить `Reminders` и `Wiki Compiler`. Интегрировать эмоциональную память и шкалу отношений.

### 🔴 Task 47.2: HYBRID VECTOR MEMORY (FAISS)
- **Файл:** `src/memory/database.py`
- **Действие:** Внедрить `EpisodicMemory` с поддержкой FAISS и безопасным фоллбэком на текстовый поиск при отсутствии библиотек.

### 🔴 Task 47.3: REFLECTION CALIBRATION
- **Файл:** `src/learning/reflection.py`
- **Действие:** Снизить порог брака. Убрать наказание за "вежливость". Сохранить агрессивную очистку JSON от тегов `<think>`.

### 🔴 Task 47.4: PLATFORM HARDENING
- **Файл:** `src/platforms/telegram_bot.py`
- **Действие:** Обновить `MessageDebouncer` (фикс утечек памяти — удалять буфер после выполнения) и `TelegramBot` по эталону из манифеста.

---

## ✅ КАТЕГОРИЧЕСКИЙ КРИТЕРИЙ УСПЕХА:
1. Система проходит Омега-Тест без ошибок `NameError`.
2. Модуль Рефлексии не заставляет бота извиняться без причины.
3. Досье пользователей в Wiki формируются без мета-комментариев.
4. Напоминания ("напомни через 1 минуту") срабатывают и логируются.
5. Статус целостности: 72/72.
