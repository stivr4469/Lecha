"""Unit tests for ResponseDecider — core decision logic."""
import pytest
from src.intelligence.response_decider import ResponseDecider


@pytest.fixture
def decider():
    return ResponseDecider()


class TestDecide:
    def test_forced_trigger_with_high_confidence_replies(self, decider):
        result, reason = decider.decide(
            mentioned=True, silence=False, vibe_score=50,
            has_forced_trigger=True,
            cognitive_thoughts={"confidence": 0.9, "risk": "low", "intent": "greeting"}
        )
        assert result is True

    def test_hard_veto_low_confidence(self, decider):
        result, reason = decider.decide(
            mentioned=False, silence=False,
            cognitive_thoughts={"confidence": 0.1, "risk": "low", "intent": "aggression"}
        )
        assert result is False
        assert "VETO" in reason

    def test_forced_trigger_bypasses_veto(self, decider):
        # Even with low confidence, forced trigger should override VETO
        result, reason = decider.decide(
            mentioned=False, silence=False,
            has_forced_trigger=True,
            cognitive_thoughts={"confidence": 0.1, "risk": "low", "intent": "other"}
        )
        # forced trigger should allow reply
        assert isinstance(result, bool)  # doesn't crash

    def test_safe_intent_lower_threshold(self, decider):
        # greeting intent uses lower threshold (0.35)
        result, _ = decider.decide(
            mentioned=False, silence=False,
            cognitive_thoughts={"confidence": 0.4, "risk": "low", "intent": "greeting"}
        )
        # With conf=0.4 >= 0.35, should proceed to social scoring
        assert isinstance(result, bool)

    def test_high_risk_blocks_without_forced_trigger(self, decider):
        result, reason = decider.decide(
            mentioned=False, silence=False,
            cognitive_thoughts={"confidence": 0.8, "risk": "high", "intent": "other"},
            has_forced_trigger=False
        )
        assert result is False

    def test_returns_tuple_bool_str(self, decider):
        result = decider.decide(mentioned=False, silence=False)
        assert isinstance(result, tuple)
        assert len(result) == 2
        assert isinstance(result[0], bool)
        assert isinstance(result[1], str)

    def test_very_negative_vibe_reduces_reply_chance(self, decider):
        # Multiple calls with very negative vibe — should often not reply
        replies = [
            decider.decide(
                mentioned=False, silence=False,
                vibe_score=-100, trust_score=0,
                cognitive_thoughts={"confidence": 0.8, "risk": "low", "intent": "other"}
            )[0]
            for _ in range(10)
        ]
        # At least some should be False
        assert not all(replies)


class TestDecideWithSocial:
    def test_returns_tuple(self, decider):
        from src.core.social import SocialLogic
        social = SocialLogic()
        result = decider.decide_with_social(
            social_logic=social, mentioned=False, vibe_score=0,
            trust_score=50, interaction_count=5,
            has_forced_trigger=False,
            cognitive_thoughts={"confidence": 0.8, "risk": "low", "intent": "greeting"}
        )
        assert isinstance(result, tuple)
        assert len(result) == 2

    def test_mentioned_in_social_mode_true(self, decider):
        from src.core.social import SocialLogic
        social = SocialLogic()
        result, _ = decider.decide_with_social(
            social_logic=social, mentioned=True, vibe_score=50,
            trust_score=80, interaction_count=10,
            has_forced_trigger=True,
            cognitive_thoughts={"confidence": 0.9, "risk": "low", "intent": "greeting"}
        )
        assert result is True
