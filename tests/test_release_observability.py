from __future__ import annotations

from datetime import datetime, timezone
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path

import yaml

from proxyrules.release import (
    build_release_notes,
    current_beijing_timestamp,
    format_release_commit_message,
    main as release_main,
    render_release_readme,
    render_status_card_svg,
)

ROOT = Path(__file__).resolve().parents[1]


def test_release_notes_and_status_cards_are_deterministic(tmp_path, capsys):
    dist_dir = ROOT / "dist"
    metadata = json.loads((dist_dir / "metadata.json").read_text(encoding="utf-8"))
    cn_window = json.loads((dist_dir / "cn-ip-window.json").read_text(encoding="utf-8"))

    first_readme = tmp_path / "first.md"
    first_cards = tmp_path / "cards-1"
    second_readme = tmp_path / "second.md"
    second_cards = tmp_path / "cards-2"

    first_msg = build_release_notes(
        dist_dir, first_readme, first_cards, synced_at="2026-12-17 17:40"
    )
    exit_code = release_main(
        [
            "--dist-dir",
            str(dist_dir),
            "--readme-out",
            str(second_readme),
            "--status-card-dir",
            str(second_cards),
            "--synced-at",
            "2026-12-17 17:40",
        ]
    )
    assert exit_code == 0
    second_msg = capsys.readouterr().out.strip()

    assert first_msg == second_msg
    assert first_readme.read_bytes() == second_readme.read_bytes()

    v2fly_short = metadata["sources"]["v2fly"]["revision"][:7]
    latest_cn_date = cn_window["snapshots"][0]["date"]
    cn_status = cn_window["status"]
    total_rules = sum(item["rules"] for item in metadata["rulesets"])
    assert first_msg == (
        f"chore(release): publish rules (cn-ip {latest_cn_date} {cn_status}, v2fly {v2fly_short})"
    )

    text = first_readme.read_text(encoding="utf-8")
    assert "# Lane 规则发布产物（`release`）" in text
    assert "- **最近同步**：`2026-12-17 17:40 (北京时间)`" in text
    assert "assets/status-card-dark.svg" in text
    assert "assets/status-card-light.svg" in text
    assert "## 上游快照" in text
    assert "## 规则集汇总" in text
    assert f"`{v2fly_short}`" in text
    assert f"`{latest_cn_date}`" in text
    assert f"`{cn_status}`" in text
    assert f"| **合计** | — | **{total_rules:,}** |" in text

    for theme in ("light", "dark"):
        first_svg = (first_cards / f"status-card-{theme}.svg").read_bytes()
        second_svg = (second_cards / f"status-card-{theme}.svg").read_bytes()
        assert first_svg == second_svg
        root = ET.fromstring(first_svg)
        assert root.tag.endswith("svg")
        svg_text = first_svg.decode("utf-8")
        assert "Lane 规则自动更新" in svg_text
        assert "最近同步 2026-12-17 17:40 (北京时间)" in svg_text
        assert latest_cn_date in svg_text
        assert v2fly_short in svg_text
        assert f"{total_rules:,} 条" in svg_text

    assert (first_cards / "status-card-light.svg").read_bytes() != (
        first_cards / "status-card-dark.svg"
    ).read_bytes()


def test_release_notes_and_cards_surface_observing_and_retained_states():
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
    assert "IPv4：`observing`, 4,134 段, 待确认 +1024 / -512" in readme
    assert "IPv6：`retained`, 1,293 段, Latest valid snapshot is stale" in readme
    assert "| **合计** | — | **5,550** |" in readme

    partial_svg = render_status_card_svg(metadata, cn_window, theme="dark")
    ET.fromstring(partial_svg)
    assert "部分观察中 · 自动重试" in partial_svg
    assert "部分待确认" in partial_svg
    assert "IPv4 4,134 · IPv6 1,293 段" in partial_svg

    retained_window = {**cn_window, "status": "retained"}
    retained_svg = render_status_card_svg(metadata, retained_window, theme="light")
    ET.fromstring(retained_svg)
    assert "暂保基线 · 自动重试中" in retained_svg
    assert "暂保基线" in retained_svg


def test_beijing_timestamp_and_now_cli_option(tmp_path):
    assert (
        current_beijing_timestamp(datetime(2026, 12, 17, 9, 41, tzinfo=timezone.utc))
        == "2026-12-17 17:41"
    )
    readme_path = tmp_path / "README.md"
    cards_dir = tmp_path / "assets"
    exit_code = release_main(
        [
            "--dist-dir",
            str(ROOT / "dist"),
            "--readme-out",
            str(readme_path),
            "--status-card-dir",
            str(cards_dir),
            "--synced-at",
            "now",
        ]
    )
    assert exit_code == 0
    svg_text = (cards_dir / "status-card-light.svg").read_text(encoding="utf-8")
    assert re.search(r"最近同步 \d{4}-\d{2}-\d{2} \d{2}:\d{2} \(北京时间\)", svg_text)


def test_release_notes_and_cards_fallback_when_optional_metadata_missing():
    commit_msg = format_release_commit_message({}, None)
    assert commit_msg == "chore(release): publish generated rules"

    readme = render_release_readme({}, None)
    assert "# Lane 规则发布产物（`release`）" in readme
    assert "dist/metadata.json" in readme

    svg = render_status_card_svg({}, None, theme="light")
    ET.fromstring(svg)
    assert "已同步 · release 分支" in svg


def test_readme_displays_dual_theme_chinese_status_card():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    for expected in (
        'media="(prefers-color-scheme: dark)"',
        "https://raw.githubusercontent.com/wenjinliuu/Lane/release/assets/status-card-dark.svg",
        'media="(prefers-color-scheme: light)"',
        "https://raw.githubusercontent.com/wenjinliuu/Lane/release/assets/status-card-light.svg",
        "https://github.com/wenjinliuu/Lane/actions/workflows/update.yml",
        "https://github.com/wenjinliuu/Lane/tree/release",
        "https://github.com/wenjinliuu/Lane/blob/release/dist/cn-ip-window.json",
    ):
        assert expected in readme

    for local_src in re.findall(r'(?:src="|!\[[^\]]*\]\()(assets/[^")]+)', readme):
        assert (ROOT / local_src).exists(), f"Missing README asset: {local_src}"


def test_update_workflow_is_valid_yaml_and_wires_release_and_failure_watchdog():
    workflow_path = ROOT / ".github/workflows/update.yml"
    workflow = yaml.safe_load(workflow_path.read_text(encoding="utf-8"))
    steps = workflow["jobs"]["update"]["steps"]

    publish_step = next(step for step in steps if step.get("id") == "publish")
    assert (
        'python -m proxyrules.release --dist-dir dist --readme-out "$stage/README.md" --status-card-dir "$stage/assets" --synced-at now'
        in publish_step["run"]
    )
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
