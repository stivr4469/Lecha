# 🏛 SOCIAL PERSONA AGENT — ПОЛНАЯ ДРЕВОВИДНАЯ АРХИТЕКТУРА (v4.0)

**46 Python файлов** | **69/69 маячков активны** | **OpenRouter API + Telegram Bot**

---

## 📁 СТРУКТУРА ПРОЕКТА

```
BOT_AGENT/
├── safe_launcher.py                          # Точка входа — запуск бота
├── integrity_checker.py                      # Контроль целостности (69 маячков)
├── collect_project.py                        # Сборка PROJECT_EXPORT.txt
│
├── config/
│   └── persona.md                            # Профиль личности (Markdown)
│
├── brain/
│   ├── users/                                # Досье пользователей (.md файлы)
│   └── topics/                               # Вики по темам (.md файлы)
│
└── src/
    ├── main.py                               # ═══ ORCHESTRATOR ═══
    │                                         # PersonaAgent — главный класс
    │                                         #   __init__()              — инициализация всех движков
    │                                         #   _ensure_db_initialized()— инициализация БД + Wiki
    │                                         #   _get_chat_context()     — получение/создание контекста чата
    │                                         #   on_message()            # ГЛАВНЫЙ ПЛАЙПЛАЙН (2 LLM-вызова)
    │                                         #   _compile_user_wiki()    # Компиляция Wiki-досье (LLM)
    │                                         #   _background_learning()  # Фоновое обучение (reflection + personality)
    │                                         #   handle_silence()        # Проактивность в тишине
    │                                         #   close()                 # Закрытие подключений
    │                                         #   _load_persona_profile() # Загрузка persona.md
    │
    ├── cognitive/                            # ═══ КОГНИТИВНЫЙ СЛОЙ ═══
    │   │
    │   ├── cognitive_core.py                 # CognitiveCore — мозг агента (ВКЛЮЧАЕТ ОРАКУЛА)
    │   │                                     #   __init__(llm_adapter)
    │   │                                     #   analyze()               # ЕДИНЫЙ LLM-вызов → JSON (vibe_delta, intent, social_rank, user_state, shadow_topic, expert_facts←ОРАКУЛ, topic_category, search_required, confidence, emotion_intensity, emotion_state_ru, thoughts, facts, name)
    │   │                                     #   _extract_json()         # Извлечение JSON из ответа
    │   │                                     #   _normalize()            # Нормализация + дефолты
    │   │                                     #   _fallback()             # Fail-Closed при ошибке
    │   │
    │   ├── context_filter.py                 # ContextFilter — фильтр релевантности контекста
    │   │                                     #   __init__(cooldown_messages=12)
    │   │                                     #   increment_counter()     # Счётчик сообщений по чату
    │   │                                     #   should_use_context()    # Проверка: можно ли инжектировать контекст (триггеры + кулдаун)
    │   │                                     #   check_response_for_context_spam() # Детекция спама контекста в ответе
    │   │                                     #   mark_context_used()     # Отметка использования контекста
    │   │
    │   ├── knowledge_guard.py                # KnowledgeGuard — защита от галлюцинаций
    │   │                                     #   __init__()
    │   │                                     #   validate()              # Проверка текста (STRICT/CASUAL режимы)
    │   │                                     #   _strict_mode_check()    # STRICT: цифры, локации, неуверенность, правдоподобная ложь
    │   │                                     #   strict_filter()         # Запрет уверенных утверждений
    │   │                                     #   add_hedging()           # Добавление смягчающих фраз
    │   │                                     #   set_mode()              # Переключение STRICT/CASUAL
    │   │
    │   ├── reasoning.py                      # ReasoningEngine — быстрый цикл мышления
    │   │                                     #   __init__(llm_adapter)
    │   │                                     #   think()                 # Быстрый LLM-вызов → JSON (intent, topic, search_required, confidence, risk)
    │   │                                     #   _parse_json_response()  # Парсинг JSON
    │   │                                     #   _fallback_parse()       # Фоллбэк при ошибке
    │   │
    │   └── social_filter.py                  # SocialFilter — фильтр «человечности» ответов
    │                                         #   __init__()
    │                                         #   check_response()        # Проверка на бот-маркеры + фразы-паразиты (Valencia spam, Qwen, «я как ИИ», «конечно!», «разумеется»)
    │                                         #   clean_parasites()       # Мягкая очистка от фраз-паразитов
    │
    ├── core/                                 # ═══ ЯДРО ═══
    │   │
    │   ├── config.py                         # Config — загрузка переменных окружения
    │   │                                     #   OPENROUTER_API_KEY, SERPER_API_KEY, TELEGRAM_BOT_TOKEN
    │   │                                     #   MODEL, MODEL_THINK, MODEL_ACT, MODEL_REFLECT
    │   │                                     #   USE_LOCAL, LOCAL_URL, LOCAL_MODEL
    │   │                                     #   USE_QWEN_CLI, QWEN_COMMAND
    │   │                                     #   USE_GEMINI_CLI, GEMINI_COMMAND
    │   │                                     #   SILENCE_THRESHOLD, COOLDOWN, PROACTIVE_INTERVAL, PROACTIVE_DELAY, ADMIN_ID
    │   │
    │   ├── llm_client.py                     # LLMAdapter — асинхронный клиент OpenRouter
    │   │                                     #   __init__(api_key, base_model, model_think, model_act, model_reflect, use_local, local_url)
    │   │                                     #   _get_session()          # Ленивая инициализация aiohttp.ClientSession
    │   │                                     #   close()                 # Закрытие сессии
    │   │                                     #   _safe_request()         # Безопасный запрос с retry + exponential backoff
    │   │                                     #   generate()              # Генерация ответа (LLMRole: THINK/ACT/REFLECT)
    │   │                                     #   generate_raw()          # Упрощённая генерация по одному промпту
    │   │
    │   ├── gemini_cli_adapter.py             # GeminiCLIAdapter — адаптер Gemini CLI
    │   │                                     #   __init__(gemini_command)
    │   │                                     #   generate()              # Формирование промпта + вызов CLI
    │   │                                     #   generate_text()         # subprocess + asyncio.wait_for
    │   │                                     #   _safe_request()         # Совместимость с LLMDecision
    │   │                                     #   _escape_shell()         # Экранирование текста для bash
    │   │                                     #   _clean_response()       # Очистка от ANSI-кодов, CLI-шума
    │   │                                     #   close()                 # Заглушка
    │   │
    │   ├── qwen_cli_adapter.py               # QwenCLIAdapter — адаптер Qwen CLI
    │   │                                     #   __init__(qwen_command)
    │   │                                     #   generate()              # Формирование промпта + вызов через subprocess
    │   │                                     #   generate_text()         # asyncio.create_subprocess_exec
    │   │                                     #   _safe_request()         # Совместимость с LLMDecision
    │   │                                     #   _escape_shell()         # Экранирование
    │   │                                     #   _clean_response()       # Очистка
    │   │                                     #   close()                 # Заглушка
    │   │
    │   ├── metrics.py                        # MetricsManager — сбор метрик
    │   │                                     #   __init__(db_path)
    │   │                                     #   init_async()            # Инициализация БД + таблица system_metrics
    │   │                                     #   _init_table()           # CREATE TABLE system_metrics
    │   │                                     #   log()                   # Запись метрики (category, name, value, metadata)
    │   │                                     #   get_aggregates()        # Агрегация за N часов (latency, kg_blocks, funnel)
    │   │                                     #   close()                 # Закрытие подключения
    │   │
    │   ├── prompt_builder.py                 # PromptBuilder — сборка многослойных промптов (v4.0)
    │   │                                     #   __init__(persona_profile)
    │   │                                     #   _get_base_identity()    # Слой 1: личность (запрет извинений, правило «удочки»)
    │   │                                     #   _get_social_hierarchy_layer() # Слой 4: маски (Leader/Peer/Outsider + Stress/Aggressive) # B77
    │   │                                     #   _get_situational_layer() # Слой 2: дата + атмосфера
    │   │                                     #   _get_reactive_directives() # Слой 3: IT/Tech, хронология, имя
    │   │                                     #   build()                 # 11 именованных аргументов: text, history_text, current_date, atmosphere, user_name, expert_layer, marketing_injection, memory_context, user_dossier, alliance_layer, location_context, social_rank, user_state
    │   │
    │   ├── response_engine.py                # ResponseEngine — генерация финального ответа
    │   │                                     #   __init__(llm, knowledge_guard)
    │   │                                     #   generate()              # LLM #2 — ответ с проверкой KnowledgeGuard
    │   │                                     #   _validate_response()    # Валидация ответа
    │   │                                     #   _regenerate()           # Регенерация при провале валидации
    │   │                                     #   _fallback()             # Фоллбэк при ошибках
    │   │
    │   └── social.py                         # SocialLogic — атмосфера чата
    │                                         #   __init__()
    │                                         #   update_atmosphere()     # Обновление по vibe_delta
    │                                         #   calculate_trust_score() # Расчёт доверия (vibe + interaction_count)
    │                                         #   get_atmosphere_metrics() # Метрики атмосферы
    │                                         #   mark_agent_spoke()      # Отметка ответа агента
    │
    ├── intelligence/                         # ═══ ИНТЕЛЛЕКТ ═══
    │   │
    │   ├── identity.py                       # Identity — эволюция идентичности
    │   │                                     #   __init__(persona_profile)
    │   │                                     #   evolve()                # Дрейф идентичности по фидбеку
    │   │                                     #   get_current_identity()  # Текущее состояние
    │   │                                     #   _apply_belief_drift()   # Изменение убеждений (B47)
    │   │
    │   ├── inner_voice.py                    # InnerVoice — внутренний голос
    │   │                                     #   __init__()
    │   │                                     #   generate_thought()      # Генерация внутренней мысли
    │   │                                     #   choose_option()         # Выбор варианта (humorous/serious/analytical)
    │   │
    │   ├── mood.py                           # MoodManager — менеджер настроения
    │   │                                     #   __init__()
    │   │                                     #   update()                # Обновление настроения (vibe_delta, atmosphere)
    │   │                                     #   get_state()             # Текущее состояние (MoodState enum: NEUTRAL/HAPPY/SAD/EXCITED)
    │   │                                     #   get_description()       # Описание состояния
    │   │                                     #   is_night_time()         # Проверка ночного режима (циркадные ритмы B64)
    │   │
    │   ├── motivation.py                     # MotivationEngine — мотивация
    │   │                                     #   __init__()
    │   │                                     #   update_goals()          # Обновление целей
    │   │                                     #   get_dominant_goal()     # Доминантная цель
    │   │                                     #   record_action()         # Запись действия (B35)
    │   │                                     #   get_dominant_goal_description() # Описание доминантной цели
    │   │
    │   ├── personality.py                    # PersonalityEngine — эволюция личности
    │   │                                     #   __init__()
    │   │                                     #   adjust_traits()         # Корректировка черт по фидбеку + vibe
    │   │                                     #   get_traits()            # Текущие черты
    │   │                                     #   _apply_positive_feedback() # Реакция на позитивный фидбек (B34)
    │   │
    │   ├── relationship.py                   # RelationshipAnalyzer — анализ отношений
    │   │                                     #   __init__(llm_adapter)
    │   │                                     #   detect_conflict()       # Детекция конфликта
    │   │                                     #   get_group_summary()     # Сводка по группе
    │   │                                     #   get_alliance_recommendation() # Рекомендация альянса (B68)
    │   │                                     #   extract_graph()         # Извлечение графа отношений (B19)
    │   │
    │   ├── response_decider.py               # ResponseDecider — решение об ответе
    │   │                                     #   __init__()
    │   │                                     #   decide_with_social()    # Решение с учётом социальной логики (mentioned, vibe, trust, interaction_count, cognitive_thoughts)
    │   │
    │   ├── tools.py                          # ToolManager — менеджер инструментов
    │   │                                     #   __init__(llm, world_context)
    │   │                                     #   detect_tool()           # Определение инструмента по тексту
    │   │                                     #   execute()               # Async выполнение (web_search, memory_search, finance, vision, reminders, terminal, world_watcher)
    │   │                                     #   execute_sync()          # Синхронное выполнение (для напоминаний)
    │   │                                     #   Классы инструментов:
    │   │                                     #     WebSearchTool         # Поиск через Serper API
    │   │                                     #     FinanceTool           # Финансовые данные
    │   │                                     #     VisionTool            # Анализ изображений (B69)
    │   │                                     #     RemindersTool         # Напоминания (SQLite таблица reminders)
    │   │                                     #       add_reminder()      # Добавление напоминания
    │   │                                     #       get_due_reminders() # Получение просроченных
    │   │                                     #       mark_executed()     # Отметка выполнения
    │   │                                     #       run()               # Парсинг «напомни через N минут ...»
    │   │                                     #     TerminalTool          # Выполнение shell-команд
    │   │                                     #     WorldWatcherTool      # Парсинг новостей (B46)
    │   │                                     #       process_and_store_news() # Обработка и сохранение
    │   │                                     #     NewsSearchTool        # Поиск новостей
    │   │
    │   └── trend_watching.py                 # TrendWatcher — мониторинг трендов
    │                                         #   __init__()
    │                                         #   check_trends()          # Проверка трендов
    │
    ├── learning/                             # ═══ ОБУЧЕНИЕ ═══
    │   │
    │   └── reflection.py                     # Reflection — рефлексия
    │                                         #   __init__(llm)
    │                                         #   evaluate()              # Оценка ответа (quality, issues) # B42, B56
    │                                         #   _parse_evaluation()     # Парсинг JSON-оценки
    │
    ├── memory/                               # ═══ ПАМЯТЬ ═══
    │   │
    │   ├── database.py                       # AsyncDatabase — SQLite (WAL, aiosqlite)
    │   │                                     #   # BEACON: B26, B27, B28, B29, B45, B51, B60, B61, B67
    │   │                                     #   Классы:
    │   │                                     #     UserProfileManager    # Управление профилями
    │   │                                     #       init_async()        # CREATE TABLE users, user_interests, inside_jokes
    │   │                                     #       update_user_async() # Обновление (name, notes, vibe_delta)
    │   │                                     #       get_user_async()    # Получение пользователя
    │   │                                     #       get_user_profile_async() # Полный профиль
    │   │                                     #       get_vibe_score()    # Получение vibe_score
    │   │                                     #       set_sales_state_async() # Установка состояния воронки
    │   │                                     #       get_sales_state_async() # Получение состояния воронки
    │   │                                     #       reset_sales_state_if_expired() # Сброс по таймауту
    │   │                                     #       add_interest()      # Добавление интереса
    │   │                                     #       get_user_interests() # Получение интересов
    │   │                                     #       detect_laughter_reaction() # Детектор смеха
    │   │                                     #       save_inside_joke()  # Сохранение шутки (B67)
    │   │                                     #       get_similar_joke()  # Поиск шутки для реактивации
    │   │                                     #       get_all_inside_jokes() # Получение всех шуток
    │   │                                     #       get_pending_reminders() # Заглушка напоминаний
    │   │                                     #       mark_reminder_sent()  # Заглушка
    │   │                                     #       close_async()       # Закрытие подключения
    │   │                                     #
    │   │                                     #     ShortTermMemory       # Краткосрочная память (B28, B29)
    │   │                                     #       init_async()        # CREATE TABLE short_term_memory
    │   │                                     #       add()               # Добавление сообщения
    │   │                                     #       _maybe_summarize()  # Триггер суммаризации (20 сообщений)
    │   │                                     #       _summarize()        # LLM-суммаризация истории
    │   │                                     #       get()               # Получение последних N сообщений
    │   │                                     #       get_chat_history()  # Получение всей истории
    │   │                                     #       set_summary_callback() # Установка callback
    │   │                                     #       clear()             # Очистка
    │   │                                     #       close_async()       # Закрытие
    │   │                                     #
    │   │                                     #     EpisodicMemory        # Эпизодическая память (FAISS) (B26, B29)
    │   │                                     #       init_async()        # CREATE TABLE episodic_memory
    │   │                                     #       add_episode()       # Добавление эпизода
    │   │                                     #       get_context_string() # Получение контекста
    │   │                                     #       semantic_search()   # FAISS + SentenceTransformer поиск (asyncio.to_thread)
    │   │                                     #       _faiss_search()     # FAISS IndexFlatIP (косинусное сходство)
    │   │                                     #       _keyword_fallback() # Фоллбэк на ключевые слова
    │   │                                     #
    │   │                                     #     WorldContextManager   # Мировой контекст
    │   │                                     #       init_async()        # CREATE TABLE world_context
    │   │                                     #       add_context()       # Добавление контекста
    │   │                                     #       get_recent_context() # Получение недавнего
    │   │                                     #
    │   │                                     #     SocialJournalManager # Социальный журнал
    │   │                                     #       init_async()        # CREATE TABLE social_journal
    │   │                                     #       log_event()         # Запись события
    │   │                                     #       get_recent_events() # Получение недавних
    │   │
    │   ├── wiki_manager.py                   # WikiManager — Markdown-память (Karpathy style) # B75
    │   │                                     #   __init__(base_dir="brain")
    │   │                                     #   init_async()            # Создание brain/users/ и brain/topics/
    │   │                                     #   read_user_dossier()     # Чтение .md файла пользователя (asyncio.to_thread)
    │   │                                     #   write_user_dossier()    # Запись .md файла (sanitized: name.lower().replace(" ", "_"))
    │   │                                     #   read_topic_info()       # Чтение .md файла темы
    │   │                                     #   write_topic_info()      # Запись .md файла темы
    │   │                                     #   _read_file()            # Синхронное чтение
    │   │                                     #   _write_file()           # Синхронная запись
    │   │                                     #   close_async()           # Заглушка
    │   │
    │   └── marketing.py                      # MarketingManager — воронка продаж
    │                                         #   __init__()
    │                                         #   get_product_by_id()     # Получение продукта
    │                                         #   find_matched_product()  # Поиск продукта по тексту/теме/тегам (B59: situation triggers)
    │                                         #   get_warmup_phrase()     # Получение фразы прогрева
    │                                         #   get_influencer_cooldown() # Кулдаун инфлюенсера (B58)
    │                                         #   get_funnel_analytics()  # Аналитика воронки (B65)
    │
    ├── platforms/                            # ═══ ПЛАТФОРМЫ ═══
    │   │
    │   ├── dashboard.py                      # Dashboard — веб-дашборд метрик
    │   │                                     #   run_dashboard()         # aiohttp сервер на порту 19999
    │   │                                     #   handle_index()          # Главная страница
    │   │                                     #   handle_metrics()        # JSON метрик
    │   │                                     #   handle_wiki()           # Wiki-досье
    │   │
    │   └── telegram_bot.py                   # TelegramBot — Telegram-бот (aiogram 3.x)
    │                                         #   __init__()
    │                                         #   _get_info()             # Получение info о боте
    │                                         #   is_admin()              # Проверка админа
    │                                         #   _cmd_start()            # /start
    │                                         #   _cmd_status()           # /status
    │                                         #   _handle_photo()         # Обработка фото
    │                                         #   _handle_message()       # Обработка сообщений + Debouncer
    │                                         #   _process_request()      # Обработка запроса (typing + response + reaction)
    │                                         #   _send_reaction()        # Отправка реакции (B62)
    │                                         #   _typing_loop()          # Имитация набора текста
    │                                         #   _on_tick_task()         # Фоновая проактивность (handle_silence)
    │                                         #   _world_update_task()    # Парсинг новостей (каждые 2 часа)
    │                                         #   _reminders_check_task() # Проверка напоминаний (каждые 10 сек)
    │                                         #   start()                 # Запуск бота + webhook delete + polling
    │                                         #   Классы:
    │                                         #     MessageDebouncer      # Склеивание быстрых сообщений
    │                                         #       __init__(base_delay=2.0, max_delay=5.0)
    │                                         #       _adaptive_delay()   # Адаптивная задержка по длине
    │                                         #       add_message()       # Добавление сообщения
    │                                         #       _wait_and_run()     # Ожидание + вызов callback
    │
    └── decision/                             # ═══ РЕШЕНИЯ (legacy) ═══
        └── __init__.py                       # Пустой пакет
```

---

## 🔄 ПОТОК ДАННЫХ (ПЛАЙПЛАЙН `on_message`)

```
Пользователь пишет сообщение
  │
  ├─ 1. _ensure_db_initialized()
  │     ├─ memory_users.init_async()
  │     ├─ wiki.init_async()
  │     └─ metrics.init_async()
  │
  ├─ 2. _get_chat_context(chat_id)
  │     ├─ EpisodicMemory (FAISS)
  │     ├─ ShortTermMemory (последние 10)
  │     └─ SocialLogic (атмосфера)
  │
  ├─ 3. memory_short.get() → history
  │   memory_short.add("user", text)
  │
  ├─ 4. wiki.read_user_dossier(active_name)
  │
  ├─ 5. cognitive.analyze() ─────────── LLM #1 ───
  │     └─ JSON: vibe_delta, intent, social_rank, user_state,
  │            shadow_topic, expert_facts (ОРАКУЛ ЗДЕСЬ!), topic_category,
  │            search_required, confidence, emotion_intensity...
  │
  ├─ 6. Shadow Theme Guard (B78)
  │     └─ shadow_topic == "politics"/"religion"? → Stealth Exit
  │
  ├─ 7. Tool Execution
  │     └─ search_required или crypto_tickers?
  │        └─ tools.execute("web_search")
  │
  ├─ 8. Decision: decide_with_social()
  │     └─ should_reply? Нет → return None
  │
  ├─ 9. expert_layer = expert_facts + tool_result
  │
  ├─ 10. prompt_engine.build() ─── 11 именованных аргументов ───
  │      ├─ text, history_text, current_date, atmosphere
  │      ├─ user_name, expert_layer, marketing_injection
  │      ├─ memory_context, user_dossier
  │      ├─ alliance_layer, location_context
  │      ├─ social_rank, user_state
  │
  ├─ 11. response_engine.generate() ────── LLM #2 ───
  │
  ├─ 12. SocialFilter.check_response()
  │     └─ Бот-маркеры? → clean_parasites()
  │
  ├─ 13. Identity Recovery
  │     └─ «я — программа/qwen»? → регенерация
  │
  ├─ 14. memory_short.add("assistant", response)
  │
  ├─ 15. asyncio.create_task(_background_learning())
  │     ├─ reflective_layer.evaluate(response)
  │     ├─ personality.adjust_traits(eval_res, vibe, len)
  │     └─ if "quality" in eval_res → overall_score
  │
  ├─ 16. asyncio.create_task(_compile_user_wiki())
  │     └─ LLM обновляет brain/users/<name>.md
  │
  └─ 17. return {"response": response, "should_react": False}
```

---

## 📊 КЛАССЫ ПО ПАКЕТАМ

| Пакет | Классы | Файлы |
|-------|--------|-------|
| `cognitive/` | CognitiveCore, ContextFilter, KnowledgeGuard, ReasoningEngine, SocialFilter | 5 |
| `core/` | Config, GeminiCLIAdapter, LLMAdapter, LLMRole, MetricsManager, PromptBuilder, QwenCLIAdapter, ResponseEngine, SocialLogic, GuardMode | 10 (из них 3 backup) |
| `intelligence/` | Identity, InnerVoice, MoodManager, MoodState, MotivationEngine, PersonalityEngine, RelationshipAnalyzer, ResponseDecider, ToolManager, +7 Tool классов, TrendWatcher | 11 (из них 1 backup) |
| `learning/` | Reflection | 1 |
| `memory/` | UserProfileManager, ShortTermMemory, EpisodicMemory, WorldContextManager, SocialJournalManager, WikiManager, MarketingManager | 3 (из них 1 backup) |
| `platforms/` | Dashboard (функции), TelegramBot, MessageDebouncer, MessageBuffer | 5 (из них 3 backup) |
| `decision/` | (пусто) | 1 |
| **Корень** | PersonaAgent | 1 (из них 6 backup) |

---

## 🔑 КЛЮЧЕВЫЕ ФАЙЛЫ (АКТИВНЫЕ, 28 шт.)

1. `src/main.py` — оркестратор, пайплайн, PersonaAgent
2. `src/cognitive/cognitive_core.py` — анализ (LLM #1)
3. `src/cognitive/context_filter.py` — контекстные кулдауны
4. `src/cognitive/knowledge_guard.py` — анти-галлюцинации
5. `src/cognitive/reasoning.py` — быстрый reasoning
6. `src/cognitive/social_filter.py` — анти-бот стиль
7. `src/core/llm_client.py` — OpenRouter API клиент
8. `src/core/prompt_builder.py` — сборка промптов (11 аргументов)
9. `src/core/response_engine.py` — генерация ответа (LLM #2)
10. `src/core/social.py` — атмосфера чата
11. `src/core/config.py` — переменные окружения
12. `src/core/metrics.py` — сбор метрик
13. `src/core/gemini_cli_adapter.py` — Gemini CLI
14. `src/core/qwen_cli_adapter.py` — Qwen CLI
15. `src/intelligence/response_decider.py` — решение об ответе
16. `src/intelligence/tools.py` — инструменты (web_search, finance, vision, reminders...)
17. `src/intelligence/mood.py` — менеджер настроения
18. `src/intelligence/personality.py` — эволюция черт
19. `src/intelligence/identity.py` — дрейф идентичности
20. `src/intelligence/relationship.py` — анализ отношений
21. `src/intelligence/motivation.py` — система мотивации
22. `src/intelligence/inner_voice.py` — внутренний голос
23. `src/intelligence/trend_watching.py` — мониторинг трендов
24. `src/learning/reflection.py` — рефлексия/оценка
25. `src/memory/database.py` — SQLite (users, STM, EM, world, journal)
26. `src/memory/wiki_manager.py` — Markdown файлы (Karpathy style)
27. `src/memory/marketing.py` — воронка продаж
28. `src/platforms/telegram_bot.py` — aiogram бот
29. `src/platforms/dashboard.py` — aiohttp дашборд

---

## 🛡 МАЯЧКИ (69 АКТИВНЫХ)

| Маячок | Файл | Назначение |
|--------|------|------------|
| B01-B05 | llm_client.py | Логирование, SafeRequest, Adapter, Generate |
| B06-B15 | main.py | Init, Context, Cognitive, OnMessage, Decision, Tools, Prompt, Reflection, Learning, Proactive |
| B18-B19 | motivation.py, relationship.py | Мотивация, Граф отношений |
| B21-B25 | identity.py, inner_voice.py, personality.py, reflection.py, tools.py | Идентичность, Внутренний голос, Личность, Рефлексия, Tools |
| B26-B29 | database.py | Episodic, Migrations, STM, FAISS |
| B30-B32 | tools.py, reasoning.py, mood.py | Семантический поиск, Reasoning, Настроение |
| B34-B37 | personality.py, reasoning.py | Позитивный фидбек, Reasoning Engine |
| B39-B46 | tools.py, knowledge_guard.py, response_engine.py, reflection.py, database.py | Валидация, World Watcher, Knowledge Guard, Response Engine, Reflection, World Context |
| B47-B54 | identity.py, dashboard.py, tools.py, social_filter.py | Belief Drift, Dashboard, Human Preambles, Social Filter, Stealth |
| B56-B62 | reflection.py, marketing.py, telegram_bot.py | Reflection Gate, Marketing, Reactions |
| B63-B69 | main.py, mood.py, database.py, tools.py, wiki_manager.py, shadow_exit | Fast Track, Dream Phase, Async DB, Inside Jokes, Vision, Wiki Core, Shadow Exit |
| B70-B78 | tools.py, context_filter.py, social_filter.py, knowledge_guard.py, prompt_builder.py, wiki_manager.py, main.py | Utility Tools, Context Filter, Cooldown, Social Filter, Stealth Mode, Knowledge Guard V2, Social Masks, Wiki Compile, Shadow Exit |
