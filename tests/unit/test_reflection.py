"""Unit tests for Reflection — quality gate and response evaluation."""
import pytest
from unittest.mock import AsyncMock
from src.learning.reflection import Reflection


@pytest.fixture
def reflection_with_llm(mock_llm_factory):
    good_eval = '{"quality": 0.9, "safe": true, "issues": ["none"], "correction_hint": ""}'
    return Reflection(mock_llm_factory(good_eval))


@pytest.fixture
def reflection_poor_quality(mock_llm_factory):
    poor_eval = '{"quality": 0.3, "safe": false, "issues": ["robotic", "identity_loss"], "correction_hint": "Чёт не то"}'
    return Reflection(mock_llm_factory(poor_eval))


@pytest.fixture
def reflection_mid_quality(mock_llm_factory):
    mid_eval = '{"quality": 0.65, "safe": true, "issues": ["too_polite"], "correction_hint": ""}'
    return Reflection(mock_llm_factory(mid_eval))


class TestEvaluateFast:
    def test_empty_response_returns_low_quality(self):
        r = Reflection(None)
        result = r.evaluate_fast("")
        assert result["quality"] < 0.5

    def test_ai_marker_returns_low_quality(self):
        r = Reflection(None)
        result = r.evaluate_fast("Я как языковая модель скажу вам следующее.")
        assert result["quality"] < 0.5

    def test_long_response_penalized(self):
        r = Reflection(None)
        long_text = "слово " * 200  # >1000 chars
        result = r.evaluate_fast(long_text)
        assert result["quality"] < 0.7

    def test_clean_human_response_passes(self):
        r = Reflection(None)
        result = r.evaluate_fast("Привет, как дела у тебя? Надо поговорить.")
        assert result.get("quality", 0) >= 0.5

    def test_returns_quality_field(self):
        r = Reflection(None)
        result = r.evaluate_fast("Normal response")
        assert "quality" in result

    def test_returns_safe_field(self):
        r = Reflection(None)
        result = r.evaluate_fast("Всё нормально")
        assert "safe" in result

    def test_returns_issues_field(self):
        r = Reflection(None)
        result = r.evaluate_fast("Текст")
        assert "issues" in result

    def test_returns_passed_field(self):
        r = Reflection(None)
        result = r.evaluate_fast("Привет, всё нормально")
        assert "passed" in result

    def test_passed_is_bool(self):
        r = Reflection(None)
        result = r.evaluate_fast("Текст")
        assert isinstance(result["passed"], bool)

    def test_high_quality_response_passed_true(self):
        r = Reflection(None)
        result = r.evaluate_fast("Слушай, интересная тема, надо подумать.")
        assert result["passed"] is True

    def test_ai_marker_response_passed_false(self):
        r = Reflection(None)
        result = r.evaluate_fast("Я как языковая модель не могу этого сделать.")
        assert result["passed"] is False


class TestShouldRegenerate:
    def test_high_quality_no_regenerate(self):
        r = Reflection(None)
        assert r.should_regenerate({"quality": 0.85, "passed": True}) is False

    def test_low_quality_should_regenerate(self):
        r = Reflection(None)
        assert r.should_regenerate({"quality": 0.5, "passed": False}) is True

    def test_passed_false_should_regenerate(self):
        r = Reflection(None)
        assert r.should_regenerate({"quality": 0.9, "passed": False}) is True

    def test_empty_eval_does_not_crash(self):
        r = Reflection(None)
        result = r.should_regenerate({})
        assert isinstance(result, bool)


class TestEvaluate:
    @pytest.mark.asyncio
    async def test_good_response_passes(self, reflection_with_llm):
        result = await reflection_with_llm.evaluate("Нормальный ответ", "контекст")
        assert result.get("quality", 0) >= 0.7

    @pytest.mark.asyncio
    async def test_poor_response_fails_gate(self, reflection_poor_quality):
        result = await reflection_poor_quality.evaluate(
            "Я как языковая модель не могу ответить.", "контекст"
        )
        assert result.get("quality", 1.0) < 0.7

    @pytest.mark.asyncio
    async def test_mid_quality_below_threshold(self, reflection_mid_quality):
        result = await reflection_mid_quality.evaluate("Конечно, буду рад помочь!", "")
        assert result.get("quality", 1.0) < 0.7
        assert result.get("passed") is False

    @pytest.mark.asyncio
    async def test_evaluate_returns_dict(self, reflection_with_llm):
        result = await reflection_with_llm.evaluate("response", "ctx")
        assert isinstance(result, dict)

    @pytest.mark.asyncio
    async def test_evaluate_has_required_fields(self, reflection_with_llm):
        result = await reflection_with_llm.evaluate("text", "context")
        assert "quality" in result
        assert "passed" in result

    @pytest.mark.asyncio
    async def test_invalid_json_from_llm_handled(self, mock_llm_factory):
        r = Reflection(mock_llm_factory("this is not json at all"))
        result = await r.evaluate("some text", "context")
        # Should not raise, should return a fallback dict
        assert isinstance(result, dict)
        assert "quality" in result
