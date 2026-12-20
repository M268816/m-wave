# Copyright 2026 Merck KGaA, Darmstadt, Germany and/or its affiliates.
# All rights reserved
# Author: Raymond Comeau, MilliporeSigma Data Systems Technician, Jaffrey NH
# This tool was created with the help of AI.

"""
The shared core of M-WAVE. Everything here is used by the shell (the main
window) and by every WavePack, and none of it knows any WavePack exists.

    app_info.py      who is running, which version, how timestamps look
    paths.py         where bundled files are read from and reports are written to
    json_files.py    read and safely write JSON files
    preferences.py   the user's saved settings (theme, journal display options)
    debug_log.py     the developer log, with the run ID on every line
    events.py        the messages a worker thread sends to the screen
    notifier.py      pop-ups, questions and progress, sent as events
    task_runner.py   runs one job at a time on a worker thread
    wavepack.py      how a WavePack describes itself to the launcher
    reporting/       journal, artifacts, PDF summary and the report folder
    ui/              Flet building blocks a WavePack view may reuse

Rule: only ``core/ui`` may import flet. Everything else in
``core`` runs in tests without a display.
"""
