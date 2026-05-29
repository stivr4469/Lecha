"""Unit tests for MotivationSystem — inner goals and weight dynamics."""
import pytest
from src.intelligence.motivation import MotivationSystem, MotivationType


@pytest.fixture
def ms():
    return MotivationSystem()


class TestInitialization:
    def test_weights_initialized(self, ms):
        assert MotivationType.ENGAGE in ms.current_weights
        assert MotivationType.OBSERVE in ms.current_weights
        assert MotivationType.AVOID in ms.current_weights

    def test_dominant_goal_none_at_start(self, ms):
        assert ms.dominant_goal is None

    def test_base_weights_clamped(self, ms):
        for w in ms.current_weights.values():
            assert 0.0 <= w <= 1.0


class TestUpdateMotivations:
    def test_negative_vibe_boosts_avoid_conflict(self, ms):
        ms.update_motivations(user_vibe=-60, chat_active=True)
        assert ms.current_weights[MotivationType.AVOID_CONFLICT] > 0.5

    def test_positive_vibe_boosts_engage(self, ms):
        ms.update_motivations(user_vibe=60, chat_active=True)
        assert ms.current_weights[MotivationType.ENGAGE_CHAT] > 0.5

    def test_poor_quality_boosts_helpful(self, ms):
        ms.update_motivations(last_response_quality=0.2)
        assert ms.current_weights[MotivationType.BE_HELPFUL] >= 0.7

    def test_all_weights_stay_clamped_after_update(self, ms):
        ms.update_motivations(user_vibe=90, last_response_quality=0.0)
        for w in ms.current_weights.values():
            assert 0.0 <= w <= 1.0, f"Weight out of bounds: {w}"

    def test_dominant_goal_set_after_update(self, ms):
        ms.update_motivations()
        assert ms.dominant_goal is not None

    def test_goal_history_appended(self, ms):
        ms.update_motivations()
        assert len(ms.goal_history) >= 1


class TestRecordAction:
    def test_positive_response_boosts_engage(self, ms):
        before = ms.current_weights[MotivationType.ENGAGE]
        ms.record_action("positive_response", True)
        assert ms.current_weights[MotivationType.ENGAGE] >= before

    def test_poor_response_boosts_avoid(self, ms):
        before = ms.current_weights[MotivationType.AVOID]
        ms.record_action("poor_response", False)
        assert ms.current_weights[MotivationType.AVOID] > before

    def test_chat_count_increments(self, ms):
        ms.record_action("chat")
        assert ms.chat_count == 1

    def test_conflict_avoided_increments(self, ms):
        ms.record_action("conflict_avoided")
        assert ms.conflicts_avoided == 1

    def test_weights_stay_clamped_after_record(self, ms):
        for _ in range(20):
            ms.record_action("positive_response", True)
        for w in ms.current_weights.values():
            assert 0.0 <= w <= 1.0


class TestGetGoalBonus:
    def test_bonus_zero_without_dominant_goal(self, ms):
        ms.dominant_goal = None
        assert ms.get_goal_bonus("respond") == 0.0

    def test_engage_chat_respond_bonus(self, ms):
        ms.dominant_goal = MotivationType.ENGAGE_CHAT
        assert ms.get_goal_bonus("respond") > 0.0

    def test_avoid_conflict_silent_bonus(self, ms):
        ms.dominant_goal = MotivationType.AVOID_CONFLICT
        assert ms.get_goal_bonus("silent") > 0.0

    def test_avoid_conflict_respond_penalty(self, ms):
        ms.dominant_goal = MotivationType.AVOID_CONFLICT
        assert ms.get_goal_bonus("respond") < 0.0

    def test_unknown_action_returns_zero(self, ms):
        ms.dominant_goal = MotivationType.ENGAGE_CHAT
        assert ms.get_goal_bonus("unknown_action") == 0.0


class TestGetDynamicGoal:
    def test_returns_valid_goal_type(self, ms):
        goal = ms.get_dynamic_goal()
        assert goal in (MotivationType.ENGAGE, MotivationType.OBSERVE, MotivationType.AVOID)

    def test_high_engage_weight_returns_engage(self, ms):
        ms.current_weights[MotivationType.ENGAGE] = 0.9
        ms.current_weights[MotivationType.OBSERVE] = 0.1
        ms.current_weights[MotivationType.AVOID] = 0.1
        assert ms.get_dynamic_goal() == MotivationType.ENGAGE


class TestApplyGoalDecay:
    def test_decay_does_not_crash(self, ms):
        ms.apply_goal_decay()  # No exception expected

    def test_decay_clamps_values(self, ms):
        ms.current_weights[MotivationType.ENGAGE] = 0.99
        ms.last_goal_change = 0  # Force old timestamp
        ms.apply_goal_decay()
        for w in ms.current_weights.values():
            assert 0.0 <= w <= 1.0


class TestReset:
    def test_reset_restores_base_weights(self, ms):
        ms.update_motivations(user_vibe=-80, last_response_quality=0.1)
        ms.reset()
        for goal, weight in ms.BASE_WEIGHTS.items():
            assert ms.current_weights[goal] == weight

    def test_reset_clears_dominant_goal(self, ms):
        ms.update_motivations()
        ms.reset()
        assert ms.dominant_goal is None
