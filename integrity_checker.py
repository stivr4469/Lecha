#!/usr/bin/env python3
"""
Система Контроля Целостности (Integrity Checker)
Проверяет наличие защитных маячков (Beacons) в критических узлах архитектуры.
"""
import os
import sys

BEACONS = {
    "src/core/llm_client.py": [
        "B01_CORE_LOGGING",
        "B02_SAFE_REQUEST_OPENAI",
        "B03_SAFE_REQUEST_GOOGLE",
        "B04_ADAPTER_INIT",
        "B05_ADAPTER_GENERATE"
    ],
    "src/core/social.py": [
        "B48_GROUP_ATMOSPHERE",
        "B53_TRUST_SCORE"
    ],
    "src/core/prompt_builder.py": [
        "B77_SOCIAL_MASKS"
    ],
    "src/main.py": [
        "B06_AGENT_INIT",
        "B07_CHAT_CONTEXT_MGR",
        "B08_COGNITIVE_ANALYSIS",
        "B09_ON_MESSAGE_CORE",
        "B10_DECISION_LOGIC",
        "B11_TOOL_EXECUTION",
        "B12_SYSTEM_PROMPT_CONSTRUCTION",
        "B13_REFLECTION_LAYER",
        "B14_LEARNING_LOOP",
        "B15_PROACTIVE_TICK",
        "B31_META_LEARNING_FULL_LOOP",
        "B32_PERSONALITY_FEEDBACK_INTEGRATION",
        "B36_PROACTIVE_SEMANTIC_SEARCH",
        "B44_FULL_PIPELINE",
        "B63_FAST_TRACK",
        "B66_DREAM_PHASE",
        "B76_WIKI_COMPILE",
        "B78_SHADOW_EXIT",
        "B80_EMPATHY_MODE"
    ],
    "src/cognitive/context_filter.py": [
        "B71_CONTEXT_FILTER",
        "B72_COOLDOWN_TRACKER"
    ],
    "src/cognitive/social_filter.py": [
        "B73_SOCIAL_FILTER",
        "B74_STEALTH_MODE"
    ],
    "src/cognitive/knowledge_guard.py": [
        "B40_KNOWLEDGE_GUARD"
    ],
    "src/core/response_engine.py": [
        "B41_RESPONSE_ENGINE"
    ],
    "src/intelligence/motivation.py": [
        "B18_MOTIVATION_LOGIC",
        "B35_ACTION_RECORDING",
        "B43_MOTIVATION_LIVE"
    ],
    "src/intelligence/relationship.py": [
        "B19_GRAPH_EXTRACTION",
        "B49_GROUP_DYNAMICS",
        "B68_SOCIAL_ALLIANCES"
    ],
    "src/intelligence/mood.py": [
        "B32_MOOD_ENGINE",
        "B64_CIRCADIAN_RHYTHMS"
    ],
    "src/intelligence/identity.py": [
        "B21_IDENTITY_DRIFT_LOGIC",
        "B47_BELIEF_DRIFT_V2"
    ],
    "src/intelligence/inner_voice.py": [
        "B22_INNER_REASONING_OPTIONS"
    ],
    "src/intelligence/personality.py": ["B23_PERSONALITY_EVOLUTION", "B34_POSITIVE_FEEDBACK_REACTION"],
    "src/learning/reflection.py": ["B42_REFLECTION_SELF_CHECK", "B56_REFLECTION_HARD_GATE"],

    "src/intelligence/tools.py": [
        "B25_TOOL_DETECTION_REGISTRY",
        "B30_SEMANTIC_MEMORY_SEARCH",
        "B39_DECISION_VALIDATOR",
        "B46_WORLD_WATCHER",
        "B54_HUMAN_PREAMBLES",
        "B69_VISION_TOOL",
        "B70_UTILITY_TOOLS"
    ],
    "src/platforms/dashboard.py": [
        "B50_DASHBOARD_CORE"
    ],
    "src/platforms/telegram_bot.py": [
        "B62_TELEGRAM_REACTIONS"
    ],
    "src/memory/database.py": [
        "B26_EPISODIC_MEMORY_MGR",
        "B27_DATABASE_MIGRATIONS",
        "B28_SHORT_TERM_CONTEXT",
        "B29_FAISS_VECTOR_INDEX",
        "B45_WORLD_CONTEXT",
        "B51_SOCIAL_JOURNAL",
        "B60_SALES_FUNNEL_STATE",
        "B61_ASYNC_DATABASE",
        "B67_INSIDE_JOKES",
        "B90_AGENT_STATE_PERSISTENCE"
    ],
    "src/memory/wiki_manager.py": [
        "B75_WIKI_CORE"
    ],
    "src/memory/marketing.py": [
        "B52_MARKETING_VAULT",
        "B58_INFLUENCER_COOLDOWN",
        "B59_SITUATION_TRIGGERS",
        "B65_FUNNEL_ANALYTICS"
    ]
}

def check_integrity():
    print("🛡  ЗАПУСК ПРОВЕРКИ ЦЕЛОСТНОСТИ АРХИТЕКТУРЫ...")
    all_passed = True
    total_beacons = sum(len(b) for b in BEACONS.values())
    found_beacons = 0

    for file_path, file_beacons in BEACONS.items():
        if not os.path.exists(file_path):
            print(f"❌ КРИТИЧЕСКАЯ ОШИБКА: Файл {file_path} не найден!")
            all_passed = False
            continue

        with open(file_path, "r", encoding="utf-8") as f:
            content = f.read()

        print(f"📄 Проверка {file_path}:")
        for beacon in file_beacons:
            if f"# BEACON: {beacon}" in content:
                print(f"  ✅ {beacon} - OK")
                found_beacons += 1
            else:
                print(f"  ❌ {beacon} - ПОТЕРЯН!")
                all_passed = False

    print("-" * 50)
    if all_passed:
        print(f"🟢 СТАТУС: {found_beacons}/{total_beacons} МАЯЧКОВ АКТИВНЫ. ЦЕЛОСТНОСТЬ ПОДТВЕРЖДЕНА.")
        return 0
    else:
        print(f"🔴 СТАТУС: НАЙДЕНО {found_beacons} ИЗ {total_beacons} МАЯЧКОВ. НАРУШЕНИЕ АРХИТЕКТУРЫ!")
        return 1

if __name__ == "__main__":
    sys.exit(check_integrity())
