# M-WAVE

**Workbook Automation & Verification Engine** · v2.0.0 · Windows · Python 3.11+ · Flet UI

M-WAVE is a Windows desktop app that checks and updates **Master Tag List /
Master Data Context (MTL/CMD) Excel workbooks** against **PI Builder CSV
exports**. Every run produces a review package: a PDF summary for
non-technical reviewers, a technical journal, and CSV artifacts that support
every result.

> **Validated scope:** only the **MTL/CMD Comparison** WavePack is approved for
> validation work. The Tag Document Generator and the CSV Profile starter pack
> are for development only and are hidden unless `M_WAVE_DEV_PACKS=1` is set.

| Read this                                                                  | For                                                                                  |
| -------------------------------------------------------------------------- | ------------------------------------------------------------------------------------ |
| this README                                                                | using, installing, building and troubleshooting M-WAVE                               |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)                               | how the code fits together: layers, threads, reporting                               |
| [docs/WAVEPACK_PRIMER.md](docs/WAVEPACK_PRIMER.md)                         | building a new WavePack, step by step                                                |
| [docs/GIT_BUNDLE_AND_PATCH_PRIMER.md](docs/GIT_BUNDLE_AND_PATCH_PRIMER.md) | using the `.bundle`, `.patch` and `.zip` delivery files                              |
| [AGENTS.md](AGENTS.md)                                                     | AI assistants (and people) helping to change the tool: rules, map, recipes, pitfalls |
| [CHANGELOG.md](CHANGELOG.md)                                               | what changed in 2.0.0 (no Excel, Flet UI)                                            |

---

## What the MTL/CMD WavePack does

| Operation   | Purpose                                                                                                                                                                                                                          | Changes the original MTL?            |
| ----------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------ |
| **Compare** | Compares a PI Builder CSV with one MTL/CMD table: shape, every value of every record, and (optionally) security strings, permission by permission, including a check against the security matrix. Result: PASS / FAIL / ERRORED. | No                                   |
| **Append**  | Inserts new records and updates changed records from the CSV into a **copy** of the MTL, then re-opens the copy and reads it back to prove the write.                                                                            | **No.** The copy is the only output. |
| **Import**  | Opens the current effective MTL in ManGo, waits for the download, and selects it.                                                                                                                                                | No                                   |

### Append rules

1. **No filters.** Append always uses the whole table and the whole CSV.
2. **Nothing is dropped silently.** Every CSV row is rejected, inserted,
   updated or unchanged, and every MTL row is kept. If the numbers do not add
   up, nothing is written.
3. **The MTL defines the schema.** PI Builder columns the MTL table doesn't use are
   left out and listed in the journal. If the CSV is missing any MTL column, a key
   column, or has duplicate keys, the run stops before anything is written.
4. **Every MTL column is compared.** The CSV must include every MTL column except
   `Version`. A blank CSV cell clears the MTL value, and every cleared value is
   listed in `cleared_values.csv`.
5. **Version.** Inserted and changed records get the MTL revision + 1. The
   revision is read from the workbook itself and must match the one shown on
   screen. Revisions must be whole numbers.
6. **Write to a copy, then prove it.** The copy is saved as
   `<doc>_v<N>_INCOMPLETE.xlsx`, written, re-opened and compared with the
   plan. Only then is it renamed `<doc>_v<N>_appended.xlsx`. If the check
   fails, it is renamed `..._UNVERIFIED_DO_NOT_USE.xlsx` and the run is FAIL.

---

## Using M-WAVE

> **Compare and every read** use `openpyxl` on the saved `.xlsx` file: no
> Excel, nothing opened in the background. Save your changes to the MTL/CMD
> first.
> **Append** writes its copy through a hidden Excel (`xlwings`), because only
> Excel keeps the MTL's text boxes and document-control template elements.
> Close the MTL in Excel before an Append.

1. Start `m-wave.exe`. The launcher opens. Pick **MTL/CMD Comparison**.
   (To switch WavePacks later, restart the app.)
2. **MTL/CMD workbook:** pick a file, or click **Import** for the current
   effective MTL. The revision is read from the file and shown on screen.
3. **PI Builder CSV:** pick the export (UTF-8 recommended).
4. Choose the **MTL/CMD table** and whether to **check security strings**.
5. _(Compare only, optional)_ enter a **filter** such as `*TIC-101*`.
6. Choose **Compare** or **Append** and click **Run**.
7. When the result dialog appears, open the report folder it names.

While a run is busy the Run and Import buttons are disabled, and closing the
window asks you to wait until the run finishes.

### The app bar

The menus are icon buttons at the top right of the window.

| Button                        | Item                                 | Effect                                                                                 |
| ----------------------------- | ------------------------------------ | -------------------------------------------------------------------------------------- |
| Report options (sliders icon) | Show timestamps / Show message types | Show the time and INFO/ERROR prefixes in the Journal panel                             |
| Theme (palette icon)          | Dark mode, accent colour             | Light or dark, plus one of nine accent colours; saved in your preferences              |
| Help (? icon)                 | MTL/CMD Instructions                 | Opens the demo video and shows the instructions                                        |
| Help (? icon)                 | About                                | Version, copyright and author                                                          |
| Exit (door icon)              |                                      | Closes the app (not while a run is busy). The window's own close button does the same. |

---

## Run outputs

```
reports/
  (<timestamp>)_<title>/
    summary.pdf      PDF for reviewers: status, numbers, findings, samples of differences
    journal.log      every step, count and decision, in order
    artifacts/       CSV snapshots, differences, security comparison, appended workbook
```

| Part          | Audience                    | Contents                                                                                                                                                                                   |
| ------------- | --------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `summary.pdf` | QA / non-technical reviewer | run ID, user, time, inputs, status, findings, differences by column and by record, security results, list of generated files                                                               |
| `journal.log` | technical reviewer          | the full run, including which config file was used and its SHA-256                                                                                                                         |
| `artifacts/`  | technical reviewer          | before/after snapshots, `comparison_by_column.csv`, `comparison_by_record.csv`, `*_non_matching_records.csv`, `compared_security_strings.csv`, append row accounting and the appended copy |

**Developer log:** `logs/<timestamp>_debug.log`, one per launch, with a run-ID
column so every line of one run can be found. It records every journal line,
pop-up and question, and every uncaught error from any thread. Attach it to
bug reports. The newest 30 logs are kept.

## Where files live

| Kind                                                          | From source                      | Packaged exe              |
| ------------------------------------------------------------- | -------------------------------- | ------------------------- |
| Bundled, read-only (`assets/`: configs, images, instructions) | `src/m_wave/assets/`             | inside the exe            |
| Writable (`reports/`, `logs/`, `user_prefs/`, `user_config/`) | `generated/` at the project root | next to the exe           |
| Large extras (demo video)                                     | `src/m_wave/assets/extras/`      | `extras/` next to the exe |

## Configuration

- **MTL rules:** `assets/configurations/mtl_config.json` (worksheets, table
  IDs, key columns, filter columns, sort rules, column types, security matrix).
  M-WAVE always reads the bundled copy, so an upgrade always brings the new
  rules. To try a change without rebuilding, put an edited copy in
  `user_config/mtl/mtl_config.json`; the journal records which file was used.
- **Tag Document Generator rules:** `assets/configurations/tdg_config.json`.
- **Preferences:** `user_prefs/user_preferences.json` (theme and journal
  display options). Created on first use; if it cannot be read, defaults are
  used and you are told once.

---

## Development setup

**Requirements:** Windows, Microsoft Excel desktop (only for Append), and
[uv](https://docs.astral.sh/uv/) (`winget install astral-sh.uv`).

```powershell
setup\setup.bat                 # or, by hand:
$env:UV_LINK_MODE = "copy"      # avoids hardlink warnings in OneDrive folders
uv venv --python 3.11 --prompt m-wave .venv
uv sync --locked --all-groups

uv run python -m m_wave         # start the app
$env:M_WAVE_DEV_PACKS = "1"     # also show developer-only WavePacks
```

### Checks

```powershell
uv run poe run         # runs "python -m m_wave"
uv run poe check       # Ruff lint + format check, Pyright, pytest
uv run poe test        # only the tests
uv run poe security    # pip-audit and Bandit
```

The tests run without Excel or a display. They cover the event queue,
the Flet event pump (with a stand-in page), theme names, background tasks,
worker questions, the run boundary and PDF output, every
MTL step (formatting, filtering, sorting, security strings, compare, append
planning, the download watcher, a full compare run, reading real `.xlsx`
tables, and a full Append read and verified on real files with a stand-in
for the Excel write), the Tag Document Generator, the starter pack, and the architecture
rules (`tests/test_architecture.py`).

### Updating a dependency

```powershell
uv lock --upgrade-package PACKAGE_NAME
uv sync --locked --all-groups
```

Commit the `uv.lock` change. Installing with `uv pip install` alone is undone
by the next `uv run`.

## Building the executable

```powershell
uv run poe build-exe              # output: dist/m-wave.exe
```

`setup/build_exe.py` runs `flet pack`, which runs PyInstaller AND puts the
Flet desktop client (the program that draws the window) inside the exe, so
the exe never downloads anything. It bundles every `m_wave` module, the
assets and the package metadata (so the About box shows the real version).
Ship the demo video in `extras/` beside the exe.

> **Running from source the first time:** Flet downloads its desktop client
> (tens of MB) from GitHub Releases into `%USERPROFILE%\.flet\client` on the
> first `uv run python -m m_wave`. If the company network blocks GitHub, set
> `FLET_CLIENT_URL` to an internal copy of the same file, copy that folder
> from a PC that has it, or test with the packaged exe.

**Release checklist**

- [ ] Version bumped in `pyproject.toml` (the app reads it from there)
- [ ] `CHANGELOG.md` updated
- [ ] `uv run poe check` and `uv run poe security` reviewed
- [ ] Bundled `mtl_config.json` reviewed
- [ ] Exe smoke test: one Import, one Compare and one Append on known inputs

## Adding a WavePack

Short version: copy `src/m_wave/wavepacks/csv_profile/`, rename it, change
`models.py`, `logic.py`, `report.py` and `view.py`, and add its `WAVEPACK` to
`INSTALLED_WAVEPACKS` in `src/m_wave/app.py`. The full walk-through is in
[docs/WAVEPACK_PRIMER.md](docs/WAVEPACK_PRIMER.md).

---

## Troubleshooting

| Symptom                                                                              | Fix                                                                                                                           |
| ------------------------------------------------------------------------------------ | ----------------------------------------------------------------------------------------------------------------------------- |
| "MTL configuration problem" when the pack opens                                      | The pop-up names the file and the missing value. Check `mtl_config.json`, and remove a broken override in `user_config/mtl/`. |
| "... is locked"                                                                      | Another program holds the file. Save and close it in Excel, then try again.                                                   |
| Excel errors, hangs or locked files (Append only)                                    | Close all MTL workbooks; check Task Manager for a leftover `EXCEL.EXE`.                                                       |
| CSV encoding errors                                                                  | M-WAVE retries as Latin-1 and saves `pi_builder_input_fixed.csv`. Otherwise re-save the file as **CSV UTF-8** in Excel.       |
| Import times out                                                                     | Sign in to ManGo in the browser that opens, and check that the browser saves to the folder named in the journal.              |
| "The revision shown ... does not match"                                              | The file changed after it was selected. Pick it again, or Import again.                                                       |
| Theme looks wrong after an upgrade                                                   | Delete `user_prefs/user_preferences.json`. Old Tk theme names still load (light/dark is kept).                                |
| From source: the window never opens, or "Preparing Flet ... for the first use" fails | Flet could not download its desktop client. See "Building the executable" above.                                              |

When reporting a bug, include the `logs/*_debug.log` and the run's report folder.

## Known limitations

- Records found on one side only make a Compare ERRORED rather than FAIL
  (unchanged from 1.4.x; tracker CR-038 holds the open question).
- The demo video (99 MB) is still stored in Git history.
- A Windows version resource in the exe, PI Web API input and a reviewer
  sign-off block in the PDF are planned (see `Cleanup_Refactor_Tracker.md`).

## Contributing

- Branch from `dev` on GitLab (`origin`); GitHub is a mirror. Use `refactor/*`,
  `feature/*` or `fix/*`.
- Keep changes to the PDF, report naming and compare/append logic in separate,
  reviewable merge requests: these outputs back validation records.
- Log with lazy `%s` arguments: `debug.info("Loaded %s rows", count)`.
- Run `uv run poe check` before pushing. Update this README with any change to
  structure, outputs or configuration.

---

**Author / maintainer:** Raymond Comeau, MilliporeSigma Data Systems, Jaffrey NH
© 2026 Merck KGaA, Darmstadt, Germany and/or its affiliates. Internal use only.
See [LICENSE](./LICENSE). Built with the help of AI.
