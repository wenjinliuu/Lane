from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


def _short_rev(value: Any) -> str | None:
    if isinstance(value, str):
        text = value.strip()
        if text:
            return text[:7]
    return None


def _latest_cn_snapshot(
    metadata: dict[str, Any],
    cn_window: dict[str, Any] | None,
) -> tuple[str | None, str | None, str | None]:
    cn_source = metadata.get("sources", {}).get("cn_ip_primary", {})
    snapshots = (cn_window or {}).get("snapshots") or []
    first_snapshot = snapshots[0] if isinstance(snapshots, list) and snapshots else {}

    date = first_snapshot.get("date")
    if not date:
        dates = cn_source.get("snapshot_dates") or []
        if isinstance(dates, list) and dates:
            date = dates[0]

    committed_at = first_snapshot.get("committed_at")
    revision = first_snapshot.get("revision") or cn_source.get("revision")
    return (
        str(date) if date else None,
        str(committed_at) if committed_at else None,
        str(revision) if revision else None,
    )


def _cn_ip_status(
    metadata: dict[str, Any],
    cn_window: dict[str, Any] | None,
) -> str | None:
    status = (cn_window or {}).get("status")
    if not status:
        status = metadata.get("sources", {}).get("cn_ip_primary", {}).get("update_status")
    return str(status) if status else None


def format_release_commit_message(
    metadata: dict[str, Any],
    cn_window: dict[str, Any] | None = None,
) -> str:
    """Return a deterministic single-line commit subject for the orphan release branch."""
    parts: list[str] = []
    cn_date, _, _ = _latest_cn_snapshot(metadata, cn_window)
    cn_status = _cn_ip_status(metadata, cn_window)
    if cn_date and cn_status:
        parts.append(f"cn-ip {cn_date} {cn_status}")
    elif cn_date:
        parts.append(f"cn-ip {cn_date}")
    elif cn_status:
        parts.append(f"cn-ip {cn_status}")

    v2fly_rev = _short_rev(metadata.get("sources", {}).get("v2fly", {}).get("revision"))
    if v2fly_rev:
        parts.append(f"v2fly {v2fly_rev}")

    if parts:
        return f"chore(release): publish rules ({', '.join(parts)})"
    return "chore(release): publish generated rules"


def _format_family_summary(
    name: str,
    family: dict[str, Any],
    coverage: dict[str, Any],
) -> str:
    label = {"ipv4": "IPv4", "ipv6": "IPv6"}.get(name.lower(), name.upper())
    status = family.get("status", "unknown")
    details: list[str] = [f"`{status}`"]
    rule_count = coverage.get("rule_count")
    if isinstance(rule_count, int):
        details.append(f"{rule_count:,} CIDRs")
    if status == "observing":
        added = family.get("pending_added_addresses")
        removed = family.get("pending_removed_addresses")
        if added is not None or removed is not None:
            details.append(f"pending +{added} / -{removed}")
    elif status == "retained" and family.get("reason"):
        details.append(str(family["reason"]))
    return f"{label}: {', '.join(details)}"


def render_release_readme(
    metadata: dict[str, Any],
    cn_window: dict[str, Any] | None = None,
) -> str:
    """Render a deterministic README for the orphan release branch.

    Uses only upstream metadata from dist/ (never wall-clock timestamps) so that
    `git rev-parse HEAD^{tree}` stays identical when no artifacts changed.
    """
    project = str(metadata.get("project") or "wenjinliuu/Lane")
    lines = [
        "# Lane Release Artifacts",
        "",
        "This is an auto-generated, single-commit orphan branch published daily by GitHub Actions.",
        (
            "Do not open PRs against this branch — source code, configuration, "
            f"and documentation live on [`main`](https://github.com/{project})."
        ),
        "",
        "- `dist/` — Nine-client profiles and rulesets referencing GitHub Raw (`release` branch)",
        (
            "- `dist-cn/` — Out-of-the-box China CDN accelerated profiles referencing "
            f"`fastly.jsdelivr.net/gh/{project}@release`"
        ),
        "- `assets/` — Self-hosted strategy group icons",
        "",
        "## Upstream Snapshot",
        "",
    ]

    v2fly = metadata.get("sources", {}).get("v2fly", {})
    v2fly_rev = v2fly.get("revision")
    v2fly_short = _short_rev(v2fly_rev)
    if v2fly_short and isinstance(v2fly_rev, str):
        lines.append(
            "- **v2fly/domain-list-community**: "
            f"[`{v2fly_short}`](https://github.com/v2fly/domain-list-community/commit/{v2fly_rev})"
        )

    cn_date, cn_committed_at, cn_rev = _latest_cn_snapshot(metadata, cn_window)
    cn_short = _short_rev(cn_rev)
    if cn_date or cn_short:
        cn_parts: list[str] = []
        if cn_date:
            cn_parts.append(f"`{cn_date}`")
        if cn_short and cn_rev:
            cn_parts.append(
                f"[`{cn_short}`](https://github.com/gaoyifan/china-operator-ip/commit/{cn_rev})"
            )
        if cn_committed_at:
            cn_parts.append(f"committed `{cn_committed_at}`")
        lines.append(f"- **gaoyifan/china-operator-ip**: {' · '.join(cn_parts)}")

    cn_status = _cn_ip_status(metadata, cn_window)
    if cn_status:
        families = (cn_window or {}).get("recovery", {}).get("families", {})
        coverage = (cn_window or {}).get("output", {}).get("coverage", {})
        family_bits = [
            _format_family_summary(
                family_name,
                families[family_name],
                coverage.get(family_name, {}),
            )
            for family_name in ("ipv4", "ipv6")
            if isinstance(families.get(family_name), dict)
        ]
        if family_bits:
            lines.append(f"- **CN-IP window**: `{cn_status}` ({'; '.join(family_bits)})")
        else:
            lines.append(f"- **CN-IP window**: `{cn_status}`")

    lines.extend(
        [
            "- **Reports**: [`dist/metadata.json`](dist/metadata.json) · "
            "[`dist/cn-ip-window.json`](dist/cn-ip-window.json) · "
            "[`dist/report.json`](dist/report.json)",
        ]
    )

    rulesets = metadata.get("rulesets") or []
    if isinstance(rulesets, list) and rulesets:
        total_rules = sum(int(item.get("rules", 0)) for item in rulesets if isinstance(item, dict))
        lines.extend(
            [
                "",
                "## Ruleset Summary",
                "",
                "| Ruleset | Policy | Rules |",
                "| --- | --- | ---: |",
            ]
        )
        for item in rulesets:
            if not isinstance(item, dict):
                continue
            rule_id = item.get("id", "")
            policy = item.get("policy", "")
            count = int(item.get("rules", 0))
            lines.append(f"| `{rule_id}` | `{policy}` | {count:,} |")
        lines.append(f"| **Total** | — | **{total_rules:,}** |")

    return "\n".join(lines) + "\n"


def build_release_notes(dist_dir: Path, readme_out: Path) -> str:
    metadata = json.loads((dist_dir / "metadata.json").read_text(encoding="utf-8"))
    window_path = dist_dir / "cn-ip-window.json"
    cn_window = (
        json.loads(window_path.read_text(encoding="utf-8"))
        if window_path.exists()
        else None
    )
    readme_out.parent.mkdir(parents=True, exist_ok=True)
    readme_out.write_text(render_release_readme(metadata, cn_window), encoding="utf-8")
    return format_release_commit_message(metadata, cn_window)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m proxyrules.release",
        description="Render deterministic release branch README and print commit message.",
    )
    parser.add_argument("--dist-dir", type=Path, required=True)
    parser.add_argument("--readme-out", type=Path, required=True)
    args = parser.parse_args(argv)
    print(build_release_notes(args.dist_dir, args.readme_out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
