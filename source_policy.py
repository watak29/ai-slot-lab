"""Fail-closed source classification shared by imports and analytics."""
from __future__ import annotations

# Keep this normalization identical to measured_source_sql() below.
MEASURED_SOURCE_ALLOWLIST = frozenset({
    "manual-entry",
    "manual-authorized-fixture",
    "authorized-measured-fixture",
    "measured-provider",
})


def normalize_source(source: str | None) -> str:
    return (source or "").strip().casefold().replace("_", "-")


def is_measured_source(source: str | None) -> bool:
    return normalize_source(source) in MEASURED_SOURCE_ALLOWLIST


def measured_source_sql(column: str = "source") -> str:
    values = ", ".join("'" + value.replace("'", "''") + "'" for value in sorted(MEASURED_SOURCE_ALLOWLIST))
    return f"lower(trim(replace({column}, '_', '-'))) IN ({values})"
