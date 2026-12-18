# Cleanup Refactor: M-WAVE

| | |
|---|---|
| **Repository / branch** | `M268816/m-wave` @ `refactor/cleanup` (GitHub mirror reviewed at v1.4.8; documentation refresh intended for v1.4.9) |
| **Document created** | 14 Dec 2026 |
| **Status** | Draft v3: cleanup-branch review plus owner-run tooling results; remaining findings are explicitly marked In progress or Open |
| **Owner** | _TBD_ |

## 1. Basis and limits of this review

**Pass 1 (v1):** `pyproject.toml`, `requirements.txt`, README, `__main__.py`, `core/gui.py`, `core/paths.py`, `core/utils.py`, `core/reporting/reporter.py`, `extensions/mtl/controller.py`, `processor.py`, `process.py`.

**Pass 2 (v2, verified on GitHub):** `mtl/function/append.py`, `compare.py`, `extract.py`, `security.py`; `mtl/format/formatting.py`, `sorting.py`; `mtl/utils/metadata.py`, `utils.py`, `paths.py`; `mtl/gui.py`, `mtl/pdf_template.py`; `core/reporting/debug_log.py`, `journal.py`, `notifier.py`, `artifacts.py`, `pdf_builder.py`, `pdf_report.py`, `pdf_utils.py`; `core/context.py`, `gui_dispatcher.py`, `gui_events.py`; `core/wavepacks/controller.py`, `gui_frame.py`, `processor.py`; `launcher/gui.py`; `wave.spec`; `.gitignore`; `security_checks/security_check.bat`; `setup/setup.bat`; listings of `quarantine/`, `extensions/example/`, `tag_doc_gen/`. Confirmed: **no `tests/` folder and no CI config** on the branch.

**Pass 3 (18 Dec 2026; GitHub mirror, `refactor/cleanup`, v1.4.8):** reviewed the current `README.md`, `pyproject.toml`, `uv.lock`, `.python-version`, `.gitignore`, `wave.spec`, `setup/setup.bat`, `security_checks/security_check.bat`, `.gitleaks`, `src/m_wave/core/ui/gui.py`, and `src/m_wave/wavepacks/mtl/controller.py`. Confirmed Poe tasks for run, lint, format, check, and security; setup performs a locked Python 3.11 sync. There is no GitHub CI in scope. **Owner-run results:** `poe check` reports Ruff findings; `poe security` reported dependency-audit and Bandit findings. This pass also reopened CR-021 after finding that the fallback theme is a tuple rather than a string. The owner intends to add the refreshed docs with v1.4.9.

**Still not reviewed:** `pdf_components.py`, `pdf_styles.py`, Example and tag_doc_gen source, `quarantine/` file contents, `run.*`, `setup.sh`, `mtl_config.json`. Items marked **(verify)** remain inferred.

**Headline from pass 2:** the append design works on a copy and never writes the original MTL (good for data integrity), but the Version written into the copy can be stale or wrong (CR-033), and config handling can silently diverge between installs (CR-034). Section 4 (planned work) is supplied by the project owner and is not code-based.

## 2. Severity legend

| Level | Meaning |
|---|---|
| **High** | Can produce wrong, misleading or lost records, or crash a run. Fix before new feature work. |
| **Medium** | Raises defect risk or slows change; blocks planned work if left alone. |
| **Low** | Hygiene, naming, consistency. Batch with nearby work. |

**Status values:** Open / In progress / Done / Deferred / Won't do.

## 3. Findings

### 3.1 High

| ID | Area | Finding | Suggested change | Phase | Status |
|---|---|---|---|---|---|
| CR-001 | MTL controller | **Resolved on the current branch:** if the MTL config cannot be loaded, controller initialization now logs/notifies and raises a clear `RuntimeError` instead of leaving `self.configs` unset. | Keep the startup failure explicit and covered by a test. | 0 | Done |
| CR-002 | Reporting | `DATETIME_FORMAT` ends in a literal `Z` (UTC) but `ReportRequest.create` uses local time (`datetime.now().astimezone()`). **v2:** the MTL GUI uses `datetime.now(UTC)` for `start_datetime` while the journal uses local time, and `DebugLog` filenames use the same `Z` format. Records can carry contradictory timestamps. | Use UTC with `Z`, or local time with an explicit offset. Use one formatter everywhere. Fold into the report naming change (PW-02). | 0 | Open |
| CR-003 | MTL processor | One `MTLProcessor` and its collaborators persist across runs and hold mutable per-run state (`report_issues`, `comparison_issues`, `comparison_fields`, `appender.issues`, `written_to_mtl`, worksheet name). `.clear()` is called by hand, so an exception before it leaks issues into the next run's PDF. | Build a fresh `RunContext` (reporter, metadata, extractor, formatter, sorter) for every run. Remove the manual `.clear()` calls. | 3 | Open |
| CR-004 | MTL workflows | The extract, snapshot, format, conform, filter, sort, snapshot sequence is duplicated across compare, append and the old `process.py`, with small undocumented differences. A fix in one can miss the others. | Extract `prepare_tables(ctx, request, *, use_version=False)` returning `PreparedTables` or `PrepareFailure`. Cover with golden-file tests first. | 3 | Open |
| CR-005 | MTL processor | Several early returns in `run_comparison` build an `ERRORED` PDF with an empty issues list (e.g. cannot extract, cannot conform, cannot sort). The PDF shows a failure with no reason. | `PrepareFailure` carries a `ReportIssue`; every non-PASS PDF must contain at least one issue. Add an assertion or test. | 3 | Open |
| CR-006 | Threading / Excel | **Resolved on the current branch:** `_worker_thread` calls `pythoncom.CoInitialize()` before Excel automation and `pythoncom.CoUninitialize()` in `finally`. The worker is still daemonized, so abrupt-shutdown behavior remains tracked under PW-09. | Keep COM initialization and uninitialization paired on the worker thread; define and test safe shutdown under PW-09. | 0 (COM init), 5 (shutdown) | Done |
| CR-033 | MTL append / data integrity | Stale or wrong Version source for append. The GUI and processor hold separate `Metadata` instances; the processor snapshot is taken before the GUI reads the revision. The version comes from config, not from the selected workbook. The revision entry is editable but ignored. | One `Metadata` read per run, inside `RunContext`, from the selected workbook. Either honour or remove the revision entry. Record the value used in the PDF. | 0 | Done |
| CR-034 | Config | Writable `mtl_config.json` is copied to the user folder once and never refreshed on upgrade. It mixes validated rules with runtime state (`mtl_version`), writes non-atomically, and no config hash appears in the PDF. Installs can silently diverge. | Split read-only rules (bundled) from user state. Schema version plus migration on upgrade. Atomic write. Put config hash in the PDF (CR-044). | 1 | Open |
| CR-035 | Error handling | `Formatting`, `Sorting` and `Extractor` swallow exceptions and return empty frames/`None`. Callers cannot tell why; this is the root cause of CR-005. | Raise typed exceptions (`PrepareFailure` with a `ReportIssue`); handle once in the operation. | 3 | Open |
| CR-036 | Reporting artifacts | Blank-key rows artifact `collected_na_rows` is saved without a `.csv` extension. In compare, the PI Builder version overwrites the MTL version and neither is shown in the PDF. | Fix extension; keep both versions as separate fields and print them in the PDF header. | 0 | Done |
| CR-037 | Security parsing | **Owner decision:** Deny entries are not currently within the validated security strings; the PI Global team may take this area. No further M-WAVE investment is planned. | Keep the current behavior documented; reopen only if the validated input scope changes. | 0 | Done |

### 3.2 Medium

| ID | Area | Finding | Suggested change | Phase | Status |
|---|---|---|---|---|---|
| CR-007 | Registry / GxP | **Resolved on the current branch:** `core/ui/gui.py` registers only the MTL/CMD WavePack; Example and the other unvalidated packs are present in source but are not registered as approved workflows. | Preserve the explicit registration allow-list and keep unvalidated packs clearly marked as development-only. | 0 | Done |
| CR-008 | Dead code | **Resolved on the current branch:** the legacy `extensions/mtl/process.py` workflow has been removed; the active MTL operations are under `wavepacks/mtl/operations/`. | Keep the legacy module removed and verify no imports remain during future package moves. | 0 | Done |
| CR-009 | Reporting | `ReportRequest.create` strips only `*`, `/`, `\` and spaces. Windows also rejects `: ? " < > \|`, and trailing dots and spaces. Path length (260) is not considered for the nested artifacts folder. | One `sanitize_filename()` helper with tests, plus a length guard. Fold into PW-02. | 2 | Open |
| CR-010 | Config I/O | `set_config_value` writes JSON non-atomically (a crash leaves a corrupt file). Exceptions are re-raised without `from e`, losing the cause. The docstring promises `False` on failure but it only raises. `load_configs` has a redundant nested `try`. | Write to a temp file and `os.replace`. Chain exceptions. Fix the contract. Replace with a typed `Preferences.load()/save()`. | 1 | Done |
| CR-011 | Dependency direction | `core/ui/gui.py` still imports `launcher.gui` and `wavepacks.mtl.gui` directly, so the shared UI owns WavePack registration; `add_wavepack` is typed as a `WavePackGUI` instance where a class is passed. `app.py` is currently only a TODO. | Move registration into a real composition root and define a typed `WavePackSpec`; keep the UI/core independent of specific WavePacks. | 6 | Open |
| CR-012 | Import side effects | `PATHS = AppPaths()` creates directories at import time. `get_user_prefs_path()` creates files. Importing a module touches disk, which makes tests hard. **v2:** `mtl/utils/paths.py` also creates folders at import. | Frozen dataclass plus explicit `ensure_dirs()` at startup. Inject a `tmp_path` in tests. | 6 | Open |
| CR-013 | Packaging | **Updated (18 Dec 2026, v1.4.8 mirror):** `pyproject.toml`, `uv.lock`, and `.python-version` are present; the setup script syncs the project from the lockfile. No root `requirements.txt` is listed on the branch. | Keep `pyproject.toml` and `uv.lock` as the dependency source of truth; review and commit lockfile changes with dependency updates. | 1 | Done |
| CR-014 | Testing | **Confirmed (v2):** no `tests/` folder; `test_files/` is gitignored. Compare and append logic backing validation records has no automated coverage. `DataAppender._plan` is pure pandas and easy to test first. | Add golden-file (CSV/workbook) characterization tests for compare, append and formatting before any refactor. Check the processing layer never imports `tkinter`. | 2 | Open |
| CR-015 | Tooling | **Updated (18 Dec 2026):** Ruff, Poe, `pip-audit`, and Bandit are configured in `pyproject.toml`; `poe check` and `poe security` run locally but currently report findings. The editable local package is excluded from the audit. **Owner decision:** no GitHub CI integration in this update; CI is deferred. | Keep scope to local tasks. Triage existing lint, audit, and Bandit findings (CR-056-CR-058). Decide separately on mypy or pre-commit; do not add CI in this branch. | 1 | In progress |
| CR-016 | Error handling | In `run_comparison`'s outer `except`, `self.debug.debug(msg + ": %s", e)` logs no traceback. The user sees an ERRORED PDF with a generic issue. | Use `self.debug.error(msg, error=e)`. Include the exception text in the `ReportIssue`. | 0 | Done |
| CR-017 | Reporting | `_build_comparison_pdf` takes `report_id`, user and created date from `ProcessorRequest`, while `Reporter` already owns them in `reporter.report`. The PDF and the journal can disagree. | Take ID, user and start time from `reporter.report` only. | 3 | Open |
| CR-018 | Documentation | The GitHub README is stale against the current tree (`core/config/`, `core/ui/`, `core/wavepack/`, `wavepacks/`, and `operations/`) and still documents the old install and build workflow. The local v1.4.9 draft now updates the source map, `uv` setup, Poe tasks, local-check status, and GitLab/GitHub roles. | Add the refreshed README with the v1.4.9 local update; keep it synchronized with structural changes. Add a changelog if release notes are required. | 6, 9 | In progress |
| CR-019 | Structure | `core/utils.py` mixes fonts and padding, geometry helpers, JSON config I/O and a debug widget. | Split into `core/ui/theme.py`, `core/ui/geometry.py`, `core/config/preferences.py`. | 6 | Open |
| CR-020 | Structure | `App` handles menus, the About dialog, close and teardown logic, theme persistence and the registry. | Extract `AboutDialog`, `MenuBuilder`, `WavePackRegistry`, close/teardown policy (see PW-09). | 6 | Open |
| CR-029 | Build | **Partially addressed:** the tracked `wave.spec` uses `upx=False` and a manually maintained hidden-import list. Its header/build comment says `m-wave.spec` while the tracked filename is `wave.spec`; no Windows version-resource file is wired yet. The current mirror copy has commas between imports; the earlier pasted local excerpt omitted some, so keep the two copies aligned. | Keep only necessary hidden imports, align the spec filename/comment/build command, generate Windows version metadata from the package version, then clean-build and smoke-test the executable. | 1, 9 | In progress |
| CR-038 | Compare logic | Records present on only one side produce ERRORED instead of FAIL. ERRORED should mean "could not evaluate". | Report as FAIL with a per-record issue (decide in Q10). | 3 | Open |
| CR-039 | MTL download | Takes any new `.xlsx` in Downloads; `_wait_until_stable` can loop forever; `shutil.move` collides with existing names; URL and document number hard-coded and duplicated in config. | Match by expected name/pattern, timeout, unique target names, single config source. | 3 | Open |
| CR-040 | Formatting | Datetime fallback parsing is ambiguous (day/month order guessed). | Explicit formats per column from config; fail loudly on unparseable values. | 3 | Open |
| CR-041 | Append / GUI | The `.xlsx` picker issue was corrected. Owner confirmed `.xlsm` is not an in-scope MTL/CMD format. | Keep the supported file type as `.xlsx`; no `.xlsm` support is planned. | 0 | Done |
| CR-042 | MTL GUI | Import sets `_mtl_is_selected` before the download succeeds. | Set only on success. | 0 | Done |
| CR-043 | Layering | Processing/reporting import `ttkbootstrap`/`tkinter`: `Notifier` (Messagebox), `Journal` (JournalDisplay), `UIRefs` in `mtl/utils/utils.py`. | Move UI out; core emits events/uses a `Notifier` protocol. Prerequisite for PW-01. | 6 | Open |
| CR-044 | Traceability / GxP | PDF lacks app version, config hash, input file SHA-256, MTL revision, timezone. User is taken from `getpass` only. | Add a "Run provenance" block to the PDF and journal. | 4 | Open |
| CR-045 | Repo | **Resolved on the current branch:** `.gitignore` no longer blocks the committed `uv.lock` and `.python-version`; both are present in the repository. | Keep generated files explicitly ignored; do not add blanket hidden-file or lockfile ignores. | 1 | Done |
| CR-046 | Security tooling | `security_checks/security_check.bat` remains in the repository. It runs Bandit, pip-audit, and Gitleaks, writes JSON reports, and uses pauses; Poe security tasks now also exist. | Decide whether the batch wrapper is retained only for Gitleaks/report output or retired. Ensure the chosen local checks return useful failure codes and do not pause. Defer CI automation. | 1 | Open |
| CR-058 | Dependency audit | Initial local `pip-audit` run (18 Dec 2026) reported vulnerable locked packages `certifi==2026.7.22` and `filelock==4.0.12`. A direct environment upgrade did not update the lockfile; a later `uv run` restored the locked versions. The current Poe task uses `--skip-editable`, addressing the local-package audit warning. | Update dependencies through uv, sync, and rerun the audit. Record any accepted residual risk against the exact package/advisory. | 1 | Open |
| CR-047 | Notifier | `Notifier.ask` waits forever on the worker thread. | Timeout plus cancel path; part of shutdown design. | 5 | Open |
| CR-048 | Excel automation | Three Excel sessions per append; originals not opened read-only. | One session per run via a context manager; open sources read-only. | 5 | Open |
| CR-055 | Excel automation / robustness | **Field report (16 Dec 2026, v1.0.0):** Excel died mid-call during MTL extraction (`0x800706BE` RPC call failed on `Books.Open` and `Book.Close`; `0x800706BA` RPC server unavailable on `App.quit`). The cleanup error replaced the original one, and the user got a generic message. Compare depends on Excel only to *read* a table. | (1) Read MTL tables for compare without Excel (openpyxl `read_only`/`data_only`, named table ranges); keep Excel only for the append write. (2) Classify COM/RPC errors into a clear "Excel stopped responding" ERRORED issue. (3) Cleanup (`close`/`quit`) must never raise or mask the first error. (4) One retry with a fresh Excel instance for read-only steps only, never for writes. (5) Open with `read_only=True`, `update_links=False`. | 3 | Open |

### 3.3 Low

| ID | Area | Finding | Suggested change | Phase | Status |
|---|---|---|---|---|---|
| CR-021 | GUI config | **Reopened on current mirror:** `DEFAULT_THEME = ("bootstrap-light",)` creates a one-item tuple because of the trailing comma, but `theme_use()` expects a theme-name string. | Set the constant to the string `"bootstrap-light"` and test startup when the saved theme preference is missing. | 0 | Open |
| CR-022 | Metadata | Direct dependency list includes transitive packages (`et_xmlfile`, `six`, `pytz`, `tzdata`, `python-dateutil`). The version is duplicated. The Merck GitLab instance is canonical; GitHub is a mirror. **v2:** `AppContext` hard-codes `"1.4.5"`. **(verify)** `datacompy>=0.13` provides `PandasCompare` and `reportlab>=5.0.1` exists as a release. | List direct imports only. Single-source the version via `importlib.metadata`. Use the canonical GitLab URL and verify dependency APIs/releases. | 1 | Done |
| CR-023 | MTL naming | `process.py` vs `processor.py`; `function/` (singular); `utils/utils.py` stutter; two `paths.py` files. | After the operations refactor: `operations/` (compare, append, download, prepare), `config.py`, `paths.py`. | 6 | Open |
| CR-024 | MTL controller | Process-type dispatch is an `if/elif` chain with a `TypeError` fallback. | `OPERATIONS: dict[ProcessorTypeOption, Operation]`. | 3 | Open |
| CR-025 | Hygiene | Leftover `_read_csv` and `_make_template` (subtitle `"Just a little subtitle"`) in the processor. Commented-out imports and registration blocks in `core/gui.py`. A "CHANGES (append fix)" comment block in `controller.py`. Controller aliases `journal`, `debug`, `notify`. Typo "unexpexted", "Collectiong". | Delete or move to `CHANGELOG.md`. Use `self.reporter.*` directly. | 0 | Done |
| CR-026 | Entry point | `Main` is a stateless wrapper class. | Plain `main()` that calls the composition root. | 6 | Open |
| CR-027 | Reporting layout | **Resolved on the current branch:** PDF reporting code is grouped under `core/reporting/pdf/` alongside journal, artifacts and notifier modules in `core/reporting/`. | Keep the PDF package boundary; avoid reintroducing PDF implementation modules at the reporting root. | 6 | Done |
| CR-028 | Setup / developer commands | Poe now provides app-run, lint, format, check, and security tasks. `setup/setup.bat` remains a useful bootstrap; `security_checks/security_check.bat` and the run scripts also remain, so the wrapper inventory is not finished. | Keep the bootstrap if useful; document Poe as the normal developer interface and either retire redundant wrappers or define their distinct purpose. No CI in this branch. | 1 | In progress |
| CR-030 | About dialog | Author and year are hard-coded in the file headers and in `_show_about_window`. | Read from package metadata. | 6 | Open |
| CR-031 | Logging | **Checked (v2, corrected):** `DebugLog` is fine. `LOG_FORMAT` **is** used by the file handler in `DebugLog.setup()` (the earlier "unused" note was wrong). `gui_dispatcher`'s `logging.getLogger(__name__)` logger (`m_wave.core.gui_dispatcher`) is a child of `m_wave`, so its records already reach the debug log in `LOG_FORMAT`. | No change needed. Optional: use `DebugLog()` in `gui_dispatcher` for consistency. Rotation is handled by `MAX_LOG_FILES` (keep the newest 30 logs). | 1 | Done |
| CR-032 | Repo | **Resolved (v2):** `quarantine/` holds parked WavePacks (`dev/kepware`, `dev/xml_to_csv`, `prod/example`, `prod/tag_doc_gen`), duplicated under `extensions/`. | Move to a separate branch or archive repo; exclude from build. | 0 | Done |
| CR-049 | Structure | Duplicate event mechanisms (`gui_events` and dispatcher); `WavePackProcessor` base class unused. | Keep one; delete the base or use it in the operations refactor. | 3 | Open |
| CR-050 | Packaging | Missing `__init__.py` in `core/reporting`, `core/wavepacks`, `extensions`, `mtl/function`, `format`, `utils`. | Add them (mypy and PyInstaller behave better). | 1 | Open |
| CR-051 | GUI nits | Stale "same or different PI environments" prompt; "Cancelled" overwrites a valid selection; `os.startfile` on a missing video; `NONE="ERROR"` sentinels. | Fix individually. | 0 | Done |
| CR-052 | Logging | `%` format bug in `_conform_blank_cells`; f-strings in logging calls; Artifacts message says `start_run`. | Lazy `%s` args; ruff `G` rules catch these. | 0 | Done |
| CR-053 | Dead code | `_passes_security_matrix`, `filter_on_keys` **(verify)**, commented-out save, no-op latin-1 `"�C"` replace. | Delete. | 0 | Done |
| CR-054 | Formatting | Lowercasing column names can collide; sort temp column names may clash with real columns. | Detect collisions; use reserved prefixes. | 3 | Open |
| CR-056 | Security tooling | First local Bandit scan (18 Dec 2026) reported 7 Low-severity findings (B406, B105 x2, B101 x3, B606); no Medium/High findings. | Triage against code semantics. Replace production asserts with explicit runtime checks if required; document narrow justified suppressions for heuristic hits. Details below. | 1 | Open |
| CR-057 | Ruff baseline | `uv run poe check` is wired, but the current lint run reports existing findings, including broad exception catches. These need contextual review; broad catches are not automatically defects in every boundary handler. | Triage findings file-by-file; narrow catches where practical, preserve deliberate boundary handling with logging, and avoid blanket suppressions. | 1 | Open |

#### CR-056: first Bandit scan details

Bandit returned a non-zero status on these Low-severity findings, so the Poe security sequence stopped at the Bandit task. These are scanner findings to triage, not all confirmed vulnerabilities:

- **B406** — `src/m_wave/core/reporting/pdf/report.py:28`, import of `xml.sax.saxutils.escape`. Confirm whether it is only escaping XML output or whether any XML parsing occurs. If it is only output escaping, assess as a possible rule false positive; `defusedxml` addresses unsafe parsing and is not automatically a replacement for an escaping function.
- **B105** — `src/m_wave/core/reporting/pdf/utils.py:58`, `PASS = "pass"`; this appears to be a report-status label, not a password.
- **B101** — `src/m_wave/wavepacks/example/processor.py:69`, `assert report is not None`.
- **B606** — `src/m_wave/wavepacks/mtl/gui.py:297`, `os.startfile(MTL_DEMO_VIDEO_PATH)`. Confirm the path is a trusted application resource and not user-controlled before deciding whether this is a false positive.
- **B105** — `src/m_wave/wavepacks/mtl/operations/compare.py:808`, `blank_token = ""`; this appears to be an empty-cell marker, not a credential.
- **B101** — `src/m_wave/wavepacks/mtl/processor.py:98` and `:200`, `assert report is not None`.

For the three production `assert` checks, use explicit `if ... is None: raise ...` checks if the condition must be enforced at runtime; Python can remove `assert` statements when running optimized bytecode. For the heuristic findings, first confirm their use and trust boundaries; if they are benign, prefer a narrow, explanatory suppression over disabling the Bandit rule globally.

#### CR-057: first Ruff baseline

The configured `check` sequence runs `ruff check src` followed by `ruff format --check src`. The owner reports lint failures, including broad exception catches. Review each at its call boundary: narrow exceptions where recovery or user-facing error handling can be more specific; retain broad catches only where they are deliberate boundaries and preserve traceback/context. Do not apply a blanket noqa or mass rewrite.

#### CR-058: first dependency-audit baseline

The initial local audit listed `certifi==2026.7.22` and `filelock==4.0.12` as vulnerable, with available fix versions in the audit output. Updating an installed package with `uv pip` changed only the environment; the lockfile remained authoritative and `uv run` restored the locked version. Use `uv lock --upgrade-package PACKAGE_NAME`, then `uv sync --locked --all-groups`, verify the resulting `uv.lock` diff, and rerun the audit. The current Poe task includes `--skip-editable`, so the local `m-wave` package is not sent to PyPI for auditing.

## 4. Planned work (supplied by the project owner, not code-reviewed)

Priority reflects dependency order and risk, not business value, which is yours to set.

| ID | Item | Priority | Depends on | Notes, risks and review hooks | Phase | Status |
|---|---|---|---|---|---|---|
| PW-01 | **GUI update to PySide6** | High (large) **v2 Tk coupling points:** `Notifier` Messagebox, `JournalDisplay`, `UIRefs`, `GUIUpdateDispatcher` polling, `core/utils.py` widgets, `gui_frame` (see CR-043). | PW-08, CR-010, CR-011, CR-019, PW-09 | Replaces `ttkbootstrap`. The GUI-independent processing and reporting layer should be untouched. Replace the `GUIUpdateDispatcher` polling with Qt signals/slots. Replace theme handling (`THEMES`) with Qt styling. Re-do PyInstaller spec and hidden imports. Exe size and startup time will change (the README is already sensitive to this). **Check licensing (LGPL) and internal approved-software status before starting.** Test headless via `pytest-qt`. | 7 | Open |
| PW-02 | **Report naming update:** `[TIMESTAMP][APPEND/COMPARE]_CustomReportName/FilterInput` | High (small) | CR-002, CR-009 | The `/` in the pattern cannot appear in a Windows folder name. Decide the separator (e.g. `_`, `-`, or a sub-folder). Timestamps must avoid `:`. Define case rules and the max length. Update `ReportRequest.create`, the README and the file-name tests together. Existing reports keep the old names, so any tooling that parses them needs a fallback. | 4 | Open |
| PW-03 | **Lightweight release/version checker** | Medium (small) | CR-012, CR-022 | Read the current version from package metadata. Compare to a small manifest on an approved internal location (e.g. SharePoint or the GitLab release). Short timeout, background thread, non-blocking, offline-safe. Notify only; **no auto-update** in a validated tool. Put the app version in every journal and PDF header (verify it already is). | 8 | Open |
| PW-04 | **PI Web API data acquisition** | Medium (large) | CR-003, CR-004, PW-02 | Introduce an `InputSource` abstraction (PI Builder CSV, PI Web API) that yields a DataFrame, so `prepare_tables` doesn't care. Needs auth design (Kerberos/Negotiate vs basic), timeouts, retries, pagination, and clear errors. No secrets in the repo (gitleaks pre-commit). For traceability, record server, endpoint, query, time and API version in the journal and as an artifact. New dependency (`httpx` or `requests` plus an auth plugin) to vet with `pip-audit`. Network access in CI: mock it. | 8 | Open |
| PW-05 | **Intentional report names that don't rely on filters** | High (small) **v2:** `report_name` currently returns the filter; download misuses the filter field to carry its name. | PW-02 | Today the report name is derived from table and filter (`request.report_name`, "Unfiltered Report"). Add an explicit user-supplied name field, validated and sanitised (CR-009). Define precedence between custom name and filter in the folder name. Needs a GUI field (build it once, in PySide6, if PW-01 is close). | 4 | Open |
| PW-06 | **PDF reviewer sign-off section** (`Reviewed By: ____  Review Date: ____`) | Medium (small) | CR-005, CR-017 | Add to the shared PDF template so it appears in every report type (compare, append, download, error). Must be on every page set or the final page, with enough space for a handwritten signature and date. Pair with report ID, app version, and run date on the same page so a signed page is traceable. Confirm the wording and any required fields with QA. | 4 | Open |
| PW-07 | **Updated launcher layout** | Low–Medium | PW-01 | Do it in PySide6, not twice. Use `WavePackSpec` (CR-011) for the cards (name, description, official/validated badge). | 7 | Open |
| PW-08 | **Professional code restructure** | High (large) | Phases 1–3 | Target layout in section 6. Executed as small PRs: composition root, `core/ui`, `core/config`, `core/reporting/pdf`, `wavepacks/` rename, `operations/` naming. README updated in each PR. | 6 | Open |
| PW-09 | **Define safe shutdown routes** | High (medium) | CR-006 | Enumerate and design each route: (a) close while idle, (b) close during a run (currently blocked with a warning; keep or offer cancel), (c) Excel crashes or is closed by the user mid-run, (d) unhandled exception in a worker, (e) OS logoff, Ctrl+C or SIGTERM, (f) hung worker. For each: what is saved, what the report says (add an `INTERRUPTED` status to the PDF/journal footer), what is cleaned (Excel instances, temp files, partial copies of the MTL), and confirmation that the original MTL is never written to. Use cooperative cancellation (a token checked between phases) and a joined, non-daemon worker with a timeout instead of a daemon thread. Add an `atexit` hook as a last resort. | 5 | Open |
| PW-10 | **Professional WavePack GUI update** | Medium | PW-01, PW-07, PW-05 | Standardise the base WavePack frame (header, inputs, options, run controls, output panel) so MTL and future packs share one layout. Accessibility, DPI scaling (replaces `apply_scaled_geometry`), consistent fonts and spacing. | 7 | Open |

## 5. Suggested change order

Each phase should merge to the branch independently and leave the app releasable.

| Phase | Goal | Items | Why here |
|---|---|---|---|
| **0. Quick fixes** | Remove wrong-but-cheap behaviour. No restructuring. | ~~CR-001, CR-006 (COM init), CR-007, CR-008, CR-016, CR-025, CR-031, CR-032, CR-033, CR-036, CR-037, CR-041, CR-042, CR-051, CR-052, CR-053~~, CR-021 (reopened) | Completed items are marked Done in the findings tables; CR-021 was reopened after reviewing the current GUI default. |
| **1. Tooling baseline** | Make later changes safe and repeatable. | ~~CR-045, CR-010, CR-013, CR-022~~, CR-015, CR-028, CR-029, CR-034, CR-046, CR-050, CR-056-CR-058 | The lockfile and local task entry points exist. Remaining work is lint/audit triage, packaging metadata, config work, and the legacy security wrapper decision; defer CI. |
| **2. Safety net** | Characterise current behaviour. | CR-014, CR-009 | Golden-file tests for compare, append, formatting and filename sanitising. These must pass unchanged through Phase 3. |
| **3. Operations refactor** | Remove the processor, fix state leaks and duplication. | CR-003, CR-004, CR-005, CR-017, CR-024, CR-035, CR-038, CR-039, CR-040, CR-049, CR-054, CR-055 | Highest correctness value. Prerequisite for PI Web API and for any new workflow. |
| **4. Reporting features** | Naming, custom names, sign-off. | CR-002, CR-044, PW-02, PW-05, PW-06 | GUI-independent, so it is done once before the PySide6 migration. One PDF-template change instead of two. |
| **5. Safe shutdown** | Define behaviour, then implement. | CR-006 (shutdown), CR-047, CR-048, PW-09 | Decide shutdown semantics before porting the close logic into a new GUI toolkit. |
| **6. Restructure** | Final layout. | PW-08, CR-011, CR-012, CR-018, CR-019, CR-020, CR-023, CR-026, ~~CR-027~~, CR-030, CR-043 | Do after tests and the operations refactor so the moves are mechanical. README updated per PR. |
| **7. PySide6 and GUI** | New toolkit and layouts. | PW-01, PW-07, PW-10 | Needs a decoupled core (Phase 6) and settled shutdown rules (Phase 5). Do the launcher and WavePack layout once. |
| **8. New capabilities** | Features that sit on the cleaned core. | PW-04, PW-03 | PI Web API needs the `InputSource` seam from Phase 3. The version checker needs paths/config from Phase 6. Can run in parallel with Phase 7. |
| **9. Release hardening** | Docs and packaging. | CR-018, CR-029 (finish), changelog, version stamping, exe version info | Final verification of the build and documentation. |

### Key dependencies

- PW-01 (PySide6) should **not** start before CR-010, CR-011, CR-019 and PW-09 are done. Otherwise Tk assumptions get ported.
- PW-02, PW-05 and PW-06 all touch `ReportRequest` and the PDF template. Do them together.
- PW-04 requires the shared `prepare_tables` pipeline (CR-004).
- CR-043 (UI out of core) must precede PW-01.
- CR-045 (.gitignore) must precede CR-013 and CR-015, or the lockfile and configs are silently untracked.
- Fix CR-033 and CR-034 before relying on append runs for records.
- CR-014 (tests) gates Phases 3, 6 and 7. Don't start those without golden tests.

## 6. Target structure (reference)

```
src/m_wave/
  __main__.py              # calls app.main()
  app.py                   # composition root: builds App, registers WavePacks
  core/
    config/                # paths.py, preferences.py
    ui/                    # theme, geometry, dispatcher/events, about, menus
    reporting/             # journal, artifacts, notifier, debug_log, reporter, pdf/
    wavepack/              # base GUI, base controller, registry, WavePackSpec
  launcher/
  wavepacks/               # renamed from extensions/
    mtl/
      gui.py, controller.py, pdf_template.py, config.py, paths.py
      operations/          # context.py, prepare.py, compare.py, append.py, download.py
      format/
    example/               # dev only
tests/
  fixtures/                # golden CSV and workbook files
```

## 7. Open questions

1. **Resolved:** Merck GitLab (`gitlab-ce.merckgroup.com`) is the canonical remote (`origin`); GitHub is a mirror for backup and access outside the company.
2. Is there a validation or QA process that must approve changes to the PDF template, report naming, or the new sign-off wording? (PW-02, PW-06)
3. Do downstream users or scripts parse the existing report folder names? (PW-02)
4. Is PySide6 (LGPL) on the approved internal software list? (PW-01)
5. Should a user be able to cancel a running process, or should closing remain blocked? (PW-09)
6. What authentication does the target PI Web API server use? (PW-04)
7. Where would the release manifest live, and who publishes it? (PW-03)
8. **Resolved:** Deny entries are not currently part of the validated security strings; no further M-WAVE work is planned unless scope changes. (CR-037)
9. Which findings marked **(verify)** have been confirmed? Update this document as they are.
10. Should records missing on one side make a comparison FAIL or ERRORED? (CR-038)
11. **Resolved:** No; `.xlsm` is not an in-scope MTL/CMD format. (CR-041)

## 8. Tracking summary

| Category | Count | Done |
|---|---|---|
| High findings | 11 | 5 |
| Medium findings | 28 | 8 |
| Low findings | 19 | 8 |
| Planned work | 10 | 0 |
| **Total** | **68** | **21** |

_Update the Status column as items are completed, and record the date and PR reference in a change log below._

### Change log

| Date | Item(s) | Change | PR / commit |
|---|---|---|---|
| 14 Dec 2026 | All | Document created from review plus planned work | n/a |
| 14 Dec 2026 | CR-002, 006, 012–015, 022, 029, 031, 032, PW-01/05/06/09; new CR-033–054 | v2: full-branch verification on GitHub; findings added, phases and counts updated | n/a |
| 16 Dec 2026 | CR-055 | Added from v1.0.0 field report (Excel RPC failures during extraction) | n/a |
| 18 Dec 2026 | CR-015, CR-046, Phase 1 | Clarified that the current branch focuses on local tooling; automated CI is deferred to a later update branch. | n/a |
| 18 Dec 2026 | CR-022 | Marked complete per owner confirmation; Merck GitLab is canonical (`origin`) and GitHub is a mirror. Latest implementation was not independently re-reviewed. | n/a |
| 18 Dec 2026 | CR-015, CR-028, CR-056 | Recorded Poe security run and Bandit baseline: seven Low-severity findings, no Medium/High; CR-015 and CR-028 marked In progress pending triage and remaining cleanup. | n/a |
| 18 Dec 2026 | CR-013, CR-015, CR-028, CR-029, CR-045, CR-056-CR-058 | Updated against GitHub mirror v1.4.8 and owner-run tooling output; docs prepared for the planned v1.4.9 update. Local checks are present but not yet clean; automated CI remains deferred. | n/a |
| 18 Dec 2026 | CR-021 | Reopened after reviewing current `core/ui/gui.py`: `DEFAULT_THEME` is a one-item tuple where the theme API expects a string. | n/a |
| 18 Dec 2026 | CR-027 | Marked Done after confirming the current mirror has PDF implementation grouped under `core/reporting/pdf/`; updated Phase 6 and totals. | n/a |

