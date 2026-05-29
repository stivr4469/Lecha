"""Unit tests for KnowledgeGuard — hallucination and overconfidence detection."""
import pytest
from src.cognitive.knowledge_guard import KnowledgeGuard, GuardMode


@pytest.fixture
def kg():
    return KnowledgeGuard()


class TestDefaultMode:
    def test_initial_mode_is_casual(self, kg):
        assert kg.mode == GuardMode.CASUAL

    def test_set_mode_strict(self, kg):
        kg.set_mode(GuardMode.STRICT)
        assert kg.mode == GuardMode.STRICT

    def test_set_mode_casual(self, kg):
        kg.set_mode(GuardMode.STRICT)
        kg.set_mode(GuardMode.CASUAL)
        assert kg.mode == GuardMode.CASUAL


class TestValidateCasualMode:
    def test_clean_casual_response_passes(self, kg):
        ok, reason = kg.validate("Как дела?", topic_category="general")
        assert ok is True

    def test_empty_text_passes(self, kg):
        ok, _ = kg.validate("", topic_category="general")
        assert ok is True

    def test_ai_self_identification_blocked(self, kg):
        ok, reason = kg.validate(
            "Я как искусственный интеллект не могу ответить.", topic_category="general"
        )
        assert ok is False
        assert reason == "ai_self_identification"

    def test_forbidden_overconfidence_casual_allowed(self, kg):
        # In CASUAL mode "железно" is allowed — strict_filter returns True
        ok, _ = kg.validate("Это железно прибыльно!", topic_category="general")
        assert ok is True

    def test_financial_hallucination_no_tool_context_blocked(self, kg):
        # Price in response but not in tool_context
        ok, reason = kg.validate("BTC будет стоить 70000$ к лету.", tool_context="", topic_category="finance")
        assert ok is False
        assert reason == "financial_hallucination"

    def test_financial_data_backed_by_tool_context_passes(self, kg):
        ok, _ = kg.validate(
            "BTC сейчас 70000$.",
            tool_context="Bitcoin price is 70000$ today",
            topic_category="finance"
        )
        assert ok is True


class TestValidateStrictMode:
    def test_strict_auto_switch_finance_mode_unchanged(self, kg):
        # validate() uses effective_mode locally — self.mode is never mutated (race-condition fix)
        kg.validate("Текст", tool_context="нет данных", topic_category="finance")
        assert kg.mode == GuardMode.CASUAL

    def test_strict_mode_applied_for_finance_topic(self, kg):
        # Strict rules kick in for finance even though self.mode stays CASUAL
        ok, reason = kg.validate(
            "Возможно это около 65000.",
            tool_context="bitcoin price 65000 usd",
            topic_category="finance",
        )
        assert ok is False  # strict_uncertainty blocks hedging in finance

    def test_strict_auto_switch_general_stays_casual(self, kg):
        kg.validate("Текст", topic_category="general")
        assert kg.mode == GuardMode.CASUAL

    def test_strict_uncertainty_with_numbers_blocked(self, kg):
        ok, reason = kg.validate(
            "Возможно BTC стоит около 65000.",
            tool_context="bitcoin price 65000 usd",
            topic_category="finance"
        )
        assert ok is False
        assert reason == "strict_uncertainty"

    def test_strict_no_tool_context_skips_number_check(self, kg):
        # When tool_context is empty, strict mode skips number mismatch
        ok, _ = kg.validate("BTC вырос на 5%", tool_context="", topic_category="finance")
        # Should not fail on strict_number_mismatch when context empty
        assert ok is True

    def test_ai_marker_blocked_in_strict(self, kg):
        ok, reason = kg.validate(
            "Мои алгоритмы подсказывают следующее.", topic_category="finance"
        )
        assert ok is False
        assert reason == "ai_self_identification"


class TestStrictFilter:
    def test_casual_mode_always_passes(self, kg):
        kg.set_mode(GuardMode.CASUAL)
        assert kg.strict_filter("Это железно и гарантированно!") is True

    def test_strict_mode_blocks_guaranty(self, kg):
        kg.set_mode(GuardMode.STRICT)
        assert kg.strict_filter("Гарантированно прибыльный актив.") is False

    def test_strict_mode_blocks_no_doubt(self, kg):
        kg.set_mode(GuardMode.STRICT)
        assert kg.strict_filter("Без сомнений, это правда.") is False

    def test_strict_mode_allows_normal_text(self, kg):
        kg.set_mode(GuardMode.STRICT)
        assert kg.strict_filter("Думаю, это может быть полезно.") is True


class TestAddHedging:
    def test_adds_prefix(self, kg):
        text = "биткоин стоит дорого"
        result = kg.add_hedging(text)
        assert len(result) > len(text)
        # Should start with a hedging phrase
        hedging_starts = ["насколько", "судя", "по имеющимся", "вероятно"]
        assert any(result.lower().startswith(h) for h in hedging_starts)

    def test_no_double_hedging(self, kg):
        text = "Вероятно, это правда"
        result = kg.add_hedging(text)
        assert result == text

    def test_empty_returns_empty(self, kg):
        assert kg.add_hedging("") == ""
