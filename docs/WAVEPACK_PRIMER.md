# Making a WavePack

A WavePack is one tool inside M-WAVE: one screen, one kind of run, one kind of
report. This guide builds one from scratch. The finished example is already in
the code: `src/m_wave/wavepacks/csv_profile/`. Keep it open while you read.

## What you get for free

When your WavePack follows the pattern below, M-WAVE already handles:

- running your work on a background thread, so the window never freezes
- one task at a time (the Run button disables itself while busy)
- a report folder per run, with `journal.log`, `summary.pdf` and `artifacts/`
- an ERRORED PDF with the error text if your code crashes
- one result pop-up at the end of every run
- the Journal panel, progress text, themes, timestamps and the close guard
  (all Flet; your view only adds its own controls)

You write only the parts that are specific to your tool.

## The five files

```
src/m_wave/wavepacks/my_pack/
  __init__.py   registers the pack (WAVEPACK)
  models.py     the request: plain data describing what the user asked for
  logic.py      the work. NO flet here
  report.py     the PDF summary
  view.py       the screen
```

Read them in this order. Data flows one way:

```
view.py  --(request)-->  logic.py  --(report template)-->  PDF
```

## Step 1: copy the starter pack

1. Copy the folder `src/m_wave/wavepacks/csv_profile` to
   `src/m_wave/wavepacks/my_pack`.
2. In every file of the copy, replace `csv_profile` with `my_pack` in the
   imports.
3. Copy `assets/instruction_files/csv_profile_instructions.txt` to
   `my_pack_instructions.txt` and change `INSTRUCTIONS_PATH` in `models.py`.

## Step 2: describe the request (`models.py`)

The request holds everything one run needs, as plain values. It is
`frozen=True`, so nothing can change it while the run is going.

```python
@dataclass(frozen=True)
class ProfileRequest:
    csv_path: Path
    key_column: str = ""

    @property
    def report_title(self) -> str:
        return f"Profile {self.csv_path.stem}"
```

Rule: **no flet types in here.** The view reads the controls and puts their
values in the request. The logic never sees a widget.

## Step 3: write the logic (`logic.py`)

One function takes the `reporter` and the request and returns a report
template. Split the work into small step functions, each easy to test.

```python
def run_profile(reporter: Reporter, request: ProfileRequest) -> ProfileReport:
    reporter.journal.title("CSV PROFILE")
    report = ProfileReport(csv_path=request.csv_path)
    try:
        frame = read_csv(reporter, request)          # may raise RunStopped
        report.row_count = len(frame)
        report.columns = profile_columns(reporter, frame)
    except RunStopped as stop:                       # a problem the user can fix
        report.issues.append(stop.issue)
        report.status = RunStatus.FAIL
        return report

    report.status = RunStatus.FAIL if report.issues else RunStatus.PASS
    return report
```

What to use, and when:

| You want to... | Use |
|---|---|
| record a step for the reviewer | `reporter.journal.info("Read 1,204 rows")` (also `heading`, `warning`, `error`) |
| update the status text | `reporter.notifier.progress("Profiling Name", 40)` |
| save a file the reviewer can open | `reporter.artifacts.save_csv("name.csv", frame, "what it holds")` |
| ask the user Yes/No mid-run | `if not reporter.notifier.ask("Continue?"): raise RunStopped(...)` |
| stop because of bad input | `raise RunStopped("Reading the file", "The file was not found: ...")` |
| record a finding in the PDF | `report.issues.append(ReportIssue("Unique keys", "3 duplicates"))` |
| note something only you need | `reporter.debug.info("Columns: %s", columns)` |

Rules:

- **No flet, no message boxes, no `print`.** Everything goes through
  `reporter`. That is what makes the logic testable and keeps the window
  responsive.
- Catch `RunStopped` once, at the top. Do not catch `Exception`: an unexpected
  error is a bug, and the run boundary turns it into an ERRORED PDF with the
  error text and the traceback in the debug log.
- `notifier.ask` works only from the worker thread (it waits for the answer).
  In the view, use `await self.dialogs.ask(...)` inside an `async def` handler.

## Step 4: the PDF (`report.py`)

Subclass `PDFReportTemplate`, add your fields, and build the body from the
shared components so every M-WAVE PDF looks the same:

```python
@dataclass
class ProfileReport(PDFReportTemplate):
    csv_path: Path | None = None
    row_count: int = 0
    issues: list[ReportIssue] = field(default_factory=list)

    def build_components(self, text_styles, width):
        return [
            status_banner(text_styles, self.status, self.status_message, width),
            data_metric_grid(text_styles, [("Rows", thousands(self.row_count))], width),
            *issue_table_section(text_styles, self.issues, width),
        ]
```

The title, report ID, user and date are filled in for you. Other components
in `core/reporting/pdf/components.py`: `data_table`, `section_heading`,
`note_box`, `empty_state`, `file_table_section`, `on_new_page`.

## Step 5: the screen (`view.py`)

Subclass `WavePackView` and write one method, `build()`, that returns the
screen. Read the controls into a request when Run is clicked, then call
`start_report_run`:

```python
class CsvProfileView(WavePackView):
    window_size = (820, 600)
    help_menu_label = "CSV Profile Instructions"

    def build(self) -> ft.Control:
        self.file_row = FilePickerRow("CSV file", ["csv"])
        self.run_button = ft.FilledButton("Profile", on_click=self._on_run_clicked)
        self.run_buttons = [self.run_button, self.file_row]  # disabled while busy
        return ft.Column(
            [
                section("Input", self.file_row.control),
                self.journal_panel.control,      # made for you by the base class
                self.run_bar(self.run_button),   # status text + progress + buttons
            ],
            expand=True,
        )

    async def _on_run_clicked(self, _event):
        if self.file_row.selected_path is None:
            await self.dialogs.warning("Pick a CSV file first.")
            return
        request = ProfileRequest(self.file_row.selected_path)
        self.start_report_run(
            title=request.report_title,
            subtitle="CSV Profile",
            build_report=lambda reporter: logic.run_profile(reporter, request),
        )
```

The base class already made `self.journal_panel`, `self.progress_bar` and
`self.status_text`; you choose where they go. Set `self.run_buttons` and the
base class disables them while a run is busy.

Three Flet rules worth knowing:

- **Every handler runs on the one event loop.** Never do slow work in a
  handler (it freezes the window, just like Tk). Slow work goes through
  `start_report_run` or `start_background_task`.
- **Use `async def` when you need to wait for the user**: `await
  self.dialogs.ask(...)`, or the file picker. `await` pauses only that
  handler; the rest of the window keeps working.
- **You rarely call `update()`.** Flet redraws after every handler, and the
  EventPump redraws after each batch of worker events.

Other hooks you can override: `did_open` (start-up work once the screen is
showing), `show_help` (async), `on_preferences_changed`, `before_close`. For
a small job with no report (for example reading a value from a file), use
`self.start_background_task(name, work, on_done)`. If your logic uses Excel
through xlwings, pass `uses_excel=True`.

## Step 6: register it

In `my_pack/__init__.py`:

```python
def _create_view(page, services):
    from m_wave.wavepacks.my_pack.view import MyPackView   # imported only when opened
    return MyPackView(page, services)

WAVEPACK = WavePackInfo(
    name="My Pack",
    description="One sentence for the launcher.",
    create_view=_create_view,
    developer_only=True,      # hidden until validated
)
```

Then add it to `INSTALLED_WAVEPACKS` in `src/m_wave/app.py`. That is the only
file outside your folder that changes.

Developer-only packs appear on the launcher only when the environment
variable `M_WAVE_DEV_PACKS=1` is set:

```powershell
$env:M_WAVE_DEV_PACKS = "1"
uv run python -m m_wave
```

## Step 7: test the logic

Because the logic has no flet, a test is a few lines (see
`tests/csv_profile/test_csv_profile.py`):

```python
def test_clean_file_passes(tmp_path):
    csv_path = tmp_path / "input.csv"
    csv_path.write_text("Name,Value\nA,1\nB,2\n")
    request = ProfileRequest(csv_path)
    outcome = run_with_report(
        Reporter(), "t", "s", tmp_path, lambda reporter: run_profile(reporter, request)
    )
    assert outcome.status is RunStatus.PASS
```

Run `uv run poe check`. It runs Ruff, Pyright and the tests, including the
architecture tests that make sure your logic never imports flet and your
pack never imports another pack.

## Checklist

- [ ] `models.py`: a frozen request, no flet
- [ ] `logic.py`: one entry function, returns a report template, catches only `RunStopped`
- [ ] `report.py`: subclass of `PDFReportTemplate`, uses the shared components
- [ ] `view.py`: sets `journal_panel`, `progress_bar`, `run_buttons`; calls `start_report_run`
- [ ] `__init__.py`: `WAVEPACK` with a lazy `create_view`, `developer_only=True` until validated
- [ ] added to `INSTALLED_WAVEPACKS` in `app.py`
- [ ] instructions file in `assets/instruction_files/`
- [ ] tests for the logic; `uv run poe check` is clean
