from __future__ import annotations

import json
import re
from pathlib import Path

import yaml

from proxyrules.release import (
    build_release_notes,
    format_release_commit_message,
    main as release_main,
    render_release_readme,
)

ROOT = Path(__file__).resolve().parents[1]


def test_release_notes_are_deterministic_and_include_upstream_summary(tmp_path, capsys):
    dist_dir = ROOT / "dist"
    metadata = json.loads((dist_dir / "metadata.json").read_text(encoding="utf-8"))
    cn_window = json.loads((dist_dir / "cn-ip-window.json").read_text(encoding="utf-8"))

    first_readme = tmp_path / "first.md"
    second_readme = tmp_path / "second.md"

    first_msg = build_release_notes(dist_dir, first_readme)
    exit_code = release_main(
        ["--dist-dir", str(dist_dir), "--readme-out", str(second_readme)]
    )
    assert exit_code == 0
    second_msg = capsys.readouterr().out.strip()

    assert first_msg == second_msg
    assert first_readme.read_bytes() == second_readme.read_bytes()

    v2fly_short = metadata["sources"]["v2fly"]["revision"][:7]
    latest_cn_date = cn_window["snapshots"][0]["date"]
    cn_status = cn_window["status"]
    assert first_msg == (
        f"chore(release): publish rules (cn-ip {latest_cn_date} {cn_status}, v2fly {v2fly_short})"
    )

    text = first_readme.read_text(encoding="utf-8")
    assert "# Lane Release Artifacts" in text
    assert "## Upstream Snapshot" in text
    assert "## Ruleset Summary" in text
    assert f"`{v2fly_short}`" in text
    assert f"`{latest_cn_date}`" in text
    assert f"`{cn_status}`" in text
    total_rules = sum(item["rules"] for item in metadata["rulesets"])
    assert f"| **Total** | — | **{total_rules:,}** |" in text


def test_release_notes_surface_observing_and_retained_cn_ip_states():
    metadata = {
        "project": "wenjinliuu/Lane",
        "sources": {
            "v2fly": {"revision": "abcdef1234567890"},
            "cn_ip_primary": {
                "revision": "1234567890abcdef",
                "snapshot_dates": ["2026-12-16"],
                "update_status": "partial",
            },
        },
        "rulesets": [
            {"id": "lan", "policy": "DIRECT", "rules": 150},
            {"id": "cn-ip", "policy": "DIRECT", "rules": 5400},
        ],
    }
    cn_window = {
        "status": "partial",
        "snapshots": [
            {
                "date": "2026-12-16",
                "revision": "1234567890abcdef",
                "committed_at": "2026-12-16T13:50:26Z",
            }
        ],
        "recovery": {
            "families": {
                "ipv4": {
                    "status": "observing",
                    "pending_added_addresses": "1024",
                    "pending_removed_addresses": "512",
                },
                "ipv6": {
                    "status": "retained",
                    "reason": "Latest valid snapshot is stale",
                },
            }
        },
        "output": {
            "coverage": {
                "ipv4": {"rule_count": 4134},
                "ipv6": {"rule_count": 1293},
            }
        },
    }

    commit_msg = format_release_commit_message(metadata, cn_window)
    assert commit_msg == "chore(release): publish rules (cn-ip 2026-12-16 partial, v2fly abcdef1)"

    readme = render_release_readme(metadata, cn_window)
    assert "IPv4: `observing`, 4,134 CIDRs, pending +1024 / -512" in readme
    assert "IPv6: `retained`, 1,293 CIDRs, Latest valid snapshot is stale" in readme
    assert "| **Total** | — | **5,550** |" in readme


def test_release_notes_fallback_when_optional_metadata_missing():
    commit_msg = format_release_commit_message({}, None)
    assert commit_msg == "chore(release): publish generated rules"

    readme = render_release_readme({}, None)
    assert "# Lane Release Artifacts" in readme
    assert "dist/metadata.json" in readme


def test_readme_displays_live_update_observability_badges():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    for expected in (
        "https://github.com/wenjinliuu/Lane/actions/workflows/update.yml/badge.svg?branch=main",
        "https://img.shields.io/github/last-commit/wenjinliuu/Lane/release?label=rules%20updated",
        "raw.githubusercontent.com%2Fwenjinliuu%2FLane%2Frelease%2Fdist%2Fcn-ip-window.json",
        "query=%24.status&label=CN-IP",
        "query=%24.snapshots%5B0%5D.date&label=CN-IP%20snapshot",
    ):
        assert expected in readme


def test_update_workflow_is_valid_yaml_and_wires_release_and_failure_watchdog():
    workflow_path = ROOT / ".github/workflows/update.yml"
    workflow = yaml.safe_load(workflow_path.read_text(encoding="utf-8"))
    steps = workflow["jobs"]["update"]["steps"]

    publish_step = next(
        step for step in steps if step.get("id") == "publish"
    )
    assert "python -m proxyrules.release --dist-dir dist --readme-out" in publish_step["run"]
    assert 'git commit -q -m "$commit_msg"' in publish_step["run"]
    assert 'if [[ -n "$prev_tree" && "$new_tree" == "$prev_tree" ]]; then' in publish_step["run"]

    watchdog_step = steps[-1]
    assert watchdog_step["name"] == "Alert on workflow failure or recovery"
    assert watchdog_step["if"] == "success() || failure()"
    assert watchdog_step["env"]["GH_REPO"] == "${{ github.repository }}"
    assert "[Update Failed] Update upstream rules workflow failed" in watchdog_step["run"]
    assert '"gh", "issue", "create"' in watchdog_step["run"]
    assert '"gh", "issue", "edit"' in watchdog_step["run"]
    assert '"gh", "issue", "close"' in watchdog_step["run"]

    # Ensure every embedded Python heredoc in update.yml is syntactically valid.
    heredoc_pattern = re.compile(r"python3?\s+-\s+<<'PY'\n(.*?)\nPY(?:\n|$)", re.DOTALL)
    checked_blocks = 0
    for step in steps:
        run_script = step.get("run")
        if not isinstance(run_script, str):
            continue
        for match in heredoc_pattern.finditer(run_script):
            compile(match.group(1), f"update.yml:{step.get('name', 'unnamed')}", "exec")
            checked_blocks += 1
    assert checked_blocks >= 4
