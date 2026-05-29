"""Integration tests for AgentStatePersistence — SQLite state storage."""
import pytest
import asyncio
import os
import tempfile
from src.memory.database import AgentStatePersistence
from src.intelligence.mood import MoodManager
from src.intelligence.personality import PersonalityEngine
from src.intelligence.identity import Identity


@pytest.fixture
async def persistence(tmp_path):
    """Fresh persistence instance backed by a temp DB file."""
    db_path = str(tmp_path / "test_agent_state.db")
    p = AgentStatePersistence(db_path=db_path)
    await p.init_async()
    yield p
    await p.close_async()


class TestBasicSaveLoad:
    @pytest.mark.asyncio
    async def test_save_and_load_dict(self, persistence):
        data = {"key": "value", "number": 42, "nested": {"a": 1}}
        await persistence.save("test_key", data)
        loaded = await persistence.load("test_key")
        assert loaded == data

    @pytest.mark.asyncio
    async def test_load_missing_returns_empty_dict(self, persistence):
        result = await persistence.load("nonexistent_key")
        assert result == {}

    @pytest.mark.asyncio
    async def test_save_overwrites_existing(self, persistence):
        await persistence.save("key", {"v": 1})
        await persistence.save("key", {"v": 2})
        loaded = await persistence.load("key")
        assert loaded["v"] == 2

    @pytest.mark.asyncio
    async def test_save_empty_dict(self, persistence):
        await persistence.save("empty", {})
        loaded = await persistence.load("empty")
        assert loaded == {}

    @pytest.mark.asyncio
    async def test_multiple_keys_independent(self, persistence):
        await persistence.save("a", {"x": 1})
        await persistence.save("b", {"x": 2})
        assert (await persistence.load("a"))["x"] == 1
        assert (await persistence.load("b"))["x"] == 2


class TestMoodPersistence:
    @pytest.mark.asyncio
    async def test_mood_round_trip(self, persistence):
        mm = MoodManager()
        mm.valence = 0.7
        mm.energy = 0.3
        await mm.save_state(persistence)

        mm2 = MoodManager()
        await mm2.load_state(persistence)
        assert abs(mm2.valence - 0.7) < 0.001
        assert abs(mm2.energy - 0.3) < 0.001

    @pytest.mark.asyncio
    async def test_mood_load_with_no_saved_state(self, persistence):
        mm = MoodManager()
        await mm.load_state(persistence)  # Should not raise
        assert mm.valence == 0.0
        assert mm.energy == 0.5

    @pytest.mark.asyncio
    async def test_mood_values_clamped_on_load(self, persistence):
        # Inject out-of-range values
        await persistence.save("mood", {"valence": 5.0, "energy": -1.0})
        mm = MoodManager()
        await mm.load_state(persistence)
        assert -1.0 <= mm.valence <= 1.0
        assert 0.0 <= mm.energy <= 1.0


class TestPersonalityPersistence:
    @pytest.mark.asyncio
    async def test_personality_round_trip(self, persistence):
        pe = PersonalityEngine()
        pe.talkativeness = 0.8
        pe.humor = 0.6
        pe.current_role = "PROFESSIONAL"
        await pe.save_state(persistence)

        pe2 = PersonalityEngine()
        await pe2.load_state(persistence)
        assert abs(pe2.talkativeness - 0.8) < 0.001
        assert abs(pe2.humor - 0.6) < 0.001
        assert pe2.current_role == "PROFESSIONAL"

    @pytest.mark.asyncio
    async def test_personality_invalid_role_falls_back(self, persistence):
        await persistence.save("personality", {"current_role": "INVALID_ROLE"})
        pe = PersonalityEngine()
        await pe.load_state(persistence)
        assert pe.current_role == "CASUAL"  # Default fallback

    @pytest.mark.asyncio
    async def test_personality_traits_clamped_on_load(self, persistence):
        await persistence.save("personality", {
            "talkativeness": 99.0, "initiative": -5.0,
            "empathy": 0.5, "humor": 0.4, "formality": 0.5,
            "current_role": "CASUAL"
        })
        pe = PersonalityEngine()
        await pe.load_state(persistence)
        assert 0.0 <= pe.talkativeness <= 1.0
        assert 0.0 <= pe.initiative <= 1.0


class TestIdentityPersistence:
    @pytest.mark.asyncio
    async def test_opinions_round_trip(self, persistence):
        identity = Identity()
        identity.update_opinion("crypto", "позитивно", "DCA works")
        identity.update_opinion("nft", "негативно", "спекуляция")
        await identity.save_state(persistence)

        identity2 = Identity()
        await identity2.load_state(persistence)
        assert identity2.get_opinion("crypto") == "позитивно"
        assert identity2.get_opinion("nft") == "негативно"

    @pytest.mark.asyncio
    async def test_drift_parameters_round_trip(self, persistence):
        identity = Identity()
        identity.drift_parameters["openness"] = 0.8
        identity.drift_parameters["stability"] = 0.2
        await identity.save_state(persistence)

        identity2 = Identity()
        await identity2.load_state(persistence)
        assert abs(identity2.drift_parameters["openness"] - 0.8) < 0.001
        assert abs(identity2.drift_parameters["stability"] - 0.2) < 0.001

    @pytest.mark.asyncio
    async def test_drift_params_clamped_on_load(self, persistence):
        await persistence.save("identity_drift", {"adaptability": 5.0, "stability": -0.5, "openness": 0.5})
        identity = Identity()
        await identity.load_state(persistence)
        for v in identity.drift_parameters.values():
            assert 0.1 <= v <= 1.0

    @pytest.mark.asyncio
    async def test_load_with_no_saved_state_ok(self, persistence):
        identity = Identity()
        await identity.load_state(persistence)  # Should not raise
        assert len(identity.beliefs) > 0
