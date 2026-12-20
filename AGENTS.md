# AGENTS.md: guide for AI assistants working on M-WAVE

This file is for AI coding assistants (Claude, Copilot, ChatGPT, Cursor and
others) helping someone change or extend M-WAVE. Read it before you change
any code. People are welcome to read it too.

If anything here conflicts with what the person you are helping asks, ask
them before you go ahead. Many of these rules exist for document-control and
validation reasons that the code alone does not show.

---

## 1. What M-WAVE is, and why care is needed

M-WAVE (Workbook Automation & Verification Engine) is a Windows desktop app
used at MilliporeSigma, Jaffrey NH. It checks and updates **MTL/CMD Excel
workbooks** (Master Tag List / Master Data Context) against **PI Builder CSV
exports**, and produces a **review package** for every run: `summary.pdf`,
`journal.log`, and CSV artifacts.

- **The outputs back validation records (GxP).** A changed PDF layout, report
  name, status rule or compare/append behaviour can affect regulated
  documentation. Treat such changes as deliberate, reviewed decisions, never
  as side effects of a cleanup.
- **Only the MTL/CMD Comparison WavePack is validated.** The Tag Document
  Generator and CSV Profile packs are developer-only (hidden unless
  `M_WAVE_DEV_PACKS=1`).
- **The MTL workbook is a controlled document.** It contains text boxes,
  shapes and template elements required for document control. See rule 3.1.

Version: see `pyproject.toml` (the app reads it from there). History:
`CHANGELOG.md`. Longer docs: `README.md`, `docs/ARCHITECTURE.md`,
`docs/WAVEPACK_PRIMER.md`.

---

## 2. Map of the code

```
src/m_wave/
  app.py              composition root: INSTALLED_WAVEPACKS, main() -> ft.run(...)
  core/               shared; knows no WavePack and no screen toolkit (except core/ui)
    events.py         EventQueue + event types: the ONLY worker -> screen channel
    notifier.py       progress / pop-ups / yes-no questions from a worker thread
    task_runner.py    one background task at a time (+ Excel COM set-up when asked)
    wavepack.py       WavePackInfo, WavePackServices, WavePackRegistry
    paths.py          AppPaths: every folder, from source and as the exe
    preferences.py    saved theme and journal options
    debug_log.py      developer log with a run-ID column
    reporting/        Reporter, Journal, Artifacts, PDF builder, run boundary
    ui/               Flet building blocks: WavePackView, Dialogs, JournalPanel,
                      FilePickerRow, theme
  shell/              Flet window: MainWindow (app bar, close guard), EventPump,
                      launcher, About
  wavepacks/<pack>/   models.py (request data), logic.py (the work),
                      report.py (PDF), view.py (screen), __init__.py (WAVEPACK)
    mtl/operations/   one module per MTL step; workbook.py reads .xlsx,
                      excel.py writes the Append copy through Excel
tests/                pytest; no display, Excel or Windows needed
setup/                setup.bat / run.bat, build_exe.py (flet pack)
```

**UI toolkit:** Flet 1.x (Flutter, Material 3), since 3.0.0. Tk/ttkbootstrap
are gone. Do not suggest Tk code or reintroduce tkinter.

---

## 3. Rules you must not break

### 3.1 Excel: read with openpyxl, write the Append copy with Excel

| Job | Tool | Where |
|---|---|---|
| Read an MTL table (Compare, Append input, Append read-back) | openpyxl, `data_only=True` | `mtl/operations/workbook.py` (`read_table`) |
| Read the revision number | openpyxl | `mtl/operations/inputs.py` (`read_last_revision`) |
| **Write the Append copy** | **xlwings (real Excel)** | `mtl/operations/excel.py`, used by `append.py` |

**Never write an MTL workbook with openpyxl, pandas, or any library other
than Excel itself.** These libraries rebuild the file when they save and
silently drop text boxes, shapes and form controls, which are
document-control elements. This was tried and rejected in December 2026
(tests passed, the document was damaged). Writing goes through Excel, and the
TaskRunner is started with `uses_excel=True` so COM is set up on the worker
thread. Reading with openpyxl is fine and preferred, because reading never
changes the file.

### 3.2 Append safety rules (`mtl/operations/append.py`)

These were agreed deliberately. Do not relax them without the owner's
explicit approval:

1. No filters: Append uses the whole table and the whole CSV.
2. No silent drops: every CSV row is rejected, inserted, updated or
   unchanged, and every MTL row is kept. If the counts do not add up, nothing
   is written.
3. The MTL defines the columns: unknown CSV columns, missing keys, duplicate
   keys or a missing `Version` column stop the run before writing.
4. Only changed cells are written. A blank CSV cell clears the MTL value, and
   every cleared value is listed in `cleared_values.csv`.
5. Version = MTL revision + 1 for inserted and changed records. The revision
   must be a whole number and must match the one shown on screen.
6. Write to a **copy** (`_INCOMPLETE.xlsx`), re-open it, compare every cell
   with the plan, then rename it to `_appended.xlsx`, or to
   `_UNVERIFIED_DO_NOT_USE.xlsx` if anything differs. **The original MTL is
   never written.**

### 3.3 Architecture rules (enforced by `tests/test_architecture.py`)

- Only `shell/`, `core/ui/`, each pack's `view.py`, and `app.py` may import
  `flet`. Nothing may import `tkinter` or `ttkbootstrap`.
- WavePacks never import each other, `m_wave.shell`, or `m_wave.app`.
- `core/` never imports a WavePack, the shell or `app.py`.
- Logic modules must load without any GUI toolkit.

If a change needs to break one of these, the design is wrong. Find another
way, or ask.

### 3.4 Threads and the screen

- Every Flet handler, sync or `async def`, runs on **one asyncio event
  loop**. A slow handler freezes the window. Slow work (pandas, files, Excel)
  must go through `WavePackView.start_report_run(...)` or
  `start_background_task(...)`, which run it on the TaskRunner's worker
  thread.
- **A worker thread never touches a Flet control.** It reports through
  `reporter.journal`, `reporter.notifier.progress/info/warning/error/ask`.
  These become events on the `EventQueue`, and the `EventPump` shows them.
- `notifier.ask()` blocks the worker until the user answers. Never call it on
  the event loop (it raises). In a view, use `await self.dialogs.ask(...)`.
- Dialogs are `async` and queued one at a time (`core/ui/dialogs.py`). From
  non-async code use `self.dialogs.show_soon(level, text, title)`.

### 3.5 Errors and reporting

- Logic raises `RunStopped(check, detail)` when a run cannot continue for a
  reason the user can fix. Catch it once at the top of the logic function and
  record `stop.issue`.
- **Do not catch broad `Exception` in logic** to hide failures or return
  empty tables. The run boundary (`core/reporting/report_run.py`) turns
  unexpected errors into an ERRORED PDF with the error text. Hidden errors
  caused real bugs in 1.4.x.
- Findings are `ReportIssue(check, detail, severity)`. Status is `RunStatus`
  (PASS / FAIL / ERRORED / NONE).
- Logic never shows the final result itself; the view shows one result
  dialog when the run ends.
- Log with lazy arguments: `debug.info("Loaded %s rows", count)`, not
  f-strings.

### 3.6 Things that need the owner's approval

Ask before you change any of these:

- PDF layout or wording, report folder and file naming, `RunStatus` rules
- Compare or Append behaviour, including how values are normalised or compared
- `assets/configurations/mtl_config.json` (worksheets, table IDs, keys, sort
  rules, security matrix)
- Moving a developer-only pack to validated, or the reverse
- Adding a runtime dependency

Known open decisions (do not "fix" these on your own): one-sided records make
Compare ERRORED rather than FAIL (tracker CR-038); a duplicate-key check in
Compare; PDF sign-off/provenance; a Cancel button during runs.

---

## 4. Tooling

Windows, PowerShell, Python 3.11+, [uv](https://docs.astral.sh/uv/).

```powershell
$env:UV_LINK_MODE = "copy"        # OneDrive-safe
uv sync --locked --all-groups     # install (or setup\setup.bat)
uv run python -m m_wave           # run (or setup\run.bat)
$env:M_WAVE_DEV_PACKS = "1"       # also show developer-only packs

uv run poe check                  # Ruff lint + format check, Pyright, pytest. Must pass.
uv run poe test                   # tests only
uv run poe security               # pip-audit + Bandit
uv run poe build-exe              # dist\m-wave.exe via flet pack (bundles the Flet client)
```

- Change dependencies with `uv add` / `uv remove` / `uv lock --upgrade-package
  NAME`, and commit `uv.lock`. `uv pip install` is undone by the next `uv run`.
- Pyright is part of `check` because it finds attribute errors Ruff cannot
  (it found three crashers in 1.4.8).
- The first run from source downloads the Flet desktop client from GitHub
  into `%USERPROFILE%\.flet\client`. A company network may block it; set
  `FLET_CLIENT_URL` to an internal copy, or use the packaged exe.
- Writable folders (`reports/`, `logs/`, `user_prefs/`, `user_config/`) are in
  `generated/` from source and next to the exe when packaged (`core/paths.py`).

---

## 5. Recipes

### Add a WavePack

Follow `docs/WAVEPACK_PRIMER.md`. In short:

1. Copy `src/m_wave/wavepacks/csv_profile/` to a new folder.
2. `models.py`: a frozen request dataclass. No flet.
3. `logic.py`: `run_x(reporter, request) -> PDFReportTemplate`. No flet, no
   pop-ups, no `print`. Use `reporter.journal`, `reporter.artifacts`,
   `reporter.notifier`.
4. `report.py`: subclass `PDFReportTemplate` and build it from the shared
   components in `core/reporting/pdf/components.py`.
5. `view.py`: subclass `WavePackView` and implement `build()`. Use
   `FilePickerRow`, `section(...)`, `self.journal_panel.control` and
   `self.run_bar(...)`, set `self.run_buttons`, and call
   `self.start_report_run(...)` from an `async def` click handler.
6. `__init__.py`: `WAVEPACK = WavePackInfo(..., developer_only=True)` with a
   `_create_view(page, services)` that imports the view lazily.
7. Add it to `INSTALLED_WAVEPACKS` in `app.py`. Add tests for the logic.

### Change the MTL rules

Edit `assets/configurations/mtl_config.json` only with the owner's approval.
To try a change without a rebuild, put an edited copy in
`user_config/mtl/mtl_config.json`. The journal records which file was used
and its SHA-256.

### Change the screen

Change only `view.py`, `core/ui/` or `shell/`. Flet notes:

- Controls are dataclasses; set `.value`, `.disabled` and so on. Flet redraws
  after each handler, and the EventPump redraws after each batch of events.
  You rarely need `update()`.
- Type event handlers with the control's declared event type, for example
  `ft.Event[ft.Button]` for a `FilledButton` (Pyright treats it as invariant).
- `ft.FilePicker()` is a service: create it inside a handler and `await
  picker.pick_files(...)`.
- Check APIs against the installed Flet version (`flet.__version__`); Flet
  changed a lot between 0.x and 1.x, and older examples online are often wrong.

---

## 6. Testing expectations

- Every behaviour change comes with a test. Logic is tested with the
  `reporter` fixture (`tests/conftest.py`) and small synthetic frames
  (`tests/mtl/sample_tables.py`). **Never commit real MTL data.**
- Workbook reading is tested on real `.xlsx` files built in `tmp_path`
  (`tests/mtl/test_workbook.py`).
- The Excel write cannot run in CI; tests replace `AppendRun._write_table`
  with a stand-in. Anything that changes `excel.py` must be checked by hand on
  Windows with Excel: one Import, one Compare and one Append on known inputs
  (the README release checklist).
- Watch for a known openpyxl trap: `sheet.cell(r, c, None)` does NOT clear a
  cell; assign `.value = None`.

---

## 7. Working agreements

- **Do not push** to GitHub or GitLab, or open merge requests, unless the
  person explicitly asks. Changes are often handed over as local branches,
  `.bundle`, `.patch` or `.zip` files.
- Keep changes small and reviewable. Keep PDF, report-naming and
  compare/append changes in separate commits from refactors.
- The owner prefers verbose, well-named, uncomplicated code and
  plain-language docs. Explain the "why" in comments where a rule exists for
  validation or document-control reasons.
- Update `README.md`, `CHANGELOG.md` and the docs when structure, outputs or
  configuration change.
- Keep the file header (copyright, author, "created with the help of AI") on
  new source files.
- AI usage is cost-sensitive. Prefer focused changes over sweeping rewrites,
  and don't regenerate files that don't need to change.
