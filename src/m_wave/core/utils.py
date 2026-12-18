# Copyright 2026 Merck KGaA, Darmstadt, Germany and/or its affiliates.
# All rights reserved
# Author: Raymond Comeau, MilliporeSigma Data Systems Technician, Jaffrey NH
# This tool was created with the help of AI.

# stdlib
import json
import os
import tempfile
import tkinter as tk
import warnings
from pathlib import Path
from tkinter import font
from typing import Any

# third party
import ttkbootstrap as tkb

# local
from m_wave.core.config.paths import PATHS

# SIMPLE CONSTANTS
H1 = ("Verdana", 20, font.BOLD)
H2 = ("Verdana", 16, font.NORMAL)
H3 = ("Verdana", 14, font.NORMAL)
H4 = ("Verdana", 12, font.NORMAL)
FONT = ("Verdana", 10, font.NORMAL)
FONT_SMALL = ("Verdana", 8, font.NORMAL)
FONT_SMALLER = ("Verdana", 7, font.NORMAL)
_MONO = "Consolas"
FONT_MONO = (_MONO, 10, font.NORMAL)
FONT_MONO_SMALL = (_MONO, 8, font.NORMAL)
FONT_MONO_SMALLER = (_MONO, 7, font.NORMAL)
FONT_MONO_BIG = (_MONO, 12, font.NORMAL)
FONT_MONO_BIGGER = (_MONO, 14, font.NORMAL)

PAD_X = 4
PAD_Y = 4
PAD = 4

LOG_FORMAT = "%(asctime)s:%(levelname)s:%(filename)s:%(name)s::%(message)s"

DATETIME_FORMAT = "%Y-%m-%dT%H_%M_%SZ"
DATETIME_FORMAT_MERCK = "%d-%b-%Y %H:%M:%S"


# CUSTOM ERROR TYPES


class ConfigFileError(RuntimeError):
    """A configuration file could not be read or written."""


# COMPUTED CONSTANTS
def get_user_prefs_path() -> Path:
    """
    Returns the user preferences path. If the generated user preferences do not
    exist, create them form the default assets first.
    """
    user_prefs_path = PATHS.user_preferences_path
    default_prefs_path = PATHS.user_preferences_template_path

    if user_prefs_path.exists():
        return user_prefs_path

    if not default_prefs_path.exists():
        warnings.warn(
            f"Default user preferences template not found at: {default_prefs_path}. "
            f"User preferences could not be initialized at : {user_prefs_path}",
            RuntimeWarning,
            stacklevel=2,
        )
        return user_prefs_path

    try:
        PATHS.user_preferences_dir.mkdir(parents=True, exist_ok=True)

        default_prefs = load_configs(default_prefs_path)
        save_configs(user_prefs_path, default_prefs)

        return user_prefs_path

    except Exception as e:
        warnings.warn(
            f"Could not create user preferences at: {user_prefs_path}. "
            f"Using defaults for this session. Error: {e}",
            RuntimeWarning,
            stacklevel=2,
        )
        return user_prefs_path


# UTILS
def get_window_scale_factor(
    window: tkb.Window,
    base_height: int = 1080,
) -> float:
    """
    Returns a scaled factor to the active screen height based on a 1080p baseline.
    """
    window.update_idletasks()
    screen_height = window.winfo_screenheight()
    scale_factor = screen_height / base_height
    return scale_factor


def _get_scaled_geometry(
    window: tkb.Window,
    width: int,
    height: int,
    base_height: int,
) -> tuple[int, int]:
    """
    Returns a scaled width and height to the active screen based on a 1080p baseline.
    """
    scale_factor = get_window_scale_factor(window=window, base_height=base_height)
    scaled_width = int(width * scale_factor)
    scaled_height = int(height * scale_factor)
    return scaled_width, scaled_height


def _find_screen_center(root, width, height):
    """
    Center the window on the screen
    ``root.geometry(find_screen_center(root, width, height)``
    """
    screen_width = root.winfo_screenwidth()
    screen_height = root.winfo_screenheight()
    x = int((screen_width / 2) - (width / 2))
    y = int((screen_height / 2) - (height / 2))

    return f"{width}x{height}+{x}+{y}"


def _find_geometry_center(root, parent_height, parent_width, height, width):
    """
    Center a widget on parent geometry.
    """
    x = int((parent_width / 2) - (width / 2))
    y = int((parent_height / 2) - (height / 2))

    return f"{width}x{height}+{x}+{y}"


def apply_scaled_geometry(
    window: tkb.Window,
    width: int,
    height: int,
    base_height: int = 1080,
    delay: int = 500,
) -> None:
    """
    Apply a deferred scaled window geometry to for the active monitor.
    """
    scaled_w, scaled_h = _get_scaled_geometry(window, width, height, base_height)
    window.after(
        delay,
        lambda: window.geometry(
            _find_screen_center(window, scaled_w, scaled_h),
        ),
    )


def create_geometry_display(
    window: tkb.Window,
    parent_frame: tkb.Frame,
    width: int,
    height: int,
    base_height=1080,
):
    """
    Creates a widget that will display the current window dimensions for debugging.
    """
    frame = tkb.Frame(parent_frame, padding=PAD)
    frame.pack(side="top", fill="x", expand=True, padx=PAD_X, pady=PAD_Y)

    s_width, s_height = _get_scaled_geometry(window, width, height, base_height)

    target_label = tkb.Label(
        frame, font=H2, text=f"Target {width}x{height} | Scaled: {s_width}x{s_height}"
    )
    target_label.pack(side="left")

    live_var = tkb.StringVar(value="Live: ...")
    live_label = tkb.Label(frame, font=H2, textvariable=live_var)
    live_label.pack(side="left")

    def _update_live(event: tk.Event) -> None:
        if event.widget is window:
            live_var.set(f"Live: {event.width}x{event.height}")

    window.bind("<Configure>", _update_live, add="+")


def load_configs(config_path: Path) -> dict:
    """
    Load a configuration for user options of a WavePack. Usually used in the
    root/AppWindow. Returns a dict of settings.
    """
    path = Path(config_path)

    try:
        with path.open("r", encoding="utf-8") as file:
            config = json.load(file)
    except (OSError, json.JSONDecodeError):
        raise ConfigFileError(f"Could not load configuration from {path}.")

    if not isinstance(config, dict):
        raise ConfigFileError(f"Configuration at {path}, must contain a JSON object.")

    return config


def save_configs(config_path: Path, config: dict[str, Any]) -> None:
    """
    Write a JSON config safely, replacing the original only after success
    """
    path = Path(config_path)
    temp_path: Path | None = None

    try:
        path.parent.mkdir(parents=True, exist_ok=True)

        # Keep a temp file beside the target so os.replace stays on
        # the same filesystem
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=path.parent,
            prefix=f".{path.name}.",
            suffix=".tmp",
            delete=False,
        ) as file:
            temp_path = Path(file.name)
            json.dump(config, file, indent=2, ensure_ascii=False)
            file.write("\n")
            file.flush()
            os.fsync(file.fileno())

        # Replace the target only after the complete JSON has been written.
        os.replace(temp_path, path)

    except (OSError, TypeError, ValueError):
        if temp_path is not None:
            try:
                temp_path.unlink(missing_ok=True)
            except OSError:
                pass
        raise ConfigFileError(f"Could not save configuration to {path}.")


def set_config_value(
    config_path: Path,
    config_variable: dict,
    key: str,
    value: Any,
) -> bool:
    """
    Write a single user configuration through a dict key.
    Returns True if the value was written. Raises runtime error if it fails.
    Warning: will mutate the given config_variable with new data.
    """
    config = load_configs(config_path)
    config[key] = value

    # The in-memory state changes only if the disk write succeeds.
    save_configs(config_path, config)

    config_variable.clear()
    config_variable.update(config)
    return True
