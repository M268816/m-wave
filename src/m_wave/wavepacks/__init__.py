# Copyright 2026 Merck KGaA, Darmstadt, Germany and/or its affiliates.
# All rights reserved
# Author: Raymond Comeau, MilliporeSigma Data Systems Technician, Jaffrey NH
# This tool was created with the help of AI.

"""
WavePacks. Each folder is one self-contained tool:

    mtl/           Master Tag List processor (validated)
    tag_doc_gen/   Tag Document Generator (developer only)
    csv_profile/   the small starter example used in docs/WAVEPACK_PRIMER.md

Rules: a WavePack imports from ``m_wave.core`` only, never from another
WavePack or from ``m_wave.shell``. Its logic never imports tkinter.
"""
