# Copyright 2026 Merck KGaA, Darmstadt, Germany and/or its affiliates.
# All rights reserved
# Author: Raymond Comeau, MilliporeSigma Data Systems Technician, Jaffrey NH
# This tool was created with the help of AI.

# stdlib
from collections.abc import Callable
from pathlib import Path
from threading import Thread

import pythoncom

# third-party
import ttkbootstrap as tkb
from ttkbootstrap.constants import DISABLED, NORMAL

# local core
from m_wave.core.config.context import AppContext
from m_wave.core.ui.dispatcher import UICall
from m_wave.core.utils import load_configs
from m_wave.core.wavepack.controller import WavePackController

# local wave pack
from m_wave.wavepacks.mtl.processor import EventMTLDownloaded, Processor
from m_wave.wavepacks.mtl.utils import (
    ProcessorRequest,
    ProcessorTypeOption,
    UIRefs,
)
from m_wave.wavepacks.mtl.utils.paths import get_mtl_config_path


class Controller(WavePackController):
    """
    Master thread controller of the reporting, processing and configuration parsing.
    """

    def __init__(self, app: tkb.Window, context: AppContext):
        super().__init__(app, context)
        self._ui_refs: UIRefs | None = None
        self._ui_updating = False
        self.on_mtl_downloaded: Callable[[str, Path], None] | None = None
        self.processor = Processor(
            self.reporter, emit_event=self._queue_processor_event
        )
        self.journal = self.reporter.journal
        self.debug = self.reporter.debug
        self.notify = self.reporter.notifier
        self.context: AppContext = context

        try:
            self.configs = load_configs(get_mtl_config_path())
        except Exception as e:
            msg = f"Could not load configurations, check the general log file: {e}"
            self.journal.error(msg)
            self.notify.error(msg)
            raise RuntimeError(msg)

    def _queue_processor_event(self, event: EventMTLDownloaded) -> None:
        """
        Worker safe, enqueue data for a handler that runs on the main thread.
        """
        self.register_to_ui(
            UICall(
                callback=self._handle_processor_event,
                args=(event,),
            )
        )

    def _handle_processor_event(self, event: EventMTLDownloaded) -> None:
        """
        Main thread handler, translates processor data into widget updates.
        """
        ui = self._ui_refs
        if ui is None:
            return

        if isinstance(event, EventMTLDownloaded) and self.on_mtl_downloaded is not None:
            self.on_mtl_downloaded(event.revision, event.path)

    def _toggle_progress_ui(self, ui: UIRefs, stop: bool = False) -> None:
        """
        Toggle the process button and progress bar states between running/disabled
        and stopped/normal.
        ``stop``: Boolean (Default: False)
        """
        if stop:
            ui.progress_bar.stop()
            ui.process_button.config(state=NORMAL)
        else:
            ui.progress_bar.start()
            ui.process_button.config(state=DISABLED)

    def _finish_process_ui(self) -> None:
        """
        Main thread handler for restoring controls after a worker runs.
        """
        ui = self._ui_refs
        if ui is not None:
            self._toggle_progress_ui(ui, stop=True)

        self._ui_refs = None
        self._ui_updating = False

    def start_process(self, request: ProcessorRequest, ui: UIRefs) -> None:
        """
        Called on the main thread when the user clicks the process button.
        """

        if self._ui_updating or self.is_running:
            self.notify.warning("Process already running!")
            return

        self.display_journal_to(ui.text_box)

        self._ui_refs = ui
        self._ui_updating = True
        self._toggle_progress_ui(ui)

        self.process_thread = Thread(
            target=self._worker_thread,
            args=(request,),
            name="Processor",
            daemon=True,
        )

        try:
            self.process_thread.start()
        except Exception:
            # Thread creation failed
            self._toggle_progress_ui(ui, stop=True)
            self._ui_refs = None
            self._ui_updating = False
            raise

    def _worker_thread(self, request: ProcessorRequest) -> None:
        """
        Worker thread for one completed process run.
        start_process -> processor.run -> report.finish (or report.finish_with_error)
        """
        pythoncom.CoInitialize()
        reporter = self.reporter
        try:
            report_name = str(
                request.report_name
                if request.report_name is not None
                else "Unfiltered Report"
            )

            if request.process_type == ProcessorTypeOption.DOWNLOAD:
                report = reporter.start_report(report_name, "Downloading the MTL")
                pdf_template = self.processor.download_mtl(request)
            elif request.process_type == ProcessorTypeOption.COMPARE:
                report = reporter.start_report(report_name, "A comparison report.")
                pdf_template = self.processor.run_comparison(request)
            elif request.process_type == ProcessorTypeOption.APPEND:
                report = reporter.start_report(
                    report_name, "Adding and updating new records."
                )
                pdf_template = self.processor.run_append(request)
            else:
                raise TypeError(
                    "Processor Type given not in ProcessorTypeOption: "
                    f"{request.process_type}"
                )

            reporter.finish_report(pdf_template)
            reporter.notifier.info(
                f"Process finished: {pdf_template.status.label}\n"
                f"Results saved to: {report.folder.name}"
            )

        except Exception as error:
            reporter.finish_report_with_error(error)
            self.notify.error(
                f"The process stopped with an unexpected error:\n{error}\n\n"
                "See journal.log in the report folder for more details."
            )
            self.debug.error(
                "The process stopped with an unexpected error: %s", error, error=error
            )

        finally:
            pythoncom.CoUninitialize()
            self.register_to_ui(UICall(self._finish_process_ui))
