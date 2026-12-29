from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from typing import Any

import pytest
import yaml

from proxyrules.binary import find_binary
from proxyrules.integrations import (
    MIHOMO_INTEGRATION_DIR,
    MIHOMO_OVERRIDE_FILENAME,
    SUB_STORE_DIR,
    SUB_STORE_SCRIPT_FILENAMES,
)
from proxyrules.render import CONFIG_FILENAMES

ROOT = Path(__file__).resolve().parents[1]
NODE_BIN = shutil.which("node")

# Reusable Node harness that mirrors Sub-Store's injected ScriptOperator globals
# ($arguments, yaml / ProxyUtils.yaml backed by PyYAML, produceArtifact) with zero npm deps.
NODE_SUBSTORE_RUNNER = r"""
const fs = require('fs');
const { execFileSync } = require('child_process');

const payload = JSON.parse(fs.readFileSync(0, 'utf-8'));
const pyBin = payload.python;

const yamlBridge = {
  safeLoad(text) {
    const out = execFileSync(
      pyBin,
      ['-c', 'import json, sys, yaml; print(json.dumps(yaml.safe_load(sys.stdin.read()), ensure_ascii=False))'],
      { input: String(text || ''), encoding: 'utf-8', maxBuffer: 20 * 1024 * 1024 }
    );
    return JSON.parse(out);
  },
  safeDump(obj) {
    return execFileSync(
      pyBin,
      ['-c', 'import json, sys, yaml; print(yaml.safe_dump(json.loads(sys.stdin.read()), allow_unicode=True, sort_keys=False, width=4096), end="")'],
      { input: JSON.stringify(obj), encoding: 'utf-8', maxBuffer: 20 * 1024 * 1024 }
    );
  },
};

const calls = [];
async function produceArtifact(opts) {
  calls.push(opts);
  return payload.artifact;
}

const scriptCode = fs.readFileSync(payload.scriptPath, 'utf-8');
const fn = new Function(
  '$arguments',
  'yaml',
  'ProxyUtils',
  'produceArtifact',
  `${scriptCode}\nreturn operator;`
);

(async () => {
  const operator = fn(
    payload.arguments || {},
    yamlBridge,
    { yaml: yamlBridge },
    produceArtifact
  );
  const res = await operator({
    $content: payload.content,
    $files: [payload.content],
    $options: {},
    $file: { name: 'test' },
  });
  process.stdout.write(JSON.stringify({ result: res, calls }));
})().catch((err) => {
  process.stderr.write(String(err && err.message ? err.message : err));
  process.exit(1);
});
"""

NODE_OVERRIDE_RUNNER = r"""
const fs = require('fs');

const payload = JSON.parse(fs.readFileSync(0, 'utf-8'));
const scriptCode = fs.readFileSync(payload.scriptPath, 'utf-8');
const fn = new Function(
  '$arguments',
  `${scriptCode}\nreturn main;`
);
const main = fn(payload.arguments);
const out = main(payload.config, payload.profileName || 'TestProfile');
process.stdout.write(JSON.stringify(out));
"""


def _require_node() -> str:
    if NODE_BIN is None:
        pytest.skip("node binary not installed")
    return NODE_BIN


def _run_substore_script(
    script_name: str,
    content: str,
    *,
    arguments: dict[str, Any] | None = None,
    artifact: Any = None,
    expect_error: bool = False,
) -> tuple[dict[str, Any], list[dict[str, Any]]] | str:
    node = _require_node()
    script_path = ROOT / "dist" / SUB_STORE_DIR / script_name
    payload = {
        "python": sys.executable,
        "scriptPath": str(script_path),
        "content": content,
        "arguments": arguments or {},
        "artifact": artifact,
    }
    proc = subprocess.run(
        [node, "-e", NODE_SUBSTORE_RUNNER],
        input=json.dumps(payload, ensure_ascii=False),
        capture_output=True,
        text=True,
        timeout=30,
    )
    if expect_error:
        assert proc.returncode != 0, "Expected script to fail, but it succeeded"
        return proc.stderr
    assert proc.returncode == 0, proc.stderr or proc.stdout
    parsed = json.loads(proc.stdout)
    return parsed["result"], parsed["calls"]


def _run_mihomo_override(
    config: dict[str, Any],
    *,
    arguments: dict[str, Any] | None = None,
    script_path: Path | None = None,
) -> dict[str, Any]:
    node = _require_node()
    payload = {
        "scriptPath": str(script_path or (ROOT / "dist" / MIHOMO_INTEGRATION_DIR / MIHOMO_OVERRIDE_FILENAME)),
        "config": config,
        "arguments": arguments,
        "profileName": "AirportDemo",
    }
    proc = subprocess.run(
        [node, "-e", NODE_OVERRIDE_RUNNER],
        input=json.dumps(payload, ensure_ascii=False),
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert proc.returncode == 0, proc.stderr or proc.stdout
    return json.loads(proc.stdout)


def _validate_with_real_mihomo(config_data: dict[str, Any]) -> None:
    mihomo = find_binary("mihomo", "LANE_MIHOMO_BIN")
    if mihomo is None:
        pytest.skip("mihomo binary not installed")
    with tempfile.TemporaryDirectory(prefix="lane-int-mihomo-") as tmp:
        tmp_path = Path(tmp)
        rp_dir = tmp_path / "rule_providers"
        rp_dir.mkdir()
        for src in (ROOT / "dist/mihomo/rules").iterdir():
            shutil.copy2(src, rp_dir / src.name)
        data = json.loads(json.dumps(config_data))
        for prov in data.get("rule-providers", {}).values():
            prov["type"] = "file"
            prov.pop("url", None)
        data["geo-auto-update"] = False
        cfg = tmp_path / "config.yaml"
        cfg.write_text(
            yaml.safe_dump(data, allow_unicode=True, sort_keys=False),
            encoding="utf-8",
        )
        proc = subprocess.run(
            [str(mihomo), "-d", str(tmp_path), "-t", "-f", str(cfg)],
            capture_output=True,
            text=True,
            timeout=30,
        )
        assert proc.returncode == 0, proc.stdout + proc.stderr


def _validate_with_real_sing_box(config_data: dict[str, Any]) -> None:
    sing_box = find_binary("sing-box", "LANE_SING_BOX_BIN")
    if sing_box is None:
        pytest.skip("sing-box binary not installed")
    with tempfile.TemporaryDirectory(prefix="lane-int-sb-") as tmp:
        cfg = Path(tmp) / "config.json"
        cfg.write_text(json.dumps(config_data, ensure_ascii=False, indent=2), encoding="utf-8")
        proc = subprocess.run(
            [str(sing_box), "check", "-c", str(cfg)],
            capture_output=True,
            text=True,
            timeout=30,
        )
        assert proc.returncode == 0, proc.stderr or proc.stdout
        assert "WARN" not in proc.stderr and "WARN" not in proc.stdout


def test_all_generated_integration_scripts_pass_node_syntax_check() -> None:
    node = _require_node()
    paths = [
        *(ROOT / "dist" / SUB_STORE_DIR / name for name in SUB_STORE_SCRIPT_FILENAMES),
        ROOT / "dist" / MIHOMO_INTEGRATION_DIR / MIHOMO_OVERRIDE_FILENAME,
    ]
    for path in paths:
        assert path.is_file(), f"Missing integration script: {path}"
        proc = subprocess.run([node, "--check", str(path)], capture_output=True, text=True)
        assert proc.returncode == 0, f"{path}: {proc.stderr}"


def test_substore_singbox_full_regions_endpoints_shadowtls_and_real_kernel() -> None:
    template = (ROOT / "dist/sing-box" / CONFIG_FILENAMES["sing-box"]).read_text(encoding="utf-8")
    mock_nodes = [
        {"type": "socks", "tag": "🇺🇸 US 01", "server": "198.51.100.1", "server_port": 443},
        {"type": "socks", "tag": "🇯🇵 JP 01", "server": "198.51.100.2", "server_port": 443},
        {"type": "socks", "tag": "🇭🇰 HK 01", "server": "198.51.100.3", "server_port": 443},
        {"type": "socks", "tag": "🇹🇼 TW 01", "server": "198.51.100.4", "server_port": 443},
        {
            "type": "shadowsocks",
            "tag": "🇸🇬 SG 01",
            "server": "198.51.100.5",
            "server_port": 443,
            "method": "aes-256-gcm",
            "password": "secret",
            "detour": "🇸🇬 SG 01_shadowtls",
        },
        {
            "type": "shadowtls",
            "tag": "🇸🇬 SG 01_shadowtls",
            "server": "198.51.100.5",
            "server_port": 443,
            "version": 3,
            "password": "st-secret",
            "tls": {"enabled": True, "server_name": "example.com"},
        },
        {
            "type": "wireguard",
            "tag": "🇺🇸 US WG",
            "address": ["172.16.0.2/32"],
            "private_key": "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=",
            "peers": [
                {
                    "address": "198.51.100.6",
                    "port": 51820,
                    "public_key": "BBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBB=",
                    "allowed_ips": ["0.0.0.0/0"],
                }
            ],
        },
        # Reserved tag collision & airport informational entries.
        {"type": "socks", "tag": "Proxy", "server": "198.51.100.7", "server_port": 443},
        {"type": "socks", "tag": "剩余流量：88 GB", "server": "198.51.100.8", "server_port": 443},
        {"type": "socks", "tag": "Sync 节点", "server": "198.51.100.9", "server_port": 443},
    ]

    result, calls = _run_substore_script(
        "lane-singbox.js",
        template,
        arguments={"collection": "AllNodes"},
        artifact=mock_nodes,
    )
    assert calls[0]["type"] == "collection"
    assert calls[0]["name"] == "AllNodes"
    assert calls[0]["platform"] == "sing-box"
    assert calls[0]["produceType"] == "internal"

    config = json.loads(result["$content"])
    by_tag = {item["tag"]: item for item in config["outbounds"]}
    assert "请替换为你的节点" not in by_tag
    assert "🇸🇬 SG 01_shadowtls" in by_tag
    assert "🇸🇬 SG 01_shadowtls" not in by_tag["Proxy"]["outbounds"]
    assert "剩余流量：88 GB" not in by_tag["Proxy"]["outbounds"]
    assert "Sync 节点" not in by_tag["Proxy"]["outbounds"]
    assert "Proxy [node]" in by_tag["Proxy"]["outbounds"]
    assert "🇺🇸 US WG" in by_tag["Proxy"]["outbounds"]
    assert "🇺🇸 US WG" in by_tag["US Auto"]["outbounds"]
    assert [ep["tag"] for ep in config.get("endpoints", [])] == ["🇺🇸 US WG"]
    assert all(
        tag in by_tag for tag in ("US Auto", "JP Auto", "HK Auto", "TW Auto", "SG Auto")
    )

    _validate_with_real_sing_box(config)


def test_substore_singbox_prunes_empty_regions_and_applies_options() -> None:
    template = (ROOT / "dist/sing-box" / CONFIG_FILENAMES["sing-box"]).read_text(encoding="utf-8")
    mock_nodes = [
        {"type": "socks", "tag": "🇺🇸 US 01", "server": "198.51.100.1", "server_port": 443},
        {"type": "socks", "tag": "🇯🇵 JP 01", "server": "198.51.100.2", "server_port": 443},
    ]
    result, _ = _run_substore_script(
        "lane-singbox.js",
        template,
        arguments={"sub": "SmallSub", "ipv6": "1", "apple_music": "proxy"},
        artifact=mock_nodes,
    )
    config = json.loads(result["$content"])
    by_tag = {item["tag"]: item for item in config["outbounds"]}
    for missing in ("HK Auto", "TW Auto", "SG Auto"):
        assert missing not in by_tag
        assert missing not in by_tag["Proxy"]["outbounds"]
        assert missing not in by_tag["AI"]["outbounds"]
    assert by_tag["US Auto"]["outbounds"] == ["🇺🇸 US 01"]
    assert by_tag["JP Auto"]["outbounds"] == ["🇯🇵 JP 01"]
    assert config["dns"]["strategy"] == "prefer_ipv4"
    resolve_rule = next(r for r in config["route"]["rules"] if r.get("action") == "resolve")
    assert resolve_rule["strategy"] == "prefer_ipv4"

    route_rules = config["route"]["rules"]
    music_idx = next(
        i for i, r in enumerate(route_rules)
        if r.get("domain_suffix") == ["music.apple.com"] and r.get("outbound") == "Streaming"
    )
    apple_cn_idx = next(i for i, r in enumerate(route_rules) if r.get("rule_set") == "apple-cn")
    assert music_idx < apple_cn_idx

    dns_rules = config["dns"]["rules"]
    music_dns_idx = next(
        i for i, r in enumerate(dns_rules)
        if r.get("domain_suffix") == ["music.apple.com"] and r.get("server") == "remote-dns"
    )
    apple_cn_dns_idx = next(
        i for i, r in enumerate(dns_rules) if "apple-cn" in (r.get("rule_set") or [])
    )
    assert music_dns_idx < apple_cn_dns_idx

    _validate_with_real_sing_box(config)


def test_substore_singbox_requires_source_name() -> None:
    template = (ROOT / "dist/sing-box" / CONFIG_FILENAMES["sing-box"]).read_text(encoding="utf-8")
    err = _run_substore_script("lane-singbox.js", template, arguments={}, expect_error=True)
    assert "缺少订阅名称参数" in err


def test_substore_mihomo_inline_prunes_empty_regions_and_validates_with_real_kernel() -> None:
    template = (ROOT / "dist/clash-verge-rev" / CONFIG_FILENAMES["clash-verge-rev"]).read_text(
        encoding="utf-8"
    )
    mock_proxies = [
        {"name": "🇺🇸 US 01", "type": "socks5", "server": "127.0.0.1", "port": 1080},
        {"name": "🇯🇵 JP 01", "type": "socks5", "server": "127.0.0.1", "port": 1081},
        {"name": "🇭🇰 HK 01", "type": "socks5", "server": "127.0.0.1", "port": 1082},
        {"name": "🇸🇬 SG 01", "type": "socks5", "server": "127.0.0.1", "port": 1084},
        {"name": "到期时间：2027-01-01", "type": "socks5", "server": "127.0.0.1", "port": 1085},
    ]
    result, calls = _run_substore_script(
        "lane-mihomo.js",
        template,
        arguments={"type": "collection", "name": "MyMix", "ipv6": "1", "apple_music": "proxy"},
        artifact=mock_proxies,
    )
    assert calls[0]["platform"] == "ClashMeta"
    parsed = yaml.safe_load(result["$content"])
    assert "proxy-providers" not in parsed
    assert len(parsed["proxies"]) == 5
    groups = {g["name"]: g for g in parsed["proxy-groups"]}
    assert "TW Auto" not in groups
    assert "TW Auto" not in groups["Proxy"]["proxies"]
    assert "TW Auto" not in groups["AI"]["proxies"]
    assert groups["Proxy"]["include-all-proxies"] is True
    assert "include-all-providers" not in groups["Proxy"]
    assert parsed["ipv6"] is True
    assert parsed["dns"]["ipv6"] is True
    assert parsed["rules"].index("DOMAIN-SUFFIX,music.apple.com,Streaming") < next(
        i for i, r in enumerate(parsed["rules"]) if r.startswith("RULE-SET,apple-cn-")
    )

    _validate_with_real_mihomo(parsed)


def test_substore_mihomo_provider_mode_and_stash_auto_detection() -> None:
    cvr_template = (ROOT / "dist/clash-verge-rev" / CONFIG_FILENAMES["clash-verge-rev"]).read_text(
        encoding="utf-8"
    )
    provider_res, provider_calls = _run_substore_script(
        "lane-mihomo.js",
        cvr_template,
        arguments={"urls": "https://sub1.example.com/a|https://sub2.example.com/b"},
    )
    assert provider_calls == []
    parsed_cvr = yaml.safe_load(provider_res["$content"])
    assert list(parsed_cvr["proxy-providers"]) == ["Subscription1", "Subscription2"]
    assert parsed_cvr["proxy-providers"]["Subscription1"]["url"] == "https://sub1.example.com/a"
    assert parsed_cvr["proxy-providers"]["Subscription2"]["path"] == "./proxy_providers/Subscription2.yaml"

    stash_template = (ROOT / "dist/stash" / CONFIG_FILENAMES["stash"]).read_text(encoding="utf-8")
    stash_res, stash_calls = _run_substore_script(
        "lane-mihomo.js",
        stash_template,
        arguments={"sub": "MainAirport"},
        artifact=[
            {"name": "🇺🇸 US 01", "type": "socks5", "server": "127.0.0.1", "port": 1080},
            {"name": "🇭🇰 HK 01", "type": "socks5", "server": "127.0.0.1", "port": 1081},
        ],
    )
    assert stash_calls[0]["platform"] == "Stash"
    parsed_stash = yaml.safe_load(stash_res["$content"])
    assert "proxy-providers" not in parsed_stash
    stash_groups = {g["name"]: g for g in parsed_stash["proxy-groups"]}
    assert stash_groups["US Auto"]["type"] == "smart"
    assert stash_groups["US Auto"]["include-all"] is True
    assert "JP Auto" not in stash_groups


def test_substore_profile_script_covers_egern_surge_loon_shadowrocket_and_qx() -> None:
    # 1. Egern inline + ipv6 + apple_music
    egern_tpl = (ROOT / "dist/egern" / CONFIG_FILENAMES["egern"]).read_text(encoding="utf-8")
    egern_res, egern_calls = _run_substore_script(
        "lane-profile.js",
        egern_tpl,
        arguments={"collection": "All", "ipv6": "1", "apple_music": "proxy"},
        artifact=[
            {"shadowsocks": {"name": "🇺🇸 US 01", "server": "1.1.1.1", "port": 443, "method": "aes-256-gcm", "password": "pw"}},
            {"shadowsocks": {"name": "官网通知", "server": "1.1.1.2", "port": 443, "method": "aes-256-gcm", "password": "pw"}},
        ],
    )
    assert egern_calls[0]["platform"] == "Egern"
    egern_cfg = yaml.safe_load(egern_res["$content"])
    assert egern_cfg["ipv6"] is True
    assert len(egern_cfg["proxies"]) == 2
    egern_groups = {next(iter(g.values()))["name"]: g for g in egern_cfg["policy_groups"]}
    assert egern_groups["我的节点"]["select"]["policies"] == ["🇺🇸 US 01"]
    assert "urls" not in egern_groups["我的节点"]["select"]
    assert "US Auto" in egern_groups and "JP Auto" not in egern_groups
    assert egern_cfg["rules"][0] or any(
        r.get("domain_suffix", {}).get("match") == "music.apple.com" for r in egern_cfg["rules"]
    )

    # 2. Surge provider mode (2 URLs) + ipv6 + apple_music
    surge_tpl = (ROOT / "dist/surge" / CONFIG_FILENAMES["surge"]).read_text(encoding="utf-8")
    surge_res, _ = _run_substore_script(
        "lane-profile.js",
        surge_tpl,
        arguments={"urls": "https://a.example/s1|https://b.example/s2", "ipv6": "1", "apple_music": "proxy"},
    )
    surge_text = surge_res["$content"]
    assert "Subscription1 = select,policy-path=https://a.example/s1," in surge_text
    assert "Subscription2 = select,policy-path=https://b.example/s2," in surge_text
    assert 'include-other-group="Subscription1,Subscription2"' in surge_text
    assert "ipv6 = true" in surge_text
    assert surge_text.index("DOMAIN-SUFFIX,music.apple.com,Streaming") < surge_text.index("/apple-cn.list")

    # 3. Loon inline mode + ipv6 + apple_music
    loon_tpl = (ROOT / "dist/loon" / CONFIG_FILENAMES["loon"]).read_text(encoding="utf-8")
    loon_res, loon_calls = _run_substore_script(
        "lane-profile.js",
        loon_tpl,
        arguments={"sub": "MyLoon", "ipv6": "1", "apple_music": "proxy"},
        artifact='🇺🇸 US 01 = shadowsocks,1.1.1.1,443,aes-256-gcm,"pw"\n剩余流量 = shadowsocks,1.1.1.2,443,aes-256-gcm,"pw"\n',
    )
    assert loon_calls[0]["platform"] == "Loon"
    loon_text = loon_res["$content"]
    assert "Subscription1 = 你的订阅地址" not in loon_text
    assert "🇺🇸 US 01 = shadowsocks," in loon_text
    assert "Proxy = select,US Auto,🇺🇸 US 01,img-url = " in loon_text
    assert "US Auto = url-test,🇺🇸 US 01,url = " in loon_text
    assert "JP Auto =" not in loon_text
    assert "ip-mode = prefer-v4" in loon_text
    assert "ipv6-vif = auto" in loon_text
    assert loon_text.index("DOMAIN-SUFFIX,music.apple.com,Streaming") < loon_text.index("FINAL,Final")

    # 4. Shadowrocket & QX option switches
    sr_tpl = (ROOT / "dist/shadowrocket" / CONFIG_FILENAMES["shadowrocket"]).read_text(encoding="utf-8")
    sr_res, _ = _run_substore_script(
        "lane-profile.js", sr_tpl, arguments={"ipv6": "1", "apple_music": "proxy"}
    )
    assert "ipv6 = true" in sr_res["$content"]
    assert sr_res["$content"].index("DOMAIN-SUFFIX,music.apple.com,Streaming") < sr_res["$content"].index(
        "/apple-cn.list"
    )

    qx_tpl = (ROOT / "dist/qx" / CONFIG_FILENAMES["qx"]).read_text(encoding="utf-8")
    qx_res, _ = _run_substore_script(
        "lane-profile.js",
        qx_tpl,
        arguments={"url": "https://sub.example/qx", "ipv6": "1", "apple_music": "proxy"},
    )
    assert "https://sub.example/qx, tag=Subscription1," in qx_res["$content"]
    assert "no-ipv6" not in qx_res["$content"]
    assert qx_res["$content"].index("host-suffix,music.apple.com,Streaming") < qx_res["$content"].index(
        "final,Final"
    )


def test_mihomo_override_script_preserves_airport_proxies_and_validates_with_real_kernel() -> None:
    airport_config = {
        "mixed-port": 7897,
        "external-controller": "127.0.0.1:9097",
        "proxies": [
            {"name": "🇺🇸 US 01", "type": "socks5", "server": "127.0.0.1", "port": 1080},
            {"name": "🇯🇵 JP 01", "type": "socks5", "server": "127.0.0.1", "port": 1081},
            {"name": "🇭🇰 HK 01", "type": "socks5", "server": "127.0.0.1", "port": 1082},
            {"name": "🇹🇼 TW 01", "type": "socks5", "server": "127.0.0.1", "port": 1083},
            {"name": "官网地址：example.com", "type": "socks5", "server": "127.0.0.1", "port": 1084},
        ],
        "proxy-groups": [{"name": "OldAirportGroup", "type": "select", "proxies": ["🇺🇸 US 01"]}],
        "rules": ["MATCH,OldAirportGroup"],
    }

    overridden = _run_mihomo_override(airport_config)
    assert overridden["mixed-port"] == 7897
    assert overridden["external-controller"] == "127.0.0.1:9097"
    assert len(overridden["proxies"]) == 5
    groups = {g["name"]: g for g in overridden["proxy-groups"]}
    assert "OldAirportGroup" not in groups
    assert "SG Auto" not in groups
    assert "SG Auto" not in groups["Proxy"]["proxies"]
    assert groups["Proxy"]["include-all"] is True

    # Rule-providers and rules must match the canonical Mihomo profile.
    canonical = yaml.safe_load(
        (ROOT / "dist/clash-verge-rev" / CONFIG_FILENAMES["clash-verge-rev"]).read_text(encoding="utf-8")
    )
    assert overridden["rule-providers"] == canonical["rule-providers"]
    assert overridden["rules"] == canonical["rules"]

    _validate_with_real_mihomo(overridden)

    # Sub-Store mihomoConfig mode with $arguments + remote proxy-providers keeps all 5 regions.
    provider_airport = {
        "proxy-providers": {
            "Airport1": {"type": "http", "url": "https://example.com/sub", "path": "./p1.yaml"}
        }
    }
    overridden_substore = _run_mihomo_override(
        provider_airport, arguments={"ipv6": "1", "apple_music": "proxy"}
    )
    sub_groups = {g["name"]: g for g in overridden_substore["proxy-groups"]}
    assert all(name in sub_groups for name in ("US Auto", "JP Auto", "HK Auto", "TW Auto", "SG Auto"))
    assert overridden_substore["ipv6"] is True
    assert overridden_substore["dns"]["ipv6"] is True
    assert overridden_substore["rules"].index("DOMAIN-SUFFIX,music.apple.com,Streaming") < next(
        i for i, r in enumerate(overridden_substore["rules"]) if r.startswith("RULE-SET,apple-cn-")
    )
