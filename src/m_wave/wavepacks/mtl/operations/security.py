# Copyright 2026 Merck KGaA, Darmstadt, Germany and/or its affiliates.
# All rights reserved
# Author: Raymond Comeau, MilliporeSigma Data Systems Technician, Jaffrey NH
# This tool was created with the help of AI.

"""
Security strings: parse them, and check them two ways.

A security string lists principals and their access rights:

    "piadmins: A(r,w) | PI_View: A(r)"

Two strings can mean the same thing but be written differently (order,
spaces), so they are never compared as text. Instead each string is parsed
into {principal: "A(r,w)"} with the rights in the canonical PI order, and then:

    check 1  MTL vs PI Builder     do both grant the same rights?
    check 2  PI Builder vs matrix  does PI match the security matrix in
                                   mtl_config.json (``security_strings``)?

Details handled here:
    * Deny entries ("D(...)") are ignored (decided: out of scope, CR-037).
    * Principals for OTHER sites (PI_XXXX_...) are ignored when the matrix
      names this site's principals.
    * "PI Web API Admins (<server>)" matches the matrix's
      "PI Web API Admins ({server})" entry for the VAL and PROD servers only.
    * Elements and element templates have "permeable" rights (r, x, s, so)
      that are removed before comparing; the CSV shows both versions.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

import pandas as pd

from m_wave.core.reporting.issues import ReportIssue, Severity
from m_wave.core.reporting.reporter import Reporter
from m_wave.wavepacks.mtl.config import TableContext

MISSING = "---"  # shown where a principal is not in one of the strings
NOT_CONFIGURED = "Not configured"  # a principal the matrix does not mention
SERVER_PRINCIPAL_PREFIX = "PI Web API Admins ("
SERVER_PRINCIPAL_TEMPLATE = "PI Web API Admins ({server})"
SITE_PRINCIPAL = re.compile(r"^PI_([A-Z0-9]{2,8})_")


class SecurityStringError(ValueError):
    """A security string could not be parsed. The message says why."""


@dataclass(frozen=True)
class PrincipalSettings:
    """One principal's rights in each source, as compared."""

    principal: str
    mtl: str  # the MTL setting as written (canonical order)
    pi: str
    matrix: str
    mtl_effective: str  # with permeable rights removed (same as mtl otherwise)
    pi_effective: str


@dataclass
class SecurityStringComparison:
    """The result of comparing one record's security cell."""

    record_name: str
    column_name: str
    principals: list[PrincipalSettings] = field(default_factory=list)
    only_in_mtl: list[str] = field(default_factory=list)
    only_in_pi: list[str] = field(default_factory=list)
    only_in_matrix: list[str] = field(default_factory=list)
    mtl_pi_differences: dict[str, tuple[str, str]] = field(default_factory=dict)
    pi_matrix_differences: dict[str, tuple[str, str]] = field(default_factory=dict)

    @property
    def mtl_matches_pi(self) -> bool:
        return not (self.only_in_mtl or self.only_in_pi or self.mtl_pi_differences)

    @property
    def pi_matches_matrix(self) -> bool:
        return not self.pi_matrix_differences

    @property
    def passes(self) -> bool:
        return self.mtl_matches_pi and self.pi_matches_matrix


class SecurityStringChecker:
    """Create one per run: it collects the issues found during that run."""

    def __init__(self, table: TableContext, reporter: Reporter) -> None:
        self.table = table
        self.journal = reporter.journal
        self.debug = reporter.debug
        self.canonical_order = table.canonical_permission_order
        self.issues: list[ReportIssue] = []

    # ------------------------------------------------------------------
    # Parsing
    # ------------------------------------------------------------------
    def parse(self, text: str, record_name: str) -> dict[str, str]:
        """'a: A(w,r) | b: A(r)' -> {'a': 'A(r,w)', 'b': 'A(r)'} (deny entries skipped)."""
        text = text.replace("\u00a0", " ")  # some copied reports use no-break spaces
        permissions: dict[str, str] = {}
        for entry in text.split("|"):
            if not entry:
                continue
            if ":" not in entry:
                raise self._parse_error(
                    f"Malformed entry in {record_name!r}: {entry!r}"
                )
            principal, permission = (part.strip() for part in entry.split(":", 1))
            if not principal or not permission:
                raise self._parse_error(
                    f"Malformed entry in {record_name!r}: {entry!r}"
                )

            access_type, has_rights, _ = "".join(permission.split()).partition("(")
            if has_rights and access_type.upper() != "A":
                self.debug.debug(
                    "Ignoring deny entry for %s in %s", principal, record_name
                )
                continue
            if principal in permissions:
                raise self._parse_error(
                    f"Principal {principal!r} appears twice in {record_name!r}"
                )
            permissions[principal] = self.normalize_permission(permission)
        return permissions

    def normalize_permission(self, permission: str) -> str:
        """'A( w , r )' -> 'A(r,w)': no spaces, rights in canonical PI order."""
        permission = "".join(permission.split())
        try:
            before, inside = permission.split("(", 1)
            rights_text, after = inside.split(")", 1)
        except ValueError:
            raise self._parse_error(
                f"Malformed permission value: {permission!r}"
            ) from None

        rights = rights_text.split(",") if rights_text else []
        if any(not right for right in rights):
            raise self._parse_error(f"Malformed permission value: {permission!r}")
        unknown = sorted(set(rights) - set(self.canonical_order))
        if unknown:
            raise self._parse_error(
                f"Unknown permission right(s): {', '.join(unknown)}. "
                "The comparison cannot safely normalize this value."
            )
        ordered = ",".join(right for right in self.canonical_order if right in rights)
        return f"{before}({ordered}){after}"

    def remove_permeable_rights(self, permission: str) -> str:
        """'A(r,w,x)' -> 'A(w)' when r and x are permeable for this worksheet."""
        before, inside = permission.split("(", 1)
        rights_text, after = inside.split(")", 1)
        permeable = set(self.table.worksheet.permeable_permission_values)
        kept = [
            right
            for right in rights_text.split(",")
            if right and right not in permeable
        ]
        ordered = ",".join(right for right in self.canonical_order if right in kept)
        return f"{before}({ordered}){after}"

    # ------------------------------------------------------------------
    # The security matrix
    # ------------------------------------------------------------------
    def matrix_for_column(self, column_name: str) -> dict[str, str]:
        """The matrix that applies to ``column_name`` ({} when none is configured)."""
        matrix = self.table.rules.security_matrix
        if not isinstance(matrix, dict):
            return {}
        if self.table.table_type.is_pi_tag_table:
            matrix = matrix.get(column_name.strip().casefold())
        return matrix if isinstance(matrix, dict) else {}

    def matrix_setting(self, matrix: dict[str, str], principal: str) -> str:
        if principal in matrix:
            return matrix[principal]
        if principal.startswith(SERVER_PRINCIPAL_PREFIX) and principal.endswith(")"):
            server = principal[len(SERVER_PRINCIPAL_PREFIX) : -1]
            if server in self.table.known_servers:
                return matrix.get(SERVER_PRINCIPAL_TEMPLATE, NOT_CONFIGURED)
        return NOT_CONFIGURED

    @staticmethod
    def drop_other_site_principals(
        permissions: dict[str, str], matrix: dict[str, str]
    ) -> dict[str, str]:
        """Ignore PI_<SITE>_ principals for sites the matrix does not mention."""
        this_site_codes = {
            match.group(1)
            for principal in matrix
            if (match := SITE_PRINCIPAL.match(principal))
        }
        if not this_site_codes:
            return permissions
        return {
            principal: setting
            for principal, setting in permissions.items()
            if not (
                (match := SITE_PRINCIPAL.match(principal))
                and match.group(1) not in this_site_codes
            )
        }

    # ------------------------------------------------------------------
    # Comparing
    # ------------------------------------------------------------------
    def compare(
        self, record_name: str, column_name: str, mtl_text: str, pi_text: str
    ) -> SecurityStringComparison | None:
        """
        Compare one record's MTL and PI strings, and PI with the matrix.
        Returns None (and records an issue) when a string cannot be parsed.
        """
        try:
            return self._compare(record_name, column_name, mtl_text, pi_text)
        except SecurityStringError as error:
            self.journal.error(f"{record_name} / {column_name}: {error}")
            return None

    def _compare(
        self, record_name: str, column_name: str, mtl_text: str, pi_text: str
    ) -> SecurityStringComparison:
        matrix = self.matrix_for_column(column_name)
        permeable = self.table.worksheet.has_permeable_permissions
        mtl = self.drop_other_site_principals(self.parse(mtl_text, record_name), matrix)
        pi = self.drop_other_site_principals(self.parse(pi_text, record_name), matrix)

        def effective(settings: dict[str, str], principal: str) -> str:
            value = settings.get(principal, MISSING)
            if value == MISSING or not permeable:
                return value
            return self.remove_permeable_rights(value)

        present = mtl.keys() | pi.keys()
        server_principal_present = any(
            p.startswith(SERVER_PRINCIPAL_PREFIX) for p in present
        )
        only_in_matrix = sorted(
            principal
            for principal in matrix
            if principal not in present
            and not (
                principal == SERVER_PRINCIPAL_TEMPLATE and server_principal_present
            )
        )
        every_principal = sorted(present | set(only_in_matrix))

        result = SecurityStringComparison(
            record_name=record_name,
            column_name=column_name,
            only_in_mtl=sorted(mtl.keys() - pi.keys()),
            only_in_pi=sorted(pi.keys() - mtl.keys()),
            only_in_matrix=only_in_matrix,
        )
        for principal in every_principal:
            settings = PrincipalSettings(
                principal=principal,
                mtl=mtl.get(principal, MISSING),
                pi=pi.get(principal, MISSING),
                matrix=self.matrix_setting(matrix, principal),
                mtl_effective=effective(mtl, principal),
                pi_effective=effective(pi, principal),
            )
            result.principals.append(settings)
            if (
                principal in mtl
                and principal in pi
                and settings.mtl_effective != settings.pi_effective
            ):
                result.mtl_pi_differences[principal] = (
                    settings.mtl_effective,
                    settings.pi_effective,
                )
            if settings.pi_effective != settings.matrix:
                result.pi_matrix_differences[principal] = (
                    settings.pi_effective,
                    settings.matrix,
                )

        self._journal_findings(result)
        return result

    def _journal_findings(self, result: SecurityStringComparison) -> None:
        if result.passes:
            return
        self.journal.error_banner(
            f"{result.record_name} security column: '{result.column_name}' has errors!"
        )
        if not result.mtl_matches_pi:
            self.journal.error("MTL/CMD vs PI:")
            for principal, (mtl_value, pi_value) in result.mtl_pi_differences.items():
                self.journal.error(
                    f"⛔ Permission '{principal}' differs: MTL/CMD {mtl_value} vs PI {pi_value}"
                )
            for principal in result.only_in_mtl:
                self.journal.error(
                    f"⛔ MTL/CMD permission '{principal}' is missing from the PI string"
                )
            for principal in result.only_in_pi:
                self.journal.error(
                    f"⛔ PI permission '{principal}' is missing from the MTL/CMD string"
                )
        if not result.pi_matches_matrix:
            self.journal.error("PI vs security matrix:")
            for principal, (
                pi_value,
                matrix_value,
            ) in result.pi_matrix_differences.items():
                if principal in result.only_in_matrix:
                    self.journal.error(
                        f"⛔ Matrix permission '{principal}' ({matrix_value}) is "
                        "missing from the PI string"
                    )
                else:
                    self.journal.error(
                        f"⛔ Permission '{principal}' does not satisfy the matrix: "
                        f"PI {pi_value} vs matrix {matrix_value}"
                    )

    # ------------------------------------------------------------------
    # The CSV artifact
    # ------------------------------------------------------------------
    def comparison_table(
        self, comparisons: list[SecurityStringComparison]
    ) -> pd.DataFrame:
        """One row per (record, column, principal) for compared_security_strings.csv."""
        permeable = self.table.worksheet.has_permeable_permissions
        rows = []
        for comparison in comparisons:
            for s in comparison.principals:
                row = {
                    "Record Name": comparison.record_name,
                    "Security Column": comparison.column_name,
                    "Permission": s.principal,
                }
                if permeable:
                    row |= {
                        "MTL/CMD Original Config": s.mtl,
                        "MTL/CMD Effective Config": s.mtl_effective,
                        "PI System Original Config": s.pi,
                        "PI System Effective Config": s.pi_effective,
                    }
                else:
                    row |= {"MTL/CMD Config": s.mtl, "PI System Config": s.pi}
                row |= {
                    "Security Matrix Config": s.matrix,
                    "MTL/CMD matches PI System": s.mtl_effective == s.pi_effective,
                    "MTL/CMD matches Security Matrix": s.mtl_effective == s.matrix,
                    "PI System matches Security Matrix": s.pi_effective == s.matrix,
                    "Passes Validation": s.pi_effective == s.matrix,
                }
                rows.append(row)
        if permeable and comparisons:
            values = ", ".join(
                f"'{v}'" for v in self.table.worksheet.permeable_permission_values
            )
            self.journal.warning(
                "This worksheet uses permeable permissions. Effective configurations "
                f"remove permeable settings ({values}) so that comparisons reference "
                "active permission values only. The 'Effective Config' columns in "
                "compared_security_strings.csv show the values that were compared."
            )
        return pd.DataFrame(rows, columns=self._table_columns(permeable))

    @staticmethod
    def _table_columns(permeable: bool) -> list[str]:
        configs = (
            [
                "MTL/CMD Original Config",
                "MTL/CMD Effective Config",
                "PI System Original Config",
                "PI System Effective Config",
            ]
            if permeable
            else ["MTL/CMD Config", "PI System Config"]
        )
        return [
            "Record Name",
            "Security Column",
            "Permission",
            *configs,
            "Security Matrix Config",
            "MTL/CMD matches PI System",
            "MTL/CMD matches Security Matrix",
            "PI System matches Security Matrix",
            "Passes Validation",
        ]

    def _parse_error(self, message: str) -> SecurityStringError:
        self.issues.append(
            ReportIssue("Reading a security string", message, Severity.CRITICAL)
        )
        return SecurityStringError(message)
