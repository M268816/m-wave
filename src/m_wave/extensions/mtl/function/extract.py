# Copyright 2026 Merck KGaA, Darmstadt, Germany and/or its affiliates.
# All rights reserved
# Author: Raymond Comeau, MilliporeSigma Data Systems Technician, Jaffrey NH
# This tool was created with the help of AI.

# stdlib
import json
import os
import shutil
import time
import webbrowser
from pathlib import Path

import openpyxl as opxl

# third party
import pandas as pd
import xlwings as xl

# local core
from m_wave.core.reporting.reporter import Reporter

# local extension
from m_wave.core.utils import DATETIME_FORMAT_MERCK
from m_wave.extensions.mtl.pdf_template import ReportIssue
from m_wave.extensions.mtl.utils.metadata import Metadata
from m_wave.extensions.mtl.utils.paths import MTL_DOC_DIR

MTL_URL = (
    "https://mango.merckgroup.com/cara/lnk/content/mango_document/2261639/Effective"
)
MTL_DOC_NUMBER = "20471406"
FILE_EXTENSION = ".xlsx"


class DataExtractor:
    """
    A data extraction class that helps pull data from excel and csv files for processing
    within the WAVE tool.
    """

    def __init__(self, reporter: Reporter, metadata: Metadata) -> None:
        self.reporter = reporter
        self.journal = reporter.journal
        self.debug = reporter.debug

        self.metadata = metadata

        # NOTE: Use .clear() to reset list.
        self.report_issues: list[ReportIssue] = []

    def _get_browser_download_dir(self) -> Path:
        """
        Reads the configured download directory from the user's machine.
        """
        downloads_folder = Path.home() / "Downloads"
        local_app_data = Path(os.environ.get("LOCALAPPDATA", Path.home()))

        candidates = [
            local_app_data / "Google" / "Chrome" / "User Data" / "Preferences",
            local_app_data / "Microsoft" / "Edge" / "User Data" / "Preferences",
        ]

        self.journal.info("Attempting to locate Downloads Directory...")

        for prefs_path in candidates:
            if prefs_path.is_file():
                try:
                    with prefs_path.open("r", encoding="utf-8") as f:
                        prefs = json.load(f)
                    custom_dir = prefs.get("download", {}).get("default_directory")
                    if custom_dir:
                        custom_path = Path(custom_dir).expanduser()
                        if custom_path.is_dir():
                            self.journal.info(
                                "Detected custom download directory successfully."
                            )
                            self.journal.info(f"Download dir: {custom_dir}")
                            return Path(custom_dir)
                except Exception as e:
                    e_text = (
                        "Could not detect a custom directory. "
                        "This is not an issue, but an observation. Will use the "
                        "default download directory instead."
                    )
                    self.journal.error(e_text)
                    self.debug.error(
                        "Exception caught wile attempting to detect "
                        "a custom download directory: %s",
                        e,
                        error=e,
                    )

        self.journal.info("No custom download directory found. Using defaults.")
        return downloads_folder

    def _get_dl_dir_snapshot(self, dl_folder: Path) -> set:
        """
        Return a set of (filename, size) tuples for all Excel files in the given dl folder.
        """
        result: set[tuple[str, int]] = set()
        try:
            for file_path in dl_folder.iterdir():
                if file_path.is_file() and file_path.suffix.lower() == FILE_EXTENSION:
                    result.add((file_path.name, file_path.stat().st_size))
        except PermissionError as e:
            self.journal.error("Permission Error when searching DL folder")
            self.debug.error(
                "Permissions error while attempting to return the file "
                "name and size for excel files in the given folder: %s",
                e,
                error=e,
            )

        return result

    def _wait_until_stable(self, filepath: Path, stable_sec: int = 2) -> None:
        prev = -1
        while True:
            try:
                curr = filepath.stat().st_size
            except FileNotFoundError:
                time.sleep(0.5)
                continue
            if curr == prev:
                time.sleep(stable_sec)
                break
            prev = curr
            time.sleep(0.5)

    def download_mtl(
        self, timeout_interval_sec: int = 1, timeout_sec: int = 90
    ) -> Path | None:
        """
        Sends a request to ManGo to download the current effective version of the MTL.
        Watches the user's download folder, moves and captures new file path.
        Returns the destination filepath to be opened with xlwings
        """
        download_dir = self._get_browser_download_dir()
        dl_snapshot_before = self._get_dl_dir_snapshot(download_dir)
        webbrowser.open(MTL_URL)

        elapsed = 0
        found = None
        while elapsed < timeout_sec:
            time.sleep(timeout_interval_sec)
            elapsed += timeout_interval_sec
            dl_snapshot_after = self._get_dl_dir_snapshot(download_dir)
            new_files = dl_snapshot_after - dl_snapshot_before

            if new_files:
                filename = sorted(new_files, key=lambda x: x[1], reverse=True)[0][0]
                found = download_dir / filename
                break
            if elapsed % 10 == 0:
                self.journal.info(f"\t... waiting({elapsed}s / {timeout_sec}s)")

        if not found:
            self.journal.warning("Process timed out, no excel file detected.")
            issue = ReportIssue(
                "Process Timeout",
                "Process timed out while downloading MTL/CMD",
                "error",
            )
            self.report_issues.append(issue)
            return None

        self._wait_until_stable(Path(found))

        destination = MTL_DOC_DIR / found.name
        shutil.move(found, destination)
        self.journal.info(
            f"{found.name} moved from {found.parent}"
            + f" to {destination.parent} as {destination.name}"
        )

        return destination

    def get_last_revision(
        self, filepath: Path, worksheet_name: str = "Revision History"
    ) -> str | None:
        """
        Parses the 'revision history' sheet to find the last revision entry.
        - Column A = Version (whole number, rows may be vertically merged)
        - Columns B-D = Date, Changed By, Description, Reference
        - A1 = merged title, data starts at A2
        - Last entry = last non-empty cell in col A before a blank
        """
        wb = None
        try:
            wb = opxl.load_workbook(filepath, data_only=True)

            # Case-insensitive sheet name search
            sheet = next(
                (wb[s] for s in wb.sheetnames if worksheet_name.lower() in s.lower()),
                None,
            )
            if sheet is None:
                self.journal.warning("No 'revision history' sheet found.")
                self.journal.warning(f"Available worksheets: {wb.sheetnames}")
                return None

            # Build a map of merged cell ranges so we can resolve
            # what value a visually merged cell actually holds.
            # In openpyxl, only the top-left cell of a merge holds the value;
            # the rest return None. This map points every cell back to its top-left.
            merge_map = {}
            for merge_range in sheet.merged_cells.ranges:
                top_left_val = sheet.cell(
                    merge_range.min_row, merge_range.min_col
                ).value
                for row in range(merge_range.min_row, merge_range.max_row + 1):
                    for col in range(merge_range.min_col, merge_range.max_col + 1):
                        merge_map[(row, col)] = top_left_val

            def resolved(row, col):
                """Return cell value, resolving merged cells to their top-left value."""
                if (row, col) in merge_map:
                    return merge_map[(row, col)]
                return sheet.cell(row, col).value

            # Scan column A downward from row 2 (skip title in A1)
            # Stop when we hit a blank — last valid row is the one before it
            last_row = None
            for row in range(2, sheet.max_row + 2):  # +2 to catch trailing blank
                val = resolved(row, 1)
                if val is None or str(val).strip() == "":
                    if last_row is not None:
                        break  # first blank after data — we're done
                else:
                    last_row = row

            if last_row is None:
                self.journal.warning("No revision entries found in column A.")
                return None

            # Collect the full row of data at last_row
            version_value = resolved(last_row, 1)

            if isinstance(version_value, float) and version_value.is_integer():
                return str(int(version_value))
            return str(version_value)
        except Exception as e:
            e_text = (
                "Exception caught while attempting to retrieve the latest revision "
                "number from the MTL/CMD"
            )
            self.journal.error(e_text)
            self.debug.error(e_text + ": %s", e, error=e)
        finally:
            if wb is not None:
                wb.close()

    def _normalize_datetime_column(
        self,
        series: pd.Series,
        datetime_format: str = DATETIME_FORMAT_MERCK,
    ) -> pd.Series:
        """
        Normalizes datetime columns that may contain:
        - pandas datetime values
        - text datetimes
        - excel serial dates, as floats or text
        """

        EXCEL_EPOCH = pd.Timestamp("1899-12-30")

        if pd.api.types.is_datetime64_any_dtype(series):
            return series.dt.round("s")

        values = series.astype("string").str.strip()

        result = pd.Series(pd.NaT, index=series.index, dtype="datetime64[ns]")

        is_missing = pd.isna(values) | values.eq("")

        numeric_values: pd.Series = pd.to_numeric(values, errors="coerce")  # type: ignore

        is_numeric = pd.notna(numeric_values) & ~is_missing

        if is_numeric.any():
            result.loc[is_numeric] = EXCEL_EPOCH + pd.to_timedelta(
                numeric_values.loc[is_numeric], unit="D"
            )

        is_text = ~is_numeric & ~is_missing

        if is_text.any():
            parsed_text = pd.to_datetime(
                values.loc[is_text],
                format=datetime_format,
                errors="coerce",
            )
            still_unparsed = parsed_text.isna()
            if still_unparsed.any():
                fallback_idx = parsed_text.index[still_unparsed]
                parsed_text.loc[fallback_idx] = pd.to_datetime(
                    values.loc[fallback_idx],
                    errors="coerce",
                )
            result.loc[is_text] = parsed_text

        return result

    def _normalize_datetime_columns(
        self,
        df: pd.DataFrame,
        datetime_columns: list[str],
        datetime_format: str = DATETIME_FORMAT_MERCK,
    ) -> pd.DataFrame:
        _df = df.copy()
        for col in datetime_columns:
            if col in _df.columns:
                _df[col] = self._normalize_datetime_column(_df[col], datetime_format)  # type: ignore
        return _df

    def extract_mtl_table(self, mtl_file_path: Path) -> pd.DataFrame:
        """
        Returns a data frame from a named excel table in the MTL.
        Will raise an exception if it fails.
        This iteration uses xlwings as the extractor. xlwings opens an instance of
        excel and data runs through the app instance. Slower but directly interacts
        with an active version of excel.
        """
        dataframe = pd.DataFrame()
        excel = None
        workbook = None
        datetime_columns = self.metadata.dataframe_formatting["datetime_columns"]
        try:
            excel = xl.App(visible=False, add_book=False)
            workbook = excel.books.open(mtl_file_path)
            worksheet = workbook.sheets[self.metadata.get_worksheet_name()]
            table = worksheet.tables[self.metadata.get_table_id()]
            dataframe: pd.DataFrame = table.range.options(
                pd.DataFrame, header=True, index=False
            ).value
            dataframe = self._normalize_datetime_columns(dataframe, datetime_columns)
            self.journal.info("MTL Data extracted successfully.")
            return dataframe
        except Exception as e:
            e_text = (
                "An unexpected error occurred while attempting MTL extraction "
                "with xlwings."
            )
            self.journal.error(e_text)
            self.debug.error(e_text + ": %s", e, error=e)
            issue = ReportIssue("Extracting MTL with xlwings.", e_text, "error")
            self.report_issues.append(issue)
            return dataframe
        finally:
            if workbook is not None:
                try:
                    workbook.close()
                    self.journal.info("Workbook closed successfully.")
                except Exception as e:
                    msg = "Could not close the workbook gracefully."
                    self.journal.error(msg)
                    self.debug.error(msg + ":%s", e, error=e)
            if excel is not None:
                try:
                    excel.quit()
                    self.journal.info("Excell closed successfully.")
                except Exception as e:
                    msg = "Could not close Excell gracefully."
                    self.journal.error(msg)
                    self.debug.error(msg + ":%s", e, error=e)

    def extract_pib_csv(
        self,
        file_path: Path,
        filter_str: str,
    ) -> pd.DataFrame:
        """
        Returns a data frame from a pi builder csv file.
        The filter string is only used for file naming in this function.
        Will raise an exception if it fails.
        """
        # Read the input csv
        df = pd.DataFrame()
        datetime_columns = self.metadata.dataframe_formatting["datetime_columns"]

        def read(path: Path, encoding: str = "utf-8") -> pd.DataFrame:
            parsed = pd.read_csv(
                path,
                na_values=[""],
                keep_default_na=False,
                encoding=encoding,
            )
            return self._normalize_datetime_columns(parsed, datetime_columns)

        try:
            self.journal.info("Extracting the Input file.")
            df = read(file_path)
            self.journal.info("Input extraction was successful!")
            return df
        except UnicodeDecodeError as e:
            warning = "Could not read the PI Builder CSV file"
            self.journal.warning(warning)
            self.debug.warning(warning + ": %s", e)
            self.journal.warning("Will attempt to convert known problem symbols...")
            try:
                df = read(file_path, encoding="latin-1")
                df = df.replace("�C", "°C", regex=False)
                df = df.replace("�F", "°F", regex=False)
                fixed_name = "pi_builder_input_fixed.csv"
                # fixed_file = self.reporter.report_dir / fixed_name
                # df.to_csv(fixed_file, encoding="utf-8-sig", index=False)
                # df = read(fixed_file)
                self.reporter.artifacts.save_csv(
                    fixed_name, df, "PI Builder csv with fixed symbols"
                )
                self.journal.info("Conversion completed!")
                self.journal.info(f"Converted input saved to: {fixed_name}")
                return df
            except Exception as e:
                error_msg = (
                    "Conversion attempt failed. This input file is unable to be"
                    + " properly processed in this format. You can try to correct this error"
                    + " yourself by opening the input CSV in excel and saving to the format:"
                    + " 'UTF-8 CSV'. Please report this error to your WAVE admin."
                )
                self.reporter.notifier.error(
                    "Could not extract PI Builder CSV.", error_msg
                )
                self.journal.error_banner("Could not convert bad input data.")
                self.journal.error(error_msg)
                self.debug.error("Bad symbol in CSV file: %s", e, error=e)
                issue = ReportIssue("Bad symbol in CSV file", error_msg, "critical")
                self.report_issues.append(issue)
                return df
        except Exception as e:
            error_msg = (
                f"Input extraction unknown exception. Please report this error.\n{e}"
            )
            self.journal.error_banner("Could not convert bad input data.")
            self.journal.error(error_msg)
            self.debug.error(error_msg, error=e)
            self.reporter.notifier.error(error_msg, "PI Builder CSV Extraction Error.")
            return df

    def could_extract(
        self, mtl_dataframe: pd.DataFrame, pib_dataframe: pd.DataFrame
    ) -> bool:
        if mtl_dataframe.empty:
            self.journal.error(
                " MTL data could not be extracted. Check your selected MTL table."
            )
            return False
        if pib_dataframe.empty:
            self.journal.error(
                " PI Builder CSV could not be extracted. Check your selected input table."
            )
            return False
        self.journal.info("✅ MTL extracted successfully!")
        mtl_row_count = mtl_dataframe.shape[0]
        mtl_col_count = mtl_dataframe.shape[1]
        self.journal.info(
            f"✅ The MTL has {mtl_row_count} rows and {mtl_col_count} columns."
        )
        self.journal.info("✅ Input csv extracted successfully!")
        pib_row_count = pib_dataframe.shape[0]
        pib_col_count = pib_dataframe.shape[1]
        self.journal.info(
            f"✅ The PI Builder csv has {pib_row_count} rows and {pib_col_count} columns."
        )
        return True
