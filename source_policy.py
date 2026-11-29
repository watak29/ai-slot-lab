"""Fail-closed source classification shared by imports and analytics."""
from __future__ import annotations
import re
import unicodedata

# Add a source only after its provenance and collection permission are verified.
MEASURED_SOURCE_ALLOWLIST = frozenset({
    "manual-entry",
    "manual-authorized-fixture",
    "authorized-measured-fixture",
    "measured-provider",
})

def normalize_source(source: str | None) -> str:
    value = unicodedata.normalize("NFKC", (source or "").strip()).casefold()
    return re.sub(r"[\s_]+", "-", value)

def is_measured_source(source: str | None) -> bool:
    return normalize_source(source) in MEASURED_SOURCE_ALLOWLIST

def measured_source_sql(column: str = "source") -> str:
    values = ", ".join("'" + value.replace("'", "''") + "'" for value in sorted(MEASURED_SOURCE_ALLOWLIST))
    return f"lower(trim(replace({column}, '_', '-'))) IN ({values})"
