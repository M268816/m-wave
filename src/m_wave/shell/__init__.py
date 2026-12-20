# Copyright 2026 Merck KGaA, Darmstadt, Germany and/or its affiliates.
# All rights reserved
# Author: Raymond Comeau, MilliporeSigma Data Systems Technician, Jaffrey NH
# This tool was created with the help of AI.

"""
The shell: the Flet window that sits on top of everything.

    main_window.py     MainWindow: app bar menus, theme, which view is showing,
                       close guard
    event_pump.py      EventPump: moves worker events onto the screen
    launcher_view.py   the WavePack chooser shown at start-up
    about_dialog.py    Help > About

The shell owns the page and every dialog. WavePacks only fill in the screen
the shell gives them.
"""
