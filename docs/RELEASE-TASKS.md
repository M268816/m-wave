# M-WAVE Release work tracker


| Field | Value |
|---|---|
| **Baseline reviewed** | GitHub mirror `M268816/m-wave`, branch `refactor/cleanup`, version **2.0.0-rc.1**, commit [`2e321807b6148fa818751029840328ab9c9d3587`](https://github.com/M268816/m-wave/commit/2e321807b6148fa818751029840328ab9c9d3587) |
| **Review date** | 21 Dec 2026 |
| **Canonical repository** | Merck GitLab (`origin`); GitHub is a mirror used for this review. |
| **Tracker location** | Local working document; do not commit unless intentionally agreed. |
| **Review limits** | Source review only. Tests, `poe check`, security scans, packaging, and Windows runtime smoke tests were **not run**. |


## How to use this tracker

- **Priority:** **P1** = resolve before a stable 2.0.0 release; **P2** = next planned maintenance release; **P3** = backlog / optional improvement.
- **Criticality:** **C1** = risk of wrong data, versioning, or report outcome; **C2** = workflow, release, security, or traceability risk; **C3** = polish, performance, or future capability.
- **Status:** **Open**, **Decision needed**, **In progress**, or **Verify**. No item is marked complete based only on this source review.
- **Work steps** describe a suggested implementation sequence; **acceptance checks** are the evidence required before closing.

## Review scope and evidence

Compared the RC1 source and project files against the previous local tracker and planned work in this conversation. Findings are based on source inspection of the MTL append/compare/config paths, task/UI flow, packaging, security script, docs, project metadata, and file listing. Relevant starting points are linked per item. This does not establish that RC1 builds or runs correctly on Windows.

## Priority 1 — data correctness and release blockers

### MW-001 — Complete MTL-only column behavior for Append
**Priority:** P1 · **Criticality:** C1 · **Status:** Done

The RC1 config defines `mtl_only_columns` (including GxP `Asset Details`), but the append path still treats all MTL columns except `Version` as required CSV fields. Insert/update logic also needs to guarantee that an MTL-owned value is never sourced from the CSV or overwritten. Wave 1.0 config compatibility is out of scope: users must replace the Wave 1.0 installation/configuration with Wave 2.0.

**Work steps**
1. Treat the Wave 2.0 config schema as the only supported schema; require `mtl_only_columns` and report a clear configuration error if it is missing or invalid.
2. Exclude `Version` and configured MTL-only columns from required CSV columns and change detection.
3. Ignore/log MTL-only columns if present in the CSV; on inserts initialize those fields blank except app-managed `Version`; on updates preserve existing MTL-owned values.
4. Add tests for required Wave 2.0 config validation, GxP `Asset Details`, missing MTL-only CSV columns, insert, update, and extra CSV columns.

**Acceptance:** Append succeeds when the PI Builder export omits MTL-only columns; inserts leave user-maintained columns blank and set `Version`; updates preserve those cells even if a CSV contains a conflicting value; normal missing required columns still stop with a clear message.

**Evidence:** [`append.py`](https://raw.githubusercontent.com/M268816/m-wave/refactor/cleanup/src/m_wave/wavepacks/mtl/operations/append.py), [`config.py`](https://raw.githubusercontent.com/M268816/m-wave/refactor/cleanup/src/m_wave/wavepacks/mtl/config.py), [`mtl_config.json`](https://raw.githubusercontent.com/M268816/m-wave/refactor/cleanup/src/m_wave/assets/configurations/mtl_config.json)

### MW-002 — Make datetime parsing explicit and non-lossy
**Priority:** P1 · **Criticality:** C1 · **Status:** Open

Date normalization can infer ambiguous day/month order and coerce unparseable strings to `NaT`. That can make distinct invalid Compare values appear blank/equal, or make an invalid Append value behave like a blank that clears data.

**Work steps**
1. Define accepted date formats/Excel serial handling explicitly for supported columns.
2. Collect parse failures with row, column, and source context; report them in the journal/artifact and stop or mark the run according to a deliberate policy rather than silently coercing.
3. Ensure invalid input is not treated as an instruction to clear an existing MTL value.
4. Add tests for ambiguous dates, serials, supported forms, invalid text, and blank-vs-invalid behavior in both Compare and Append.

**Acceptance:** Inputs are parsed deterministically; invalid dates are visible and cannot silently produce a passing comparison or clear stored data.

**Evidence:** [`inputs.py`](https://raw.githubusercontent.com/M268816/m-wave/refactor/cleanup/src/m_wave/wavepacks/mtl/operations/inputs.py), [`formatting.py`](https://raw.githubusercontent.com/M268816/m-wave/refactor/cleanup/src/m_wave/wavepacks/mtl/operations/formatting.py)

### MW-003 — Prevent re-append from reusing an old revision
**Priority:** P1 · **Criticality:** C1 · **Status:** Open

Append creates an output workbook while retaining the original Revision History. Using that generated output as the next source can read the old revision and assign the same next version again.

**Work steps**
1. Choose a safe policy: preferably identify generated outputs using a durable marker/metadata rather than relying only on a filename suffix.
2. Refuse or explicitly warn/confirm before using a previously generated append output; alternatively update revision history correctly if that is supported.
3. Ensure rejected runs do not create a misleading output artifact and explain how to restart from the authoritative source.
4. Add a regression test for a second append attempt.

**Acceptance:** A repeat append cannot silently produce duplicate revision/version values.

**Evidence:** [`append.py`](https://raw.githubusercontent.com/M268816/m-wave/refactor/cleanup/src/m_wave/wavepacks/mtl/operations/append.py), [`excel.py`](https://raw.githubusercontent.com/M268816/m-wave/refactor/cleanup/src/m_wave/wavepacks/mtl/operations/excel.py)

**Development Comments:** This should probably be set in the wave standard operation procedure (SOP) document. Maybe warn against it, but it should be up to the user to make sure they are appending to the correct document. In the future, we might want to create an automatic revision note, with a bumped revision number, then reload the newly created apended document as the current MTL Input as a "nice to have." but right now, users should append data, make their own revision notes, then go through the process of a revision update. This gets tricky when multiple people need to make append procedures on the same revision, so automation for that work process would be nice to have. Maybe the append process can have options for "update the MTL to the new revision (creates a final)", "append new revision notes for concurrent development (creates a working copy for multiple additions that adds a revision +1)", "append in place (use the current revision as the upsert revision for concurrent development, uses the revision already set instead of +1 the version)"

### MW-004 — Make one-sided Compare records fail the report
**Priority:** P1 · **Criticality:** C1 · **Status:** Open

**Owner decision:** Records found on only one side must produce **FAIL**. RC1 still returns `ERRORED` for any non-matching comparison, so the chosen behavior is not implemented. Column-only structural differences are a separate policy decision and should not be silently conflated with unmatched records.

**Work steps**
1. Separate record-only mismatches from missing/extra columns in result classification.
2. Return FAIL for records only in MTL or only in PI Builder, and include counts and useful record identifiers in the journal/report.
3. Keep structural column mismatch as ERRORED unless the owner chooses otherwise.
4. Add isolated tests for only-MTL records, only-CSV records, both directions together, and column-only mismatch; update README and changelog.

**Acceptance:** Each record-only mismatch yields FAIL with accurate directional counts; no-data-mismatch reports still PASS; structural input errors remain clearly distinct.

**Evidence:** [`compare.py`](https://raw.githubusercontent.com/M268816/m-wave/refactor/cleanup/src/m_wave/wavepacks/mtl/operations/compare.py), [`test_compare_and_append.py`](https://raw.githubusercontent.com/M268816/m-wave/refactor/cleanup/tests/mtl/test_compare_and_append.py)



## Priority 2 — robustness and release quality

### MW-005 — Detect case-folded Compare column collisions
**Priority:** P2 · **Criticality:** C2 · **Status:** Open

Compare normalizes column labels to lowercase; distinct source columns that differ only by case can collapse to a duplicate name and produce ambiguous results.

**Work steps:** Validate uniqueness after normalization; stop before comparison and report the conflicting original labels; add tests for case-only duplicates and ordinary unique headers.

**Acceptance:** Ambiguous normalized headers never reach comparison and the user sees which columns conflict.

**Evidence:** [`compare.py`](https://raw.githubusercontent.com/M268816/m-wave/refactor/cleanup/src/m_wave/wavepacks/mtl/operations/compare.py)

**Development Comments:** All column names should be collected and defined by the PI system through PI Builder exports, even in the MTL. Changes to these column names, if found to be erroneous shall be updated in a new revision of the MTL to work with the m-wave.

### MW-006 — Resolve supported Excel extension policy
**Priority:** P2 · **Criticality:** C2 · **Status:** Decision needed

The MTL picker accepts `.xlsx` and `.xlsm`, while the earlier scope decision was that macro-enabled workbooks are out of scope.

**Work steps:** Confirm whether `.xlsm` is supported; if not, remove it from picker and validation. If yes, document macro-preservation limitations and test read/write/export without executing macros.

**Acceptance:** Picker, validation, user guidance, and tests agree on supported file types.

**Evidence:** [`view.py`](https://raw.githubusercontent.com/M268816/m-wave/refactor/cleanup/src/m_wave/wavepacks/mtl/view.py)

### MW-007 — Complete RC1 release verification
**Priority:** P1 · **Criticality:** C2 · **Status:** Verify

This review did not run automated checks or produce/run the packaged Windows app. Source inspection cannot confirm release readiness.

**Work steps:** Run `uv sync --locked --all-groups`, `uv run poe check`, `uv run poe security`, and `uv run poe build-exe`; record tool versions, results, and intentional exclusions. On Windows, smoke-test the delivered `dist/m-wave/` folder, app startup, and known Import, Compare, and Append examples with representative workbooks.

**Acceptance:** Dependency sync and checks pass or documented findings have owners; the packaged app launches, completes representative workflows, and writes reports/logs to expected writable locations.

**Evidence:** [`pyproject.toml`](https://raw.githubusercontent.com/M268816/m-wave/refactor/cleanup/pyproject.toml), [`build_exe.py`](https://raw.githubusercontent.com/M268816/m-wave/refactor/cleanup/setup/build_exe.py)

### MW-008 — Move security scans to Poe and preserve JSON results
**Priority:** P2 · **Criticality:** C2 · **Status:** Done

The security scan workflow is being moved from `security_check.bat` into Poe tasks. The three JSON reports should remain available under `security_checks/`, and the overall task must accurately reflect failures without stopping before later scanners run. CI remains intentionally deferred.

**Work steps:** Define one task per scanner with outputs `sec-pip-audit.json`, `sec-bandit.json`, and `sec-gitleaks.json`; make the sequence continue through all scanners but return nonzero if any scanner fails; ignore generated reports in Git; document that Gitleaks is an external executable while Bandit and pip-audit are Python dev tools; test both clean and failing scan paths.

**Acceptance:** `uv run poe security` creates fresh, valid JSON reports for each available scanner, runs later scanners after an earlier failure, and returns nonzero if any required scan fails. No generated reports are accidentally committed.

**Provided scan baseline (21 Dec 2026):** Gitleaks report is empty (`[]`). pip-audit reported zero vulnerabilities among the non-editable package entries; the editable `m-wave` distribution was skipped. Bandit findings are tracked in MW-009.

**Evidence:** Provided reports `sec-gitleaks.json`, `sec-pip-audit.json`, and `sec-bandit.json`; [`security_check.bat`](https://raw.githubusercontent.com/M268816/m-wave/refactor/cleanup/security_checks/security_check.bat); [`pyproject.toml`](https://raw.githubusercontent.com/M268816/m-wave/refactor/cleanup/pyproject.toml)

### MW-009 — Resolve and document Bandit findings
**Priority:** P2 · **Criticality:** C2 · **Status:** Open

The provided Bandit JSON contains **8 low-severity findings** (0 medium, 0 high): five B101 assertions, two B406 warnings for `xml.sax.saxutils.escape`, and one B105 warning for the `RunStatus.PASS = "pass"` label.

**Work steps**
1. Replace the five runtime assertions with explicit checks and meaningful errors: `mtl/logic.py` lines 103, 147, and 174; `mtl/operations/workbook.py` line 89; and `mtl/view.py` line 213. Add tests for missing request paths, invalid table bounds, and missing config as appropriate.
2. Review B406 in `core/reporting/pdf/components.py` line 10 and `core/reporting/pdf/error_report.py` line 14. Confirm the imported `escape` function is used only to escape report output, not to parse untrusted XML. If confirmed, add a narrowly scoped Bandit justification/suppression; `defusedxml` is for safe XML parsing and is not a drop-in replacement for output escaping.
3. Review B105 in `core/reporting/status.py` line 14. Confirm `"pass"` is a report status label, not a credential; if confirmed, document/suppress only that finding narrowly without changing the report status contract.
4. Rerun Bandit and inspect the new JSON; record any remaining findings and why they are accepted or still need remediation.

**Acceptance:** The five assertions are replaced with runtime-enforced validation; B406/B105 are either corrected or narrowly justified based on verified use; no unexplained findings remain in the updated scan.

**Evidence:** Provided `sec-bandit.json`; locations in `src/m_wave/core/reporting/pdf/components.py`, `src/m_wave/core/reporting/pdf/error_report.py`, `src/m_wave/core/reporting/status.py`, `src/m_wave/wavepacks/mtl/logic.py`, `src/m_wave/wavepacks/mtl/operations/workbook.py`, and `src/m_wave/wavepacks/mtl/view.py`.





## Priority 2 — reporting, packaging, and operational safety

### MW-010 — Add input/run provenance to reports
**Priority:** P2 · **Criticality:** C2 · **Status:** Open

The journal records some run metadata, but the PDF does not provide enough provenance to identify the app/config/input versions used.

**Work steps:** Add app version, config SHA-256, MTL and CSV input SHA-256, MTL revision, and timezone/UTC offset to the journal and a compact PDF block. Avoid exposing unnecessary local paths or sensitive data. Test hashes against the exact inputs used.

**Acceptance:** A reviewer can identify the exact inputs and configuration for a report; tests verify each provenance value.

**Evidence:** [`reporter.py`](https://raw.githubusercontent.com/M268816/m-wave/refactor/cleanup/src/m_wave/core/reporting/reporter.py), [`builder.py`](https://raw.githubusercontent.com/M268816/m-wave/refactor/cleanup/src/m_wave/core/reporting/pdf/builder.py)

### MW-011 — Add a reviewer sign-off section to PDFs
**Priority:** P2 · **Criticality:** C2 · **Status:** Done

The planned reviewer sign-off block is not present in the shared report components/templates.

**Work steps:** Confirm final wording/fields with the report owner or QA; implement a shared final-page block with `Reviewed By: __________` and `Review Date: __________`; preserve report ID/version association; test every report type and page-break behavior.

**Acceptance:** Applicable PDFs have legible sign-off fields on the last page and the approved wording.

**Evidence:** [`components.py`](https://raw.githubusercontent.com/M268816/m-wave/refactor/cleanup/src/m_wave/core/reporting/pdf/components.py), [`builder.py`](https://raw.githubusercontent.com/M268816/m-wave/refactor/cleanup/src/m_wave/core/reporting/pdf/builder.py)

### MW-012 — Implement intentional report naming
**Priority:** P2 · **Criticality:** C2 · **Status:** Decision needed

Append/Compare names are derived from operation, worksheet, and filter; there is no intentional custom-name input, and Download has a fixed title.

**Work steps:** Add an optional custom report name to the request/UI; decide whether it replaces or supplements the filter; generate the requested timestamp + operation + custom-name/filter pattern; sanitize path separators, reserved names, whitespace, and length; retain a sensible Download default.

**Acceptance:** Custom names work for Append, Compare, and Download; blank names fall back consistently; safe-name and precedence tests pass.

**Evidence:** [`models.py`](https://raw.githubusercontent.com/M268816/m-wave/refactor/cleanup/src/m_wave/wavepacks/mtl/models.py), [`reporter.py`](https://raw.githubusercontent.com/M268816/m-wave/refactor/cleanup/src/m_wave/core/reporting/reporter.py)

### MW-013 — Move mutable user data out of the application folder
**Priority:** P2 · **Criticality:** C2 · **Status:** Decision needed

The one-folder build uses `flet pack -D`, but runtime paths still place logs, reports, preferences, config overrides, and stored MTL files near the app. A protected install location can block writes; replacing the app folder can lose user data.

**Work steps:** Choose per-category destinations (recommended: preferences/config/imports under `%LOCALAPPDATA%\M-WAVE`; reports under Documents; logs under LocalAppData); define migration/fallback behavior; keep bundled read-only assets separate; test packaged and development runs.

**Acceptance:** Installation in a non-writable directory works, user data survives upgrades, and existing files are not silently moved or deleted.

**Evidence:** [`paths.py`](https://raw.githubusercontent.com/M268816/m-wave/refactor/cleanup/src/m_wave/core/paths.py), [`build_exe.py`](https://raw.githubusercontent.com/M268816/m-wave/refactor/cleanup/setup/build_exe.py)

### MW-014 — Embed Windows executable version metadata
**Priority:** P2 · **Criticality:** C2 · **Status:** Open

The About screen reads package version metadata, but Windows executable file/product version and publisher metadata are not configured.

**Work steps:** Pass version fields from project metadata into the Flet/PyInstaller build; define product/company/copyright values; verify Windows Explorer Properties and app surfaces.

**Acceptance:** The distributed executable's product/version details agree with About and release notes.

**Evidence:** [`build_exe.py`](https://raw.githubusercontent.com/M268816/m-wave/refactor/cleanup/setup/build_exe.py), [`pyproject.toml`](https://raw.githubusercontent.com/M268816/m-wave/refactor/cleanup/pyproject.toml)

### MW-015 — Reconcile user-facing docs and build instructions
**Priority:** P2 · **Criticality:** C2 · **Status:** Open

RC1 docs have stale/inconsistent details: README describes one-sided Compare records as ERRORED; the build-script docstring says one-file / `dist/m-wave.exe` while the command uses one-folder `-D`; the changelog URL points to the wrong location; hot-reload instructions should be discoverable; and generated-spec statements need reconciliation.

**Work steps:** Update README behavior/setup/dev commands and output layout; correct the build docstring and changelog URL/release headings; remove obsolete tracker references; verify commands against current project config/build script.

**Acceptance:** README, changelog, project URL, and build script consistently describe RC1; commands are copy/paste-tested by a developer.

**Evidence:** [`README.md`](https://raw.githubusercontent.com/M268816/m-wave/refactor/cleanup/README.md), [`CHANGELOG.md`](https://raw.githubusercontent.com/M268816/m-wave/refactor/cleanup/docs/CHANGELOG.md), [`pyproject.toml`](https://raw.githubusercontent.com/M268816/m-wave/refactor/cleanup/pyproject.toml), [`build_exe.py`](https://raw.githubusercontent.com/M268816/m-wave/refactor/cleanup/setup/build_exe.py)

### MW-016 — Ignore generated Flet icon artifacts
**Priority:** P3 · **Criticality:** C3 · **Status:** Validate

A `generated-*.ico` file can appear during local builds and should not be committed if it is build output.

**Work steps:** Confirm no generated icon is intentionally tracked; add a scoped ignore rule; untrack any generated output only if present.

**Acceptance:** Build-created icons remain untracked while the source WAVE icon remains versioned.

**Evidence:** [`.gitignore`](https://raw.githubusercontent.com/M268816/m-wave/refactor/cleanup/.gitignore)

### MW-017 — Define and test safe shutdown routes
**Priority:** P2 · **Criticality:** C2 · **Status:** Decision needed

The window blocks normal close during work, but worker threads are daemonized and there is no cooperative cancellation state. Hung Excel operations and OS shutdown need explicit handling.

**Work steps:** Document idle, busy, revision-read, hung-worker, and OS logoff behavior; decide whether to keep blocking close or add cancellation; if cancellation is chosen, implement checkpoints and an explicit interrupted result; safely identify/clean incomplete copies without touching source files.

**Acceptance:** Each shutdown route has defined messaging and tests; interruption cannot be reported as success or corrupt the authoritative MTL.

**Evidence:** [`task_runner.py`](https://raw.githubusercontent.com/M268816/m-wave/refactor/cleanup/src/m_wave/core/task_runner.py), [`main_window.py`](https://raw.githubusercontent.com/M268816/m-wave/refactor/cleanup/src/m_wave/shell/main_window.py)

## Priority 3 — backlog and measured improvements

### MW-018 — Measure MTL revision-read performance before optimizing
**Priority:** P3 · **Criticality:** C3 · **Status:** Open

Revision reading may be slow for large workbooks, but no representative benchmark is recorded.

**Work steps:** Log elapsed time and workbook size for representative MTLs; profile before changing implementation; if needed, test a read-only approach that handles merged revision cells correctly.

**Acceptance:** Keep current code if measurements do not justify a change; otherwise demonstrate equivalent revision results and a material improvement.

**Evidence:** [`excel.py`](https://raw.githubusercontent.com/M268816/m-wave/refactor/cleanup/src/m_wave/wavepacks/mtl/operations/excel.py)

**Developer Comments**: Elapsed time is being captured, averages to about 20 seconds per read. No dicision made on if we need to change this process.

### MW-019 — Add an offline-safe release/version checker
**Priority:** P3 · **Criticality:** C3 · **Status:** Open

This planned feature has not been started.

**Work steps:** Choose an approved manifest location and owner; implement a non-blocking background check with timeout/offline handling; notify only and never auto-update; test current/newer/unavailable/malformed responses.

**Acceptance:** Network failure does not delay launch or disable workflows; nothing is downloaded or installed automatically.

### MW-020 — Add PI Web API as an input source
**Priority:** P3 · **Criticality:** C3 · **Status:** Open

This planned feature has not been started. The source abstraction and authentication model need design.

**Work steps:** Define the source interface and supported queries; approve authentication and secret storage; record server/query provenance without secrets; mock paging, errors, and normalization before integration.

**Acceptance:** API data uses the same validated preparation path as file inputs; secrets never enter logs/reports; failures are actionable.

### MW-021 — Distinguish slow work from stalled work in the UI
**Priority:** P3 · **Criticality:** C3 · **Status:** Open

The busy animation communicates activity, but long operations without progress events can still look frozen.

**Work steps:** Track the last progress/status event; after a conservative threshold show a neutral “still working; last update …” message; reset it on progress/completion; do not infer failure or offer unsafe cancellation based only on elapsed time.

**Acceptance:** The status helps users recognize a long operation without falsely claiming it is hung.

### MW-022 — Add Advanced filtering features.
**Priority:** P3 · **Criticality:** C3 · **Status:** Open

Advanced filtering features requested. being able to add more arguments and negative statements would help users filter appropriatly.

**Work steps:** Not sure yet, but I need to add symbols like "NOT=<some_filter>; AND=<some_filter>; OR=<some_filter>;". using a ";" to separate statements seems like the right way to go for this too.

**Acceptance:** Advanced filtering can be used to remove (NOT) and operate (AND, OR) to start. 

### MW-023 — Remove Permission error spam
**Priority:** P3 · **Criticality:** C1 · **Status:** Open

Stress tests using a full PI Point comparison bogged down the new GUI significantly because the Security Error reporting does not have spam protection. 10k entries all with 2 errors per entry caused 40k rows of spam that caused the app to slow significantly

**Work steps:** Not sure yet, but I need to add spam protection, or remove the errors from the journal and only report them through the pdf and csv files.

**Acceptance:** Mass security string errors stop spamming the GUI.

### MW-024 — Remove Permission error spam
**Priority:** P2 · **Criticality:** C1 · **Status:** Open

Append function of the MTL/CMD wavepack does not actually use the security string checking I don't think.

**Work steps:** Not sure yet, but I need to investigate this.

**Acceptance:** The append operation has the ability to check security strings before appeding them to the MTL/CMD.

### MW-025 — Reports should not show the first 300 items
**Priority:** P3 · **Criticality:** C1 · **Status:** Open

PDF reports should show about 50 examples, or the first 50 records of an operation then truncate after that

**Work steps:** Not sure yet, probably a single variable change

**Acceptance:** Large operations don't create PDF reports with man pages of examples, a full review will be needed anyway with that many problems.

## Suggested change order

1. **Protect data and result correctness:** MW-001–MW-004, with focused regression tests alongside each change.
2. **Establish release confidence:** MW-007; then address MW-008 and MW-009. Do not mark verification complete until Windows build and smoke tests are run.
3. **Input/report robustness:** MW-005 and MW-006; confirm `.xlsm` support policy.
4. **Reporting and operations:** MW-010–MW-017. Group shared PDF work (provenance and sign-off), then handle naming, storage, metadata, docs, icon hygiene, and shutdown.
5. **Backlog:** MW-018 measurement, MW-019 version checker, MW-020 PI Web API; MW-021 is optional UX polish.

## Decisions to confirm

- Should Compare treat columns present on only one side as **ERRORED** (recommended), distinct from the decided FAIL for one-sided records?
- Should Append reject prior generated outputs using durable workbook metadata, or safely update Revision History?
- Is `.xlsm` officially unsupported, as previously planned, or should macro-enabled workbooks be supported?
- What exact reviewer wording/fields does QA require?
- Does a custom report name replace the filter or follow it? What separator/pattern is preferred?
- Should reports go to Documents while preferences/config/imports go to LocalAppData (recommended), or elsewhere?
- Should closing remain blocked during work, or should cooperative cancellation be designed?
- Who owns the release manifest/location, and what PI Web API authentication method is approved?

## Tracker revision

21 Dec 2026 — Rebased the local tracker on mirror commit `2e321807b6148fa818751029840328ab9c9d3587` (`2.0.0-rc.1`); removed shipped/obsolete items instead of retaining a closed-items catalogue; reset active IDs; added priorities, criticality, work steps, acceptance checks, source links, and a source-only verification caveat.

22 Dec 2026 - Added MW-022, MW-023, MW-024, MW-025. Marked done: MW-008, and MW-011.

