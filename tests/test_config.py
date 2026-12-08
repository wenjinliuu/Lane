from collections import Counter
from copy import deepcopy
from pathlib import Path

import pytest

from proxyrules.config import ConfigError, load_project_config, validate_config
from proxyrules.v2fly import parse_custom_file


ROOT = Path(__file__).resolve().parents[1]


def test_manifest_invariants() -> None:
    config = load_project_config(ROOT)
    validate_config(config)
    policies = config["policies"]
    assert policies["service_options"][0] == "Proxy"
    assert policies["service_groups"][-1] == "Final"
    assert [item["name"] for item in policies["base_groups"]] == ["Proxy"]
    assert [item["code"] for item in policies["regions"]] == [
        "US",
        "JP",
        "HK",
        "TW",
        "SG",
    ]
    assert policies["service_groups"] == [
        "AI",
        "Brokerage",
        "Crypto",
        "TikTok",
        "Streaming",
        "Gaming",
        "Google",
        "Microsoft",
        "Apple",
        "Final",
    ]
    assert policies["service_options"] == [
        "Proxy",
        "DIRECT",
        "US Auto",
        "JP Auto",
        "HK Auto",
        "TW Auto",
        "SG Auto",
    ]
    assert all(name.isascii() for name in policies["service_groups"])
    assert all(region["name"].isascii() for region in policies["regions"])
    assert all("manual_name" not in region for region in policies["regions"])
    assert not {
        "Schwab", "YouTube", "Emby", "Telegram", "Social", "Developer",
    }.intersection(policies["service_groups"])
    assert [region["surge_smart_name"] for region in policies["regions"]] == [
        "US Auto Smart", "JP Auto Smart", "HK Auto Smart", "TW Auto Smart", "SG Auto Smart"
    ]
    assert not {
        "Auto", "Fallback", "Global", "South Korea",
        "US Manual", "JP Manual", "HK Manual", "TW Manual", "SG Manual",
    }.intersection(policies["service_options"])


def test_crypto_is_exactly_four_selected_exchanges() -> None:
    config = load_project_config(ROOT)
    crypto = next(
        entry for entry in config["rulesets"]["rulesets"] if entry["id"] == "crypto"
    )
    assert crypto["v2fly"] == ["binance", "okx", "bybit"]
    custom = (ROOT / crypto["custom"]).read_text(encoding="utf-8")
    assert "domain:bitget.com" in custom


def test_no_adblock_or_download_policy() -> None:
    config = load_project_config(ROOT)
    ids = {entry["id"].lower() for entry in config["rulesets"]["rulesets"]}
    assert not ids.intersection(
        {"ads", "adblock", "advertising", "reject", "download", "game-download"}
    )


def test_broker_rules_are_split_by_service_and_match_phase() -> None:
    config = load_project_config(ROOT)
    rulesets = {entry["id"]: entry for entry in config["rulesets"]["rulesets"]}

    brokerage = rulesets["brokerage"]
    assert brokerage["policy"] == "Brokerage"
    assert brokerage["v2fly"] == ["futu"]
    assert "no_resolve" not in brokerage
    brokerage_path = ROOT / brokerage["custom"]
    brokerage_custom = brokerage_path.read_text(encoding="utf-8")
    assert "domain:skytigris.cn" in brokerage_custom
    assert "full:geotest.lbkrs.com" in brokerage_custom
    for broad_domain in (
        "itiger.com", "itigerup.com", "laohu8.com", "tigerbbs.com",
        "lbkrs.com", "longbridge.com", "longbridge.hk", "wbrks.com",
    ):
        assert f"domain:{broad_domain}" not in brokerage_custom
    assert "domain:moomoo.com" in brokerage_custom
    for domain in ("futubos.com", "futuie.com", "futuhainan.com"):
        assert f"domain:{domain}" in brokerage_custom
    brokerage_rules = parse_custom_file(brokerage_path)
    assert len(brokerage_rules) == 58
    assert Counter(rule.kind for rule in brokerage_rules) == {
        "domain": 47,
        "full": 11,
    }

    brokerage_ip = rulesets["brokerage-ip"]
    assert brokerage_ip["policy"] == "Brokerage"
    assert brokerage_ip["no_resolve"] is True
    brokerage_ip_rules = parse_custom_file(ROOT / brokerage_ip["custom"])
    assert len(brokerage_ip_rules) == 63
    assert Counter(rule.kind for rule in brokerage_ip_rules) == {"ipcidr": 63}
    ordered = list(rulesets)
    assert ordered[-4:] == [
        "brokerage-ip", "china", "proxy", "cn-ip"
    ]

    schwab = rulesets["schwab"]
    assert schwab["policy"] == "Brokerage"
    schwab_custom = (ROOT / schwab["custom"]).read_text(encoding="utf-8")
    assert "domain:schwab.com" in schwab_custom
    assert "DIRECT" not in schwab_custom
    assert len(parse_custom_file(ROOT / schwab["custom"])) == 5


def test_merged_rulesets_preserve_declarative_components() -> None:
    config = load_project_config(ROOT)
    by_id = {entry["id"]: entry for entry in config["rulesets"]["rulesets"]}

    assert [c["id"] for c in by_id["streaming"]["components"]] == [
        "emby", "streaming-core"
    ]
    assert by_id["streaming"]["components"][0]["custom"] == "rules/custom/emby.list"
    assert (ROOT / "rules/custom/emby.list").is_file()

    assert by_id["proxy-services"]["policy"] == "Proxy"
    assert by_id["proxy-services"]["no_resolve"] is True
    assert [c["id"] for c in by_id["proxy-services"]["components"]] == [
        "telegram", "social", "developer", "telegram-ip"
    ]

    assert by_id["google"]["policy"] == "Google"
    assert [c["id"] for c in by_id["google"]["components"]] == [
        "youtube", "google-core"
    ]

    for retired in ("emby", "youtube", "telegram", "social", "developer", "telegram-ip"):
        assert retired not in by_id


@pytest.mark.parametrize("mutation", ["mix-direct", "drop-no-resolve", "readd-manual"])
def test_manifest_rejects_component_and_manual_regressions(mutation: str) -> None:
    config = deepcopy(load_project_config(ROOT))
    by_id = {entry["id"]: entry for entry in config["rulesets"]["rulesets"]}
    if mutation == "mix-direct":
        by_id["google"]["v2fly"] = ["google"]
    elif mutation == "drop-no-resolve":
        by_id["proxy-services"].pop("no_resolve", None)
    else:
        config["policies"]["regions"][0]["manual_name"] = "US Manual"
    with pytest.raises(ConfigError):
        validate_config(config)
