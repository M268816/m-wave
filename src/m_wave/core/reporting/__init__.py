# Copyright 2026 Merck KGaA, Darmstadt, Germany and/or its affiliates.
# All rights reserved
# Author: Raymond Comeau, MilliporeSigma Data Systems Technician, Jaffrey NH
# This tool was created with the help of AI.

"""
Reporting: everything a run leaves behind for reviewers.

    reporter.py     Reporter, the one object WavePack logic writes to
    report_run.py   run_with_report(), the boundary around every run
    journal.py      the technical journal (journal.log + the screen)
    artifacts.py    evidence files in the report's artifacts/ folder
    issues.py       ReportIssue, Severity and RunStopped
    status.py       RunStatus (PASS / FAIL / ERRORED)
    pdf/            the PDF summary for non-technical reviewers
"""
