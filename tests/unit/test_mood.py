"""Unit tests for MoodManager — valence/energy and circadian rhythms."""
import pytest
from src.intelligence.mood import MoodManager, MoodState


@pytest.fixture
def mm():
    return MoodManager()


class TestInitialization:
    def test_default_valence(self, mm):
        assert mm.valence == 0.0

    def test_default_energy(self, mm):
        assert mm.energy == 0.5

    def test_default_not_night_mode(self, mm):
        assert mm.night_mode is False


class TestUpdate:
    def test_positive_emotion_raises_valence(self, mm):
        mm.update(1.0, 5.0)
        assert mm.valence > 0.0

    def test_negative_emotion_lowers_valence(self, mm):
        mm.update(-1.0, -5.0)
        assert mm.valence < 0.0

    def test_valence_clamped_at_1(self, mm):
        for _ in range(20):
            mm.update(1.0, 10.0)
        assert mm.valence <= 1.0

    def test_valence_clamped_at_minus_1(self, mm):
        for _ in range(20):
            mm.update(-1.0, -10.0)
        assert mm.valence >= -1.0

    def test_energy_clamped_at_1(self, mm):
        for _ in range(20):
            mm.update(1.0, 10.0)
        assert mm.energy <= 1.0

    def test_energy_stays_non_negative(self, mm):
        for _ in range(20):
            mm.update(-1.0, -10.0)
        assert mm.energy >= 0.0

    def test_invalid_feedback_handled(self, mm):
        # Should not raise
        mm.update(0.5, "not_a_number")
        assert -1.0 <= mm.valence <= 1.0


class TestApplyDecay:
    def test_positive_valence_decays_toward_zero(self, mm):
        mm.valence = 0.8
        mm.apply_decay()
        assert mm.valence < 0.8

    def test_negative_valence_decays_toward_zero(self, mm):
        mm.valence = -0.8
        mm.apply_decay()
        assert mm.valence > -0.8

    def test_neutral_valence_unchanged(self, mm):
        mm.valence = 0.0
        mm.apply_decay()
        assert mm.valence == 0.0

    def test_energy_decays_toward_0_5(self, mm):
        mm.energy = 0.9
        mm.apply_decay()
        assert mm.energy < 0.9

    def test_low_energy_rises_toward_0_5(self, mm):
        mm.energy = 0.1
        mm.apply_decay()
        assert mm.energy > 0.1


class TestGetState:
    def test_neutral_default(self, mm):
        assert mm.get_state() == MoodState.NEUTRAL

    def test_high_valence_high_energy_excited(self, mm):
        mm.valence = 0.8
        mm.energy = 0.9
        assert mm.get_state() == MoodState.EXCITED

    def test_high_valence_low_energy_joyful(self, mm):
        mm.valence = 0.8
        mm.energy = 0.4
        assert mm.get_state() == MoodState.JOYFUL

    def test_low_valence_high_energy_irritable(self, mm):
        mm.valence = -0.8
        mm.energy = 0.9
        assert mm.get_state() == MoodState.IRRITABLE

    def test_low_valence_low_energy_sad(self, mm):
        mm.valence = -0.8
        mm.energy = 0.2
        assert mm.get_state() == MoodState.SAD

    def test_neutral_valence_very_low_energy_lonely(self, mm):
        mm.valence = 0.1
        mm.energy = 0.1
        assert mm.get_state() == MoodState.LONELY

    def test_sleepy_in_night_mode(self, mm):
        mm.night_mode = True
        mm.circadian_energy = 0.1
        assert mm.get_state() == MoodState.SLEEPY


class TestCircadianRhythms:
    @pytest.mark.parametrize("hour,expected_min,expected_max", [
        (3, 0.2, 0.35),   # Night: low energy
        (7, 0.3, 0.75),   # Morning: rising
        (10, 0.7, 1.0),   # Late morning: high
        (15, 0.85, 1.0),  # Day: peak
        (20, 0.35, 0.75), # Evening: declining
        (23, 0.15, 0.45), # Late night: low
    ])
    def test_circadian_energy_range(self, mm, hour, expected_min, expected_max):
        energy = mm.get_circadian_energy(hour)
        assert expected_min <= energy <= expected_max, f"hour={hour} energy={energy}"

    def test_update_circadian_sets_night_mode(self, mm):
        mm.update_circadian_rhythms(hour=3)
        assert mm.night_mode is True
        assert mm.circadian_energy < 0.5

    def test_update_circadian_clears_night_mode_during_day(self, mm):
        mm.update_circadian_rhythms(hour=14)
        assert mm.night_mode is False

    def test_is_night_returns_bool(self, mm):
        result = mm.is_night_time()
        assert isinstance(result, bool)

    def test_is_sleepy_requires_night_mode(self, mm):
        mm.night_mode = False
        mm.circadian_energy = 0.1
        assert mm.is_sleepy() is False

    def test_is_sleepy_true_in_night_low_energy(self, mm):
        mm.night_mode = True
        mm.circadian_energy = 0.1
        assert mm.is_sleepy() is True


class TestGetDescription:
    def test_returns_string(self, mm):
        desc = mm.get_description()
        assert isinstance(desc, str)
        assert len(desc) > 0

    def test_contains_state_name(self, mm):
        desc = mm.get_description()
        state = mm.get_state()
        assert state.value in desc


class TestGetTiredPhrase:
    def test_empty_outside_night(self, mm):
        mm.night_mode = False
        assert mm.get_tired_phrase() == ""

    def test_returns_string_in_night_mode(self, mm):
        mm.night_mode = True
        phrase = mm.get_tired_phrase()
        assert isinstance(phrase, str)
        assert len(phrase) > 0

    def test_phrase_is_one_of_known_phrases(self, mm):
        mm.night_mode = True
        phrase = mm.get_tired_phrase()
        known_phrases = [
            "Слушай, я уже одним глазом сплю",
            "Ночь на дворе",
            "Ты не в курсе сколько времени",
            "Дружище, сейчас бы в кровать",
            "Утро вечера мудренее",
        ]
        assert any(p in phrase for p in known_phrases)


class TestCircadianDefaultHour:
    def test_get_circadian_energy_no_arg_returns_float(self, mm):
        energy = mm.get_circadian_energy()
        assert isinstance(energy, float)
        assert 0.0 <= energy <= 1.0

    def test_update_circadian_no_arg_runs_without_error(self, mm):
        mm.update_circadian_rhythms()
        assert isinstance(mm.circadian_energy, float)
        assert isinstance(mm.night_mode, bool)


class TestStatePersistence:
    @pytest.mark.asyncio
    async def test_save_state_calls_persistence(self, mm):
        saved = {}

        class MockPersistence:
            async def save(self, key, value):
                saved[key] = value

        await mm.save_state(MockPersistence())
        assert "mood" in saved
        assert "valence" in saved["mood"]
        assert "energy" in saved["mood"]

    @pytest.mark.asyncio
    async def test_load_state_restores_values(self, mm):
        class MockPersistence:
            async def load(self, key):
                return {"valence": 0.6, "energy": 0.8} if key == "mood" else None

        await mm.load_state(MockPersistence())
        assert mm.valence == pytest.approx(0.6)
        assert mm.energy == pytest.approx(0.8)

    @pytest.mark.asyncio
    async def test_load_state_clamps_out_of_range(self, mm):
        class MockPersistence:
            async def load(self, key):
                return {"valence": 5.0, "energy": -2.0} if key == "mood" else None

        await mm.load_state(MockPersistence())
        assert -1.0 <= mm.valence <= 1.0
        assert 0.0 <= mm.energy <= 1.0

    @pytest.mark.asyncio
    async def test_load_state_no_data_keeps_defaults(self, mm):
        class MockPersistence:
            async def load(self, key):
                return None

        await mm.load_state(MockPersistence())
        assert mm.valence == 0.0
        assert mm.energy == 0.5
