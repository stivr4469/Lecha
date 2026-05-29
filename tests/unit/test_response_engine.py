"""Unit tests for ResponseEngine — generate, generate_summary, generate_with_fallback."""
import pytest
from unittest.mock import MagicMock
from src.core.response_engine import ResponseEngine
from src.cognitive.knowledge_guard import KnowledgeGuard


@pytest.fixture
def guard():
    g = KnowledgeGuard()
    return g


@pytest.fixture
def engine_good(mock_llm_factory, guard):
    return ResponseEngine(mock_llm_factory("Нормально, братан"), guard)


@pytest.fixture
def engine_none_llm(mock_llm_factory, guard):
    return ResponseEngine(mock_llm_factory(None), guard)


# ---------------------------------------------------------------------------
# generate
# ---------------------------------------------------------------------------

class TestGenerate:
    @pytest.mark.asyncio
    async def test_returns_text_on_valid_response(self, engine_good):
        result = await engine_good.generate([], "", "", "ответить")
        assert isinstance(result, str)
        assert len(result) > 0

    @pytest.mark.asyncio
    async def test_none_llm_response_returns_none(self, engine_none_llm):
        result = await engine_none_llm.generate([], "", "", "ответить")
        assert result is None

    @pytest.mark.asyncio
    async def test_uses_system_prompt_when_provided(self, mock_llm_factory, guard):
        llm = mock_llm_factory("ответ")
        engine = ResponseEngine(llm, guard)
        await engine.generate([], "", "", "цель", system_prompt="СИСТЕМНЫЙ ПРОМПТ")
        last_call = llm.calls[-1]
        assert "СИСТЕМНЫЙ ПРОМПТ" in str(last_call["messages"])

    @pytest.mark.asyncio
    async def test_llm_exception_returns_none(self, guard):
        class BrokenLLM:
            async def generate(self, *args, **kwargs):
                raise RuntimeError("dead")

        engine = ResponseEngine(BrokenLLM(), guard)
        result = await engine.generate([], "", "", "ответить")
        assert result is None

    @pytest.mark.asyncio
    async def test_short_history_used_for_context(self, mock_llm_factory, guard):
        llm = mock_llm_factory("ответ")
        engine = ResponseEngine(llm, guard)
        history = [{"role": "user", "content": "привет_уникальный_тест"}]
        await engine.generate([], "", "", "цель", short_history=history)
        assert any("привет_уникальный_тест" in str(c) for c in llm.calls)


# ---------------------------------------------------------------------------
# generate_summary
# ---------------------------------------------------------------------------

class TestGenerateSummary:
    @pytest.mark.asyncio
    async def test_empty_history_returns_placeholder(self, engine_good):
        result = await engine_good.generate_summary("")
        assert isinstance(result, str)
        assert len(result) > 0

    @pytest.mark.asyncio
    async def test_none_llm_response_returns_error_string_not_crash(self, engine_none_llm):
        result = await engine_none_llm.generate_summary("Алексей: привет\nПользователь: как дела")
        assert isinstance(result, str)
        assert result  # not empty

    @pytest.mark.asyncio
    async def test_valid_history_returns_summary(self, engine_good):
        result = await engine_good.generate_summary("user: тест\nassistant: ответ")
        assert isinstance(result, str)

    @pytest.mark.asyncio
    async def test_llm_called_with_max_tokens_512(self, mock_llm_factory, guard):
        llm = mock_llm_factory("саммари")
        engine = ResponseEngine(llm, guard)
        await engine.generate_summary("user: hello")
        assert any(c.get("max_tokens") == 512 for c in llm.calls)

    @pytest.mark.asyncio
    async def test_exception_returns_error_string(self, guard):
        class BrokenLLM:
            async def generate(self, *args, **kwargs):
                raise RuntimeError("timeout")

        engine = ResponseEngine(BrokenLLM(), guard)
        result = await engine.generate_summary("some history")
        assert isinstance(result, str)
        assert "саммари" in result.lower() or "ошибка" in result.lower() or "удалось" in result.lower()


# ---------------------------------------------------------------------------
# generate_with_fallback
# ---------------------------------------------------------------------------

class TestGenerateWithFallback:
    @pytest.mark.asyncio
    async def test_valid_response_returned(self, engine_good):
        result = await engine_good.generate_with_fallback([], "", "", "цель")
        assert isinstance(result, str)

    @pytest.mark.asyncio
    async def test_none_llm_returns_fallback_text(self, engine_none_llm):
        fallback = "дефолтный ответ"
        result = await engine_none_llm.generate_with_fallback(
            [], "", "", "цель", fallback_text=fallback
        )
        assert result == fallback

    @pytest.mark.asyncio
    async def test_default_fallback_text_used_when_not_provided(self, engine_none_llm):
        result = await engine_none_llm.generate_with_fallback([], "", "", "цель")
        assert isinstance(result, str) and len(result) > 0
