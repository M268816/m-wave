# Copyright 2026 Merck KGaA, Darmstadt, Germany and/or its affiliates.
# All rights reserved
# Author: Raymond Comeau, MilliporeSigma Data Systems Technician, Jaffrey NH
# This tool was created with the help of AI.

from __future__ import annotations

import os
from threading import Thread
from typing import TYPE_CHECKING

import pythoncom

if TYPE_CHECKING:
    from m_wave.core.ui.gui import App

# stdlib
from pathlib import Path
from tkinter import ttk
from tkinter.filedialog import askopenfilename

# third party
import ttkbootstrap as tkb
from ttkbootstrap.constants import (
    BOTH,
    BOTTOM,
    INDETERMINATE,
    LEFT,
    NO,
    PRIMARY,
    READONLY,
    RIGHT,
    SUCCESS,
    TOP,
    YES,
    E,
    N,
    S,
    X,
    Y,
)
from ttkbootstrap.widgets.scrolled import ScrolledText

# local core
from m_wave.core.utils import FONT_MONO, PAD, PAD_X, PAD_Y
from m_wave.core.wavepack.gui_frame import WavePackGUI

# local extension
from m_wave.wavepacks.mtl.controller import (
    Controller,
)
from m_wave.wavepacks.mtl.operations.extract import DataExtractor
from m_wave.wavepacks.mtl.utils import (
    CheckSecurityOption,
    ProcessorRequest,
    ProcessorTypeOption,
    UIRefs,
)
from m_wave.wavepacks.mtl.utils.metadata import Metadata
from m_wave.wavepacks.mtl.utils.paths import MTL_DEMO_VIDEO_PATH, MTL_INSTRUCTIONS_PATH

REVISION_UNKNOWN = "Import Needed."
REVISION_READING = "Reading..."
REVISION_UNREADABLE = "Unreadable"
_NOT_A_REVISION = {REVISION_UNKNOWN, REVISION_READING, REVISION_UNREADABLE}


class MTLFrame(WavePackGUI):
    """
    MTL/CMD WavePack GUI and object variables.
    """

    def __init__(self, parent: tkb.Frame, app: App) -> None:
        super().__init__(
            parent,
            height=525,
            height_min=525,
            width=850,
            width_min=850,
            resizable=(True, True),
        )
        self.app = app
        self.context = self.app.context
        self.controller: Controller = Controller(self.app, self.context)
        self.controller.on_mtl_downloaded = self._on_mtl_downloaded
        self.help_label = "MTL/CMD"

        if self.reporter is not None:
            self.metadata = Metadata(self.reporter)
        else:
            raise RuntimeError("Cannot set metadata without an initialized Report.")

        # TK Variables options
        self.opt_use_timestamps = tkb.BooleanVar(
            value=self.context.user_preferences.get("use_timestamps")
        )
        self.opt_use_msg_types = tkb.BooleanVar(
            value=self.context.user_preferences.get("use_msg_types")
        )
        self.opt_mtl_worksheet_name = tkb.StringVar()
        self.opt_mtl_path = tkb.StringVar(value="Select a file or import from ManGo.")
        self.opt_pib_path = tkb.StringVar(value="Select a file.")
        self.opt_filter = tkb.StringVar()
        self.opt_process = tkb.StringVar(value=ProcessorTypeOption.NONE)
        self.opt_check_security = tkb.StringVar(value=CheckSecurityOption.NONE)
        self.mtl_version = tkb.StringVar(value=REVISION_UNKNOWN)
        self._mtl_is_selected = tkb.BooleanVar(value=False)
        self._input_is_selected = tkb.BooleanVar(value=False)

        # Main content frame
        self.container = ttk.Frame(self, padding=PAD)
        self.container.pack(side=TOP, fill=BOTH, expand=YES)

        self._build_file_select()
        self._build_config_options()
        self._build_process_row()
        self._build_text_display()

        self.app.after(0, self._check_for_mtl_document)

        self.write("Welcome to the WAVE. Start the process by choosing your files.")
        self.write("For more information please use the Help Menu.")

    @property
    def reporter(self):
        if self.controller.reporter:
            return self.controller.reporter
        else:
            raise RuntimeError("Report not set. cannot use GUI reporter property.")

    def write(self, msg: str) -> None:
        """Write a line to the text box without initializing a report."""
        try:
            widget = self.stext.text  # the tk.Text inside the ScrolledText
            widget.configure(state="normal")
            widget.insert("end", f"{msg}\n")
            widget.configure(state="disabled")
            widget.see("end")
        except Exception as e:
            raise RuntimeError(f"Could not write to the gui text box: {e}")

    def get_scrolled_text(self) -> ScrolledText:
        return self.stext

    def build_menus(self, menubar: tkb.Menu) -> None:
        report_menu = tkb.Menu(menubar, tearoff=False)
        for label, var, key in (
            ("Report Timestamps", self.opt_use_timestamps, "use_timestamps"),
            ("Report Message Types", self.opt_use_msg_types, "use_msg_types"),
        ):
            report_menu.add_checkbutton(
                label=label,
                variable=var,
                command=lambda k=key, v=var: self.app._on_option_change(k, v),
            )
        menubar.add_cascade(label="Report Options", menu=report_menu)

    def _check_for_mtl_document(self) -> None:
        """
        Startup only: if a local MLT exists, select it and read its revision.
        """
        self.write("Checking files for a MTL document.")
        mtl_doc_path = self.metadata.mtl_document_path
        if not mtl_doc_path.exists():
            warn = (
                "Local version of the MTL not found. "
                "Use the Import button to automatically "
                "download a current effective version of the MTL."
            )
            self.write(warn)
            return
        self.write("MTL file found.")
        self.opt_mtl_path.set(str(mtl_doc_path))
        self._read_revision_async(mtl_doc_path)

    def _read_revision_async(self, path: Path) -> None:
        """
        Read the revisio nof 'path' on a worker thread, then update the display
        on the mian thread. used at startup and whenever the MLT file changes.
        """
        self.mtl_version.set(REVISION_READING)
        self._mtl_is_selected.set(False)
        self._show_busy("Reading the MTL revision.\nThis may take a moment...")
        result: dict = {}

        def work() -> None:
            pythoncom.CoInitialize()
            try:
                extractor = DataExtractor(self.reporter, self.metadata)
                result["revision"] = extractor.get_last_revision(path)
            except Exception as e:
                result["error"] = e
            finally:
                pythoncom.CoUninitialize()

        thread = Thread(target=work, daemon=True)
        thread.start()
        self._poll_mtl_version(thread, result)

    def _poll_mtl_version(self, thread: Thread, result: dict) -> None:
        """
        Main-thread poll. Checks the worker every 100ms and finishes the UI updates
        once its done.
        """

        if not self.winfo_exists():
            return

        if thread.is_alive():
            self.after(100, self._poll_mtl_version, thread, result)
            return

        self._hide_busy()

        if "error" in result:
            self.mtl_version.set(REVISION_UNREADABLE)
            msg = f"Could not read the revision of the local MTL: {result['error']}"
            self.write(msg)
            return

        last_rev = str(result.get("revision") or "").strip()
        if not last_rev:
            msg = (
                "Could not determine the revision of the local MTL.\n"
                "Use the Import button to download the latest revision."
            )
            self.write(msg)
            return

        # Display only. Do NOT call self.metadata.set_mtl_version()
        self.mtl_version.set(last_rev)
        self._mtl_is_selected.set(True)
        msg = (
            f"Selected MTL document is revision: {last_rev}.\n"
            "If this revision is incorrect. Please use the Import button\n"
            "to download the latest effective revision."
        )
        self.write(msg)

    def _show_busy(self, message: str) -> None:
        """
        Shows a small modal loading window over the app. Safe to call twice.
        """
        if getattr(self, "_busy_window", None) is not None:
            return

        parent = self.winfo_toplevel()
        win = tkb.Toplevel(parent)
        win.title("Please wait")
        win.resizable(False, False)
        win.transient(parent)
        win.protocol("WM_DELETE_WINDOW", lambda: None)  # block the close button

        body = ttk.Frame(win, padding=20)
        body.pack(fill=BOTH, expand=YES)
        ttk.Label(body, text=message, justify="center").pack(pady=(0, 12))
        bar = tkb.Progressbar(body, mode="indeterminate", length=260)
        bar.pack()
        bar.start(12)

        # Center over the parent window.
        win.update_idletasks()
        x = parent.winfo_rootx() + (parent.winfo_width() - win.winfo_width()) // 2
        y = parent.winfo_rooty() + (parent.winfo_height() - win.winfo_height()) // 2
        win.geometry(f"+{max(x, 0)}+{max(y, 0)}")

        win.grab_set()
        self._busy_window = win
        self._busy_bar = bar

    def _hide_busy(self) -> None:
        """
        Closes the loading window if it is open.
        """
        win = getattr(self, "_busy_window", None)
        if win is None:
            return
        try:
            self._busy_bar.stop()
            win.grab_release()
            win.destroy()
        finally:
            self._busy_window = None
            self._busy_bar = None

    def load_mtl_instructions(self) -> str:
        try:
            with open(MTL_INSTRUCTIONS_PATH, "r", encoding="utf-8") as f:
                return f.read()
        except Exception as e:
            return f"Could not load MTL instructions:\n\n{e}"

    def show_help(self):
        msg = "Instructional Video will now open.\nText instructions sent to display."
        self.write(msg)
        self.write(self.load_mtl_instructions())
        os.startfile(MTL_DEMO_VIDEO_PATH)
        # vid_link = self.controller.configs["mtl_help_vid_url"]
        # webbrowser.open(vid_link, new=1)

    def _on_pick_mtl_clicked(self) -> None:
        """
        Pick an MTL workbook, then read its revision from the file.
        """
        file_path = askopenfilename(
            title="Select the MTL/CMD workboook.",
            filetypes=[("Excel workbooks", ("*.xlsx", "*.xlsm"))],
        )
        if not file_path:
            return
        path = Path(file_path)
        self.opt_mtl_path.set(str(path))
        self._read_revision_async(path)

    def _build_file_select(self) -> None:
        """
        Builds the file selection widgets for the UI.
        """
        frame = tkb.Labelframe(
            self.container,
            text="Select your files.",
            padding=PAD,
        )
        frame.pack(side=TOP, anchor=N, fill=X, expand=NO)

        row = tkb.Frame(frame, padding=PAD)
        row.pack(fill=X)
        import_button = tkb.Button(
            row,
            text="Import",
            bootstyle=PRIMARY,
            padding=PAD,
            width=15 - int(PAD / 1.5),
            command=self._on_import_clicked,
        )
        import_button.pack(side=RIGHT)
        pick_button = tkb.Button(
            row,
            text="Pick File",
            bootstyle=PRIMARY,
            padding=PAD,
            width=15 - int(PAD / 1.5),
            command=self._on_pick_mtl_clicked,
        )
        pick_button.pack(side=RIGHT, padx=(0, PAD_X * 2.3))

        label = tkb.Label(
            row,
            text="Select your MTL Excel Document:",
            padding=PAD,
            width=30,
        )
        label.pack(side=LEFT)
        entry = tkb.Entry(row, textvariable=self.opt_mtl_path, state=READONLY)
        entry.pack(side=LEFT, fill=BOTH, expand=YES, padx=PAD_X)

        self._build_file_row(
            frame,
            "Select your Pi Builder export CSV:",
            self.opt_pib_path,
            self._input_is_selected,
            30,
            ("*.csv",),
        )

    def _build_file_row(
        self,
        frame: tkb.Labelframe,
        label_text: str,
        path_variable: tkb.StringVar,
        is_selected: tkb.BooleanVar,
        width: int = 20,
        file_types: tuple[str] | None = None,
    ):
        """
        Instantiates/Builds the file picking widgets for the UI.
        """
        row = tkb.Frame(frame, padding=PAD)
        row.pack(fill=X)
        label = tkb.Label(row, text=label_text, padding=PAD, width=width)
        label.pack(side=LEFT)
        entry = tkb.Entry(row, textvariable=path_variable, state=READONLY)
        entry.pack(side=LEFT, fill=BOTH, expand=YES, padx=PAD_X)
        button = tkb.Button(
            row,
            text="Pick file",
            bootstyle=PRIMARY,
            padding=PAD,
            width=width,
            command=(
                lambda: self._set_filepath(
                    path_variable,
                    is_selected,
                    file_types,
                )
            ),
        )
        button.pack(side=RIGHT)

    def _set_filepath(
        self,
        string_variable: tkb.StringVar,
        is_selected: tkb.BooleanVar,
        file_types: tuple[str] | None = None,
    ) -> None:
        """
        Sets a file path string variable and updates the state tracking boolean.
        """
        if file_types is None:
            types = [
                ("Supported files", ("*.xlsx",)),
            ]
        else:
            types = [
                ("Supported files", file_types),
            ]

        file_path = askopenfilename(title="Select a file.", filetypes=types)

        file_path = file_path.replace("/", "\\")

        if file_path:
            string_variable.set(file_path)
            is_selected.set(True)

    def _build_config_options(self, width: int = 30) -> None:
        """
        Builds the processing configuration option widgets for the UI.
        """
        frame = tkb.Labelframe(
            self.container,
            text="Configure the WAVE processing options.",
            padding=PAD,
        )
        frame.pack(side=TOP, fill=X)

        top_row = ttk.Frame(frame, padding=PAD)
        top_row.pack(fill=X, expand=YES)

        bottom_row = ttk.Frame(frame, padding=PAD)
        bottom_row.pack(fill=X, expand=True)

        label = tkb.Label(top_row, text="Filter:", padding=PAD, width=width, anchor=E)
        label.pack(side=LEFT, padx=PAD_X)

        entry = tkb.Entry(top_row, textvariable=self.opt_filter)
        entry.pack(side=LEFT, padx=PAD_X)

        cbox_label = tkb.Label(
            top_row,
            text="MTL/CMD Table:",
            padding=PAD,
        )
        cbox_label.pack(side=LEFT, padx=PAD_X)

        keys = list(self.metadata.worksheet_metadata.keys())
        self.mtl_worksheet_cbox = tkb.Combobox(top_row, values=keys)
        self.mtl_worksheet_cbox.pack(side=LEFT, fill=X, expand=YES, padx=PAD_X)
        self.mtl_worksheet_cbox.current(0)
        self.mtl_worksheet_cbox.bind(
            "<<ComboboxSelected>>", self._on_mtl_worksheet_selected
        )

        default_value = self.mtl_worksheet_cbox.get()
        self.opt_mtl_worksheet_name.set(default_value)

        env_type_label = tkb.Label(
            bottom_row,
            text="Check Security Strings:",
            padding=PAD,
            width=width,
            anchor=E,
        )
        env_type_label.pack(side=LEFT, padx=PAD_X)

        env_types = {
            "Please Select an Option": CheckSecurityOption.NONE,
            "Yes": CheckSecurityOption.YES,
            "No": CheckSecurityOption.NO,
        }
        self.comparison_type_cbox = tkb.Combobox(
            bottom_row, values=list(env_types.keys())
        )
        self.comparison_type_cbox.pack(side=LEFT, fill=X, expand=YES, padx=PAD_X)
        self.comparison_type_cbox.current(0)
        self.comparison_type_cbox.bind(
            "<<ComboboxSelected>>",
            lambda e: self._on_compare_type_selected(e, env_map=env_types),
        )
        default_type = self.comparison_type_cbox.get()
        self.opt_check_security.set(
            env_types[default_type]
        )  # returns the enum value (default: "none")

        self.version_entry = tkb.Entry(
            bottom_row,
            textvariable=self.mtl_version,
            state=READONLY,
        )
        self.version_entry.pack(side=RIGHT, padx=PAD_X)

        version_key_label = tkb.Label(
            bottom_row,
            text="MTL Revision:",
            padding=PAD,
        )
        version_key_label.pack(side=RIGHT, padx=PAD_X)

    def _on_mtl_worksheet_selected(self, event) -> None:
        """
        Gets the new table selection and sets the data_table option when its combobox
        is changed.
        """
        _ = event
        val = self.mtl_worksheet_cbox.get()
        self.opt_mtl_worksheet_name.set(val)

    def _on_compare_type_selected(self, event, env_map: dict) -> None:
        """
        Changes the comparison type when its combobox is changed.
        Gets the new table selection and sets the data_table option when its combobox
        is changed.
        """
        _ = event
        val = self.comparison_type_cbox.get()
        self.opt_check_security.set(env_map[val])

    def _build_text_display(self) -> None:
        """
        Builds the text display widgets for the UI.
        """
        frame = tkb.Labelframe(self.container, text="Process Output.")
        frame.pack(side=TOP, fill=BOTH, expand=YES)
        self.stext = ScrolledText(frame, height=24, font=FONT_MONO)
        self.stext.pack(side=TOP, fill=BOTH, padx=PAD_X, pady=PAD_Y, expand=YES)
        self.controller.display_journal_to(self.stext)

    def _build_process_row(self) -> None:
        """
        Builds the footer row that holds the processing options and progress bar
        indicator.
        """
        frame = tkb.Labelframe(self.container, text="Process Status")
        frame.pack(side=BOTTOM, fill=X, anchor=S)

        self.progress_bar = tkb.Progressbar(frame, mode=INDETERMINATE)
        self.progress_bar.pack(side=LEFT, expand=YES, padx=PAD_X, pady=PAD_Y, fill=X)

        self.radio_append = tkb.Radiobutton(
            frame,
            text="Append",
            variable=self.opt_process,
            value=ProcessorTypeOption.APPEND.value,
        )
        self.radio_append.pack(side=LEFT, padx=PAD_X, pady=PAD_Y, fill=Y)

        self.radio_compare = tkb.Radiobutton(
            frame,
            text="Compare",
            variable=self.opt_process,
            value=ProcessorTypeOption.COMPARE.value,
        )
        self.radio_compare.pack(side=LEFT, padx=PAD_X, pady=PAD_Y, fill=Y)

        self.process_button = tkb.Button(
            frame,
            text="Process",
            bootstyle=SUCCESS,
            padding=PAD,
            width=20,
            command=self._on_process_clicked,
        )
        self.process_button.pack(side=RIGHT, padx=PAD_X, pady=PAD_Y, fill=Y)

    def _on_import_clicked(self) -> None:
        """
        Attempts to import the MTL on button clicked. Builds a request and passes ui
        objects to the process thread.
        """

        revision = (
            None
            if self.mtl_version.get() in _NOT_A_REVISION
            else self.mtl_version.get()
        )

        req = ProcessorRequest(
            process_type=ProcessorTypeOption.DOWNLOAD,
            check_security=CheckSecurityOption.NONE,
            filter="MTL_CMD ManGo Download",
            mtl_worksheet_name=self.opt_mtl_worksheet_name.get(),
            mtl_file_path=Path(self.opt_mtl_path.get()),
            pib_file_path=Path(self.opt_pib_path.get()),
            expected_revision=None,
        )

        ui = UIRefs(
            progress_bar=self.progress_bar,
            process_button=self.process_button,
            opt_process=self.opt_process,
            text_box=self.stext,
            mtl_version=self.mtl_version,
            mtl_path=self.opt_mtl_path,
            pib_path=self.opt_pib_path,
        )

        self.controller.start_process(req, ui)

    def _on_process_clicked(self) -> None:
        """
        Builds the requests and ui objects to pass to the process thread when the
        process button is clicked.
        """
        if not (self._mtl_is_selected.get() and self._input_is_selected.get()):
            self.write(
                "Please select both files. The MTL Revision must be read before processing."
            )
            return

        if self.opt_check_security.get() == CheckSecurityOption.NONE.value:
            self.write("Plase select whether to check security strings.")
            return

        if self.opt_process.get() == ProcessorTypeOption.NONE.value:
            self.write("Please select a process option.")
            self.write(
                "Comparisons will compare data between PI Builder and the MTL/CMD."
            )
            self.write(
                "Appending will attempt to create new records in the MTL/CMD from"
            )
            self.write("A PI Builder csv, or update existing records.")
            return

        shown_revision = self.mtl_version.get().strip()
        expected_revision = (
            shown_revision if shown_revision not in _NOT_A_REVISION else None
        )

        req = ProcessorRequest(
            process_type=ProcessorTypeOption(self.opt_process.get()),
            check_security=CheckSecurityOption(self.opt_check_security.get()),
            filter=self.opt_filter.get(),
            mtl_worksheet_name=self.opt_mtl_worksheet_name.get(),
            mtl_file_path=Path(self.opt_mtl_path.get()),
            pib_file_path=Path(self.opt_pib_path.get()),
            expected_revision=expected_revision,
        )

        ui = UIRefs(
            self.progress_bar,
            self.process_button,
            self.opt_process,
            self.stext,
            self.mtl_version,
            self.opt_mtl_path,
            self.opt_pib_path,
        )

        self.controller.start_process(req, ui)

    def _on_mtl_downloaded(self, revision: str, path: Path) -> None:
        """
        Call after the mtl download event in the controller.
        """
        revision = str(revision or "").strip()
        self.opt_mtl_path.set(str(path))
        if not revision:
            self.mtl_version.set(REVISION_UNREADABLE)
            self._mtl_is_selected.set(False)
            self.write("The MTL was downloaded but its revision could not be read.")
            return
        self.mtl_version.set(revision)
        self._mtl_is_selected.set(True)
        self.write(f"Downloaded MTL selected. Revision: {revision}")
