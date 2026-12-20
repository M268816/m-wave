# Copyright 2026 Merck KGaA, Darmstadt, Germany and/or its affiliates.
# All rights reserved
# Author: Raymond Comeau, MilliporeSigma Data Systems Technician, Jaffrey NH
# This tool was created with the help of AI.

"""
The PDF summary.

    builder.py       PDFReportTemplate (subclass it), the page shell, PdfWriter
    components.py    building blocks: status banner, tables, metric cards,
                     the standard findings table and generated-files table
    styles.py        fonts, colors and sizes (change them here for every report)
    formatting.py    number, date and path text helpers
    error_report.py  the ready-made ERRORED report
"""
