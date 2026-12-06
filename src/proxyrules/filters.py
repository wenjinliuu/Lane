from __future__ import annotations

from typing import Any


def region_filter(region_pattern: str, exclude_pattern: str | None = None) -> str:
    """Match a region using positive terms, optionally excluding info nodes."""

    if exclude_pattern:
        return rf"(?i)^(?!.*(?:{exclude_pattern})).*(?:{region_pattern}).*$"
    return rf"(?i)^.*(?:{region_pattern}).*$"


def manual_filter(exclude_pattern: str | None = None) -> str:
    """Match all real proxy nodes, optionally excluding subscription info rows."""

    if exclude_pattern:
        return rf"(?i)^(?!.*(?:{exclude_pattern})).+$"
    return ".+"


def build_filters(policies: dict[str, Any]) -> dict[str, Any]:
    exclude_pattern = policies.get("exclude_pattern") or ""
    return {
        "exclude": rf"(?i){exclude_pattern}" if exclude_pattern else "",
        "manual": manual_filter(exclude_pattern or None),
        "manual_positive": ".+",
        "regions": {
            region["name"]: region_filter(region["pattern"], exclude_pattern or None)
            for region in policies["regions"]
        },
        "regions_positive": {
            region["name"]: region_filter(region["pattern"])
            for region in policies["regions"]
        },
    }
