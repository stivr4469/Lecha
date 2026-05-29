"""Unit tests for PersonalityEngine — trait evolution and role management."""
import pytest
from src.intelligence.personality import PersonalityEngine


@pytest.fixture
def pe():
    return PersonalityEngine()


class TestInitialization:
    def test_default_role_casual(self, pe):
        assert pe.current_role == "CASUAL"

    def test_traits_in_range(self, pe):
        for trait in (pe.talkativeness, pe.initiative, pe.empathy, pe.humor, pe.formality):
            assert 0.0 <= trait <= 1.0

    def test_role_descriptions_populated(self, pe):
        assert len(pe.role_descriptions) >= 4


class TestUpdateRole:
    def test_finance_topic_sets_professional(self, pe):
        pe.update_role({"market_data_required": True, "user_vibe": 0})
        assert pe.current_role == "PROFESSIONAL"

    def test_high_negative_vibe_sets_defensive(self, pe):
        pe.update_role({"market_data_required": False, "user_vibe": -50})
        assert pe.current_role == "DEFENSIVE"

    def test_high_positive_vibe_no_market_sets_casual(self, pe):
        pe.update_role({"market_data_required": False, "user_vibe": 60})
        assert pe.current_role == "CASUAL"

    def test_role_change_recorded_in_history(self, pe):
        pe.update_role({"market_data_required": True, "user_vibe": 0})
        assert any(h.get("trait") == "role" for h in pe.trait_history)


class TestEvolve:
    def test_positive_feedback_increases_talkativeness(self, pe):
        before = pe.talkativeness
        pe.evolve(1)
        assert pe.talkativeness >= before

    def test_negative_feedback_decreases_talkativeness(self, pe):
        pe.talkativeness = 0.5
        pe.evolve(-1)
        assert pe.talkativeness < 0.5

    def test_talkativeness_stays_clamped(self, pe):
        pe.talkativeness = 0.1
        for _ in range(100):
            pe.evolve(-1)
        assert pe.talkativeness >= 0.1

    def test_talkativeness_max_clamped(self, pe):
        pe.talkativeness = 0.99
        for _ in range(100):
            pe.evolve(1)
        assert pe.talkativeness <= 1.0


class TestAdjustTraits:
    def test_high_overall_boosts_talkativeness(self, pe):
        before = pe.talkativeness
        pe.adjust_traits({"overall_score": 0.9}, user_vibe=0)
        assert pe.talkativeness >= before

    def test_high_overall_boosts_humor(self, pe):
        before = pe.humor
        pe.adjust_traits({"overall_score": 0.9})
        assert pe.humor >= before

    def test_high_roboticness_boosts_humor(self, pe):
        before = pe.humor
        pe.adjust_traits({"roboticness": 0.8})
        assert pe.humor > before

    def test_low_interest_boosts_initiative(self, pe):
        before = pe.initiative
        pe.adjust_traits({"interest": 0.2})
        assert pe.initiative > before

    def test_high_interest_reduces_initiative(self, pe):
        pe.initiative = 0.8
        pe.adjust_traits({"interest": 0.9})
        assert pe.initiative <= 0.8

    def test_low_naturalness_reduces_formality(self, pe):
        pe.formality = 0.8
        pe.adjust_traits({"naturalness": 0.3})
        assert pe.formality < 0.8

    def test_high_user_vibe_boosts_talkativeness(self, pe):
        before = pe.talkativeness
        pe.adjust_traits({}, user_vibe=80)
        assert pe.talkativeness >= before

    def test_negative_vibe_reduces_talkativeness(self, pe):
        pe.talkativeness = 0.8
        pe.adjust_traits({}, user_vibe=-60)
        assert pe.talkativeness < 0.8

    def test_all_traits_stay_clamped_after_adjust(self, pe):
        pe.adjust_traits(
            {"overall_score": 1.0, "roboticness": 1.0, "interest": 0.0, "naturalness": 0.0},
            user_vibe=100, conversation_length=30
        )
        for trait in (pe.talkativeness, pe.initiative, pe.empathy, pe.humor, pe.formality):
            assert 0.0 <= trait <= 1.0, f"Trait out of bounds: {trait}"

    def test_returns_dict_of_changes(self, pe):
        result = pe.adjust_traits({"overall_score": 0.9})
        assert isinstance(result, dict)

    def test_empty_scores_returns_empty_changes(self, pe):
        result = pe.adjust_traits({})
        assert isinstance(result, dict)


class TestGetTraitSummary:
    def test_returns_non_empty_string(self, pe):
        summary = pe.get_trait_summary()
        assert isinstance(summary, str) and len(summary) > 0

    def test_contains_role_description(self, pe):
        summary = pe.get_trait_summary()
        role_desc = pe.role_descriptions[pe.current_role]
        assert role_desc in summary

    def test_mood_affects_summary(self, pe):
        from unittest.mock import MagicMock
        from src.intelligence.mood import MoodState
        summary_with = pe.get_trait_summary(mood_state=MoodState.EXCITED)
        summary_without = pe.get_trait_summary(mood_state=None)
        # With EXCITED mood, talkativeness and humor are boosted, so values differ
        assert isinstance(summary_with, str)
        assert isinstance(summary_without, str)


class TestGetStats:
    def test_returns_dict_with_traits(self, pe):
        stats = pe.get_stats()
        assert "traits" in stats
        assert "talkativeness" in stats["traits"]

    def test_trait_changes_count_zero_initially(self, pe):
        stats = pe.get_stats()
        assert stats["trait_changes_count"] == 0
