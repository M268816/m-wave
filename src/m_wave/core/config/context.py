# Copyright 2026 Merck KGaA, Darmstadt, Germany and/or its affiliates.
# All rights reserved
# Author: Raymond Comeau, MilliporeSigma Data Systems Technician, Jaffrey NH
# This tool was created with the help of AI.

# stdlib
import getpass
from datetime import datetime
from importlib.metadata import version

# third party
# local
from m_wave.core.utils import get_user_prefs_path, load_configs

USER = getpass.getuser()
APP_VERSION = version("m-wave")


class AppContext:
    """
    Master application contextualizer. Controls root/app and User Preferences.
    """

    def __init__(self) -> None:
        self.app_version: str = APP_VERSION
        self.user_preferences: dict = load_configs(get_user_prefs_path())
        self.user_id: str = USER
        self.session_id = self.user_id + "_" + str(datetime.now())

        # -------------------------------------------------------------------------
        # Possible future context variables #
        # -------------------------------------------------------------------------
        # active_user: str             # who is logged in
        # environment: str             # DEV / VAL / PROD
        # feature_flags: dict          # toggle experimental features
        # session_id: str              # for logging/audit trails
        # license_info: LicenseInfo    # if the app ever gets licensed
        # app_version: str             # centralized, not hardcoded in About window
