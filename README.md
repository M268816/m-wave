# M-WAVE

**Workbook Automation & Verification Engine** · v1.4.9 · Windows · Python 3.11+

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

These are the design rules in `wavepacks/mtl/operations/append.py`:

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

Paths are resolved by `core/config/paths.py` (`AppPaths`), so the same code works from source and from the packaged exe.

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
    main["__main__.py<br/>debug logging and application start"] --> app["core/ui/gui.py<br/>App: root window and WavePack registry"]
    app --> launcher["launcher/gui.py<br/>WavePack selection"]
    app --> mtlgui["wavepacks/mtl/gui.py<br/>MTL/CMD interface"]
    mtlgui --> ctrl["wavepacks/mtl/controller.py<br/>worker thread and UI state"]
    ctrl --> proc["wavepacks/mtl/processor.py<br/>workflow coordination"]
    proc --> ops["wavepacks/mtl/operations/<br/>extract, compare, append, security"]
    ctrl --> reporter["core/reporting/reporter.py<br/>Reporter"]
    proc --> reporter
    reporter --> parts["DebugLog · Journal · Artifacts · PDF · Notifier"]
    ctrl -. "UI dispatcher/events" .-> app
```

**Key ideas**

- **WavePacks are plug-ins.** The shared controller, GUI-frame and processor interfaces are in `core/wavepack/`; the current MTL/CMD implementation is in `wavepacks/mtl/`.
- **Runs happen on a worker thread.** The WavePack controller starts the run. UI updates are dispatched back to the Tk main thread through `core/ui/dispatcher.py` and `core/ui/events.py`.
- **One `Reporter` per WavePack.** It starts and finishes each run and owns the run's journal, artifacts, PDF, notifications and report metadata.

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
├── .python-version             # Python 3.11 project pin
├── .gitleaks                   # Gitleaks configuration
├── pyproject.toml              # package metadata, dependencies, Poe and Ruff config
├── uv.lock                     # resolved dependency versions
├── wave.spec                   # PyInstaller one-file build specification
├── setup/                      # Windows and shell setup/run helpers
├── security_checks/            # legacy local report wrapper; Poe tasks are in pyproject.toml
└── src/m_wave/
    ├── __main__.py             # application entry point
    ├── app.py                  # reserved composition root; currently a TODO
    ├── assets/                 # bundled configurations, images and instructions
    ├── core/
    │   ├── config/             # AppContext and application paths
    │   ├── reporting/          # Reporter, journal, artifacts, notifier and pdf/
    │   ├── ui/                 # Tk application, dispatcher and UI events
    │   ├── wavepack/           # shared controller, GUI-frame and processor bases
    │   └── utils.py            # shared utility functions
    ├── launcher/gui.py         # WavePack launcher screen
    └── wavepacks/
        ├── mtl/                # MTL/CMD GUI, controller and processor
        │   ├── operations/     # append, compare, extract and security
        │   ├── format/         # formatting and sorting
        │   └── utils/          # MTL-specific helpers
        ├── example/            # development example
        └── tag_doc_gen/        # separate, unvalidated WavePack
```

---

## Development setup

**Requirements:** Windows, Microsoft Excel desktop, and [uv](https://docs.astral.sh/uv/) (`winget install astral-sh.uv` or `scoop install uv`). M-WAVE currently uses `xlwings` for Excel automation, so Excel must be installed for MTL/CMD workflows.

The project dependencies are declared in `pyproject.toml`; `uv.lock` records the resolved versions. Use `uv sync` to install the project and keep the virtual environment aligned with the lockfile.

### Quick start

From the project root, run:

```bat
setup\setup.bat
```

The setup script creates `.venv` with Python 3.11 and installs the project plus all dependency groups from the lockfile. It sets `UV_LINK_MODE=copy` for this command, which avoids hardlink warnings in OneDrive or other cloud-synced folders. If the script is unavailable, use the manual setup below.

### Manual setup

In PowerShell, from the project root:

```powershell
$env:UV_LINK_MODE = "copy"
uv venv --python 3.11 --prompt m-wave .venv
uv sync --locked --all-groups --python 3.11
```

`--locked` makes the command use the committed `uv.lock` and fail if it no longer matches `pyproject.toml`. `--all-groups` includes development tools such as Poe, Ruff, pytest, Bandit and PyInstaller.

You do not need to activate `.venv`; `uv run` executes commands in the project environment:

```powershell
# Start the application
uv run python -m m_wave

# Or use the installed command, if the project entry point is available
uv run m-wave
```

### Code quality and security checks

Run the project's local Poe tasks from the project root:

```powershell
uv run poe check
uv run poe security
```

These are local Poe tasks declared in `pyproject.toml`:

- `uv run poe check` runs `ruff check src` and `ruff format --check src`.
- `uv run poe security` runs `pip-audit --local --skip-editable` and Bandit against `src/m_wave`.

The current checks are wired up but are not yet clean. Ruff reports existing lint findings; the security run has reported dependency and Bandit findings. Review them rather than suppressing warnings wholesale or rewriting every broad exception handler automatically. See CR-015 and CR-056–CR-058 in `Cleanup_Refactor_Tracker.md` for the current triage. These checks run locally; automated GitHub CI is intentionally deferred to a later update.

`security_checks/security_check.bat` remains in the repository as a legacy report wrapper and also runs Gitleaks. Gitleaks is not included in `uv run poe security`; CR-028 and CR-046 track the remaining decision about the wrapper and the security-check workflow.

### Updating a dependency

Installing a newer package directly into `.venv` with `uv pip install --upgrade` does not update the project's lockfile. A later `uv run` or `uv sync` can restore the version recorded in `uv.lock`. To make a package update persistent, update the lockfile and sync the environment:

```powershell
uv lock --upgrade-package PACKAGE_NAME
uv sync --locked --all-groups
```

Review and commit the resulting `uv.lock` change. If the package is constrained by a dependency in `pyproject.toml`, update that constraint as appropriate before locking.

### Tests

There is not yet an established characterization test suite for compare, append and formatting (CR-014). `pytest` and `pytest-cov` are in the development dependency group; add and run tests with `uv run pytest` as the suite is built.

---

## Building the executable

The development dependency group includes PyInstaller. From the project root, with the environment synchronized:

```powershell
uv run pyinstaller wave.spec
```

The output goes to `dist/`. Ship large extras such as the demo video in `extras/` beside the exe, not inside the one-file build, because bundling them slows startup.

**Release checklist**

- [ ] Bump the package version in `pyproject.toml`; `AppContext` reads it from installed package metadata (`core/config/context.py`, CR-022)
- [ ] `wave.spec` hidden imports match the current module names (CR-029)
- [ ] Windows version information is generated from the package version and embedded in the executable (CR-029)
- [ ] Bundled `mtl_config.json` reviewed; users told to reset their working copy if it changed
- [ ] Review local `uv run poe check` and `uv run poe security` results; resolve findings or document an approved rationale
- [ ] Exe smoke-tested: one Compare and one Append on known inputs

---

## Adding a WavePack

1. Create `src/m_wave/wavepacks/<name>/` with `gui.py`, `controller.py` and `processor.py`, following the shared interfaces in `core/wavepack/`.
2. Use the WavePack's `Reporter` for **all** run output. Processing code should not import `tkinter` or `ttkbootstrap`; user prompts go through the reporting/notifier interface.
3. Register the GUI frame in `core/ui/gui.py` using `add_wavepack(...)`. This registration is still coupled to the UI; a separate composition root is planned, not yet implemented.
4. Mark the WavePack as development-only unless it has been separately validated.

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
| `.venv` built against the wrong Python (`cp311` vs `cp314` wheels) | Delete `.venv` and recreate it with `uv venv --python 3.11 --prompt m-wave .venv`, then run `uv sync --locked --all-groups`. |
| A package upgrade disappears after `uv run` | `uv run` syncs the environment to the project lockfile. Use `uv lock --upgrade-package PACKAGE_NAME`, then `uv sync --locked --all-groups`; review and commit the `uv.lock` change. |
| uv warns that hardlinks failed in a cloud-synced folder | Set `$env:UV_LINK_MODE = "copy"` in PowerShell before syncing, or use the setup script, which sets this for its own run. The warning is about the copy method, not a failed dependency install. |

When reporting a bug, include the `logs/*_debug.log` from the session and the run's report folder.

---

## Known limitations and roadmap

Work on the `refactor/cleanup` branch is tracked in **`Cleanup_Refactor_Tracker.md`** (IDs `CR-xxx` / `PW-xx`). The items users are most likely to notice:

- Append's `Version` source can be out of date (CR-033), and the working config isn't refreshed on upgrade (CR-034).
- Some ERRORED reports don't give a reason (CR-005, CR-035).
- Closing during a run isn't handled cleanly yet, and Excel can be left running (CR-006, PW-09).
- The file picker accepts only `.xlsx` (CR-041).
- Local lint and security tools are configured but report findings that are still being triaged (CR-015, CR-056-CR-058); automated CI is deferred.
- The PyInstaller spec still needs a Windows version resource generated from package metadata (CR-029).

**Planned:** report names in the form `[TIMESTAMP][APPEND|COMPARE]_<custom name or filter>`, a reviewer sign-off block in the PDF (*Reviewed By / Review Date*), run provenance in the PDF (app version, config hash, input checksums), PI Web API as an input source, a lightweight version checker, and a PySide6 GUI with an updated launcher and WavePack layout. The package now uses `wavepacks/` and `operations/` in place of the previous `extensions/` and `function/` layout.

---

## Contributing

- Branch from `dev` on the canonical Merck GitLab remote (`origin`); GitHub is a mirror for backup and access outside the company. Name branches `refactor/*`, `feature/*` or `fix/*`.
- Keep changes to the PDF, report naming and the compare/append logic in **separate, reviewable PRs**. These outputs back validation records.
- Log with lazy `%s` arguments, not f-strings: `debug.info("Loaded %s rows", n)`.
- Run `uv run poe check` and `uv run poe security` before pushing. Review the reported findings; do not suppress them wholesale. These checks are currently local, with CI automation deferred to a later update branch.
- Update this README in the same PR as any change to structure, outputs or configuration.

---

**Author / maintainer:** Raymond Comeau, MilliporeSigma Data Systems, Jaffrey NH
© 2026 Merck KGaA, Darmstadt, Germany and/or its affiliates. Internal use only. See [LICENSE](./LICENSE). Built with the help of AI.

