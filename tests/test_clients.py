from pathlib import Path
import json
import re
import shutil

import pytest
import yaml

from proxyrules.compiler import CompiledRuleset
from proxyrules.config import load_project_config
from proxyrules.model import Rule
from proxyrules.render import (
    BASE_GROUP_NAME, CONFIG_COMPAT_FILENAMES, CONFIG_FILENAMES,
    EGERN_RULE_FIELDS, GENERATED_HEADER,
    LOON_CN_REGION_RULE_CONTENT, LOON_CN_REGION_RULE_ID,
    MIHOMO_TARGETS, NODE_GROUP_NAME, QX_BASE_GROUP_NAME,
    QX_CN_REGION_RULE_CONTENT, QX_CN_REGION_RULE_ID,
    RULES_DIR, QX_REQUIRED_EMPTY_SECTIONS, QX_REQUIRED_SECTIONS,
    STASH_PROVIDER_NAME, SUBSCRIPTION_PLACEHOLDER, TARGETS,
    render_all, render_egern_ruleset, render_rule, rule_filename, rule_filenames,
)
from proxyrules.validate import ValidationError, _section, validate_generated


ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize(
    "target", ["stash", "loon", "shadowrocket", "surge", *MIHOMO_TARGETS]
)
def test_text_rules_preserve_exact_suffix_and_no_resolve(target):
    assert render_rule(Rule("full", "geotest.lbkrs.com"), target) == "DOMAIN,geotest.lbkrs.com"
    assert render_rule(Rule("domain", "skytigris.cn"), target) == "DOMAIN-SUFFIX,skytigris.cn"
    assert render_rule(Rule("ipcidr", "1.14.242.0/23"), target, True) == "IP-CIDR,1.14.242.0/23,no-resolve"
    assert render_rule(Rule("ipcidr6", "2001:db8::/32"), target, True) == "IP-CIDR6,2001:db8::/32,no-resolve"


@pytest.mark.parametrize("kind,value,expected", [
    ("full", "example.com", "host"),
    ("domain", "example.com", "host-suffix"),
    ("keyword", "example", "host-keyword"),
    ("ipcidr", "1.14.242.0/23", "ip-cidr"),
    ("ipcidr6", "2001:db8::/32", "ip6-cidr"),
])
def test_qx_native_rules_have_policies(kind, value, expected):
    assert render_rule(Rule(kind, value), "qx", True, "Brokerage") == f"{expected},{value},Brokerage"
    assert render_rule(Rule(kind, value), "qx", policy="DIRECT") == f"{expected},{value},direct"


def test_regex_is_never_converted_to_url_regex():
    rule = Rule("regexp", r"^example\d+\.com$")
    assert render_rule(rule, "stash") == "DOMAIN-REGEX," + rule.value
    for target in MIHOMO_TARGETS:
        assert render_rule(rule, target) == "DOMAIN-REGEX," + rule.value
    for target in ("surge", "qx", "loon", "shadowrocket"):
        assert render_rule(rule, target) is None
    ruleset = CompiledRuleset("test", "Test", "Manual", (rule,))
    assert yaml.safe_load(render_egern_ruleset(ruleset)) == {"domain_regex_set": [rule.value]}
    with pytest.raises(ValueError, match="YAML"):
        render_rule(rule, "egern")


def test_egern_all_rule_kinds_and_no_resolve():
    rules = (
        Rule("full", "cdn.futustatic.com"), Rule("domain", "futu.com"),
        Rule("keyword", "futu"), Rule("regexp", r"^futu\d\.com$"),
        Rule("ipcidr", "1.14.242.0/23"), Rule("ipcidr6", "2001:db8::/32"),
    )
    result = yaml.safe_load(render_egern_ruleset(CompiledRuleset("broker", "Broker", "Brokerage", rules, True)))
    assert result["no_resolve"] is True
    for rule in rules:
        assert result[EGERN_RULE_FIELDS[rule.kind]] == [rule.value]


def test_stash_uses_specialized_payloads_without_changing_rule_semantics(tmp_path):
    config = load_project_config(ROOT)
    ruleset = CompiledRuleset(
        "sample",
        "Sample",
        "Manual",
        (
            Rule("full", "api.example.com"),
            Rule("domain", "example.com"),
            Rule("regexp", r"^edge\d{1,3}\.example\.net$"),
            Rule("ipcidr", "192.0.2.0/24"),
            Rule("ipcidr6", "2001:db8::/32"),
        ),
        True,
    )
    render_all(
        tmp_path,
        config["project"],
        config["policies"],
        config["icons"],
        [ruleset],
    )
    profile = yaml.safe_load(
        (tmp_path / "dist/stash/Lane_stash.yaml").read_text()
    )
    assert list(profile["rule-providers"]) == [
        "sample-domain", "sample-ipcidr", "sample-classical"
    ]
    assert [
        profile["rule-providers"][provider]["behavior"]
        for provider in profile["rule-providers"]
    ] == ["domain", "ipcidr", "classical"]
    assert [
        profile["rule-providers"][provider]["format"]
        for provider in profile["rule-providers"]
    ] == ["mrs", "mrs", "text"]
    assert profile["rules"][:3] == [
        "RULE-SET,sample-domain,Manual",
        "RULE-SET,sample-ipcidr,Manual,no-resolve",
        "RULE-SET,sample-classical,Manual",
    ]
    assert (tmp_path / "dist/mihomo/rules/sample-domain.mrs").stat().st_size > 0
    assert (tmp_path / "dist/mihomo/rules/sample-ipcidr.mrs").stat().st_size > 0

    def payload(name):
        return [
            line for line in (
                tmp_path / "dist/stash/rules" / f"{name}.list"
            ).read_text().splitlines()
            if line and not line.startswith("#")
        ]

    assert payload("sample-domain") == ["api.example.com", "+.example.com"]
    assert payload("sample-ipcidr") == ["192.0.2.0/24", "2001:db8::/32"]
    assert payload("sample-classical") == [
        r"DOMAIN-REGEX,^edge\d{1,3}\.example\.net$"
    ]
    assert payload("sample") == [
        "DOMAIN,api.example.com",
        "DOMAIN-SUFFIX,example.com",
        "DOMAIN-REGEX,^edge\\d{1,3}\\.example\\.net$",
        "IP-CIDR,192.0.2.0/24,no-resolve",
        "IP-CIDR6,2001:db8::/32,no-resolve",
    ]


@pytest.mark.parametrize("target", MIHOMO_TARGETS)
def test_mihomo_clients_use_shared_mrs_providers_and_keep_compat_lists(
    tmp_path, target
):
    config = load_project_config(ROOT)
    ruleset = CompiledRuleset(
        "sample",
        "Sample",
        "Brokerage",
        (
            Rule("domain", "example.com"),
            Rule("regexp", r"^edge\d+\.example\.net$"),
            Rule("ipcidr", "192.0.2.0/24"),
            Rule("ipcidr6", "2001:db8::/32"),
        ),
        True,
    )
    render_all(
        tmp_path,
        config["project"],
        config["policies"],
        config["icons"],
        [ruleset],
    )
    profile = yaml.safe_load(
        (tmp_path / "dist" / target / CONFIG_FILENAMES[target]).read_text()
    )
    interval = config["project"]["updates"]["rule_interval"]
    assert profile["rule-providers"] == {
        "sample-domain": {
            "type": "http",
            "behavior": "domain",
            "format": "mrs",
            "url": "https://raw.githubusercontent.com/wenjinliuu/Lane/release/dist/mihomo/rules/sample-domain.mrs",
            "path": "./rule_providers/sample-domain.mrs",
            "interval": interval,
        },
        "sample-ipcidr": {
            "type": "http",
            "behavior": "ipcidr",
            "format": "mrs",
            "url": "https://raw.githubusercontent.com/wenjinliuu/Lane/release/dist/mihomo/rules/sample-ipcidr.mrs",
            "path": "./rule_providers/sample-ipcidr.mrs",
            "interval": interval,
        },
        "sample-classical": {
            "type": "http",
            "behavior": "classical",
            "format": "text",
            "url": "https://raw.githubusercontent.com/wenjinliuu/Lane/release/dist/mihomo/rules/sample-classical.list",
            "path": "./rule_providers/sample-classical.list",
            "interval": interval,
        },
    }
    assert profile["rules"] == [
        "RULE-SET,sample-domain,Brokerage",
        "RULE-SET,sample-ipcidr,Brokerage,no-resolve",
        "RULE-SET,sample-classical,Brokerage",
        "GEOIP,CN,DIRECT",
        "MATCH,Final",
    ]
    # Legacy classical .list remains published for existing profiles.
    payload = [
        line
        for line in (
            tmp_path / "dist" / target / "rules/sample.list"
        ).read_text().splitlines()
        if line and not line.startswith("#")
    ]
    assert payload == [
        "DOMAIN-SUFFIX,example.com",
        r"DOMAIN-REGEX,^edge\d+\.example\.net$",
        "IP-CIDR,192.0.2.0/24",
        "IP-CIDR6,2001:db8::/32",
    ]


def test_shadowrocket_maps_shared_proxy_rule_policy_to_builtin_proxy(tmp_path):
    config = load_project_config(ROOT)
    ruleset = CompiledRuleset(
        "sample", "Sample", BASE_GROUP_NAME, (Rule("domain", "example.com"),)
    )
    render_all(
        tmp_path,
        config["project"],
        config["policies"],
        config["icons"],
        [ruleset],
    )
    text = (tmp_path / "dist/shadowrocket/Lane_shadowrocket.conf").read_text()
    assert any(
        line.startswith("RULE-SET,") and line.endswith(",PROXY")
        for line in _section(text, "Rule")
    )


def test_generated_rule_counts_agree_with_capability_report():
    metadata = json.loads((ROOT / "dist/metadata.json").read_text())
    report = json.loads((ROOT / "dist/report.json").read_text())
    for target in TARGETS:
        for entry in metadata["rulesets"]:
            if target == "sing-box":
                path = ROOT / "dist" / target / RULES_DIR / f"{entry['id']}.json"
                parsed = json.loads(path.read_text())
                count = sum(
                    len(values)
                    for rule_obj in parsed["rules"]
                    for values in rule_obj.values()
                    if isinstance(values, list)
                )
            elif target == "egern":
                path = ROOT / "dist" / target / RULES_DIR / rule_filename(
                    target, entry["id"]
                )
                parsed = yaml.safe_load(path.read_text())
                count = sum(
                    len(values) for values in parsed.values() if isinstance(values, list)
                )
            else:
                path = ROOT / "dist" / target / RULES_DIR / rule_filename(
                    target, entry["id"]
                )
                count = sum(
                    1 for line in path.read_text().splitlines()
                    if line and not line.startswith("#")
                )
            assert (
                count
                + report["unsupported_rules"][target].get(entry["id"], 0)
                == entry["rules"]
            )


def test_subscription_templates_and_local_update_guidance():
    for target, filename in CONFIG_FILENAMES.items():
        text = (ROOT / "dist" / target / filename).read_text()
        if target in {"shadowrocket", "qx", "sing-box"}:
            assert SUBSCRIPTION_PLACEHOLDER not in text
            if target == "qx":
                for section in QX_REQUIRED_SECTIONS:
                    assert f"[{section}]" in text
                assert _section(text, "server_remote") == []
                assert "设置 → 节点 → 节点资源" in text
            continue
        occurrences = [line for line in text.splitlines() if SUBSCRIPTION_PLACEHOLDER in line
                       and not line.lstrip().startswith(("#", ";", "//"))]
        assert len(occurrences) == 1
        assert "本地配置" in text and "重新填入" in text
        assert "#!MANAGED-CONFIG" not in text
        assert "auto_update:" not in text
    stash = yaml.safe_load((ROOT / "dist/stash/Lane_stash.yaml").read_text())
    provider = stash["proxy-providers"]["Subscription1"]
    assert provider["interval"] > 0
    assert provider["benchmark-url"] == load_project_config(ROOT)["project"]["benchmark"]["url"]
    assert not (ROOT / "dist" / "qx" / "server-placeholder.conf").exists()


def test_proxy_exposes_regional_auto_groups_and_node_pool_on_supported_clients():
    auto_names = ["US Auto", "JP Auto", "HK Auto", "TW Auto", "SG Auto"]

    stash = yaml.safe_load((ROOT / "dist/stash/Lane_stash.yaml").read_text())
    stash_groups = {group["name"]: group for group in stash["proxy-groups"]}
    assert NODE_GROUP_NAME not in stash_groups
    assert stash_groups[BASE_GROUP_NAME]["proxies"] == auto_names
    assert stash_groups[BASE_GROUP_NAME]["include-all"] is True
    stash_exclude = stash_groups[BASE_GROUP_NAME]["exclude-filter"]
    assert stash_exclude
    assert not any(re.search(stash_exclude, name) for name in auto_names)
    for name in auto_names:
        assert stash_groups[name]["type"] == "smart"
        assert stash_groups[name]["include-all"] is True
        assert stash_groups[name]["exclude-filter"] == stash_exclude
        assert not any(k in stash_groups[name] for k in ("interval", "tolerance", "lazy"))

    for target in MIHOMO_TARGETS:
        profile = yaml.safe_load(
            (ROOT / "dist" / target / CONFIG_FILENAMES[target]).read_text()
        )
        groups = {group["name"]: group for group in profile["proxy-groups"]}
        assert NODE_GROUP_NAME not in groups
        assert groups[BASE_GROUP_NAME]["proxies"] == auto_names
        assert groups[BASE_GROUP_NAME]["include-all-providers"] is True
        mihomo_exclude = groups[BASE_GROUP_NAME]["exclude-filter"]
        assert mihomo_exclude
        assert not any(re.search(mihomo_exclude, name) for name in auto_names)
        for name in auto_names:
            assert groups[name]["include-all-providers"] is True
            assert groups[name]["exclude-filter"] == mihomo_exclude

    loon_groups = {
        line.split("=", 1)[0].strip(): line.split("=", 1)[1].strip()
        for line in _section(
            (ROOT / "dist" / "loon" / CONFIG_FILENAMES["loon"]).read_text(),
            "Proxy Group",
        )
    }
    assert loon_groups[BASE_GROUP_NAME].split(",")[1:6] == auto_names
    assert loon_groups[BASE_GROUP_NAME].split(",")[6] == NODE_GROUP_NAME

    # Shadowrocket has no generated Proxy group: its built-in PROXY policy is the node picked
    # on the home screen, and every service group offers the region Auto groups.
    shadow_groups = {
        line.split("=", 1)[0].strip(): line.split("=", 1)[1].strip()
        for line in _section(
            (ROOT / "dist/shadowrocket/Lane_shadowrocket.conf").read_text(), "Proxy Group"
        )
    }
    assert BASE_GROUP_NAME not in shadow_groups
    assert shadow_groups["Final"].split(",")[1] == "PROXY"
    for name in auto_names:
        assert name in shadow_groups["Final"].split(",")
        assert shadow_groups[name].startswith("url-test,")

    surge_groups = {
        line.split("=", 1)[0].strip(): line.split("=", 1)[1].strip()
        for line in _section((ROOT / "dist/surge/Lane_surge.conf").read_text(), "Proxy Group")
    }
    assert surge_groups[BASE_GROUP_NAME].split(",")[1:6] == [
        "US Auto Smart", "JP Auto Smart", "HK Auto Smart", "TW Auto Smart", "SG Auto Smart"
    ]
    assert f",include-other-group={NODE_GROUP_NAME},policy-regex-filter=" in surge_groups[BASE_GROUP_NAME]
    assert surge_groups[NODE_GROUP_NAME].endswith(",hidden=true")

    qx_proxy = next(
        line for line in _section((ROOT / "dist/qx/Lane_qx.conf").read_text(), "policy")
        if line.startswith(f"static = {QX_BASE_GROUP_NAME},")
    )
    assert [part.strip() for part in qx_proxy.split("=", 1)[1].split(",")][1:6] == auto_names
    assert [part.strip() for part in qx_proxy.split("=", 1)[1].split(",")][6].startswith(
        "server-tag-regex=(?i)^(?!.*"
    )
    assert f"static = {BASE_GROUP_NAME}," not in _section(
        (ROOT / "dist/qx/Lane_qx.conf").read_text(), "policy"
    )
    assert not any(
        line.startswith(f"static = {NODE_GROUP_NAME},")
        for line in _section((ROOT / "dist/qx/Lane_qx.conf").read_text(), "policy")
    )

    egern = yaml.safe_load((ROOT / "dist/egern/Lane_egern.yaml").read_text())
    egern_groups = {
        next(iter(group.values()))["name"]: next(iter(group.values()))
        for group in egern["policy_groups"]
    }
    assert egern_groups[BASE_GROUP_NAME]["policies"] == [NODE_GROUP_NAME, *auto_names]
    assert "urls" not in egern_groups[BASE_GROUP_NAME]
    assert egern_groups[NODE_GROUP_NAME]["urls"] == [SUBSCRIPTION_PLACEHOLDER]
    assert "hidden" not in egern_groups[NODE_GROUP_NAME]
    egern_text = (ROOT / "dist/egern/Lane_egern.yaml").read_text()
    assert "&id" not in egern_text and "*id" not in egern_text


def test_brokerage_keeps_tiger_and_longbridge_to_tested_minimums():
    rules = {
        line for line in (ROOT / "dist/surge/rules/brokerage.list").read_text().splitlines()
        if line and not line.startswith("#")
    }
    assert "DOMAIN-SUFFIX,skytigris.cn" in rules
    assert "DOMAIN,geotest.lbkrs.com" in rules
    for broad_domain in (
        "itiger.com", "itigergrowth.com", "itigergrowtha.com", "itigerup.com",
        "laohu8.com", "tigerbbs.cn", "tigerbbs.com", "xiaohu8.com",
        "lbctrl.com", "lbkrs.com", "longbridge.cloud", "longbridge.cn",
        "longbridge.com", "longbridge.global", "longbridge.hk", "longbridge.sg",
        "longbridgeapp.com", "longbridgehk.com", "longportapp.com", "wbrks.com",
    ):
        assert f"DOMAIN-SUFFIX,{broad_domain}" not in rules


def test_region_groups_match_positive_terms_and_exclude_info_nodes():
    text = (ROOT / "dist/egern/Lane_egern.yaml").read_text()
    groups = yaml.safe_load(text)["policy_groups"]
    all_names = [next(iter(group.values()))["name"] for group in groups]
    assert not any(name.endswith(" Manual") for name in all_names)
    regional = {next(iter(group.values()))["name"]: group for group in groups[-5:]}
    for code, label in (("US", "美国"), ("JP", "日本"), ("HK", "香港"), ("TW", "台湾"), ("SG", "新加坡")):
        entry = regional[f"{code} Auto"]
        assert "smart" in entry
        group = entry["smart"]
        expression = group["filter"]
        assert group["flatten"] is True
        assert re.search(expression, f"{label} 10x 高倍率")
        assert re.search(expression, f"{code.lower()} 01")
        assert re.search(expression, f"S1-{code.lower()} 01")
        assert not re.search(expression, "韩国 KR 01")
        assert not re.search(expression, f"{label} 剩余流量：100GB")
        assert not re.search(expression, f"{code}-官网-测试")


def test_surge_expands_subscription_members_instead_of_selected_node():
    groups = _section((ROOT / "dist/surge/Lane_surge.conf").read_text(), "Proxy Group")
    assert "policy-path=" in groups[0]
    assert groups[0].startswith("Subscription1 = select,")
    assert groups[0].endswith(",hidden=true")
    assert groups[1].startswith(
        f"{NODE_GROUP_NAME} = select,include-other-group=Subscription1,"
        "include-all-proxies=true,policy-regex-filter="
    )
    assert groups[1].endswith(",hidden=true")
    assert groups[2].startswith(
        f"{BASE_GROUP_NAME} = select,US Auto Smart,JP Auto Smart,"
        f"HK Auto Smart,TW Auto Smart,SG Auto Smart,include-other-group={NODE_GROUP_NAME},"
        "policy-regex-filter="
    )
    assert ",icon-url=" in groups[2]
    for line in groups[-5:]:
        assert f"include-other-group={NODE_GROUP_NAME}" in line
        assert "policy-regex-filter=" in line
        assert f",{BASE_GROUP_NAME}," not in line
    # Hidden subscription and node pool groups have no icon; every visible group does.
    assert "icon-url=" not in groups[0]
    assert "icon-url=" not in groups[1]
    for line in groups[2:]:
        assert "icon-url=" in line


def test_changed_rules_do_not_change_profile_timestamps(tmp_path):
    config = load_project_config(ROOT)
    rule = Rule("domain", "example.com")
    base = CompiledRuleset("sample", "Sample", "Manual", (rule,))
    args = (tmp_path, config["project"], config["policies"], config["icons"])
    render_all(*args, [base])
    before = {target: (tmp_path / "dist" / target / filename).read_bytes()
              for target, filename in CONFIG_FILENAMES.items()}
    changed = CompiledRuleset("sample", "Sample", "Manual", (rule, Rule("full", "api.example.com")))
    render_all(*args, [changed])
    for target, filename in CONFIG_FILENAMES.items():
        assert (tmp_path / "dist" / target / filename).read_bytes() == before[target]
    first = {str(path.relative_to(tmp_path)): path.read_bytes() for path in (tmp_path / "dist").rglob("*") if path.is_file()}
    render_all(*args, [changed])
    assert first == {str(path.relative_to(tmp_path)): path.read_bytes() for path in (tmp_path / "dist").rglob("*") if path.is_file()}


def test_stale_generated_rule_files_are_removed(tmp_path):
    config = load_project_config(ROOT)
    args = (tmp_path, config["project"], config["policies"], config["icons"])
    old = CompiledRuleset("obsolete", "Obsolete", "Manual", (Rule("domain", "example.com"),))
    render_all(*args, [old])
    render_all(*args, [])
    for target in TARGETS:
        path = tmp_path / "dist" / target / RULES_DIR
        expected = (
            {f"{LOON_CN_REGION_RULE_ID}.lsr", f"{LOON_CN_REGION_RULE_ID}.list"}
            if target == "loon"
            else {f"{QX_CN_REGION_RULE_ID}.list"}
            if target == "qx"
            else set()
        )
        assert path.is_dir()
        assert {entry.name for entry in path.iterdir()} == expected
        assert not (tmp_path / "dist" / target / "rules-full").exists()
        assert not (tmp_path / "dist" / target / "rules-profile").exists()


def test_legacy_migration_preserves_unrecognized_rule_files(tmp_path):
    config = load_project_config(ROOT)
    args = (tmp_path, config["project"], config["policies"], config["icons"])
    for target in TARGETS:
        suffix = "yaml" if target == "egern" else "list"
        for directory in ("rules-full", "rules-profile"):
            legacy = tmp_path / "dist" / target / directory
            legacy.mkdir(parents=True)
            (legacy / f"generated.{suffix}").write_text(
                GENERATED_HEADER + "DOMAIN-SUFFIX,example.com\n"
            )
            (legacy / f"personal.{suffix}").write_text("personal content\n")

    render_all(*args, [])

    for target in TARGETS:
        suffix = "yaml" if target == "egern" else "list"
        for directory in ("rules-full", "rules-profile"):
            legacy = tmp_path / "dist" / target / directory
            assert not (legacy / f"generated.{suffix}").exists()
            assert (legacy / f"personal.{suffix}").read_text() == "personal content\n"


def test_validator_rejects_broken_remote_rule_reference(tmp_path):
    shutil.copytree(ROOT / "dist", tmp_path / "dist")
    shutil.copytree(ROOT / "rules", tmp_path / "rules")
    shutil.copytree(ROOT / "assets/icons", tmp_path / "assets/icons")
    path = tmp_path / "dist/qx/Lane_qx.conf"
    path.write_text(
        path.read_text().replace(
            "/qx/rules/ai.list", "/qx/rules/missing.list"
        )
    )
    with pytest.raises(ValidationError, match="remote rule URLs"):
        validate_generated(tmp_path, load_project_config(ROOT))


def test_canonical_names_and_new_repository_urls():
    expected = {"Lane_stash.yaml", "Lane_loon.lcf", "Lane_shadowrocket.conf",
                "Lane_surge.conf", "Lane_qx.conf", "Lane_egern.yaml",
                "Lane_flclash.yaml", "Lane_clash_verge_rev.yaml",
                "Lane_sing_box.json"}
    assert set(CONFIG_FILENAMES.values()) == expected
    config = load_project_config(ROOT)
    assert config["project"]["project"]["name"] == "Lane"
    for target, filename in CONFIG_FILENAMES.items():
        text = (ROOT / "dist" / target / filename).read_text()
        assert "/wenjinliuu/Lane/" in text
        assert "/ProxyRules/" not in text
        assert not (ROOT / "dist" / target / f"{target}.conf").exists()
        assert not (ROOT / "dist" / target / f"{target}.yaml").exists()


def test_clash_verge_rev_publishes_one_profile_for_all_desktop_platforms():
    readme = (ROOT / "README.md").read_text()
    profile_path = "dist/clash-verge-rev/Lane_clash_verge_rev.yaml"
    assert readme.count(profile_path) == 1
    assert "Windows · macOS · Linux" in readme
    assert "三个桌面系统共用同一份 YAML" in readme
    for os_specific_name in (
        "Lane_clash_verge_rev_windows.yaml",
        "Lane_clash_verge_rev_macos.yaml",
        "Lane_clash_verge_rev_linux.yaml",
    ):
        assert os_specific_name not in readme


def test_clash_verge_rev_and_flclash_share_the_mihomo_schema():
    flclash = yaml.safe_load(
        (ROOT / "dist/flclash/Lane_flclash.yaml").read_text()
    )
    clash_verge = yaml.safe_load(
        (ROOT / "dist/clash-verge-rev/Lane_clash_verge_rev.yaml").read_text()
    )
    assert clash_verge == flclash


def test_loon_preferred_and_compatibility_suffixes_are_published_identically():
    preferred_profile = ROOT / "dist/loon" / CONFIG_FILENAMES["loon"]
    assert CONFIG_COMPAT_FILENAMES["loon"] == ("Lane_loon.conf",)
    compatibility_profile = ROOT / "dist/loon/Lane_loon.conf"
    assert compatibility_profile.read_bytes() == preferred_profile.read_bytes()

    for preferred_path in (ROOT / "dist/loon" / RULES_DIR).glob("*.lsr"):
        preferred, compatibility = rule_filenames("loon", preferred_path.stem)
        assert preferred.endswith(".lsr")
        assert compatibility.endswith(".list")
        compatibility_path = ROOT / "dist/loon" / RULES_DIR / compatibility
        assert compatibility_path.read_bytes() == preferred_path.read_bytes()

    remote_rules = _section(preferred_profile.read_text(), "Remote Rule")
    assert remote_rules
    assert all(line.split(",", 1)[0].endswith(".lsr") for line in remote_rules)


def test_loon_geoip_fallback_is_the_last_remote_rule_before_final():
    profile = (ROOT / "dist/loon" / CONFIG_FILENAMES["loon"]).read_text()
    remote_rules = _section(profile, "Remote Rule")
    assert "/cn-ip.lsr," in remote_rules[-2]
    assert (
        f"/{LOON_CN_REGION_RULE_ID}.lsr, policy = DIRECT, "
        "tag = CN Region, enabled = true"
    ) in remote_rules[-1]
    assert _section(profile, "Rule") == ["FINAL,Final"]

    preferred = ROOT / "dist/loon/rules" / f"{LOON_CN_REGION_RULE_ID}.lsr"
    compatibility = preferred.with_suffix(".list")
    assert preferred.read_text() == LOON_CN_REGION_RULE_CONTENT
    assert compatibility.read_bytes() == preferred.read_bytes()


def test_qx_geoip_fallback_is_the_last_remote_rule_before_final():
    profile = (ROOT / "dist/qx/Lane_qx.conf").read_text()
    remote_rules = _section(profile, "filter_remote")
    assert "/cn-ip.list," in remote_rules[-2]
    assert (
        f"/{QX_CN_REGION_RULE_ID}.list, tag={QX_CN_REGION_RULE_ID}, "
        "force-policy=direct,"
    ) in remote_rules[-1]
    assert _section(profile, "filter_local") == ["final,Final"]
    cn_region = ROOT / "dist/qx/rules" / f"{QX_CN_REGION_RULE_ID}.list"
    assert cn_region.read_text() == QX_CN_REGION_RULE_CONTENT


def test_validator_rejects_local_qx_geoip_fallback(tmp_path):
    shutil.copytree(ROOT / "dist", tmp_path / "dist")
    shutil.copytree(ROOT / "rules", tmp_path / "rules")
    shutil.copytree(ROOT / "assets/icons", tmp_path / "assets/icons")
    path = tmp_path / "dist/qx/Lane_qx.conf"
    path.write_text(path.read_text().replace(
        "final,Final", "geoip,cn,direct\nfinal,Final"
    ))
    with pytest.raises(ValidationError, match="geoip,cn belongs"):
        validate_generated(tmp_path, load_project_config(ROOT))


def test_readme_exposes_both_loon_profile_downloads_with_preferred_first():
    readme = (ROOT / "README.md").read_text()
    preferred = "dist/loon/Lane_loon.lcf"
    compatibility = "dist/loon/Lane_loon.conf"
    assert preferred in readme
    assert compatibility in readme
    assert readme.index(preferred) < readme.index(compatibility)


def test_readme_explains_cn_ip_updates_and_rule_layout():
    readme = (ROOT / "README.md").read_text()
    for statement in (
        "新增地址连续 7 个不同 UTC 日期都存在才加入",
        "无需人工放行",
        "Domain 和 IP 为什么有时分开",
        "为什么 Loon / Quantumult X 的 `GEOIP,CN` 不写在本地",
        "`CN IP → GEOIP,CN → Final`",
    ):
        assert statement in readme


@pytest.mark.parametrize("artifact", ["profile", "rule"])
def test_validator_rejects_missing_loon_compatibility_artifact(tmp_path, artifact):
    shutil.copytree(ROOT / "dist", tmp_path / "dist")
    shutil.copytree(ROOT / "rules", tmp_path / "rules")
    shutil.copytree(ROOT / "assets/icons", tmp_path / "assets/icons")
    path = (
        tmp_path / "dist/loon/Lane_loon.conf"
        if artifact == "profile"
        else tmp_path / "dist/loon/rules/ai.list"
    )
    path.unlink()
    with pytest.raises(ValidationError, match="Missing generated|Missing compatibility"):
        validate_generated(tmp_path, load_project_config(ROOT))


def test_validator_rejects_divergent_loon_compatibility_rule(tmp_path):
    shutil.copytree(ROOT / "dist", tmp_path / "dist")
    shutil.copytree(ROOT / "rules", tmp_path / "rules")
    shutil.copytree(ROOT / "assets/icons", tmp_path / "assets/icons")
    path = tmp_path / "dist/loon/rules/ai.list"
    path.write_text(path.read_text() + "DOMAIN,unexpected.example\n")
    with pytest.raises(ValidationError, match="compatibility rule differs"):
        validate_generated(tmp_path, load_project_config(ROOT))


def test_validator_rejects_local_loon_geoip_fallback(tmp_path):
    shutil.copytree(ROOT / "dist", tmp_path / "dist")
    shutil.copytree(ROOT / "rules", tmp_path / "rules")
    shutil.copytree(ROOT / "assets/icons", tmp_path / "assets/icons")
    for filename in ("Lane_loon.lcf", "Lane_loon.conf"):
        path = tmp_path / "dist/loon" / filename
        path.write_text(path.read_text().replace(
            "[Rule]\nFINAL,Final", "[Rule]\nGEOIP,CN,DIRECT\nFINAL,Final"
        ))
    with pytest.raises(ValidationError, match="GEOIP,CN belongs"):
        validate_generated(tmp_path, load_project_config(ROOT))


def test_surge_carries_policy_group_icons_and_shadowrocket_does_not():
    """Surge iOS and Mac both read icon-url; Shadowrocket has no such parameter."""

    config = load_project_config(ROOT)
    icon_config = config["icons"]
    icon_base = icon_config["base"].rstrip("/")
    surge_groups = {
        line.split(" = ", 1)[0]: line.split(" = ", 1)[1]
        for line in _section((ROOT / "dist/surge/Lane_surge.conf").read_text(), "Proxy Group")
    }
    policies = config["policies"]
    for name in [BASE_GROUP_NAME, *policies["service_groups"]]:
        expected = f"{icon_base}/{icon_config['icons'][name]}"
        assert surge_groups[name].endswith(f",icon-url={expected}")
    for region in policies["regions"]:
        # icons.yaml stays client neutral, so the Smart group reuses the Auto icon.
        smart = f"{icon_base}/{icon_config['icons'][region['auto_name']]}"
        assert surge_groups[region["surge_smart_name"]].endswith(f",icon-url={smart}")
    assert "icon-url=" not in surge_groups["Subscription1"]
    assert "icon-url=" not in surge_groups[NODE_GROUP_NAME]
    assert icon_base not in (ROOT / "dist/shadowrocket/Lane_shadowrocket.conf").read_text()


def test_shadowrocket_service_groups_follow_the_built_in_proxy_policy():
    """Shadowrocket's PROXY policy is the node picked on the home screen."""

    config = load_project_config(ROOT)
    policies = config["policies"]
    text = (ROOT / "dist/shadowrocket/Lane_shadowrocket.conf").read_text()
    groups = {
        line.split(" = ", 1)[0]: line.split(" = ", 1)[1]
        for line in _section(text, "Proxy Group")
    }
    assert BASE_GROUP_NAME not in groups
    assert BASE_GROUP_NAME not in [line.split(",")[-1] for line in _section(text, "Rule")]
    expected_options = [
        "PROXY" if option == BASE_GROUP_NAME else option
        for option in policies["service_options"]
    ]
    assert len(expected_options) == 7
    for service in policies["service_groups"]:
        assert groups[service] == (
            f"select,{','.join(expected_options)},policy-select-name=PROXY"
        )
    for region in policies["regions"]:
        # url-test is Shadowrocket's automatic type; no extra switch enables it.
        assert groups[region["auto_name"]].startswith("url-test,")
        assert "interval=" in groups[region["auto_name"]]
    assert any(
        "/proxy-services.list,PROXY" in line for line in _section(text, "Rule")
    )


def test_merged_component_rule_files_are_not_published_separately():
    retired = ("emby", "youtube", "telegram", "social", "developer", "telegram-ip")
    for target in TARGETS:
        names = {path.name for path in (ROOT / "dist" / target / RULES_DIR).iterdir()}
        for stem in retired:
            assert not any(
                name == f"{stem}.{ext}" or name.startswith(f"{stem}-")
                for name in names
                for ext in ("list", "lsr", "yaml", "json", "srs", "mrs")
            ), f"{target} still publishes retired {stem}"
    shared_names = {path.name for path in (ROOT / "dist/mihomo/rules").iterdir()}
    for stem in retired:
        assert not any(name.startswith(f"{stem}-") for name in shared_names)

    # QX must map proxy-services' Proxy policy to its renamed 代理选择 group.
    qx_profile = (ROOT / "dist/qx/Lane_qx.conf").read_text(encoding="utf-8")
    assert f"tag=proxy-services, force-policy={QX_BASE_GROUP_NAME}," in qx_profile
    qx_lines = [
        line for line in (ROOT / "dist/qx/rules/proxy-services.list").read_text().splitlines()
        if line and not line.startswith("#")
    ]
    assert qx_lines and all(line.endswith(f",{QX_BASE_GROUP_NAME}") for line in qx_lines)


@pytest.mark.parametrize("target,old,new,error", [
    ("surge", ",icon-url=", ",icon-uri=", "Surge Proxy"),
    ("surge", "policy-regex-filter=(?i)", 'policy-regex-filter="(?i)', "must not be quoted"),
    ("surge", "Google.png", "Missing.png", "missing self-hosted icon"),
    ("stash", "  include-all: true\n",
     "  include-all: false\n", "Stash Proxy"),
    ("flclash", "  include-all-providers: true\n",
     "  include-all-providers: false\n", "FlClash Proxy"),
    ("clash-verge-rev", "  include-all-providers: true\n",
     "  include-all-providers: false\n", "Clash Verge Rev Proxy"),
    ("shadowrocket", "Final = select,PROXY,",
     "Final = select,Proxy,", "must default to PROXY"),
    ("qx", "excluded_routes = 224.0.0.0/4, 239.255.255.250/32",
     "excluded_routes = 224.0.0.0/4, 239.255.255.250/32, ff02::fb/128",
     "excluded_routes"),
    ("surge", "tun-excluded-routes = 224.0.0.0/4, 239.255.255.250/32",
     "tun-excluded-routes = 224.0.0.0/4, 239.255.255.250/32, ff02::fb/128",
     "tun-excluded-routes"),
    ("egern", "domain_wildcard:", "wildcard:", "domain_wildcard"),
    ("egern", "- smart:\n    name: US Auto", "- auto_test:\n    name: US Auto", "native smart"),
    ("stash", "type: smart\n", "type: url-test\n", "Invalid Stash region group"),
    ("stash", "  exclude-filter:", "  x-exclude-filter:", "Stash Proxy"),
])
def test_validator_rejects_client_capability_regressions(tmp_path, target, old, new, error):
    shutil.copytree(ROOT / "dist", tmp_path / "dist")
    shutil.copytree(ROOT / "rules", tmp_path / "rules")
    shutil.copytree(ROOT / "assets/icons", tmp_path / "assets/icons")
    path = tmp_path / "dist" / target / CONFIG_FILENAMES[target]
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new, 1), encoding="utf-8")
    with pytest.raises(ValidationError, match=error):
        validate_generated(tmp_path, load_project_config(ROOT))


def test_no_profile_decrypts_https():
    """Lane routes on TCP/SNI and does not configure HTTPS decryption."""

    for target, filename in CONFIG_FILENAMES.items():
        text = (ROOT / "dist" / target / filename).read_text()
        assert "[MITM]" not in text
        assert not re.search(r"(?m)^\s*hostname\s*=", text)
        if target == "qx":
            assert _section(text, "mitm") == []
            for section in QX_REQUIRED_EMPTY_SECTIONS:
                assert _section(text, section) == []
        else:
            assert "[mitm]" not in text


def test_validator_rejects_any_profile_mitm_section(tmp_path):
    shutil.copytree(ROOT / "dist", tmp_path / "dist")
    shutil.copytree(ROOT / "rules", tmp_path / "rules")
    shutil.copytree(ROOT / "assets/icons", tmp_path / "assets/icons")
    path = tmp_path / "dist/surge/Lane_surge.conf"
    path.write_text(
        path.read_text(encoding="utf-8") + "\n[MITM]\nhostname = *\n",
        encoding="utf-8",
    )
    with pytest.raises(ValidationError, match="must not configure HTTPS decryption"):
        validate_generated(tmp_path, load_project_config(ROOT))
