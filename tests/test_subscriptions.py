from pathlib import Path
import re
import shutil

import pytest
import yaml

from proxyrules.config import load_project_config
from proxyrules.render import (
    BASE_GROUP_NAME, CONFIG_FILENAMES, MIHOMO_TARGETS, NODE_GROUP_NAME,
    QX_REQUIRED_EMPTY_SECTIONS, QX_REQUIRED_SECTIONS, STASH_PROVIDER_NAME,
    SUBSCRIPTION_PLACEHOLDER,
)
from proxyrules.validate import ValidationError, _section, validate_generated


ROOT = Path(__file__).resolve().parents[1]
URLS = [f"https://subscription{number}.example.com/nodes" for number in (1, 2, 3)]
NODE_INTERVAL = load_project_config(ROOT)["project"]["updates"]["node_interval"]


def _profile(target):
    return (ROOT / "dist" / target / CONFIG_FILENAMES[target]).read_text(encoding="utf-8")


@pytest.mark.parametrize("target", [t for t in CONFIG_FILENAMES if t != "sing-box"])
def test_plain_placeholder_and_service_guidance_at_top(target):
    text = _profile(target)
    heading = text.split("\n\n", 1)[0]
    assert "Brokerage：富途/Moomoo 保留域名与 IP 覆盖；老虎、长桥仅保留实测关键域名；嘉信规则并入本组" in heading
    assert "Crypto：仅 Binance、OKX、Bybit、Bitget" in heading
    assert "嘉信独立分流" not in heading
    assert "默认均为 Proxy" in heading
    assert "不保证入金或交易结果" in heading
    assert "勿上传私人订阅" not in text
    if target in {"shadowrocket", "qx"}:
        assert SUBSCRIPTION_PLACEHOLDER not in text
        if target == "qx":
            assert "[server_remote] 保持为空" in text
            assert "在应用内添加" in text
            assert "[server_remote]" in text
            assert "[server_local]" in text
        else:
            assert "多订阅" not in text
    else:
        assert SUBSCRIPTION_PLACEHOLDER == "你的订阅地址"
        assert f'"{SUBSCRIPTION_PLACEHOLDER}"' not in text
        assert f"'{SUBSCRIPTION_PLACEHOLDER}'" not in text
        assert "多订阅" in text
        assert "示例链接" not in text
        assert "导入启用前" in heading
        active = [line for line in text.splitlines() if SUBSCRIPTION_PLACEHOLDER in line
                  and not line.lstrip().startswith(("#", ";", "//"))]
        assert len(active) == 1


def test_stash_all_nodes_automatically_includes_every_provider():
    text = _profile("stash")
    original = yaml.safe_load(text)
    assert list(original["proxy-providers"]) == ["Subscription1"]
    match = re.search(r"(?m)^  # Subscription2:\n(?:  # .*\n)+", text)
    assert match is not None
    block = match.group()
    enabled = "".join(line.replace("  # ", "  ", 1) for line in block.splitlines(keepends=True))
    second = enabled.replace(SUBSCRIPTION_PLACEHOLDER, URLS[1])
    third = enabled.replace("Subscription2:", "Subscription3:", 1).replace(SUBSCRIPTION_PLACEHOLDER, URLS[2])
    edited = text.replace(f"url: {SUBSCRIPTION_PLACEHOLDER}", f"url: {URLS[0]}", 1)
    edited = edited.replace(block, second + third)
    parsed = yaml.safe_load(edited)
    providers = parsed["proxy-providers"]
    assert list(providers) == ["Subscription1", "Subscription2", "Subscription3"]
    for name, url in zip(providers, URLS):
        assert providers[name] == {**original["proxy-providers"]["Subscription1"], "url": url}
    proxy_group = parsed["proxy-groups"][0]
    assert proxy_group["name"] == BASE_GROUP_NAME
    assert proxy_group["proxies"] == [
        "US Auto", "JP Auto", "HK Auto", "TW Auto", "SG Auto"
    ]
    assert proxy_group["include-all"] is True
    assert proxy_group["exclude-filter"]
    assert "use" not in proxy_group
    assert not any(group["name"] == NODE_GROUP_NAME for group in parsed["proxy-groups"])
    assert "无需维护订阅名称" in text
    for group in parsed["proxy-groups"][-5:]:
        assert group["include-all"] is True


@pytest.mark.parametrize("target", MIHOMO_TARGETS)
def test_mihomo_provider_url_is_local_and_rules_remain_remote(target):
    text = _profile(target)
    original = yaml.safe_load(text)
    provider = original["proxy-providers"][STASH_PROVIDER_NAME]
    assert provider["url"] == SUBSCRIPTION_PLACEHOLDER
    assert provider["type"] == "http"
    assert provider["path"] == "./proxy_providers/Subscription1.yaml"
    assert provider["interval"] == NODE_INTERVAL

    match = re.search(r"(?m)^  # Subscription2:\n(?:  # .*\n)+", text)
    assert match is not None
    block = match.group()
    enabled = "".join(
        line.replace("  # ", "  ", 1)
        for line in block.splitlines(keepends=True)
    ).replace(SUBSCRIPTION_PLACEHOLDER, URLS[1])
    edited = text.replace(
        f"url: {SUBSCRIPTION_PLACEHOLDER}", f"url: {URLS[0]}", 1
    ).replace(block, enabled)
    parsed = yaml.safe_load(edited)
    assert list(parsed["proxy-providers"]) == ["Subscription1", "Subscription2"]
    assert parsed["proxy-providers"]["Subscription1"]["url"] == URLS[0]
    assert parsed["proxy-providers"]["Subscription2"]["url"] == URLS[1]
    assert (
        parsed["proxy-providers"]["Subscription2"]["path"]
        == "./proxy_providers/Subscription2.yaml"
    )
    groups = {group["name"]: group for group in parsed["proxy-groups"]}
    assert NODE_GROUP_NAME not in groups
    assert groups[BASE_GROUP_NAME]["include-all-providers"] is True
    assert groups[BASE_GROUP_NAME]["proxies"] == [
        "US Auto", "JP Auto", "HK Auto", "TW Auto", "SG Auto"
    ]
    for name in ("US Auto", "JP Auto", "HK Auto", "TW Auto", "SG Auto"):
        assert groups[name]["include-all-providers"] is True
    assert all(
        value["type"] == "http"
        and value["behavior"] in {"domain", "ipcidr", "classical"}
        and value["format"] == ("mrs" if value["behavior"] in {"domain", "ipcidr"} else "text")
        and "/dist/mihomo/rules/" in value["url"]
        for value in parsed["rule-providers"].values()
    )


def test_loon_additional_subscriptions_do_not_require_filter_changes():
    text = _profile("loon")
    assert _section(text, "Remote Proxy") == [f"Subscription1 = {SUBSCRIPTION_PLACEHOLDER}"]
    edited = text.replace(f"Subscription1 = {SUBSCRIPTION_PLACEHOLDER}", f"Subscription1 = {URLS[0]}")
    edited = edited.replace(
        f"# Subscription2 = {SUBSCRIPTION_PLACEHOLDER}",
        f"Subscription2 = {URLS[1]}\nSubscription3 = {URLS[2]}",
    )
    assert _section(edited, "Remote Proxy") == [
        f"Subscription{index} = {url}" for index, url in enumerate(URLS, 1)
    ]
    for section in ("Remote Filter", "Proxy Group"):
        assert _section(edited, section) == _section(text, section)


def test_qx_keeps_server_remote_empty_for_app_managed_resources():
    text = _profile("qx")
    assert SUBSCRIPTION_PLACEHOLDER not in text
    assert not (ROOT / "dist" / "qx" / "server-placeholder.conf").exists()
    assert _section(text, "server_remote") == []
    assert _section(text, "server_local") == []
    for section in QX_REQUIRED_EMPTY_SECTIONS:
        assert _section(text, section) == []
    assert "[server_remote] 保持为空" in text
    assert "设置 → 节点 → 节点资源" in text
    assert "在应用内添加" in text
    assert tuple(re.findall(r"(?m)^\[([^\]]+)\]$", text)) == QX_REQUIRED_SECTIONS


def test_surge_hidden_subscriptions_are_expanded_through_node_group():
    text = _profile("surge")
    groups = _section(text, "Proxy Group")
    commented = next(line for line in text.splitlines() if line.startswith("# Subscription2 = select,"))
    second = commented.removeprefix("# ").replace(SUBSCRIPTION_PLACEHOLDER, URLS[1])
    third = second.replace("Subscription2 =", "Subscription3 =").replace(URLS[1], URLS[2])
    edited = text.replace(groups[0], groups[0].replace(SUBSCRIPTION_PLACEHOLDER, URLS[0]), 1)
    edited = edited.replace(commented, second + "\n" + third)
    edited = edited.replace(
        f"{NODE_GROUP_NAME} = select,include-other-group=Subscription1,",
        f'{NODE_GROUP_NAME} = select,include-other-group="Subscription1,Subscription2,Subscription3",',
    )
    parsed = {line.split(" = ", 1)[0]: line.split(" = ", 1)[1]
              for line in _section(edited, "Proxy Group")}
    for index, url in enumerate(URLS, 1):
        assert parsed[f"Subscription{index}"] == (
            f"select,policy-path={url},update-interval={NODE_INTERVAL},hidden=true"
        )
    assert parsed[NODE_GROUP_NAME].startswith(
        'select,include-other-group="Subscription1,Subscription2,Subscription3",'
        'include-all-proxies=true,policy-regex-filter='
    )
    assert parsed[NODE_GROUP_NAME].endswith(",hidden=true")
    assert "icon-url=" not in parsed[NODE_GROUP_NAME]
    assert "policy-path=" not in parsed[NODE_GROUP_NAME]
    assert f"include-other-group={NODE_GROUP_NAME}," in parsed[BASE_GROUP_NAME]
    policies = load_project_config(ROOT)["policies"]
    expected_visible = [
        BASE_GROUP_NAME,
        *policies["service_groups"],
        *[region["surge_smart_name"] for region in policies["regions"]],
    ]
    assert [name for name, value in parsed.items() if "hidden=true" not in value] == expected_visible
    for region in policies["regions"]:
        assert f"include-other-group={NODE_GROUP_NAME}," in parsed[region["surge_smart_name"]]
    assert 'include-other-group="Subscription1,Subscription2"' in text


def test_egern_all_nodes_accepts_additional_urls_without_duplication():
    text = _profile("egern")
    original = yaml.safe_load(text)
    assert original["policy_groups"][0]["select"]["urls"] == [SUBSCRIPTION_PLACEHOLDER]
    edited = text.replace(
        f"    - {SUBSCRIPTION_PLACEHOLDER}\n", f"    - {URLS[0]}\n", 1
    )
    edited = edited.replace(
        f"    # - {SUBSCRIPTION_PLACEHOLDER}\n",
        f"    - {URLS[1]}\n    - {URLS[2]}\n",
        1,
    )
    parsed = yaml.safe_load(edited)
    assert parsed["policy_groups"][0]["select"]["urls"] == URLS
    assert parsed["policy_groups"][0]["select"]["update_interval"] == NODE_INTERVAL
    assert parsed["policy_groups"][2:] == original["policy_groups"][2:]
    assert "urls" not in parsed["policy_groups"][1]["select"]


@pytest.mark.parametrize("target,old,new,error", [
    ("surge", "hidden=true\n", "hidden=false\n", "hidden source group"),
    ("surge", f"{NODE_GROUP_NAME} = select,include-other-group=Subscription1,",
     f"{NODE_GROUP_NAME} = select,include-other-group=Subscription2,", "我的节点 must expand"),
    ("egern", f"    - {SUBSCRIPTION_PLACEHOLDER}\n",
     f'    - "{SUBSCRIPTION_PLACEHOLDER}"\n', "must not be quoted"),
    ("loon", f"# Subscription2 = {SUBSCRIPTION_PLACEHOLDER}\n", "", "commented second"),
    ("qx", "Lane 不提供节点；[server_remote] 保持为空，不内置虚拟地址或订阅占位",
     "Lane 不提供节点；[server_remote] 可填写订阅", "subscription guidance"),
    ("qx", "[server_remote]\n# [server_remote] 保持为空。",
     "[server_remote]\nhttps://example.com/nodes, tag=Example\n# [server_remote] 保持为空。",
     "must remain empty"),
])
def test_validator_rejects_subscription_template_regressions(tmp_path, target, old, new, error):
    shutil.copytree(ROOT / "dist", tmp_path / "dist")
    shutil.copytree(ROOT / "rules", tmp_path / "rules")
    shutil.copytree(ROOT / "assets/icons", tmp_path / "assets/icons")
    path = tmp_path / "dist" / target / CONFIG_FILENAMES[target]
    text = path.read_text(encoding="utf-8")
    assert old in text
    edited = text.replace(old, new, 1)
    path.write_text(edited, encoding="utf-8")
    if target == "loon":
        (tmp_path / "dist/loon/Lane_loon.conf").write_text(
            edited, encoding="utf-8"
        )
    with pytest.raises(ValidationError, match=error):
        validate_generated(tmp_path, load_project_config(ROOT))


@pytest.mark.parametrize("section", QX_REQUIRED_SECTIONS)
def test_validator_rejects_any_missing_qx_complete_profile_section(tmp_path, section):
    shutil.copytree(ROOT / "dist", tmp_path / "dist")
    shutil.copytree(ROOT / "rules", tmp_path / "rules")
    shutil.copytree(ROOT / "assets/icons", tmp_path / "assets/icons")
    path = tmp_path / "dist/qx/Lane_qx.conf"
    text = path.read_text(encoding="utf-8")
    marker = f"\n[{section}]\n"
    assert marker in text
    path.write_text(
        text.replace(marker, f"\n[{section}_removed]\n", 1),
        encoding="utf-8",
    )
    with pytest.raises(ValidationError, match=rf"must include {section}"):
        validate_generated(tmp_path, load_project_config(ROOT))
