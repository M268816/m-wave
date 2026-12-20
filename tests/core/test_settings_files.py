"""Preferences and JSON files."""

from m_wave.core.json_files import JsonFileError, read_json_object, write_json_atomic
from m_wave.core.preferences import PreferencesStore, UserPreferences


def test_preferences_round_trip(tmp_path):
    store = PreferencesStore(tmp_path / "prefs.json")
    store.save(
        UserPreferences(
            theme="nord-dark", show_timestamps=True, show_message_types=False
        )
    )
    loaded = store.load()
    assert loaded == UserPreferences("nord-dark", True, False)
    assert store.load_problem is None


def test_broken_preferences_fall_back_to_defaults(tmp_path):
    path = tmp_path / "prefs.json"
    path.write_text("{ not json", encoding="utf-8")
    store = PreferencesStore(path)
    assert store.load() == UserPreferences()
    assert store.load_problem is not None


def test_json_write_is_atomic_and_readable(tmp_path):
    path = tmp_path / "data.json"
    write_json_atomic(path, {"a": 1})
    assert read_json_object(path) == {"a": 1}
    assert not list(tmp_path.glob("*.tmp"))


def test_reading_a_json_list_is_refused(tmp_path):
    path = tmp_path / "list.json"
    path.write_text("[1, 2]", encoding="utf-8")
    try:
        read_json_object(path)
    except JsonFileError:
        pass
    else:
        raise AssertionError("a JSON list is not an object")
