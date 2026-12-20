# Copyright 2026 Merck KGaA, Darmstadt, Germany and/or its affiliates.
# All rights reserved
# Author: Raymond Comeau, MilliporeSigma Data Systems Technician, Jaffrey NH
# This tool was created with the help of AI.

"""
M-WAVE: Workbook Automation & Verification Engine.

    app.py       the composition root: which WavePacks ship, and main()
    shell/       the main window, launcher and event pump (owns all widgets)
    core/        shared services every WavePack uses; knows no WavePack
    wavepacks/   one folder per WavePack; each depends only on core
"""
