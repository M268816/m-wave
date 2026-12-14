# M-WAVE

**Workbook Automation & Verification Engine** · v1.4.6 · Windows · Python 3.11+

M-WAVE is a Windows desktop app that checks and updates **Master Tag List / Master Data Context (MTL/CMD) Excel workbooks** against **PI Builder CSV exports**. Every run produces a review package: a PDF summary for non-technical reviewers, a technical journal, and CSV artifacts that support every result.

> **Validated scope:** Only the **MTL/CMD WavePack** is approved for official validation work. Other WavePacks, including Example and anything in `quarantine/`, are for development only. Do not use them for validation protocols.

---

## Contents

1. [What it does](#what-it-does)
2. [Using M-WAVE](#using-m-wave)
3. [Run outputs](#run-outputs)
4. [Where files live](#where-files-live)
5. [Configuration](#configuration)
6. [Architecture](#architecture)
7. [Development setup](#development-setup)
8. [Building the executable](#building-the-executable)
9. [Adding a WavePack](#adding-a-wavepack)
10. [Troubleshooting](#troubleshooting)
11. [Known limitations and roadmap](#known-limitations-and-roadmap)
12. [Contributing](#contributing)

---

## What it does

| Operation | Purpose | Changes the original MTL? |
|---|---|---|
| **Compare** | Compares a PI Builder CSV with a named MTL/CMD table: shape, per-record values, and parsed security strings. Reports PASS / FAIL / ERRORED. | No |
| **Append (upsert)** | Inserts new records and updates changed records from the CSV. Writes the result to a **copy** of the MTL in the report folder, then re-opens the copy and reads it back to prove the write. | **No.** The copy is the only output. |
| **Import (download)** | Downloads the current effective MTL document from Mango and selects it for the session. | No |

### Append rules

These are the design rules in `extensions/mtl/function/append.py`:

1. **No filters.** Append uses the whole table and the whole CSV. If you enter a filter, Append ignores it and logs a warning.
2. **No silent drops.** Every CSV row lands in exactly one bucket: rejected, inserted, updated or unchanged. Every MTL row is kept. If the counts don't add up, nothing is written.
3. **The MTL defines the schema.** Unknown CSV columns, missing key columns, duplicate keys or a missing `Version` column stop the run before anything is written.
4. **Column-scoped updates.** Only columns that appear in the CSV are written. A blank CSV cell clears the MTL value, and every cleared value is listed in `cleared_values.csv`.
5. **Version.** Inserted and changed records get the current MTL version + 1. Unchanged records keep their Version.
6. **Full sort.** The finished table is sorted with the normal MTL sort rules.
7. **Write to a copy, then prove it.** The run passes only if the read-back matches.

---

## Using M-WAVE

> **Before you start:** close every MTL/CMD workbook in Excel. M-WAVE drives Excel through `xlwings`.

1. Start `M-WAVE.exe`. The **WavePack Launcher** opens.
2. Pick **MTL/CMD Processor**. Your choice is locked for the session. To switch WavePacks, restart the app.
3. Select the inputs:
   - **MTL/CMD workbook** (`.xlsx`), or click **Import** to download the current effective MTL.
   - **PI Builder export** (`.csv`, UTF-8 recommended).
4. Choose the target **table**. The list comes from `mtl_config.json`.
5. *(Compare only, optional)* Enter a **filter**.
6. Pick **Compare** or **Append** and start the run.
7. Review the run's report folder (see [Run outputs](#run-outputs)). The PDF opens the review and the journal and artifacts support it.

### Rules while running

- Don't change configuration or report options during a run. M-WAVE rejects the change and restores the previous value.
- Don't close M-WAVE during a run. You'll be warned, and any work in progress is lost (see [Known limitations](#known-limitations-and-roadmap)).
- Don't put a `Version` column in an Append CSV. M-WAVE manages Version itself.

### Menus

| Menu | Item | Effect |
|---|---|---|
| File | Exit | Closes the app. Asks first if a session is active. |
| Report Options | Report Timestamps / Message Types | Shows or hides timestamps and INFO/ERROR prefixes in the on-screen output. |
| Themes | *(list)* | Changes the UI theme. The choice is saved to user preferences. |
| Help | MTL/CMD Instructions | Shows the bundled instructions and opens reference links. |
| Help | About | Shows version, copyright and author. |

---

## Run outputs

Each run creates its own folder under `reports/`:

```
reports/
  <TIMESTAMP>_<report name>/
    summary.pdf        # non-technical summary: status, issues, differences
    journal.log        # technical journal: every step, count and decision
    artifacts/         # evidence files a technical reviewer can open
```

| Part | Audience | Contents |
|---|---|---|
| `summary.pdf` | QA / non-technical reviewer | Run ID, user, start time, inputs, status (PASS / FAIL / ERRORED), issues, column and security difference summaries |
| `journal.log` | Technical reviewer | Step-by-step record of the run, including formatting, conforming, filtering, sorting and per-record results (truncated after 256 records; see the CSVs for the full list) |
| `artifacts/` | Technical reviewer | Before/after snapshots of each input, comparison CSVs, rows found on only one side, `cleared_values.csv` and the updated MTL copy (Append only) |

> The report folder name is currently built from the table and filter. A naming scheme that doesn't depend on the filter is planned (see the roadmap).

---

## Where files live

Paths are resolved by `core/paths.py` (`AppPaths`), so the same code works from source and from the packaged exe.

| Kind | From source | Packaged `.exe` |
|---|---|---|
| Bundled, read-only (`assets/`: configs, images, instructions) | `src/m_wave/assets/` | PyInstaller extraction folder (`sys._MEIPASS`) |
| Generated, writable (`reports/`, `logs/`, user preferences, user config) | `generated/` at the project root | Next to the `.exe` |
| External extras (large files such as the MTL demo video) | `extras/` | `extras/` next to the `.exe`, shipped in the zip distribution |

Logs, reports and preferences never go into the temporary extraction folder.

**Developer log:** `logs/<TIMESTAMP>_debug.log`, one file per launch. It contains every journal line, every pop-up and question, and uncaught exceptions from the main thread, worker threads and Tk callbacks, each with file, function and line number. **Attach this file to bug reports.**

---

## Configuration

### MTL config

- **Bundled template:** `src/m_wave/assets/configurations/mtl_config.json`
- **Working copy:** `<generated>/user_config/mtl-cmd_processor/configurations/mtl_config.json`

The working copy is created from the template on first run. It defines:

- the compatible `mtl_version`
- worksheet → `table_id` → table type mappings, and whether each table supports compare
- per-table rules: `index_keys` (composite match keys), filter columns or key-based filtering, object-type ordering, sort order and direction
- formatting rules: numeric columns, Classic GxP columns that are added when missing, and the canonical security-string order

> ⚠️ The working copy is **not refreshed on upgrade**. After installing a new version with config changes, delete the working copy so the new template is copied in. A fix is tracked as CR-034.

### User preferences

`user_preferences.json` in the generated user-preferences folder stores the theme and the report display options (`use_timestamps`, `use_msg_types`). It is created from the bundled default, updated from the menus, and recreated if it's deleted or corrupt.

---

## Architecture

```mermaid
flowchart TD
    main["__main__.py<br/>DebugLog.setup, App"] --> app["core/gui.py App<br/>window, menus, WavePack registry"]
    app --> launcher["launcher/gui.py<br/>WavePack selection"]
    app --> wpgui["extensions/mtl/gui.py<br/>MTL WavePack GUI"]
    wpgui --> ctrl["extensions/mtl/controller.py<br/>MTLController: worker thread, UI state"]
    ctrl --> proc["extensions/mtl/processor.py<br/>MTLProcessor: runs the workflow"]
    proc --> ops["function/: extract, compare, append, security<br/>format/: formatting, sorting"]
    ctrl --> rep["core/reporting/reporter.py<br/>Reporter"]
    proc --> rep
    rep --> parts["DebugLog · Journal · Artifacts · PdfReport · Notifier"]
    ctrl -. "UICall via gui_dispatcher" .-> app
```

**Key ideas**

- **WavePacks are plug-ins.** Each one has a GUI frame (`core/wavepacks/gui_frame.py`), a controller (`core/wavepacks/controller.py`) and its own processing code.
- **Runs happen on a worker thread.** The controller starts the run. All UI updates go back to the Tk main thread through `core/gui_dispatcher.py`, and pop-ups go through a FIFO modal queue so dialogs never overlap.
- **One `Reporter` per WavePack.** It starts and finishes each run and owns its five parts:

  | Part | Role |
  |---|---|
  | `debug` (DebugLog) | Developer detail |
  | `journal` (Journal) | Technical record of the run |
  | `artifacts` (Artifacts) | Evidence files |
  | `pdf` (PdfReport) | Non-technical summary |
  | `notifier` (Notifier) | Pop-ups and questions for the user |
  | `report` (ReportRequest) | Name, ID, folder and start time of the run |

  ```python
  reporter.start_report("Example Comparison")
  try:
      pdf_template = processor.run(request)   # writes journal and artifacts
      reporter.finish_report(pdf_template)    # saves the PDF, closes the journal
  except Exception as error:
      reporter.finish_report_with_error(error)  # ERRORED PDF; traceback goes to DebugLog
  ```

### Source layout

```
m-wave/
├── pyproject.toml            # metadata, dependencies, dev group
├── requirements.txt          # legacy install list (being replaced by uv.lock)
├── wave.spec                 # PyInstaller spec
├── setup/                    # setup.bat / run.bat (plus .sh variants)
├── security_checks/          # security_check.bat (bandit, pip-audit, gitleaks)
├── quarantine/               # parked, unsupported WavePacks (not built)
└── src/m_wave/
    ├── __main__.py           # entry point
    ├── assets/               # configurations/, images/, instruction_files/
    ├── core/
    │   ├── gui.py            # App: root window, menus, WavePack registry
    │   ├── context.py        # AppContext: shared runtime state
    │   ├── gui_dispatcher.py # worker → main-thread UI calls
    │   ├── gui_events.py
    │   ├── paths.py          # AppPaths (PyInstaller-aware)
    │   ├── utils.py          # fonts, layout, JSON config I/O, date formats
    │   ├── reporting/        # reporter, debug_log, journal, artifacts, notifier, pdf_*
    │   └── wavepacks/        # base controller, gui_frame, processor
    ├── launcher/gui.py       # WavePack launcher screen
    └── extensions/
        ├── mtl/
        │   ├── gui.py, controller.py, processor.py, pdf_template.py
        │   ├── function/     # extract (incl. download), compare, append, security
        │   ├── format/       # formatting, sorting
        │   └── utils/        # metadata, paths, utils
        └── example/          # development example only
```

> `extensions/mtl/process.py` is legacy code from before the reporting refactor and is scheduled for deletion (CR-008).

---

## Development setup

**Requirements:** Windows, Microsoft Excel, [uv](https://docs.astral.sh/uv/) (`winget install astral-sh.uv` or `scoop install uv`). uv provides Python 3.11 if it isn't already installed.

### Quick start

```bat
setup\setup.bat
setup\run.bat
```

### Manual setup

Every command pins the interpreter, so it doesn't matter which `python` comes first on `PATH`:

```bat
uv venv --python 3.11 .venv
uv pip install -r requirements.txt --python .venv\Scripts\python.exe
uv pip install -e . --python .venv\Scripts\python.exe
```

Run it with:

```bat
.venv\Scripts\python -m m_wave
```

or, from the activated venv, `m-wave`.

### Security checks

```bat
security_checks\security_check.bat
```

This runs `bandit`, `pip-audit` and `gitleaks`. `gitleaks` is a standalone Go binary, not a Python package. Install it with `scoop install gitleaks` and **never** add it to `requirements.txt`.

### Tests

There is no test suite yet. Characterisation tests for compare, append and formatting are the next tooling step (CR-014). `pytest` and `pytest-cov` are already in the `dev` dependency group.

---

## Building the executable

```bat
.venv\Scripts\activate
uv pip install pyinstaller
pyinstaller wave.spec
```

The output goes to `dist/`. Ship large extras such as the demo video in `extras/` beside the exe, not inside the one-file build, because bundling them slows startup.

**Release checklist**

- [ ] Version bumped in `pyproject.toml` **and** `core/context.py` (both currently hard-code it; see CR-022)
- [ ] `wave.spec` hidden imports match the current module names (CR-029)
- [ ] Bundled `mtl_config.json` reviewed; users told to reset their working copy if it changed
- [ ] Security checks pass
- [ ] Exe smoke-tested: one Compare and one Append on known inputs

---

## Adding a WavePack

1. Create `src/m_wave/extensions/<name>/` with `gui.py` (subclass of `WavePackGUI`) and `controller.py` (subclass of `WavePackController`).
2. Use the controller's `Reporter` for **all** output. Processing code must never import `tkinter` or `ttkbootstrap`; user prompts go through `reporter.notifier`.
3. Register it in `core/gui.py`:

   ```python
   self.add_wavepack("My WavePack", MyWavePackGUI, "Short description.")
   ```

4. Mark it as development-only unless it has been validated.

---

## Troubleshooting

| Symptom | Fix |
|---|---|
| `Configuration not found. Cannot run application.` | Check that `assets/configurations/mtl_config.json` exists and is valid JSON. For an exe, check that `wave.spec` bundles `assets/`. Delete the working copy to regenerate it. |
| Results look wrong after an upgrade | The old working `mtl_config.json` is still in use. Delete it and restart. |
| `TclError: ... is not a valid theme` | Delete `user_preferences.json` and restart. |
| Excel errors, hangs or locked files | Close all MTL workbooks and check Task Manager for leftover `EXCEL.EXE` processes. |
| CSV encoding errors | M-WAVE tries a fallback encoding and may write a `*_fixed.csv`. Otherwise re-save the file as **CSV UTF-8** from Excel. |
| Import picks the wrong file | Import takes the newest `.xlsx` in Downloads. Clear old MTL downloads first (CR-039). |
| `.venv` built against the wrong Python (`cp311` vs `cp314` wheels) | Delete `.venv` and recreate it with `uv venv --python 3.11 .venv`. |
| `pip` can't find `gitleaks` | Remove it from `requirements.txt` and install it with Scoop. |

When reporting a bug, include the `logs/*_debug.log` from the session and the run's report folder.

---

## Known limitations and roadmap

Work on the `refactor/cleanup` branch is tracked in **`Cleanup_Refactor.md`** (IDs `CR-xxx` / `PW-xx`). The items users are most likely to notice:

- Append's `Version` source can be out of date (CR-033), and the working config isn't refreshed on upgrade (CR-034).
- Some ERRORED reports don't give a reason (CR-005, CR-035).
- Closing during a run isn't handled cleanly yet, and Excel can be left running (CR-006, PW-09).
- The file picker accepts only `.xlsx` (CR-041).

**Planned:** report names in the form `[TIMESTAMP][APPEND|COMPARE]_<custom name or filter>`, a reviewer sign-off block in the PDF (*Reviewed By / Review Date*), run provenance in the PDF (app version, config hash, input checksums), PI Web API as an input source, a lightweight version checker, a PySide6 GUI with a new launcher and WavePack layout, and a package restructure (`extensions/` → `wavepacks/`, `function/` → `operations/`).

---

## Contributing

- Branch from `dev`. Name branches `refactor/*`, `feature/*` or `fix/*`.
- Keep changes to the PDF, report naming and the compare/append logic in **separate, reviewable PRs**. These outputs back validation records.
- Log with lazy `%s` arguments, not f-strings: `debug.info("Loaded %s rows", n)`.
- Run the security checks before you push.
- Update this README in the same PR as any change to structure, outputs or configuration.

---

**Author / maintainer:** Raymond Comeau, MilliporeSigma Data Systems, Jaffrey NH
© 2026 Merck KGaA, Darmstadt, Germany and/or its affiliates. Internal use only. See [LICENSE](./LICENSE). Built with the help of AI.
