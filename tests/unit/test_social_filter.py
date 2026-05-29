"""Unit tests for SocialFilter — bot-marker and parasite-phrase detection."""
import pytest
from src.cognitive.social_filter import SocialFilter


@pytest.fixture
def sf():
    return SocialFilter()


# ── check_response ──────────────────────────────────────────────────────────

class TestCheckResponse:
    def test_clean_response_passes(self, sf):
        is_clean, reason = sf.check_response("Привет, что нового?")
        assert is_clean is True
        assert reason == "ok"

    def test_empty_response_passes(self, sf):
        is_clean, reason = sf.check_response("")
        assert is_clean is True

    def test_none_response_passes(self, sf):
        is_clean, reason = sf.check_response(None)
        assert is_clean is True

    def test_bot_marker_ai_detected(self, sf):
        is_clean, reason = sf.check_response("Я как ИИ не могу этого сказать.")
        assert is_clean is False
        assert "bot_style" in reason

    def test_bot_marker_language_model(self, sf):
        is_clean, reason = sf.check_response("Как языковая модель я отвечу так...")
        assert is_clean is False

    def test_bot_marker_case_insensitive(self, sf):
        is_clean, _ = sf.check_response("Я КАК ИИ смотрю на это иначе")
        assert is_clean is False

    def test_parasite_phrase_valencia(self, sf):
        is_clean, reason = sf.check_response("Кстати, в Валенсии это обычная практика.")
        assert is_clean is False
        assert "parasite_phrase" in reason

    def test_parasite_phrase_btw_speaking(self, sf):
        is_clean, reason = sf.check_response("Кстати говоря, интересная мысль.")
        assert is_clean is False

    def test_natural_mention_of_valencia_passes(self, sf):
        # Not a parasite phrase — doesn't match regex pattern
        is_clean, _ = sf.check_response("Я живу в Валенсии уже три года.")
        assert is_clean is True

    def test_bot_marker_qwen(self, sf):
        is_clean, _ = sf.check_response("Это Qwen, я отвечу на твой вопрос.")
        assert is_clean is False

    def test_assistant_marker(self, sf):
        is_clean, _ = sf.check_response("Как ассистент, могу сказать следующее.")
        assert is_clean is False

    def test_no_false_positive_on_numbers(self, sf):
        is_clean, _ = sf.check_response("BTC сейчас около 60000 баксов.")
        assert is_clean is True

    def test_no_false_positive_on_exclamation(self, sf):
        # "конечно!" is in BOT_STYLE_MARKERS
        is_clean, _ = sf.check_response("Конечно! Давай обсудим.")
        assert is_clean is False


# ── evaluate_shadow_risk ──────────────────────────────────────────────────────

class TestEvaluateShadowRisk:
    def test_no_shadow_topic_returns_false(self, sf):
        assert sf.evaluate_shadow_risk({}) is False

    def test_high_toxicity_returns_true(self, sf):
        analysis = {"shadow_topic": "violence", "toxicity": 0.9, "is_provocation": False}
        assert sf.evaluate_shadow_risk(analysis) is True

    def test_provocation_returns_true(self, sf):
        analysis = {"shadow_topic": "politics", "toxicity": 0.3, "is_provocation": True}
        assert sf.evaluate_shadow_risk(analysis) is True

    def test_low_toxicity_no_provocation_returns_false(self, sf):
        analysis = {"shadow_topic": "religion", "toxicity": 0.2, "is_provocation": False}
        assert sf.evaluate_shadow_risk(analysis) is False

    def test_border_toxicity_0_7_returns_false(self, sf):
        analysis = {"shadow_topic": "politics", "toxicity": 0.7, "is_provocation": False}
        # Strictly > 0.7, so 0.7 itself should pass
        assert sf.evaluate_shadow_risk(analysis) is False

    def test_border_toxicity_above_0_7_returns_true(self, sf):
        analysis = {"shadow_topic": "politics", "toxicity": 0.71, "is_provocation": False}
        assert sf.evaluate_shadow_risk(analysis) is True


# ── clean_parasites ──────────────────────────────────────────────────────────

class TestCleanParasites:
    def test_removes_parasite_phrase(self, sf):
        text = "Кстати, в Валенсии всегда тепло. Хорошая погода."
        cleaned = sf.clean_parasites(text)
        assert "Кстати, в Валенсии" not in cleaned.lower()

    def test_clean_text_unchanged(self, sf):
        text = "Ну и что дальше?"
        assert sf.clean_parasites(text) == text

    def test_no_double_spaces(self, sf):
        text = "Кстати, в Валенсии круто живётся."
        cleaned = sf.clean_parasites(text)
        assert "  " not in cleaned
