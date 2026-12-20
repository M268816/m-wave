# M-WAVE architecture

This page explains how the code is put together and why. If you only want to
add a WavePack, read [WAVEPACK_PRIMER.md](WAVEPACK_PRIMER.md) instead.

## The picture

```
                       +-----------------------------------+
                       |  shell/   (the window)            |
                       |  Flet: MainWindow, EventPump,     |
                       |  launcher, About                  |
                       +-----------------+-----------------+
                                         | opens one
                                         v
   +-----------------------+   +-----------------------+   +-----------------------+
   | wavepacks/mtl         |   | wavepacks/tag_doc_gen |   | wavepacks/csv_profile |
   |  view.py   (screen)   |   |  view.py              |   |  view.py              |
   |  logic.py  (no flet)  |   |  logic.py             |   |  logic.py             |
   +-----------+-----------+   +-----------+-----------+   +-----------+-----------+
               |                           |                           |
               +---------------------------+---------------------------+
                                           | use
                                           v
                       +-----------------------------------+
                       |  core/   (shared, knows no pack)  |
                       |  events, task_runner, notifier,   |
                       |  reporting, paths, preferences,   |
                       |  wavepack (registry), ui helpers  |
                       +-----------------------------------+
```

Arrows point one way only. Three rules keep it that way, and
`tests/test_architecture.py` checks them on every test run:

1. **Only screens import flet.** That is `shell/`, `core/ui/`, each pack's
   `view.py`, and `app.py` (which starts Flet). Everything else can be
   tested without a display. Nothing imports tkinter any more.
2. **WavePacks never import each other or the shell.** A pack depends on
   `core/` and nothing else, so you can add, remove or copy one safely.
3. **`core/` knows no WavePack.** The one place that lists the packs is
   `app.py` (`INSTALLED_WAVEPACKS`).

## Threads: one rule

Flet runs every button handler, sync or `async def`, on ONE asyncio event
loop (the "UI side"). A handler that does slow work freezes the window, just
as a slow Tk command did. So:

- Work (reading workbooks, comparing, writing files) runs on **one worker thread**
  started by `core/task_runner.py`. Only one task runs at a time; the Run
  buttons are disabled meanwhile.
- The worker never touches a control. It **posts events** to one
  `EventQueue` (`core/events.py`):

  | Event | Posted by | Shown as |
  |---|---|---|
  | `LogLineEvent` | `reporter.journal.info(...)` | a line in the Journal panel |
  | `ProgressEvent` | `reporter.notifier.progress(...)` | the status text next to the progress bar |
  | `MessageEvent` | `reporter.notifier.info/warning/error(...)` | a dialog |
  | `QuestionEvent` | `reporter.notifier.ask(...)` | a Yes/No dialog; the worker waits for the answer |
  | `CallbackEvent` | the task runner when work finishes | runs `on_done(result)` on the event loop |

- The `EventPump` (`shell/event_pump.py`) is an asyncio task. It sleeps
  until the queue's wake-up call says "something arrived" (no timer), takes
  every waiting event, shows it, and redraws the page ONCE per batch.
- Dialogs (`core/ui/dialogs.py`) are `async`: code `await`s the answer
  instead of blocking. They are shown one at a time (an `asyncio.Lock`),
  each in its own small task, so the journal keeps scrolling behind an open
  dialog.
- When the window closes, the queue is closed: any open question is answered
  "no answer" so a worker can never wait forever.

## One run, start to finish

```
view._on_run_clicked()                       event loop
  request = MtlRequest(...)                  widget values, read once
  self.start_report_run(title, subtitle, build_report=lambda r: logic.run_compare(r, request))
        |
        v
TaskRunner.start(...)                        worker thread
  run_with_report(reporter, ..., build_report)
     reporter.start_report()  -> reports/<timestamp>_<title>/journal.log
     template = logic.run_compare(reporter, request)
         journal lines, progress, artifacts, maybe a question
         returns CompareReport(status=..., ...)
     reporter.finish_report(template) -> summary.pdf
        |  (an unexpected exception here becomes an ERRORED PDF instead)
        v
CallbackEvent -> view shows ONE result dialog  event loop
```

`run_with_report` (`core/reporting/report_run.py`) is the **run boundary**: the
report folder, journal header/footer and PDF are always written, and an
unexpected exception is turned into an ERRORED PDF with the error text. Logic
code therefore only catches problems it understands (see `RunStopped` below).

## Reporting: four outputs, four audiences

Every logic function receives a `Reporter` (`core/reporting/reporter.py`):

| Part | Audience | Use it for |
|---|---|---|
| `reporter.journal` | technical reviewer | each step, each decision, each count. Saved as `journal.log` and shown on screen |
| `reporter.artifacts` | technical reviewer | files they can open: CSV snapshots, differences, the appended workbook |
| the returned PDF template | QA / non-technical reviewer | `summary.pdf`: status, numbers, findings |
| `reporter.debug` | you, the developer | detail for debugging; goes to `logs/<timestamp>_debug.log` with the run ID |
| `reporter.notifier` | the person at the screen | progress, pop-ups, Yes/No questions |

### Status and findings

- `RunStatus` (`core/reporting/status.py`): `PASS`, `FAIL`, `ERRORED`, `NONE`.
- `ReportIssue(check, detail, severity)` (`core/reporting/issues.py`) is the
  one way to record a finding. Every PDF lists findings with the same table
  (`issue_table_section`).
- `RunStopped(check, detail)` is raised when a run **cannot go on for a
  reason the user can fix** (missing column, empty filter result, user said
  Stop). The logic catches it once, adds `stop.issue` to the report and sets
  the status. Anything else is a bug and goes to the run boundary.

## Configuration and files

`core/paths.py` (`AppPaths`) works out every folder once, for both "running
from source" and "running as the exe":

| Kind | From source | Packaged exe |
|---|---|---|
| Bundled, read-only (`assets/`) | `src/m_wave/assets/` | inside the exe |
| Writable (`logs/`, `reports/`, `user_prefs/`, `user_config/`) | `generated/` | next to the exe |
| Large extras (demo video) | `src/m_wave/assets/extras/` | `extras/` next to the exe |

Config files are **read from the bundled copy**. To change MTL rules without a
rebuild, place an edited `mtl_config.json` in `user_config/mtl/`; the journal
records which file and its SHA-256 for every run.

## Folder map

```
src/m_wave/
  app.py                 the composition root: INSTALLED_WAVEPACKS, main()
  core/
    app_info.py          name, version, user, time formats
    paths.py             AppPaths: every folder
    json_files.py        safe JSON read / atomic write
    preferences.py       theme and journal display options
    debug_log.py         the developer log (one per launch, run ID column)
    events.py            the event types and the EventQueue
    notifier.py          progress, pop-ups and questions from a worker
    task_runner.py       one background task at a time (+ Excel COM set-up for Append)
    wavepack.py          WavePackInfo, WavePackServices, WavePackRegistry
    reporting/           Reporter, Journal, Artifacts, PDF builder, run boundary
    ui/                  Flet: WavePackView base class, JournalPanel, FilePickerRow, Dialogs, theme
  shell/                 MainWindow (app bar, close guard), EventPump, launcher, About
  wavepacks/
    mtl/                 MTL/CMD compare, append, import (validated)
    tag_doc_gen/         Tag Document Generator (developer only)
    csv_profile/         the starter example (developer only)
```
