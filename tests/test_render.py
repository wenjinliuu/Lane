from pathlib import Path

import yaml

from proxyrules.config import load_project_config, validate_config
from proxyrules.model import Rule
from proxyrules.render import (
    BASE_GROUP_NAME,
    CONFIG_COMPAT_FILENAMES,
    CONFIG_FILENAMES,
    HIJACK_DNS_SERVERS,
    MIHOMO_FAKE_IP_FILTER,
    MIHOMO_TARGETS,
    MULTICAST_EXCLUDED_ROUTES,
    NODE_GROUP_NAME,
    PROFILE_HEADER,
    REAL_IP_DOMAINS,
    RULES_DIR,
    STASH_REAL_IP_DOMAINS,
    SUBSCRIPTION_PLACEHOLDER,
    _with_stable_update_time,
    render_rule,
    render_stash_payload_rule,
    rule_filenames,
)
from proxyrules.validate import validate_generated


ROOT = Path(__file__).resolve().parents[1]


def test_rule_rendering_capabilities() -> None:
    regex = Rule("regexp", r"^example\\.com$")
    assert render_rule(regex, "stash") == r"DOMAIN-REGEX,^example\\.com$"
    for target in MIHOMO_TARGETS:
        assert render_rule(regex, target) == r"DOMAIN-REGEX,^example\\.com$"
    assert render_rule(regex, "loon") is None
    assert render_rule(regex, "shadowrocket") is None
    cidr = Rule("ipcidr", "149.154.160.0/20")
    assert render_rule(cidr, "loon", no_resolve=True).endswith(",no-resolve")
    assert render_stash_payload_rule(Rule("full", "api.example.com"), "domain") == (
        "api.example.com"
    )
    assert render_stash_payload_rule(Rule("domain", "example.com"), "domain") == (
        "+.example.com"
    )
    assert render_stash_payload_rule(cidr, "ipcidr") == "149.154.160.0/20"
    assert render_stash_payload_rule(Rule("keyword", "example"), "classical") == (
        "DOMAIN-KEYWORD,example"
    )


def test_checked_in_outputs_are_valid_and_udp_fallback_is_fail_closed() -> None:
    config = load_project_config(ROOT)
    validate_config(config)
    validate_generated(ROOT, config)

    main_configs = [ROOT / "dist" / target / filename
                    for target, filename in CONFIG_FILENAMES.items()]
    for target, filename in CONFIG_FILENAMES.items():
        if target == "sing-box":
            continue
        text = (ROOT / "dist" / target / filename).read_text(encoding="utf-8")
        assert text.startswith(
            PROFILE_HEADER +
            "# Last updated: "
        )
    for target, filenames in CONFIG_COMPAT_FILENAMES.items():
        primary = ROOT / "dist" / target / CONFIG_FILENAMES[target]
        for filename in filenames:
            assert (ROOT / "dist" / target / filename).read_bytes() == primary.read_bytes()

    for preferred_path in (ROOT / "dist" / "loon" / RULES_DIR).glob("*.lsr"):
        _, compatibility = rule_filenames("loon", preferred_path.stem)
        compatibility_path = preferred_path.with_name(compatibility)
        assert compatibility_path.read_bytes() == preferred_path.read_bytes()
    main_text = "\n".join(
        path.read_text(encoding="utf-8") for path in main_configs
    )

    stash_text = main_configs[0].read_text(encoding="utf-8")
    loon_text = main_configs[1].read_text(encoding="utf-8")
    shadow_text = main_configs[2].read_text(encoding="utf-8")
    main_by_target = {
        target: (ROOT / "dist" / target / filename).read_text(encoding="utf-8")
        for target, filename in CONFIG_FILENAMES.items()
    }
    udp_fallback = {
        "loon": "udp-fallback-mode = REJECT",
        "shadowrocket": "udp-policy-not-supported-behaviour = REJECT",
        "surge": "udp-policy-not-supported-behaviour = REJECT",
        "qx": "fallback_udp_policy = reject",
    }
    for target, setting in udp_fallback.items():
        assert main_by_target[target].count(setting) == 1
    assert "ip-mode = v4-only" in loon_text
    assert "ipv6-vif = off" in loon_text
    assert "sni-sniffing = true" in loon_text
    assert "ip-mode = ipv4-only" not in loon_text
    assert "ipv6 = false" not in loon_text
    assert all(
        value not in main_by_target[target].lower()
        for target in CONFIG_FILENAMES
        for value in ("block-quic", "udp_drop_list", "disable-udp-ports")
    )
    assert "REJECT" not in main_by_target["stash"].upper()
    assert "REJECT" not in main_by_target["egern"].upper()
    assert "REJECT" not in main_by_target["flclash"].upper()
    assert "REJECT" not in main_by_target["clash-verge-rev"].upper()
    assert "REJECT" not in main_by_target["sing-box"].upper()

    stash = yaml.safe_load(stash_text)
    assert {provider["behavior"] for provider in stash["rule-providers"].values()} == {
        "domain", "ipcidr", "classical"
    }
    assert {provider["format"] for provider in stash["rule-providers"].values()} == {
        "mrs", "text"
    }
    assert stash["proxy-providers"]["Subscription1"]["url"] == SUBSCRIPTION_PLACEHOLDER
    assert "Stash / Clash" in stash_text
    assert "Loon 格式" in loon_text
    assert "添加节点订阅" not in shadow_text
    assert "US Auto" in stash_text and "US Manual" not in main_text
    assert "Fallback" not in main_text
    assert "South Korea" not in main_text

    service_names = config["policies"]["service_groups"]
    region_names = [region["auto_name"] for region in config["policies"]["regions"]]
    expected_group_names = [BASE_GROUP_NAME, *service_names, *region_names]
    assert [group["name"] for group in stash["proxy-groups"]] == expected_group_names

    loon_group_block = loon_text.split("[Proxy Group]\n", 1)[1].split(
        "\n[Remote Rule]", 1
    )[0]
    assert [
        line.split(" = ", 1)[0]
        for line in loon_group_block.splitlines()
        if " = " in line
    ] == expected_group_names

    shadow_group_block = shadow_text.split("[Proxy Group]\n", 1)[1].split(
        "\n[Rule]", 1
    )[0]
    # Shadowrocket has no generated Proxy group: it follows the built-in PROXY policy.
    assert [
        line.split(" = ", 1)[0]
        for line in shadow_group_block.splitlines()
        if " = " in line
    ] == [name for name in expected_group_names if name != BASE_GROUP_NAME]

    icon_config = config["icons"]
    icon_base = icon_config["base"].rstrip("/")
    for group in stash["proxy-groups"]:
        icon_name = group["name"]
        assert group["icon"] == f"{icon_base}/{icon_config['icons'][icon_name]}"

    expected_icons = {
        "Proxy": "lane/Proxy.png",
        "我的节点": "lane/Nodes.png",
        "AI": "lane/AI.png",
        "Brokerage": "lane/Brokerage.png",
        "Crypto": "lane/Crypto.png",
        "TikTok": "lane/TikTok.png",
        "Streaming": "lane/Streaming.png",
        "Gaming": "lane/Gaming.png",
        "Google": "lane/Google.png",
        "Microsoft": "lane/Microsoft.png",
        "Apple": "lane/Apple.png",
        "Final": "lane/Final.png",
        "US Auto": "lane/US.png",
        "JP Auto": "lane/JP.png",
        "HK Auto": "lane/HK.png",
        "TW Auto": "lane/China.png",
        "SG Auto": "lane/SG.png",
    }
    assert icon_config["icons"] == expected_icons

    reserve_icons = ("YouTube.png", "Emby.png", "Telegram.png", "Social.png", "Developer.png")
    for filename in reserve_icons:
        path = ROOT / "assets/icons/lane" / filename
        data = path.read_bytes()
        assert data[:8] == b"\x89PNG\r\n\x1a\n", filename
        assert (int.from_bytes(data[16:20], "big"),
                int.from_bytes(data[20:24], "big")) == (144, 144), filename

    for name, relative in icon_config["icons"].items():
        path = ROOT / "assets/icons" / relative
        data = path.read_bytes()
        assert data[:8] == b"\x89PNG\r\n\x1a\n", name
        assert (int.from_bytes(data[16:20], "big"),
                int.from_bytes(data[20:24], "big")) == (144, 144), name

    for target in ("stash", "loon", "qx", "egern", *MIHOMO_TARGETS):
        text = main_by_target[target]
        assert all(
            f"{icon_base}/{relative}" in text
            for name, relative in icon_config["icons"].items()
            if not (target != "egern" and name == NODE_GROUP_NAME)
        )
        assert "raw.githubusercontent.com/Koolson/Qure" not in text
        assert "third-party/qure" not in text

    assert (ROOT / "assets/icons/lane").is_dir()
    assert not (ROOT / "assets/icons/third-party").exists()
    assert not (ROOT / "assets/icons/preview.png").exists()


def test_client_dns_and_multicast_capability_matrix() -> None:
    paths = {
        target: ROOT / "dist" / target / filename
        for target, filename in CONFIG_FILENAMES.items()
    }
    text = {target: path.read_text() for target, path in paths.items()}
    route_csv = ", ".join(MULTICAST_EXCLUDED_ROUTES)
    real_ip_csv = ", ".join(REAL_IP_DOMAINS)
    hijack_csv = ", ".join(HIJACK_DNS_SERVERS)

    assert f"bypass-tun = {route_csv}" in text["loon"]
    assert f"tun-excluded-routes = {route_csv}" in text["shadowrocket"]
    # Surge logs "Invalid excluded route" for an IPv6 entry and QX documents IPv4
    # ranges only, so both carry the IPv4 subset.
    ipv4_route_csv = ", ".join(r for r in MULTICAST_EXCLUDED_ROUTES if ":" not in r)
    assert f"excluded_routes = {ipv4_route_csv}" in text["qx"]
    assert f"tun-excluded-routes = {ipv4_route_csv}" in text["surge"]
    for target in ("qx", "surge"):
        assert "ff02::fb/128" not in text[target]
    egern = yaml.safe_load(text["egern"])
    assert egern["vif_excluded_routes"] == list(MULTICAST_EXCLUDED_ROUTES)
    assert "excluded" not in text["stash"]

    stash = yaml.safe_load(text["stash"])
    assert stash["dns"]["fake-ip-filter"] == list(STASH_REAL_IP_DOMAINS)
    for target in MIHOMO_TARGETS:
        mihomo = yaml.safe_load(text[target])
        assert mihomo["dns"]["fake-ip-filter"] == list(MIHOMO_FAKE_IP_FILTER)
        assert mihomo["dns"]["respect-rules"] is True
        assert mihomo["dns"]["cache-algorithm"] == "arc"
        assert mihomo["dns"]["default-nameserver"] == [
            "223.5.5.5", "119.29.29.29"
        ]
        assert mihomo["dns"]["proxy-server-nameserver"] == [
            "https://dns.alidns.com/dns-query",
            "https://doh.pub/dns-query",
        ]
        assert mihomo["dns"]["direct-nameserver"] == [
            "https://dns.alidns.com/dns-query",
            "https://doh.pub/dns-query",
        ]
        assert mihomo["dns"]["nameserver"] == [
            "https://dns.alidns.com/dns-query",
            "https://doh.pub/dns-query",
        ]
        assert mihomo["dns"]["fallback"] == [
            "https://cloudflare-dns.com/dns-query",
            "https://dns.google/dns-query",
        ]
        assert mihomo["sniffer"]["enable"] is True
    assert f"real-ip = {real_ip_csv}" in text["loon"]
    assert f"always-real-ip = {real_ip_csv}" in text["shadowrocket"]
    assert f"always-real-ip = {real_ip_csv}" in text["surge"]
    assert f"dns_exclusion_list = {real_ip_csv}" in text["qx"]
    assert egern["real_ip_domains"] == list(REAL_IP_DOMAINS)

    for target in ("loon", "shadowrocket", "surge"):
        assert f"hijack-dns = {hijack_csv}" in text[target]
    assert egern["hijack_dns"] == list(HIJACK_DNS_SERVERS)
    assert "hijack-dns" not in text["stash"]
    assert "hijack-dns" not in text["qx"]
    assert "*:53" not in "\n".join(text.values())
    assert "dns-server = system" in text["surge"]
    assert "dns-server = system" in text["loon"]
    assert "\n[dns]\nno-ipv6\n" in text["qx"]
    assert "server = system" not in text["qx"]
    assert egern["dns"]["bootstrap"] == ["system"]
    assert egern["dns"]["proxy_nameservers"] == ["223.5.5.5", "119.29.29.29"]
    assert egern["dns"]["forward"] == [
        {"domain_wildcard": {"match": "*", "value": "bootstrap"}}
    ]

    all_profiles = "\n".join(text.values())
    assert "lancache.steamcontent.com" not in all_profiles
    assert "appboot.netflix.com" not in all_profiles


def test_update_time_is_preserved_when_content_is_unchanged(tmp_path: Path) -> None:
    path = tmp_path / "config.conf"
    body = PROFILE_HEADER + "value=one\n"
    first = _with_stable_update_time(path, body)
    path.write_text(first, encoding="utf-8")

    assert "# Last updated: " in first
    assert _with_stable_update_time(path, body) == first

    changed = _with_stable_update_time(path, body.replace("one", "two"))
    assert "value=two" in changed
    assert changed != first


def test_render_and_validate_mirror_profiles(tmp_path: Path) -> None:
    import shutil
    from proxyrules.compiler import CompiledRuleset
    from proxyrules.model import Rule
    from proxyrules.render import render_mirror_profiles
    from proxyrules.validate import _active_rule_ids, validate_mirror_profiles

    shutil.copytree(ROOT / "rules", tmp_path / "rules")
    config = load_project_config(ROOT)
    active_ids = set(_active_rule_ids(tmp_path, config["rulesets"]["rulesets"]))
    rulesets = [
        CompiledRuleset(
            id=entry["id"],
            title=entry["title"],
            policy=entry["policy"],
            no_resolve=bool(entry.get("no_resolve", False)),
            rules=(
                (Rule("ipcidr", "10.0.0.0/8"),)
                if entry["id"] in {"brokerage-ip", "cn-ip"}
                else (Rule("domain", "example.com"), Rule("ipcidr", "149.154.160.0/20"))
                if entry["id"] == "proxy-services"
                else (Rule("domain", "example.com"),)
            ),
        )
        for entry in config["rulesets"]["rulesets"]
        if entry["id"] in active_ids
    ]
    mirror_base = "https://fastly.jsdelivr.net/gh/wenjinliuu/Lane@release"
    written = render_mirror_profiles(
        tmp_path,
        config["project"],
        config["policies"],
        config["icons"],
        rulesets,
        mirror_raw_base=mirror_base,
        mirror_dir="dist-cn",
    )
    assert len(written) == len(CONFIG_FILENAMES) + 2
    assert (tmp_path / "dist-cn/integrations/mihomo/lane-override.js") in written
    validate_mirror_profiles(
        tmp_path,
        config,
        mirror_raw_base=mirror_base,
        mirror_dir="dist-cn",
    )
