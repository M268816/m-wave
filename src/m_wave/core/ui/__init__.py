# Copyright 2026 Merck KGaA, Darmstadt, Germany and/or its affiliates.
# All rights reserved
# Author: Raymond Comeau, MilliporeSigma Data Systems Technician, Jaffrey NH
# This tool was created with the help of AI.

"""
Flet building blocks a WavePack view may reuse. The only part of ``core`` that
imports flet.

    wavepack_view.py   WavePackView, the base class of every WavePack screen
    journal_panel.py   the "Journal" box that shows the journal on screen
    dialogs.py         awaitable message boxes (info, warning, error, yes/no)
    file_row.py        a read-only path field + "Pick file" button
    theme.py           spacing, fonts, accent colours and the section() card
"""
