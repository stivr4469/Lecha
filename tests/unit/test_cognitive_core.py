"""Unit tests for CognitiveCore — JSON extraction, normalization, fallback, analyze."""
import pytest
from src.cognitive.cognitive_core import CognitiveCore


# ---------------------------------------------------------------------------
# _extract_json
# ---------------------------------------------------------------------------

class TestExtractJson:
    def _cc(self):
        return CognitiveCore(None)

    def test_plain_json_parsed(self):
        result = self._cc()._extract_json('{"key": "value"}')
        assert result == {"key": "value"}

    def test_json_inside_markdown_fence(self):
        result = self._cc()._extract_json('```json\n{"key": "value"}\n```')
        assert result == {"key": "value"}

    def test_json_with_surrounding_text(self):
        result = self._cc()._extract_json('Here you go: {"key": "value"} done.')
        assert result == {"key": "value"}

    def test_nested_json_parsed(self):
        result = self._cc()._extract_json('{"a": {"b": 1}}')
        assert result == {"a": {"b": 1}}

    def test_plain_text_returns_none(self):
        assert self._cc()._extract_json("no json here") is None

    def test_empty_string_returns_none(self):
        assert self._cc()._extract_json("") is None

    def test_malformed_json_returns_none(self):
        assert self._cc()._extract_json("{broken json") is None

    def test_array_without_object_returns_none(self):
        # _extract_json looks for {} — a bare array is not a dict
        result = self._cc()._extract_json("[1, 2, 3]")
        assert result is None


# ---------------------------------------------------------------------------
# _normalize
# ---------------------------------------------------------------------------

class TestNormalize:
    def _cc(self):
        return CognitiveCore(None)

    def test_empty_dict_gets_all_defaults(self):
        result = self._cc()._normalize({})
        assert result["vibe_delta"] == 0
        assert result["should_respond"] is True
        assert result["social_rank"] == "Peer"
        assert result["user_state"] == "Chill"
        assert result["toxicity"] == 0.0
        assert result["confidence"] == 0.5

    def test_vibe_delta_string_coerced_to_int(self):
        result = self._cc()._normalize({"vibe_delta": "3"})
        assert result["vibe_delta"] == 3
        assert isinstance(result["vibe_delta"], int)

    def test_vibe_delta_float_coerced_to_int(self):
        result = self._cc()._normalize({"vibe_delta": 2.9})
        assert result["vibe_delta"] == 2

    def test_vibe_delta_invalid_defaults_to_zero(self):
        result = self._cc()._normalize({"vibe_delta": "not_a_number"})
        assert result["vibe_delta"] == 0

    def test_vibe_delta_none_defaults_to_zero(self):
        result = self._cc()._normalize({"vibe_delta": None})
        assert result["vibe_delta"] == 0

    def test_confidence_string_coerced_to_float(self):
        result = self._cc()._normalize({"confidence": "0.8"})
        assert result["confidence"] == pytest.approx(0.8)

    def test_confidence_invalid_defaults_to_half(self):
        result = self._cc()._normalize({"confidence": "bad"})
        assert result["confidence"] == 0.5

    def test_toxicity_coerced_to_float(self):
        result = self._cc()._normalize({"toxicity": "0.3"})
        assert result["toxicity"] == pytest.approx(0.3)

    def test_toxicity_invalid_defaults_to_zero(self):
        result = self._cc()._normalize({"toxicity": None})
        assert result["toxicity"] == 0.0

    def test_existing_fields_preserved(self):
        result = self._cc()._normalize({"intent": "question", "vibe_delta": 5})
        assert result["intent"] == "question"
        assert result["vibe_delta"] == 5

    def test_partial_dict_gets_missing_defaults_only(self):
        result = self._cc()._normalize({"social_rank": "Leader"})
        assert result["social_rank"] == "Leader"
        assert result["user_state"] == "Chill"


# ---------------------------------------------------------------------------
# _fallback
# ---------------------------------------------------------------------------

class TestFallback:
    def _cc(self):
        return CognitiveCore(None)

    def test_has_all_required_keys(self):
        result = self._cc()._fallback("test text")
        for key in ["vibe_delta", "intent", "should_respond", "confidence",
                    "risk", "toxicity", "social_rank", "user_state"]:
            assert key in result

    def test_should_respond_is_false(self):
        assert self._cc()._fallback("test")["should_respond"] is False

    def test_risk_is_high(self):
        assert self._cc()._fallback("test")["risk"] == "high"

    def test_confidence_is_zero(self):
        assert self._cc()._fallback("test")["confidence"] == 0.0

    def test_vibe_delta_is_zero(self):
        assert self._cc()._fallback("test")["vibe_delta"] == 0

    def test_toxicity_is_non_zero(self):
        assert self._cc()._fallback("test")["toxicity"] > 0.0


# ---------------------------------------------------------------------------
# analyze (mocked LLM)
# ---------------------------------------------------------------------------

_FULL_JSON = (
    '{"vibe_delta": 3, "intent": "question", "inner_monologue": "", '
    '"should_respond": true, "confidence": 0.8, "risk": "low", '
    '"topic_category": "tech", "search_required": false, '
    '"emotion_intensity": 0.5, "emotion_state_ru": "радость", '
    '"thoughts": "", "facts": null, "goals": null, "expert_facts": null, '
    '"name": null, "social_rank": "Peer", "user_state": "Chill", '
    '"shadow_topic": null, "toxicity": 0.0, "is_provocation": false}'
)


class TestAnalyze:
    @pytest.mark.asyncio
    async def test_valid_json_response_parsed(self, mock_llm_factory):
        cc = CognitiveCore(mock_llm_factory(_FULL_JSON))
        result = await cc.analyze("привет", "", "Алексей")
        assert result["intent"] == "question"
        assert result["vibe_delta"] == 3

    @pytest.mark.asyncio
    async def test_garbage_llm_response_uses_fallback(self, mock_llm_factory):
        cc = CognitiveCore(mock_llm_factory("ой всё сломалось"))
        result = await cc.analyze("текст", "", "Алексей")
        assert result["should_respond"] is False
        assert result["confidence"] == 0.0
        assert result["risk"] == "high"

    @pytest.mark.asyncio
    async def test_llm_exception_uses_fallback(self):
        class BrokenLLM:
            async def generate(self, *args, **kwargs):
                raise RuntimeError("network error")

        cc = CognitiveCore(BrokenLLM())
        result = await cc.analyze("текст", "", "Алексей")
        assert result["confidence"] == 0.0

    @pytest.mark.asyncio
    async def test_explicit_current_date_injected_into_llm_call(self, mock_llm_factory):
        llm = mock_llm_factory(_FULL_JSON)
        cc = CognitiveCore(llm)
        await cc.analyze("текст", "", "Алексей", current_date="01.01.2099")
        assert any("01.01.2099" in str(c) for c in llm.calls)

    @pytest.mark.asyncio
    async def test_missing_current_date_uses_todays_date(self, mock_llm_factory):
        from datetime import datetime
        llm = mock_llm_factory(_FULL_JSON)
        cc = CognitiveCore(llm)
        await cc.analyze("текст", "", "Алексей")
        today = datetime.now().strftime("%d.%m.%Y")
        assert any(today in str(c) for c in llm.calls)

    @pytest.mark.asyncio
    async def test_returns_normalized_types(self, mock_llm_factory):
        cc = CognitiveCore(mock_llm_factory(_FULL_JSON))
        result = await cc.analyze("текст", "", "Алексей")
        assert isinstance(result["vibe_delta"], int)
        assert isinstance(result["confidence"], float)
        assert isinstance(result["toxicity"], float)

    @pytest.mark.asyncio
    async def test_llm_called_with_max_tokens_1024(self, mock_llm_factory):
        llm = mock_llm_factory(_FULL_JSON)
        cc = CognitiveCore(llm)
        await cc.analyze("текст", "", "Алексей")
        assert any(c.get("max_tokens") == 1024 for c in llm.calls)
