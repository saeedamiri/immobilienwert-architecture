"""Role-scoped row access guard preventing multi-surface ML data leakage.

Standalone architectural sample demonstrating whitelist-based role isolation
across all five fitting surfaces (model fit, encoder vocabulary/ranges,
outcome-derived priors, hyperparameter selection, and conformal calibration),
plus final scoring and candidate-vs-incumbent row parity.
"""

from __future__ import annotations

import copy
import hashlib
import json
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any, Iterable, Mapping, Sequence

# Named purpose constants so typos fail at import rather than silently bypassing checks.
MODEL_FIT = "model_fit"
ENCODER_VOCABULARY_AND_RANGES = "encoder_vocabulary_and_ranges"
OUTCOME_PRIOR_COMPILATION = "outcome_prior_compilation"
HYPERPARAMETER_SELECTION = "hyperparameter_selection_and_early_stopping"
CONFORMAL_CALIBRATION = "conformal_calibration"
FINAL_SCORING = "final_scoring_and_reported_metrics"
WIRING_PARITY = "wiring_parity_training_vs_serving"

# Whitelist matrix: purpose -> roles permitted to enter that surface.
PURPOSE_PERMITTED_ROLES: dict[str, frozenset[str]] = {
    MODEL_FIT: frozenset({"train"}),
    ENCODER_VOCABULARY_AND_RANGES: frozenset({"train"}),
    OUTCOME_PRIOR_COMPILATION: frozenset({"train"}),
    HYPERPARAMETER_SELECTION: frozenset({"train", "validation"}),
    CONFORMAL_CALIBRATION: frozenset({"calibration"}),
    FINAL_SCORING: frozenset({"evaluation"}),
    WIRING_PARITY: frozenset({"evaluation"}),
}

ROLES = ("train", "validation", "calibration", "evaluation")
EVALUATION_ONLY_COLUMNS: frozenset[str] = frozenset({"noise_free_log_price_per_m2"})


class RowAccessError(RuntimeError):
    """Base error for all role-access refusals."""


class PurposeNotPermitted(RowAccessError):
    """The row role is not whitelisted for the requested purpose."""


class RoleMaterializationError(RowAccessError):
    """Rows could not be wrapped into a valid role-tagged container."""


class ComparisonMismatch(RowAccessError):
    """Two evaluation cohorts do not share the exact same ordered rows and dataset."""


class EvaluationOnlyColumnError(RowAccessError):
    """A column restricted to final evaluation appeared in a general row set."""


def _freeze_value(value: Any) -> Any:
    if isinstance(value, Mapping):
        return MappingProxyType({k: _freeze_value(v) for k, v in value.items()})
    if isinstance(value, (list, tuple)):
        return tuple(_freeze_value(v) for v in value)
    return copy.deepcopy(value)


def refuse_evaluation_only_columns(columns: Iterable[str], *, where: str) -> None:
    """Fail closed if an evaluation-only column enters a feature or training table."""
    present = sorted(set(columns) & EVALUATION_ONLY_COLUMNS)
    if present:
        raise EvaluationOnlyColumnError(
            f"{where} contains evaluation-only columns {present}; "
            "these columns may never enter features or training rows."
        )


def permitted_roles(purpose: str) -> frozenset[str]:
    """Return whitelisted roles for a purpose; refuse any undeclared purpose."""
    try:
        return PURPOSE_PERMITTED_ROLES[purpose]
    except KeyError:
        raise PurposeNotPermitted(
            f"Unknown purpose {purpose!r}. Known purposes: {sorted(PURPOSE_PERMITTED_ROLES)}"
        ) from None


def role_membership_digest(role: str, row_ids: Sequence[str]) -> str:
    """Order-sensitive SHA-256 digest of a role's row IDs."""
    payload = json.dumps({"role": role, "row_ids": list(row_ids)}, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


@dataclass(frozen=True)
class MaterializedRows:
    """Rows unwrapped for one declared, permitted purpose, carrying provenance."""

    role: str
    purpose: str
    row_ids: tuple[str, ...]
    dataset_sha256: str
    role_membership_sha256: str
    records: tuple[Mapping[str, Any], ...] = field(repr=False)

    def __len__(self) -> int:
        return len(self.row_ids)


class RoleRows:
    """Role-tagged row container that refuses blind access to its records.

    Deliberately exposes no `.records` or `.frame` property; immutable records
    live in a name-mangled slot (`_RoleRows__records`) so callers must go
    through `for_purpose(...)`.
    """

    __slots__ = ("__records", "_role", "_row_ids", "_dataset_sha256", "_membership_sha256")

    def __init__(
        self,
        *,
        role: str,
        records: Sequence[Mapping[str, Any]],
        row_ids: Sequence[str],
        dataset_sha256: str,
    ) -> None:
        if role not in ROLES:
            raise RoleMaterializationError(f"Unsupported role {role!r}; expected one of {ROLES}")
        if not isinstance(dataset_sha256, str) or not dataset_sha256.strip():
            raise RoleMaterializationError("dataset_sha256 must be a non-empty string")
        if len(records) != len(row_ids):
            raise RoleMaterializationError("records and row_ids must have identical length")
        if any(not isinstance(rid, str) or not rid.strip() for rid in row_ids):
            raise RoleMaterializationError("row_ids must contain only non-empty strings")
        if len(set(row_ids)) != len(row_ids):
            raise RoleMaterializationError("row_ids within a role must be unique")
        for idx, row in enumerate(records):
            refuse_evaluation_only_columns(row.keys(), where=f"RoleRows[{role}][{idx}]")

        self.__records = tuple(_freeze_value(dict(row)) for row in records)
        self._role = role
        self._row_ids = tuple(row_ids)
        self._dataset_sha256 = dataset_sha256.strip()
        self._membership_sha256 = role_membership_digest(role, self._row_ids)

    @property
    def role(self) -> str:
        return self._role

    @property
    def row_ids(self) -> tuple[str, ...]:
        return self._row_ids

    @property
    def dataset_sha256(self) -> str:
        return self._dataset_sha256

    @property
    def role_membership_sha256(self) -> str:
        return self._membership_sha256

    def for_purpose(self, purpose: str) -> MaterializedRows:
        """Unwrap immutable records only when this role is whitelisted for `purpose`."""
        allowed = permitted_roles(purpose)
        if self._role not in allowed:
            raise PurposeNotPermitted(
                f"Role {self._role!r} is not permitted for purpose {purpose!r} "
                f"(allowed: {sorted(allowed)})."
            )
        return MaterializedRows(
            role=self._role,
            purpose=purpose,
            row_ids=self._row_ids,
            dataset_sha256=self._dataset_sha256,
            role_membership_sha256=self._membership_sha256,
            records=self.__records,
        )


def assert_disjoint_roles(role_sets: Mapping[str, RoleRows]) -> None:
    """Verify no row ID appears in more than one role."""
    seen: dict[str, str] = {}
    for role_name, role_rows in role_sets.items():
        if role_rows.role != role_name:
            raise RoleMaterializationError(
                f"Key {role_name!r} does not match RoleRows.role {role_rows.role!r}"
            )
        for row_id in role_rows.row_ids:
            if row_id in seen:
                raise RoleMaterializationError(
                    f"Row ID {row_id!r} appears in both {seen[row_id]!r} and {role_name!r}"
                )
            seen[row_id] = role_name


def assert_same_evaluation_rows(candidate: MaterializedRows, incumbent: MaterializedRows) -> None:
    """Ensure candidate and incumbent are compared on identical non-empty ordered evaluation rows."""
    if candidate.role != "evaluation" or incumbent.role != "evaluation":
        raise ComparisonMismatch("Both cohorts must have role 'evaluation'")
    if candidate.purpose != FINAL_SCORING or incumbent.purpose != FINAL_SCORING:
        raise ComparisonMismatch("Both cohorts must be unwrapped for FINAL_SCORING")
    if not candidate.row_ids or not incumbent.row_ids:
        raise ComparisonMismatch("Evaluation cohorts must be non-empty")
    if candidate.dataset_sha256 != incumbent.dataset_sha256:
        raise ComparisonMismatch(
            f"Dataset mismatch: {candidate.dataset_sha256!r} vs {incumbent.dataset_sha256!r}"
        )
    if candidate.row_ids != incumbent.row_ids:
        raise ComparisonMismatch("Candidate and incumbent evaluation row IDs or ordering differ")
