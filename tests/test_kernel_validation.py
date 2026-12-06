from __future__ import annotations

import fnmatch
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

import pytest
import yaml

from proxyrules.binary import find_binary
from proxyrules.model import Rule
from proxyrules.render import (
    CONFIG_FILENAMES,
    MIHOMO_TARGETS,
    VERIFIED_WILDCARD_FALLBACKS,
    render_rule,
)


ROOT = Path(__file__).resolve().parents[1]


def test_verified_wildcard_fallbacks_preserve_target_hosts() -> None:
    samples = [
        (
            r"^chatgpt-async-webps-prod-\S+-\d+\.webpubsub\.azure\.com$",
            "chatgpt-async-webps-prod-eastus-12.webpubsub.azure.com",
            "other.webpubsub.azure.com",
        ),
        (
            r".+\.dkr\.ecr\.[^\.]+\.amazonaws\.com$",
            "123456789012.dkr.ecr.us-east-1.amazonaws.com",
            "s3.us-east-1.amazonaws.com",
        ),
        (
            r"^.+-mihayo\.akamaized\.net$",
            "autopatchcn-mihayo.akamaized.net",
            "static.akamaized.net",
        ),
        (
            r"^cdn\d-epicgames-\d+\.file\.myqcloud\.com$",
            "cdn1-epicgames-1251447533.file.myqcloud.com",
            "cdn1-other-1251447533.file.myqcloud.com",
        ),
    ]
    for pattern, positive, negative in samples:
        glob = VERIFIED_WILDCARD_FALLBACKS[pattern]
        assert re.search(pattern, positive)
        assert fnmatch.fnmatchcase(positive, glob)
        assert not re.search(pattern, negative)
        assert not fnmatch.fnmatchcase(negative, glob)
        rule = Rule("regexp", pattern)
        assert render_rule(rule, "loon") == f"DOMAIN-WILDCARD,{glob}"
        assert render_rule(rule, "qx", policy="AI") == f"host-wildcard,{glob},AI"
        assert render_rule(rule, "surge") is None
        assert render_rule(rule, "shadowrocket") is None


def test_sing_box_profile_and_srs_round_trip_with_real_binary() -> None:
    sing_box = find_binary("sing-box", "LANE_SING_BOX_BIN")
    if sing_box is None:
        pytest.skip("sing-box binary not installed")
    profile = ROOT / "dist/sing-box" / CONFIG_FILENAMES["sing-box"]
    proc = subprocess.run(
        [str(sing_box), "check", "-c", str(profile)],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert proc.returncode == 0, proc.stderr or proc.stdout
    assert "WARN" not in proc.stderr and "WARN" not in proc.stdout

    # Decompile a sample .srs to confirm valid binary format.
    with tempfile.TemporaryDirectory(prefix="lane-srs-check-") as tmp:
        out = Path(tmp) / "ai.json"
        decompile = subprocess.run(
            [str(sing_box), "rule-set", "decompile", str(ROOT / "dist/sing-box/rules/ai.srs"), "-o", str(out)],
            capture_output=True,
            text=True,
            timeout=30,
        )
        assert decompile.returncode == 0, decompile.stderr
        parsed = json.loads(out.read_text(encoding="utf-8"))
        assert parsed["rules"] and "suno.com" in parsed["rules"][0]["domain_suffix"]


@pytest.mark.parametrize("target", MIHOMO_TARGETS)
def test_mihomo_profiles_and_mrs_binaries_validate_with_real_kernel(target: str) -> None:
    mihomo = find_binary("mihomo", "LANE_MIHOMO_BIN")
    if mihomo is None:
        pytest.skip("mihomo binary not installed")
    with tempfile.TemporaryDirectory(prefix=f"lane-mihomo-{target}-") as tmp:
        tmp_path = Path(tmp)
        rp_dir = tmp_path / "rule_providers"
        pp_dir = tmp_path / "proxy_providers"
        rp_dir.mkdir()
        pp_dir.mkdir()
        for src in (ROOT / "dist/mihomo/rules").iterdir():
            shutil.copy2(src, rp_dir / src.name)
        (pp_dir / "Subscription1.yaml").write_text(
            "proxies:\n"
            "  - {name: '🇺🇸 US 01', type: socks5, server: 127.0.0.1, port: 1080}\n"
            "  - {name: '🇯🇵 JP 01', type: socks5, server: 127.0.0.1, port: 1081}\n"
            "  - {name: '🇭🇰 HK 01', type: socks5, server: 127.0.0.1, port: 1082}\n"
            "  - {name: '🇹🇼 TW 01', type: socks5, server: 127.0.0.1, port: 1083}\n"
            "  - {name: '🇸🇬 SG 01', type: socks5, server: 127.0.0.1, port: 1084}\n",
            encoding="utf-8",
        )
        data = yaml.safe_load(
            (ROOT / "dist" / target / CONFIG_FILENAMES[target]).read_text(encoding="utf-8")
        )
        for prov in data["proxy-providers"].values():
            prov["type"] = "file"
            prov.pop("url", None)
        for prov in data["rule-providers"].values():
            prov["type"] = "file"
            prov.pop("url", None)
        data["geo-auto-update"] = False
        cfg = tmp_path / "config.yaml"
        cfg.write_text(yaml.safe_dump(data, allow_unicode=True, sort_keys=False), encoding="utf-8")
        proc = subprocess.run(
            [str(mihomo), "-d", str(tmp_path), "-t", "-f", str(cfg)],
            capture_output=True,
            text=True,
            timeout=30,
        )
        assert proc.returncode == 0, proc.stdout + proc.stderr
