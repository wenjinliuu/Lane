from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

BEIJING_TZ = timezone(timedelta(hours=8))

SANS_FONT = (
    "'PingFang SC', 'Hiragino Sans GB', 'Microsoft YaHei', "
    "-apple-system, BlinkMacSystemFont, 'Segoe UI', system-ui, sans-serif"
)
MONO_FONT = (
    "'SF Mono', ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace"
)

_THEMES: dict[str, dict[str, str]] = {
    "light": {
        "card_bg_top": "#FFFFFF",
        "card_bg_bottom": "#F8FAFC",
        "card_border": "#E2E8F0",
        "divider": "#E2E8F0",
        "glow_opacity": "0.09",
        "text_primary": "#0F172A",
        "text_secondary": "#475569",
        "text_muted": "#64748B",
        "ok_bg": "#ECFDF5",
        "ok_border": "#A7F3D0",
        "ok_dot": "#10B981",
        "ok_halo": "#34D399",
        "ok_text": "#047857",
        "ok_metric": "#059669",
        "warn_bg": "#FFFBEB",
        "warn_border": "#FDE68A",
        "warn_dot": "#F59E0B",
        "warn_halo": "#FBBF24",
        "warn_text": "#B45309",
        "warn_metric": "#D97706",
        "err_bg": "#FEF2F2",
        "err_border": "#FECACA",
        "err_dot": "#EF4444",
        "err_halo": "#F87171",
        "err_text": "#B91C1C",
        "err_metric": "#DC2626",
        "info_bg": "#EFF6FF",
        "info_border": "#BFDBFE",
        "info_dot": "#3B82F6",
        "info_halo": "#60A5FA",
        "info_text": "#1D4ED8",
        "info_metric": "#2563EB",
    },
    "dark": {
        "card_bg_top": "#161B22",
        "card_bg_bottom": "#11161D",
        "card_border": "#30363D",
        "divider": "#262C36",
        "glow_opacity": "0.14",
        "text_primary": "#F0F6FC",
        "text_secondary": "#9BA7B4",
        "text_muted": "#7D8590",
        "ok_bg": "#0D281E",
        "ok_border": "#1F5E43",
        "ok_dot": "#34D399",
        "ok_halo": "#10B981",
        "ok_text": "#6EE7B7",
        "ok_metric": "#34D399",
        "warn_bg": "#2B210B",
        "warn_border": "#6B4C11",
        "warn_dot": "#FBBF24",
        "warn_halo": "#F59E0B",
        "warn_text": "#FCD34D",
        "warn_metric": "#FBBF24",
        "err_bg": "#2D1115",
        "err_border": "#7A252E",
        "err_dot": "#F87171",
        "err_halo": "#EF4444",
        "err_text": "#FCA5A5",
        "err_metric": "#F87171",
        "info_bg": "#0F223B",
        "info_border": "#1E4976",
        "info_dot": "#60A5FA",
        "info_halo": "#3B82F6",
        "info_text": "#93C5FD",
        "info_metric": "#60A5FA",
    },
}


def current_beijing_timestamp(now: datetime | None = None) -> str:
    """Return current time formatted in Asia/Shanghai (UTC+8) as YYYY-MM-DD HH:MM."""
    dt = (now or datetime.now(timezone.utc)).astimezone(BEIJING_TZ)
    return dt.strftime("%Y-%m-%d %H:%M")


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


def _family_counts(
    metadata: dict[str, Any],
    cn_window: dict[str, Any] | None,
) -> tuple[int | None, int | None]:
    coverage = (cn_window or {}).get("output", {}).get("coverage", {})
    v4 = coverage.get("ipv4", {}).get("rule_count")
    v6 = coverage.get("ipv6", {}).get("rule_count")
    if not isinstance(v4, int) or not isinstance(v6, int):
        for item in metadata.get("rulesets") or []:
            if isinstance(item, dict) and item.get("id") == "cn-ip":
                kinds = item.get("kinds") or {}
                if not isinstance(v4, int) and isinstance(kinds.get("ipcidr"), int):
                    v4 = kinds["ipcidr"]
                if not isinstance(v6, int) and isinstance(kinds.get("ipcidr6"), int):
                    v6 = kinds["ipcidr6"]
                break
    return (v4 if isinstance(v4, int) else None, v6 if isinstance(v6, int) else None)


def _status_presentation(
    cn_status: str | None,
    cn_window: dict[str, Any] | None,
) -> tuple[str, str, str]:
    """Return (tone, header_pill_label, dual_stack_label)."""
    families = (cn_window or {}).get("recovery", {}).get("families", {})
    family_states = {
        name: str(families[name].get("status", ""))
        for name in ("ipv4", "ipv6")
        if isinstance(families.get(name), dict)
    }

    if cn_status == "updated":
        return ("ok", "状态正常 · 自动同步中", "双栈正常")
    if cn_status == "partial":
        if "observing" in family_states.values() and "retained" not in family_states.values():
            return ("warn", "部分观察中 · 自动重试", "7 日观察中")
        return ("warn", "部分观察中 · 自动重试", "部分待确认")
    if cn_status == "retained":
        return ("err", "暂保基线 · 自动重试中", "暂保基线")
    return ("info", "已同步 · release 分支", "已发布")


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


def render_status_card_svg(
    metadata: dict[str, Any],
    cn_window: dict[str, Any] | None = None,
    *,
    theme: str = "light",
    synced_at: str | None = None,
) -> str:
    """Render a deterministic Simplified Chinese SVG status card (light or dark)."""
    if theme not in _THEMES:
        raise ValueError(f"Unsupported theme: {theme}")
    palette = _THEMES[theme]

    cn_date, _, cn_rev = _latest_cn_snapshot(metadata, cn_window)
    cn_short = _short_rev(cn_rev)
    cn_status = _cn_ip_status(metadata, cn_window)
    v2fly_short = _short_rev(metadata.get("sources", {}).get("v2fly", {}).get("revision"))
    v4_count, v6_count = _family_counts(metadata, cn_window)

    rulesets = [
        item for item in (metadata.get("rulesets") or []) if isinstance(item, dict)
    ]
    total_rules = sum(int(item.get("rules", 0)) for item in rulesets)
    ruleset_count = len(rulesets)

    tone, pill_label, dual_stack_label = _status_presentation(cn_status, cn_window)
    pill_bg = palette[f"{tone}_bg"]
    pill_border = palette[f"{tone}_border"]
    pill_dot = palette[f"{tone}_dot"]
    pill_halo = palette[f"{tone}_halo"]
    pill_text = palette[f"{tone}_text"]
    dual_metric_color = palette[f"{tone}_metric"]

    col1_value = cn_date or "—"
    col1_sub = f"BGP 3/5 共识 · {cn_short}" if cn_short else "gaoyifan/china-operator-ip"

    if v4_count is not None and v6_count is not None:
        col2_sub = f"IPv4 {v4_count:,} · IPv6 {v6_count:,} 段"
    else:
        col2_sub = "纯 BGP IPv4 / IPv6 兜底"

    col3_value = v2fly_short or "—"
    col3_sub = "domain-list-community"

    col4_value = f"{total_rules:,} 条" if total_rules else "—"
    col4_sub = (
        f"{ruleset_count} 组远程规则 · 9 端适配"
        if ruleset_count
        else "9 款客户端 · .mrs / .srs"
    )

    grad_card = f"lane-card-bg-{theme}"
    grad_icon = f"lane-icon-bg-{theme}"
    grad_glow = f"lane-ambient-{theme}"

    title_text = escape("Lane 规则自动更新")
    if synced_at:
        subtitle_raw = f"最近同步 {synced_at} (北京时间) · 覆盖 9 款客户端 · 含 .mrs / .srs"
    else:
        subtitle_raw = "产物每日自动发布至 release 分支 · 覆盖 9 款客户端 · 含 .mrs / .srs 二进制规则"
    subtitle_text = escape(subtitle_raw)
    aria_sync = f"，最近同步 {synced_at} (北京时间)" if synced_at else ""

    return "\n".join(
        [
            '<svg xmlns="http://www.w3.org/2000/svg" width="880" height="166" '
            'viewBox="0 0 880 166" role="img" '
            f'aria-label="{escape(f"Lane 规则自动更新状态：{pill_label}{aria_sync}，中国 IP 快照 {col1_value}，v2fly {col3_value}，共 {col4_value}")}">',
            "  <defs>",
            f'    <linearGradient id="{grad_card}" x1="0" y1="0" x2="0" y2="1">',
            f'      <stop offset="0%" stop-color="{palette["card_bg_top"]}"/>',
            f'      <stop offset="100%" stop-color="{palette["card_bg_bottom"]}"/>',
            "    </linearGradient>",
            f'    <linearGradient id="{grad_icon}" x1="0" y1="0" x2="1" y2="1">',
            '      <stop offset="0%" stop-color="#4CC9FF"/>',
            '      <stop offset="52%" stop-color="#1E90FF"/>',
            '      <stop offset="100%" stop-color="#1660E8"/>',
            "    </linearGradient>",
            f'    <radialGradient id="{grad_glow}" cx="0%" cy="0%" r="100%">',
            f'      <stop offset="0%" stop-color="#38BDF8" stop-opacity="{palette["glow_opacity"]}"/>',
            '      <stop offset="100%" stop-color="#38BDF8" stop-opacity="0"/>',
            "    </radialGradient>",
            '    <clipPath id="lane-card-clip">',
            '      <rect x="0.5" y="0.5" width="879" height="165" rx="16"/>',
            "    </clipPath>",
            "  </defs>",
            '  <g clip-path="url(#lane-card-clip)">',
            f'    <rect x="0.5" y="0.5" width="879" height="165" rx="16" fill="url(#{grad_card})"/>',
            f'    <rect x="0" y="0" width="320" height="110" fill="url(#{grad_glow})"/>',
            "  </g>",
            f'  <rect x="0.5" y="0.5" width="879" height="165" rx="16" fill="none" stroke="{palette["card_border"]}" stroke-width="1"/>',
            "",
            "  <!-- Brand icon (matches Lane Liquid Glass Proxy icon) -->",
            f'  <rect x="24" y="17" width="34" height="34" rx="9" fill="url(#{grad_icon})"/>',
            '  <rect x="24.5" y="17.5" width="33" height="33" rx="8.5" fill="none" stroke="#FFFFFF" stroke-opacity="0.32" stroke-width="1"/>',
            '  <path d="M33.2 27.6 L39.2 34 L33.2 40.4" fill="none" stroke="#FFFFFF" stroke-opacity="0.72" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"/>',
            '  <path d="M40.8 27.6 L46.8 34 L40.8 40.4" fill="none" stroke="#FFFFFF" stroke-opacity="0.98" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"/>',
            "",
            "  <!-- Header title and subtitle -->",
            f'  <text x="70" y="32" fill="{palette["text_primary"]}" font-family="{SANS_FONT}" font-size="15.5" font-weight="600">{title_text}</text>',
            f'  <text x="70" y="50" fill="{palette["text_muted"]}" font-family="{SANS_FONT}" font-size="11.5">{subtitle_text}</text>',
            "",
            "  <!-- Live status pill -->",
            f'  <rect x="692" y="20" width="164" height="28" rx="14" fill="{pill_bg}" stroke="{pill_border}" stroke-width="1"/>',
            f'  <circle cx="708" cy="34" r="6" fill="{pill_halo}" fill-opacity="0.30"/>',
            f'  <circle cx="708" cy="34" r="3.4" fill="{pill_dot}"/>',
            f'  <text x="720" y="38" fill="{pill_text}" font-family="{SANS_FONT}" font-size="12" font-weight="600">{escape(pill_label)}</text>',
            "",
            "  <!-- Dividers -->",
            f'  <line x1="24" y1="68" x2="856" y2="68" stroke="{palette["divider"]}" stroke-width="1"/>',
            f'  <line x1="220" y1="86" x2="220" y2="148" stroke="{palette["divider"]}" stroke-width="1"/>',
            f'  <line x1="440" y1="86" x2="440" y2="148" stroke="{palette["divider"]}" stroke-width="1"/>',
            f'  <line x1="660" y1="86" x2="660" y2="148" stroke="{palette["divider"]}" stroke-width="1"/>',
            "",
            "  <!-- Column 1: CN-IP snapshot date -->",
            f'  <text x="24" y="96" fill="{palette["text_muted"]}" font-family="{SANS_FONT}" font-size="11.5" font-weight="500">{escape("中国 IP 快照")}</text>',
            f'  <text x="24" y="125" fill="{palette["text_primary"]}" font-family="{MONO_FONT}" font-size="20" font-weight="700" letter-spacing="-0.3">{escape(col1_value)}</text>',
            f'  <text x="24" y="146" fill="{palette["text_secondary"]}" font-family="{SANS_FONT}" font-size="11.5">{escape(col1_sub)}</text>',
            "",
            "  <!-- Column 2: CN-IP dual-stack health -->",
            f'  <text x="244" y="96" fill="{palette["text_muted"]}" font-family="{SANS_FONT}" font-size="11.5" font-weight="500">{escape("CN-IP 双栈状态")}</text>',
            f'  <text x="244" y="125" fill="{dual_metric_color}" font-family="{SANS_FONT}" font-size="19" font-weight="700">{escape(dual_stack_label)}</text>',
            f'  <text x="244" y="146" fill="{palette["text_secondary"]}" font-family="{SANS_FONT}" font-size="11.5">{escape(col2_sub)}</text>',
            "",
            "  <!-- Column 3: v2fly revision -->",
            f'  <text x="464" y="96" fill="{palette["text_muted"]}" font-family="{SANS_FONT}" font-size="11.5" font-weight="500">{escape("域名上游 v2fly")}</text>',
            f'  <text x="464" y="125" fill="{palette["text_primary"]}" font-family="{MONO_FONT}" font-size="20" font-weight="700" letter-spacing="-0.2">{escape(col3_value)}</text>',
            f'  <text x="464" y="146" fill="{palette["text_secondary"]}" font-family="{SANS_FONT}" font-size="11.5">{escape(col3_sub)}</text>',
            "",
            "  <!-- Column 4: Rule scale -->",
            f'  <text x="684" y="96" fill="{palette["text_muted"]}" font-family="{SANS_FONT}" font-size="11.5" font-weight="500">{escape("已发布规则规模")}</text>',
            f'  <text x="684" y="125" fill="{palette["text_primary"]}" font-family="{SANS_FONT}" font-size="20" font-weight="700">{escape(col4_value)}</text>',
            f'  <text x="684" y="146" fill="{palette["text_secondary"]}" font-family="{SANS_FONT}" font-size="11.5">{escape(col4_sub)}</text>',
            "</svg>",
            "",
        ]
    )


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
        details.append(f"{rule_count:,} 段")
    if status == "observing":
        added = family.get("pending_added_addresses")
        removed = family.get("pending_removed_addresses")
        if added is not None or removed is not None:
            details.append(f"待确认 +{added} / -{removed}")
    elif status == "retained" and family.get("reason"):
        details.append(str(family["reason"]))
    return f"{label}：{', '.join(details)}"


def render_release_readme(
    metadata: dict[str, Any],
    cn_window: dict[str, Any] | None = None,
    *,
    synced_at: str | None = None,
) -> str:
    """Render a Simplified Chinese README for the orphan release branch."""
    project = str(metadata.get("project") or "wenjinliuu/Lane")
    lines = [
        "# Lane 规则发布产物（`release`）",
        "",
        "<picture>",
        '  <source media="(prefers-color-scheme: dark)" srcset="assets/status-card-dark.svg">',
        '  <source media="(prefers-color-scheme: light)" srcset="assets/status-card-light.svg">',
        '  <img alt="Lane 规则自动更新状态卡片" src="assets/status-card-light.svg" width="100%">',
        "</picture>",
        "",
        "本分支由 GitHub Actions 每日自动构建并以单提交 orphan 方式发布，请勿直接向本分支提交 PR；"
        f"源码、声明式配置与完整文档位于 [`main`](https://github.com/{project})。",
        "",
        "- `dist/` — 九端配置、规则集与 `integrations/` 生态脚本（引用 GitHub Raw `release` 分支）",
        (
            "- `dist-cn/` — 国内加速版配置与覆写脚本（内置规则与图标均指向 "
            f"`fastly.jsdelivr.net/gh/{project}@release`）"
        ),
        "- `assets/` — 自托管策略组图标与实时状态卡片",
        "",
        "## 上游快照",
        "",
    ]

    if synced_at:
        lines.append(f"- **最近同步**：`{synced_at} (北京时间)`")

    v2fly = metadata.get("sources", {}).get("v2fly", {})
    v2fly_rev = v2fly.get("revision")
    v2fly_short = _short_rev(v2fly_rev)
    if v2fly_short and isinstance(v2fly_rev, str):
        lines.append(
            "- **域名上游 `v2fly/domain-list-community`**："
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
            cn_parts.append(f"上游提交 `{cn_committed_at}`")
        lines.append(f"- **中国 IP 上游 `gaoyifan/china-operator-ip`**：{' · '.join(cn_parts)}")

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
            lines.append(f"- **CN-IP 稳定窗**：`{cn_status}`（{'；'.join(family_bits)}）")
        else:
            lines.append(f"- **CN-IP 稳定窗**：`{cn_status}`")

    lines.append(
        "- **详细报告**：[`dist/metadata.json`](dist/metadata.json) · "
        "[`dist/cn-ip-window.json`](dist/cn-ip-window.json) · "
        "[`dist/report.json`](dist/report.json)"
    )

    rulesets = metadata.get("rulesets") or []
    if isinstance(rulesets, list) and rulesets:
        total_rules = sum(
            int(item.get("rules", 0)) for item in rulesets if isinstance(item, dict)
        )
        lines.extend(
            [
                "",
                "## 规则集汇总",
                "",
                "| 规则集 | 策略 | 规则条数 |",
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
        lines.append(f"| **合计** | — | **{total_rules:,}** |")

    return "\n".join(lines) + "\n"


def build_release_notes(
    dist_dir: Path,
    readme_out: Path,
    status_card_dir: Path | None = None,
    *,
    synced_at: str | None = None,
) -> str:
    metadata = json.loads((dist_dir / "metadata.json").read_text(encoding="utf-8"))
    window_path = dist_dir / "cn-ip-window.json"
    cn_window = (
        json.loads(window_path.read_text(encoding="utf-8"))
        if window_path.exists()
        else None
    )
    readme_out.parent.mkdir(parents=True, exist_ok=True)
    readme_out.write_text(
        render_release_readme(metadata, cn_window, synced_at=synced_at),
        encoding="utf-8",
    )

    if status_card_dir is not None:
        status_card_dir.mkdir(parents=True, exist_ok=True)
        for theme in ("light", "dark"):
            card_path = status_card_dir / f"status-card-{theme}.svg"
            card_path.write_text(
                render_status_card_svg(
                    metadata, cn_window, theme=theme, synced_at=synced_at
                ),
                encoding="utf-8",
            )

    return format_release_commit_message(metadata, cn_window)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m proxyrules.release",
        description="Render release branch README, SVG status cards, and commit message.",
    )
    parser.add_argument("--dist-dir", type=Path, required=True)
    parser.add_argument("--readme-out", type=Path, required=True)
    parser.add_argument("--status-card-dir", type=Path)
    parser.add_argument(
        "--synced-at",
        type=str,
        help="Optional Beijing time heartbeat (YYYY-MM-DD HH:MM) or 'now'.",
    )
    args = parser.parse_args(argv)
    synced_at = (
        current_beijing_timestamp() if args.synced_at == "now" else args.synced_at
    )
    print(
        build_release_notes(
            args.dist_dir,
            args.readme_out,
            args.status_card_dir,
            synced_at=synced_at,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
