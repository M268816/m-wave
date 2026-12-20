"""Saved theme names, including the ones the Tk versions wrote."""

import pytest

from m_wave.core.preferences import DEFAULT_THEME
from m_wave.core.ui.theme import DEFAULT_ACCENT, ThemeChoice, parse_theme


@pytest.mark.parametrize(
    ("saved", "expected"),
    [
        ("teal-dark", ThemeChoice("teal", "dark")),
        ("deep-orange-light", ThemeChoice("deep-orange", "light")),
        ("nord-dark", ThemeChoice(DEFAULT_ACCENT, "dark")),  # old ttkbootstrap name
        ("bootstrap-light", ThemeChoice(DEFAULT_ACCENT, "light")),
        ("blue", ThemeChoice("blue", "light")),
        ("", parse_theme(DEFAULT_THEME)),
        (None, parse_theme(DEFAULT_THEME)),
    ],
)
def test_parse_theme(saved, expected):
    assert parse_theme(saved) == expected


def test_choice_round_trips_through_the_preference_text():
    choice = ThemeChoice("pink", "dark")
    assert parse_theme(choice.preference_text) == choice
