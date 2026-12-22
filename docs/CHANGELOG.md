# Changelog

## Unreleased

- `AGENTS.md` (and a `CLAUDE.md` pointer): a guide for AI assistants that
  help coworkers change the tool: the code map, the rules that must not
  break (Append writes through Excel only), tooling, recipes and pitfalls.

## 2.0.0-rc.2 (21 Dec 2026): security poe setup
- **uv run poe security** should now be used for security checking, removing
  security_checks.bat
- added security-gitleaks to poe
- added release-tasks.md, tracker for 2.0.0 release bug fixes and additions.
- changed append logic to remove mtl-only columns from the required column check on
  CSV columns
- The append verification step failed when it detected different carriage return
  values. Updated append verificaiton step to normalize carriage returns.
- Updated About logo to use the transparent version.
- Updated New Version append to a decimal string to match the MTL ("*.0")
- Added a reviewer signoff on the bottom of the cover pages on the mtl/cmd
  pdf reports.



## 2.0.0-rc.1 (21 Dec 2026): Initial RC fixes
- uv run poe build-exe does not build one-file executables, instead building
  will use the folder option to help with startup times.
- Added a rotating lambda symbol to help communicate the app has not stalled
  when the progress bar is using incremental states.
- Append process for the MTL is now more lienient on the column selection in
  the pi builder csv. It will truncate the CSV columns and align them to the 
  MTL instead of ending the run with an error. The run will still error if the
  pi builder csv is missing MTL columns.
- Fixed a bug that would not update the UI after a new MTL/CMD was selected 
  using the file picker. It looked the the app was doing nothing while it was
  actually running in the background.
- Fixed a bug that could result in the chosen MTL not being used as the document
  for the process if the MTL selection changed during a revision read.
- Changed MTL options layout.
- Updated notification dialog text sizes.
- Theme spacing 8 -> 4
- added main.py so that flet can run a hot reload session. (use in active venv)

## 2.0.0-rc.0 (20 Dec 2026): Compare without Excel

Every READ of an MTL workbook now uses openpyxl on the saved file. Compare no
longer starts a hidden Excel at all. Append still writes its copy through
Excel (xlwings), so the MTL's text boxes and document-control template
elements are kept exactly.

### Changed

- `wavepacks/mtl/operations/workbook.py` (new): `read_table` reads the
  configured Excel table from the file (`data_only`: the values Excel saved).
  Used by Compare, by Append for the starting MTL, and by Append's read-back
  check of the copy Excel wrote.
- `excel.py` is now only for writing the Append copy (its xlwings
  `read_table` was removed).
- The MTL view asks the task runner for Excel set-up (COM) only for Append.
- A table's totals row, if it has one, is no longer read as a data row.

The window is rebuilt with Flet 1.x (Material 3) instead of Tk/ttkbootstrap.
The run logic, reports and PDF are unchanged: no file under
`wavepacks/*/logic.py`, `operations/`, `report.py` or `core/reporting/`
changed.

### Changed

- `shell/` and `core/ui/` rewritten in Flet; each pack's `view.py` rebuilt.
  Cards, outlined fields, a segmented Compare/Append switch, an app bar with
  icon menus, and a light/dark mode with nine accent colours.
- The EventPump is an asyncio task woken by the queue (`EventQueue.set_wake_up`)
  instead of a 50 ms timer, and redraws once per batch of events.
- Dialogs are `async` and queued one at a time; no nested Tk loops.
- `WavePackView` is a plain class with a `build()` method (breaking change
  for WavePack authors, hence 3.0.0). `create_view` receives the Flet page.
- Instructions open in a scrollable dialog instead of the journal.
- The journal colours warnings, errors and questions, keeps the newest 5,000
  lines on screen (journal.log keeps all), and has a Clear button.
- The exe is built with `uv run poe build-exe` (`flet pack`, which bundles the
  Flet client). `wave.spec` is removed.
- Saved theme names from 2.x still load (light/dark kept, accent reset).

### Removed

- ttkbootstrap, `shell/window_geometry.py`, `DebugLog.record_tk_callback_errors`
  (Flet handler errors are logged through `page.on_error`).

A rebuild of the code structure. The MTL/CMD results are the same as 1.4.8
(checked with a golden comparison), except for the bug fixes listed below.

### Structure

- New layout: `core/` (shared, knows no WavePack), `shell/` (the window),
  `wavepacks/<name>/` with `models.py`, `logic.py`, `report.py`, `view.py`.
- `app.py` is the one place that lists the installed WavePacks.
- One event queue between the worker thread and the window replaces four
  polling loops. Pop-ups and questions from a run go through it.
- One background task at a time (`core/task_runner.py`); the revision read
  and Import use it too, so the close guard sees them.
- The run boundary (`run_with_report`) always writes the report folder,
  journal and PDF, and turns an unexpected error into an ERRORED PDF that
  says what the error was.
- One shared `ReportIssue` / `Severity` / `RunStatus` for every WavePack.
- MTL config is read once per run from the bundled file (or an override in
  `user_config/mtl/`), and its SHA-256 is written to the journal.
- New starter WavePack, **CSV Profile**, and `docs/WAVEPACK_PRIMER.md`.
- The Example WavePack is removed; the Tag Document Generator is ported and
  stays developer-only.

### Fixed

- Append crashed on every run in 1.4.8 (CR-059).
- GxP compares ended ERRORED because conforming columns raised an error when
  both tables had the same number of columns but different names (CR-070).
- An unfinished append copy could look finished: it is now written as
  `_INCOMPLETE` and renamed only after the read-back check (CR-065).
- Revision `3.10` became Version `4.1`; versions are whole numbers now (CR-066).
- ERRORED PDFs with no reason (CR-005, CR-016).
- Import: used a hard-coded URL, could wait forever, picked any new workbook,
  and failed on Windows when an earlier import existed (CR-039, CR-068).
- The default theme was a tuple, so a missing preference broke start-up (CR-021).
- Report folder names now remove every character Windows rejects (CR-009).
- Timestamps carry the real UTC offset instead of a literal `Z` (CR-002).
- Text with `<` or `&` could break the PDF.
- The demo video no longer fails when it is missing; the online link is used.
- The rows-without-keys artifact was overwritten for the second table.

### Tooling

- `uv run poe check` now runs Ruff, Pyright (with `pandas-stubs`) and pytest.
- 72 tests that need neither Excel nor a display, including architecture
  rules (`tests/test_architecture.py`).
- `wave.spec` finds every module automatically and bundles the package
  version for the About box.
