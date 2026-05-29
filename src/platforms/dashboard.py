"""
Admin Dashboard 3.0 — Production Observability для Social Persona Agent
"""
import asyncio
import json
import logging
from datetime import datetime
from typing import Optional, Dict, Any

from aiohttp import web

# BEACON: B50_DASHBOARD_CORE

logger = logging.getLogger(__name__)

class AdminDashboard:
    def __init__(self, agent_ref: Optional[Any] = None, host: str = "127.0.0.1", port: int = 19999):
        self.agent_ref = agent_ref
        self.host = host
        self.port = port
        self.app = web.Application()
        self.runner = None
        
        # Регистрация маршрутов
        self.app.add_routes([
            web.get('/', self.handle_index),
            web.get('/api/status', self.handle_api_status),
            web.get('/api/world', self.handle_api_world),
            web.get('/api/social', self.handle_api_social),
            web.get('/api/trust', self.handle_api_trust),
            web.get('/api/influence', self.handle_api_influence),
            web.get('/api/funnel', self.handle_api_funnel),
            web.get('/api/metrics', self.handle_api_metrics)
        ])
        
    async def start(self):
        self.runner = web.AppRunner(self.app)
        await self.runner.setup()
        site = web.TCPSite(self.runner, self.host, self.port)
        await site.start()
        logger.info(f"[DASHBOARD] Сервер запущен на http://{self.host}:{self.port}")
        
    async def stop(self):
        if self.runner:
            await self.runner.cleanup()

    async def _get_agent_data(self) -> Dict[str, Any]:
        if self.agent_ref is None: return {}
        data = {"mood": None, "personality": None, "identity": None, "world_context": None, "chats": None}
        # Mood
        try:
            if hasattr(self.agent_ref, "mood"):
                mood = self.agent_ref.mood
                data["mood"] = {
                    "valence": round(mood.valence, 2),
                    "energy": round(mood.energy, 2),
                    "circadian_energy": round(getattr(mood, "circadian_energy", 0.5), 2),
                    "night_mode": mood.is_night_time(),
                    "is_sleepy": mood.is_sleepy(),
                    "label": mood.get_description(),
                    "state": mood.get_state().value if hasattr(mood.get_state(), 'value') else str(mood.get_state())
                }
        except Exception as e:
            logger.error(f"[DASHBOARD] mood error: {e}")
        # Personality
        try:
            if hasattr(self.agent_ref, "personality"):
                p = self.agent_ref.personality
                data["personality"] = {
                    "role": getattr(p, "current_role", "CASUAL"),
                    "traits": getattr(p, "traits", {}),
                    "feedback_count": len(getattr(p, "feedback_history", []))
                }
        except Exception as e:
            logger.error(f"[DASHBOARD] personality error: {e}")
        # Identity
        try:
            if hasattr(self.agent_ref, "identity"):
                ident = self.agent_ref.identity
                data["identity"] = {
                    "drift": getattr(ident, "drift_parameters", {}),
                    "opinions_count": len(getattr(ident, "opinions", {})),
                    "opinions": list(getattr(ident, "opinions", {}).keys())[:10]
                }
        except Exception as e:
            logger.error(f"[DASHBOARD] identity error: {e}")
        # World context (используем существующий get_recent_context)
        try:
            if hasattr(self.agent_ref, "world_context"):
                recent = await self.agent_ref.world_context.get_recent_context(count=5, hours=24)
                data["world_context"] = {"recent_count": len(recent), "items": recent[:5]}
        except Exception as e:
            logger.error(f"[DASHBOARD] world_context error: {e}")
        # Chats
        try:
            chat_memories = getattr(self.agent_ref, "chat_memories_short", {})
            data["chats"] = {"active_count": len(chat_memories), "chat_ids": list(chat_memories.keys())[:10]}
        except Exception as e:
            logger.error(f"[DASHBOARD] chats error: {e}")
        return data

    async def handle_index(self, request):
        html = """<!DOCTYPE html>
<html lang="ru">
<head>
    <title>Алексей — Панель мониторинга</title>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <style>
        * { box-sizing: border-box; }
        body {
            font-family: 'Segoe UI', -apple-system, Arial, sans-serif;
            background: #0a0e1a;
            color: #e0e6f0;
            padding: 20px;
            margin: 0;
            min-height: 100vh;
        }
        h1 {
            color: #00d9ff;
            text-align: center;
            font-size: 1.8em;
            margin: 0 0 5px 0;
        }
        .subtitle {
            text-align: center;
            color: #6a7a9a;
            font-size: 0.9em;
            margin-bottom: 20px;
        }
        .status-bar {
            display: flex;
            justify-content: center;
            gap: 20px;
            margin-bottom: 20px;
            flex-wrap: wrap;
        }
        .status-pill {
            background: #1a2030;
            padding: 8px 16px;
            border-radius: 20px;
            font-size: 0.85em;
            border: 1px solid #2a3550;
        }
        .status-pill .dot {
            display: inline-block;
            width: 8px;
            height: 8px;
            border-radius: 50%;
            margin-right: 6px;
            background: #00ff88;
            box-shadow: 0 0 6px #00ff88;
        }
        .grid {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(380px, 1fr));
            gap: 16px;
            margin-bottom: 16px;
        }
        .card {
            background: #131828;
            padding: 20px;
            border-radius: 12px;
            border: 1px solid #2a3550;
            box-shadow: 0 2px 10px rgba(0,0,0,0.4);
        }
        .card h2 {
            margin: 0 0 15px 0;
            font-size: 1.05em;
            color: #8ab4ff;
            border-bottom: 1px solid #2a3550;
            padding-bottom: 10px;
            font-weight: 600;
        }
        table {
            width: 100%;
            border-collapse: collapse;
            font-size: 0.92em;
        }
        table td {
            padding: 8px 10px;
            border-bottom: 1px solid #1f2838;
        }
        table td:first-child {
            color: #8a96b0;
            width: 55%;
        }
        table td:last-child {
            text-align: right;
            font-weight: 600;
            color: #e0e6f0;
        }
        .val-good { color: #00ff88; }
        .val-warn { color: #ffaa00; }
        .val-bad  { color: #ff5566; }
        .val-num { color: #00d9ff; font-size: 1.1em; }
        .metrics-row {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(140px, 1fr));
            gap: 12px;
        }
        .metric-box {
            background: #1a2030;
            padding: 14px;
            border-radius: 8px;
            text-align: center;
            border: 1px solid #2a3550;
        }
        .metric-label {
            color: #6a7a9a;
            font-size: 0.75em;
            text-transform: uppercase;
            letter-spacing: 0.5px;
            margin-bottom: 6px;
        }
        .metric-value {
            font-size: 1.8em;
            font-weight: 700;
            color: #00d9ff;
        }
        .opinions-list, .chats-list {
            list-style: none;
            padding: 0;
            margin: 10px 0 0 0;
        }
        .opinions-list li, .chats-list li {
            background: #1a2030;
            padding: 6px 12px;
            border-radius: 6px;
            margin-bottom: 5px;
            font-size: 0.88em;
            border-left: 3px solid #00d9ff;
        }
        .empty {
            color: #556070;
            font-style: italic;
            font-size: 0.88em;
        }
        .yes { color: #00ff88; font-weight: 600; }
        .no  { color: #6a7a9a; }
        .footer-time {
            text-align: center;
            color: #556070;
            font-size: 0.8em;
            margin-top: 10px;
        }
    </style>
    <script>
        function fmt(v, digits=2) {
            if (v === null || v === undefined) return '—';
            return (typeof v === 'number') ? v.toFixed(digits) : v;
        }
        function yn(v) { return v ? '<span class="yes">Да</span>' : '<span class="no">Нет</span>'; }
        function emptyList(msg) { return '<div class="empty">' + msg + '</div>'; }

        function moodClass(valence) {
            if (valence > 0.3) return 'val-good';
            if (valence < -0.3) return 'val-bad';
            return 'val-num';
        }

        function roleLabel(role) {
            const m = {'CASUAL':'Дружелюбный','PROFESSIONAL':'Эксперт','DEFENSIVE':'Осторожный','SUPPORTIVE':'Поддерживающий'};
            return m[role] || role;
        }

        async function update() {
            try {
                const [status, metrics, funnel, trust] = await Promise.all([
                    fetch('/api/status').then(r => r.json()),
                    fetch('/api/metrics').then(r => r.json()),
                    fetch('/api/funnel').then(r => r.json()),
                    fetch('/api/trust').then(r => r.json())
                ]);

                const d = status.data || {};

                // === Настроение ===
                const mood = d.mood || {};
                document.getElementById('mood-state').innerText = mood.state || '—';
                const valEl = document.getElementById('mood-valence');
                valEl.innerText = fmt(mood.valence);
                valEl.className = moodClass(mood.valence || 0);
                document.getElementById('mood-energy').innerText = fmt(mood.energy);
                document.getElementById('mood-circadian').innerText = fmt(mood.circadian_energy);
                document.getElementById('mood-night').innerHTML = yn(mood.night_mode);
                document.getElementById('mood-sleepy').innerHTML = yn(mood.is_sleepy);

                // === Личность ===
                const pers = d.personality || {};
                document.getElementById('pers-role').innerText = roleLabel(pers.role || 'CASUAL');
                document.getElementById('pers-feedback').innerText = pers.feedback_count || 0;
                const traits = pers.traits || {};
                const traitKeys = Object.keys(traits);
                document.getElementById('pers-traits').innerText = traitKeys.length > 0
                    ? traitKeys.map(k => k + ': ' + fmt(traits[k])).join(', ')
                    : '—';

                // === Идентичность ===
                const ident = d.identity || {};
                const drift = ident.drift || {};
                document.getElementById('id-adapt').innerText = fmt(drift.adaptability);
                document.getElementById('id-stab').innerText = fmt(drift.stability);
                document.getElementById('id-open').innerText = fmt(drift.openness);
                document.getElementById('id-ops').innerText = ident.opinions_count || 0;
                const opsList = document.getElementById('id-ops-list');
                const ops = ident.opinions || [];
                opsList.innerHTML = ops.length > 0
                    ? ops.map(o => '<li>' + o + '</li>').join('')
                    : emptyList('Мнений пока нет');

                // === Активность ===
                const chats = d.chats || {};
                document.getElementById('act-chats').innerText = chats.active_count || 0;
                const world = d.world_context || {};
                document.getElementById('act-news').innerText = world.recent_count || 0;

                // === Воронка продаж ===
                const fs = funnel.funnel_stats || {};
                document.getElementById('fun-idle').innerText = fs.idle || 0;
                document.getElementById('fun-warm').innerText = fs.warming_up || 0;
                document.getElementById('fun-cool').innerText = fs.cooldown || 0;
                document.getElementById('fun-total').innerText = (fs.idle||0) + (fs.warming_up||0) + (fs.cooldown||0);

                // === Продукты ===
                document.getElementById('prod-count').innerText = trust.products_loaded || 0;
                const pnames = trust.product_names || [];
                document.getElementById('prod-list').innerHTML = pnames.length > 0
                    ? pnames.map(p => '<li>' + p + '</li>').join('')
                    : emptyList('Продукты не загружены');

                // === Технические метрики ===
                const sys = metrics.system || {};
                const ai = metrics.ai || {};
                const latency = sys.avg_latency_sec || 0;
                const latEl = document.getElementById('sys-latency');
                latEl.innerText = fmt(latency, 1) + ' с';
                latEl.className = 'metric-value ' + (latency > 60 ? 'val-bad' : latency > 30 ? 'val-warn' : 'val-good');
                document.getElementById('sys-blocks').innerText = ai.hallucinations_prevented || 0;

                // === Нижний статус ===
                document.getElementById('time').innerText = new Date().toLocaleString('ru-RU');
            } catch (e) {
                console.error('Ошибка обновления:', e);
                document.getElementById('time').innerText = 'Ошибка: ' + e.message;
            }
        }
        setInterval(update, 5000);
        window.addEventListener('load', update);
    </script>
</head>
<body>
    <h1>🎭 Алексей — Панель мониторинга</h1>
    <div class="subtitle">Social Persona Agent · Production Dashboard</div>

    <div class="status-bar">
        <div class="status-pill"><span class="dot"></span>Онлайн</div>
        <div class="status-pill">Обновление каждые 5 с</div>
    </div>

    <div class="grid">

        <div class="card">
            <h2>🎭 Настроение бота</h2>
            <table>
                <tr><td>Текущее состояние</td><td id="mood-state">—</td></tr>
                <tr><td>Валентность (-1..+1)</td><td id="mood-valence" class="val-num">—</td></tr>
                <tr><td>Энергия (0..1)</td><td id="mood-energy">—</td></tr>
                <tr><td>Циркадная энергия</td><td id="mood-circadian">—</td></tr>
                <tr><td>Ночной режим</td><td id="mood-night">—</td></tr>
                <tr><td>Сонный</td><td id="mood-sleepy">—</td></tr>
            </table>
        </div>

        <div class="card">
            <h2>🧠 Личность</h2>
            <table>
                <tr><td>Текущая роль</td><td id="pers-role">—</td></tr>
                <tr><td>Получено фидбека</td><td id="pers-feedback" class="val-num">0</td></tr>
                <tr><td>Черты характера</td><td id="pers-traits">—</td></tr>
            </table>
        </div>

        <div class="card">
            <h2>🌱 Эволюция идентичности</h2>
            <table>
                <tr><td>Адаптивность</td><td id="id-adapt">—</td></tr>
                <tr><td>Стабильность</td><td id="id-stab">—</td></tr>
                <tr><td>Открытость новому</td><td id="id-open">—</td></tr>
                <tr><td>Сформировано мнений</td><td id="id-ops" class="val-num">0</td></tr>
            </table>
            <div style="color: #8a96b0; font-size: 0.85em; margin-top: 12px;">Последние темы:</div>
            <ul id="id-ops-list" class="opinions-list"></ul>
        </div>

        <div class="card">
            <h2>💬 Активность</h2>
            <table>
                <tr><td>Активных чатов</td><td id="act-chats" class="val-num">0</td></tr>
                <tr><td>Новостей в памяти (24ч)</td><td id="act-news" class="val-num">0</td></tr>
            </table>
        </div>

        <div class="card">
            <h2>🔥 Воронка продаж</h2>
            <div class="metrics-row">
                <div class="metric-box">
                    <div class="metric-label">Всего юзеров</div>
                    <div class="metric-value" id="fun-total">0</div>
                </div>
                <div class="metric-box">
                    <div class="metric-label">Не в воронке</div>
                    <div class="metric-value val-num" id="fun-idle">0</div>
                </div>
                <div class="metric-box">
                    <div class="metric-label">Прогрев</div>
                    <div class="metric-value val-warn" id="fun-warm">0</div>
                </div>
                <div class="metric-box">
                    <div class="metric-label">Продано</div>
                    <div class="metric-value val-good" id="fun-cool">0</div>
                </div>
            </div>
        </div>

        <div class="card">
            <h2>⚡ Технические метрики (24ч)</h2>
            <div class="metrics-row">
                <div class="metric-box">
                    <div class="metric-label">Средняя задержка</div>
                    <div class="metric-value val-good" id="sys-latency">0 с</div>
                </div>
                <div class="metric-box">
                    <div class="metric-label">Блокировок галлюцинаций</div>
                    <div class="metric-value val-good" id="sys-blocks">0</div>
                </div>
            </div>
        </div>

        <div class="card" style="grid-column: 1 / -1;">
            <h2>🛒 Загруженные продукты (<span id="prod-count">0</span>)</h2>
            <ul id="prod-list" class="opinions-list" style="columns: 2; column-gap: 15px;"></ul>
        </div>

    </div>

    <div class="footer-time">Обновлено: <span id="time">—</span></div>
</body>
</html>"""
        return web.Response(text=html, content_type="text/html")

    async def handle_api_status(self, request):
        data = await self._get_agent_data()
        return web.json_response({"timestamp": datetime.now().isoformat(), "data": data})

    async def handle_api_metrics(self, request):
        if self.agent_ref is None or not hasattr(self.agent_ref, 'metrics'):
            return web.json_response({"error": "Metrics not available"}, status=503)
        try:
            stats = await self.agent_ref.metrics.get_aggregates(hours=24)
            return web.json_response(stats)
        except Exception as e:
            return web.json_response({"error": str(e)}, status=500)

    async def handle_api_world(self, request):
        data = await self._get_agent_data()
        return web.json_response({"world": data.get("world_context")})

    async def handle_api_social(self, request):
        return web.json_response({"status": "feature coming soon"})

    async def handle_api_trust(self, request):
        if self.agent_ref is None: return web.json_response({"error": "Agent not available"}, status=503)
        try:
            products = self.agent_ref.marketing.products if hasattr(self.agent_ref, 'marketing') else []
            return web.json_response({
                "products_loaded": len(products),
                "product_names": [p.get("product_name", "?") for p in products[:10]],
                "timestamp": datetime.now().isoformat()
            })
        except Exception as e:
            logger.error(f"[DASHBOARD] Error: {e}")
            return web.json_response({"error": str(e)}, status=500)

    async def handle_api_influence(self, request):
        if self.agent_ref is None: return web.json_response({"error": "Agent not available"}, status=503)
        try:
            data = {"timestamp": datetime.now().isoformat(), "features": {"sales_funnel": True}}
            if hasattr(self.agent_ref, 'marketing'):
                data["products_count"] = len(self.agent_ref.marketing.products)
            return web.json_response(data)
        except Exception as e:
            return web.json_response({"error": str(e)}, status=500)

    async def handle_api_funnel(self, request):
        if self.agent_ref is None: return web.json_response({"error": "Agent not available"}, status=503)
        try:
            # Реальная статистика из БД: сколько юзеров в warming_up/cooldown
            stats = {"idle": 0, "warming_up": 0, "cooldown": 0}
            if hasattr(self.agent_ref, 'memory_users') and self.agent_ref.memory_users.conn:
                async with self.agent_ref.memory_users.conn.execute(
                    "SELECT sales_state, COUNT(*) FROM users GROUP BY sales_state"
                ) as cursor:
                    async for row in cursor:
                        state = row[0] or "idle"
                        stats[state] = row[1]
            return web.json_response({"timestamp": datetime.now().isoformat(), "funnel_stats": stats})
        except Exception as e:
            return web.json_response({"error": str(e)}, status=500)

async def run_dashboard(agent_ref: Any, host: str = "127.0.0.1", port: int = 19999):
    dashboard = AdminDashboard(agent_ref, host, port)
    await dashboard.start()
    while True:
        await asyncio.sleep(3600)
