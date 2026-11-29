"""Runtime data-licence load guard enforcing source-registry clearance.

Standalone architectural sample demonstrating fail-closed, path-normalized,
three-state load enforcement:
1. Allowed: accepted source with a shippable commercial-use licence.
2. Permanently refused: non-commercial or prohibited terms (no override allowed).
3. Refused unless owned & unexpired dated violation: quarantined/unclear sources
   automatically re-lock the day their tracking deadline expires.
Unregistered or invalid/traversal paths fail closed by default.
"""

from __future__ import annotations

import posixpath
from dataclasses import dataclass
from datetime import date
from typing import Any, Mapping

SHIPPABLE_COMMERCIAL_STATES: frozenset[str] = frozenset(
    {"permitted", "permitted_with_attribution", "permitted_share_alike"}
)
PROHIBITED_COMMERCIAL_STATES: frozenset[str] = frozenset(
    {"prohibited", "non_commercial", "academic_only"}
)


class SourceNotLoadableError(RuntimeError):
    """Raised when mandatory code attempts to open a non-cleared source."""


@dataclass(frozen=True)
class Refusal:
    """Structured explanation of why a data path may not be opened."""

    path: str
    source_name: str
    status: str
    commercial_use: str
    reason: str
    reaches_product: bool = True

    @property
    def message(self) -> str:
        return (
            f"{self.path} ({self.source_name!r}, status={self.status!r}, "
            f"commercial_use={self.commercial_use!r}) refused: {self.reason}"
        )


@dataclass(frozen=True)
class DatedViolation:
    """Time-bounded waiver for an unclear/quarantined source; never covers prohibited terms."""

    owner: str
    deadline: str

    def refusal_reason(self, today: date) -> str | None:
        """Return None if active, otherwise the specific reason this waiver does not apply."""
        if not self.owner or not self.owner.strip():
            return "dated violation has no owner"
        try:
            deadline_date = date.fromisoformat(self.deadline)
        except ValueError:
            return f"dated violation has unparseable deadline {self.deadline!r}"
        if deadline_date < today:
            return f"dated violation expired on {self.deadline}"
        return None


def _normalize_repo_path(path: str) -> str:
    raw = path.replace("\\", "/").strip()
    if not raw or raw.startswith("/"):
        raise ValueError(f"Path must be non-empty and repo-relative: {path!r}")
    norm = posixpath.normpath(raw)
    if norm in (".", "..") or norm.startswith("../"):
        raise ValueError(f"Path escapes repository root: {path!r}")
    return norm


class LoadGuard:
    """Enforces registry clearance before any data path is opened."""

    def __init__(
        self,
        *,
        sources: Mapping[str, Mapping[str, Any]],
        violations: Mapping[str, DatedViolation] | None = None,
        allow_unregistered: bool = False,
    ) -> None:
        normalized: dict[str, dict[str, Any]] = {}
        for raw_key, entry in sources.items():
            norm_key = _normalize_repo_path(raw_key)
            if norm_key in normalized:
                raise ValueError(f"Duplicate normalized source path: {norm_key!r}")
            normalized[norm_key] = dict(entry)
        self._sources = normalized
        self._violations = dict(violations or {})
        self._allow_unregistered = allow_unregistered
        self._refusals: dict[str, Refusal] = {}

    @property
    def refusals(self) -> tuple[Refusal, ...]:
        """All refusals recorded since the last reset, for health & diagnostics."""
        return tuple(self._refusals.values())

    def reset_refusals(self) -> None:
        self._refusals.clear()

    def check(self, path: str, *, today: date | None = None) -> Refusal | None:
        """Return None if loading is permitted; otherwise record and return a Refusal."""
        try:
            norm_path = _normalize_repo_path(path)
        except ValueError as exc:
            refusal = Refusal(
                path=path,
                source_name=path,
                status="invalid_path",
                commercial_use="unknown",
                reason=str(exc),
                reaches_product=True,
            )
            self._refusals[path] = refusal
            return refusal

        entry = self._sources.get(norm_path)
        if entry is None:
            if self._allow_unregistered:
                return None
            refusal = Refusal(
                path=norm_path,
                source_name=norm_path,
                status="unregistered",
                commercial_use="unknown",
                reason="path is not registered in the source registry",
                reaches_product=True,
            )
            self._refusals[norm_path] = refusal
            return refusal

        today = today or date.today()
        source_name = str(entry.get("name", norm_path))
        status = str(entry.get("status", "quarantined"))
        commercial_use = str(entry.get("commercial_use", "unclear"))
        reaches_product = bool(entry.get("reaches_product", True))

        # Rule 1: Prohibited / non-commercial sources are refused permanently.
        if commercial_use in PROHIBITED_COMMERCIAL_STATES:
            refusal = Refusal(
                path=norm_path,
                source_name=source_name,
                status=status,
                commercial_use=commercial_use,
                reason="commercial terms are prohibited; temporary overrides are not allowed",
                reaches_product=reaches_product,
            )
            self._refusals[norm_path] = refusal
            return refusal

        # Rule 2: Accepted sources with shippable commercial terms are allowed.
        if status == "accepted" and commercial_use in SHIPPABLE_COMMERCIAL_STATES:
            return None

        # Rule 3: Quarantined/unclear sources require an owned, unexpired dated violation.
        violation = self._violations.get(source_name)
        if violation is not None:
            violation_reason = violation.refusal_reason(today)
            if violation_reason is None:
                return None
            reason = violation_reason
        else:
            reason = "terms are not accepted for commercial shipping"

        refusal = Refusal(
            path=norm_path,
            source_name=source_name,
            status=status,
            commercial_use=commercial_use,
            reason=reason,
            reaches_product=reaches_product,
        )
        self._refusals[norm_path] = refusal
        return refusal

    def require(self, path: str, *, today: date | None = None) -> None:
        """Fail closed by raising SourceNotLoadableError for mandatory loaders."""
        refusal = self.check(path, today=today)
        if refusal is not None:
            raise SourceNotLoadableError(refusal.message)
