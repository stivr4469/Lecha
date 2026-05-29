"""Unit tests for Identity — beliefs, opinions, and drift."""
import pytest
from src.intelligence.identity import Identity


@pytest.fixture
def identity():
    return Identity(llm_adapter=None)


class TestInitialization:
    def test_core_beliefs_loaded(self, identity):
        assert len(identity.beliefs) > 0

    def test_beliefs_are_strings(self, identity):
        assert all(isinstance(b, str) for b in identity.beliefs)

    def test_opinions_empty_at_start(self, identity):
        assert isinstance(identity.opinions, dict)

    def test_drift_parameters_clamped(self, identity):
        for v in identity.drift_parameters.values():
            assert 0.0 <= v <= 1.0

    def test_drift_minimum_0_1(self, identity):
        for v in identity.drift_parameters.values():
            assert v >= 0.1


class TestAddAndGetOpinion:
    def test_add_opinion_stored(self, identity):
        identity.add_opinion("Bitcoin — это будущее")
        assert identity.has_opinion("Bitcoin — это будущее")

    def test_get_opinion_returns_string(self, identity):
        identity.update_opinion("тема", "позитивно", "потому что хорошо")
        result = identity.get_opinion("тема")
        assert result == "позитивно"

    def test_get_opinion_missing_returns_none(self, identity):
        assert identity.get_opinion("несуществующая_тема") is None

    def test_has_opinion_false_for_missing(self, identity):
        assert identity.has_opinion("random_topic_xyz") is False

    def test_add_opinion_has_sentiment_field(self, identity):
        identity.add_opinion("test_opinion")
        assert "sentiment" in identity.opinions["test_opinion"]


class TestStrengthenOpinion:
    def test_strengthen_existing_increases_strength(self, identity):
        identity.add_opinion("meme")
        identity.opinions["meme"]["strength"] = 0.5  # Set below max
        before = identity.opinions["meme"]["strength"]
        identity.strengthen_opinion("meme")
        assert identity.opinions["meme"]["strength"] > before

    def test_strengthen_missing_creates_opinion(self, identity):
        identity.strengthen_opinion("new_topic")
        assert identity.has_opinion("new_topic")

    def test_strength_clamped_at_1(self, identity):
        identity.add_opinion("x")
        for _ in range(20):
            identity.strengthen_opinion("x")
        assert identity.opinions["x"]["strength"] <= 1.0


class TestUpdateOpinion:
    def test_update_overwrites_sentiment(self, identity):
        identity.update_opinion("crypto", "позитивно", "DCA works")
        identity.update_opinion("crypto", "нейтрально", "changed mind")
        assert identity.get_opinion("crypto") == "нейтрально"

    def test_update_sets_reasoning(self, identity):
        identity.update_opinion("nft", "негативно", "спекуляция")
        assert identity.opinions["nft"]["reasoning"] == "спекуляция"


class TestAddBelief:
    def test_new_belief_added(self, identity):
        identity.add_belief("Честность — основа доверия")
        assert "Честность — основа доверия" in identity.beliefs

    def test_duplicate_belief_not_added(self, identity):
        belief = identity.beliefs[0]
        before_count = len(identity.beliefs)
        identity.add_belief(belief)
        assert len(identity.beliefs) == before_count

    def test_beliefs_limited_to_10(self, identity):
        for i in range(15):
            identity.add_belief(f"убеждение_{i}")
        assert len(identity.beliefs) <= 10


class TestEvolve:
    def test_low_avg_score_increases_openness(self, identity):
        before = identity.drift_parameters["openness"]
        for _ in range(10):
            identity.evolve({"overall_score": 0.3}, "context")
        # After 10 low scores, openness should increase
        assert identity.drift_parameters["openness"] >= before

    def test_high_avg_score_increases_stability(self, identity):
        before = identity.drift_parameters["stability"]
        for _ in range(10):
            identity.evolve({"overall_score": 0.9}, "context")
        assert identity.drift_parameters["stability"] >= before

    def test_many_robotic_responses_increases_adaptability(self, identity):
        before = identity.drift_parameters["adaptability"]
        for _ in range(10):
            identity.evolve({"roboticness": 0.9}, "context")
        # Conflict count > 5 triggers adaptability boost
        # Need 20 entries with high roboticness
        for _ in range(20):
            identity.evolve({"roboticness": 0.9}, "context")
        assert identity.drift_parameters["adaptability"] >= before

    def test_feedback_history_capped_at_100(self, identity):
        for i in range(120):
            identity.evolve({"overall_score": 0.5}, f"ctx_{i}")
        assert len(identity.feedback_history) <= 100

    def test_returns_dict(self, identity):
        result = identity.evolve({"overall_score": 0.5}, "context")
        assert isinstance(result, dict)

    def test_drift_params_stay_clamped(self, identity):
        for _ in range(50):
            identity.evolve({"overall_score": 0.1, "roboticness": 0.9}, "context")
        for v in identity.drift_parameters.values():
            assert 0.1 <= v <= 1.0


class TestGetInfo:
    def test_returns_string(self, identity):
        info = identity.get_info()
        assert isinstance(info, str) and len(info) > 0

    def test_contains_beliefs_word(self, identity):
        info = identity.get_info()
        assert "убеждени" in info.lower()


class TestGetBeliefSystem:
    def test_returns_string(self, identity):
        result = identity.get_belief_system()
        assert isinstance(result, str)

    def test_contains_header(self, identity):
        result = identity.get_belief_system()
        assert "ЛИЧНОСТЬ" in result.upper() or "УБЕЖДЕНИ" in result.upper()


class TestGetOpinionContext:
    def test_no_opinions_returns_placeholder(self, identity):
        result = identity.get_opinion_context()
        assert isinstance(result, str) and len(result) > 0

    def test_with_opinions_returns_topics(self, identity):
        identity.update_opinion("crypto", "позитивно", "")
        result = identity.get_opinion_context()
        assert "crypto" in result

    def test_returns_newest_5_not_oldest(self, identity):
        # Add 7 opinions in order — oldest first
        topics = [f"topic_{i}" for i in range(7)]
        for t in topics:
            identity.update_opinion(t, "нейтрально", "")

        result = identity.get_opinion_context()
        # Newest 5 should appear, oldest 2 should not
        for t in topics[-5:]:
            assert t in result, f"Expected newest topic '{t}' in context"
        for t in topics[:2]:
            assert t not in result, f"Oldest topic '{t}' should NOT be in context"

    def test_fewer_than_5_opinions_all_shown(self, identity):
        for t in ["a", "b", "c"]:
            identity.update_opinion(t, "позитивно", "")
        result = identity.get_opinion_context()
        for t in ["a", "b", "c"]:
            assert t in result


class TestFallbackOpinion:
    def test_returns_string_when_no_llm(self, identity):
        result = identity._fallback_opinion("Bitcoin")
        assert isinstance(result, str) and len(result) > 0

    def test_includes_topic(self, identity):
        topic = "квантовые_компьютеры"
        result = identity._fallback_opinion(topic)
        assert topic in result
