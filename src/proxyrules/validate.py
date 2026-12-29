from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import yaml

from .cn_window import canonical_cidr_text, coverage_stats
from .filters import build_filters
from .integrations import (
    GENERATED_JS_HEADER,
    MIHOMO_INTEGRATION_DIR,
    MIHOMO_OVERRIDE_FILENAME,
    SUB_STORE_DIR,
    SUB_STORE_SCRIPT_FILENAMES,
)
from .render import (
    BASE_GROUP_NAME,
    CONFIG_COMPAT_FILENAMES,
    CONFIG_FILENAMES,
    IPV4_EXCLUDED_ROUTES,
    LOON_CN_REGION_RULE_CONTENT,
    LOON_CN_REGION_RULE_ID,
    LOON_CN_REGION_RULE_POLICY,
    MIHOMO_FAKE_IP_FILTER,
    MIHOMO_TARGETS,
    NODE_GROUP_NAME,
    QX_BASE_GROUP_NAME,
    QX_CN_REGION_RULE_CONTENT,
    QX_CN_REGION_RULE_ID,
    QX_CN_REGION_RULE_POLICY,
    QX_REQUIRED_EMPTY_SECTIONS,
    QX_REQUIRED_SECTIONS,
    QX_SUBSCRIPTION_GUIDANCE_MARKERS,
    RULES_DIR,
    SHADOWROCKET_MANUAL_POLICY,
    SHARED_MIHOMO_DIR,
    SING_BOX_PLACEHOLDER_TAG,
    STASH_BEHAVIOR_ORDER,
    STASH_PROVIDER_NAME,
    SUBSCRIPTION_PLACEHOLDER,
    rule_filename,
    rule_filenames,
    shadowrocket_options,
    stash_provider_id,
)
from .v2fly import DomainListError, parse_cidr_text, parse_custom_file


class ValidationError(ValueError):
    pass


def _validate_policy_graph(policies: dict[str, Any]) -> None:
    base_names = {entry["name"] for entry in policies["base_groups"]}
    regions = policies["regions"]
    region_auto_names = {entry["auto_name"] for entry in regions}
    services = set(policies["service_groups"])
    all_groups = base_names | region_auto_names | services

    graph: dict[str, set[str]] = {name: set() for name in all_groups}
    for service in services:
        graph[service].update(
            option for option in policies["service_options"] if option in all_groups
        )

    visiting: set[str] = set()
    visited: set[str] = set()

    def visit(name: str, chain: tuple[str, ...]) -> None:
        if name in visiting:
            raise ValidationError(f"Policy cycle: {' -> '.join((*chain, name))}")
        if name in visited:
            return
        visiting.add(name)
        for child in graph[name]:
            visit(child, (*chain, name))
        visiting.remove(name)
        visited.add(name)

    for group in sorted(graph):
        visit(group, ())


def _section(text: str, name: str) -> list[str]:
    lines: list[str] = []
    active = False
    for raw in text.splitlines():
        stripped = raw.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            active = stripped == f"[{name}]"
            continue
        if active and stripped and not stripped.startswith(("#", ";", "//")):
            lines.append(stripped)
    return lines


def _section_headers(text: str) -> tuple[str, ...]:
    return tuple(
        stripped[1:-1]
        for raw in text.splitlines()
        if (stripped := raw.strip()).startswith("[") and stripped.endswith("]")
    )


def _validate_subscription_template(target: str, text: str) -> None:
    active = [
        line for line in text.splitlines()
        if SUBSCRIPTION_PLACEHOLDER in line
        and not line.lstrip().startswith(("#", ";", "//"))
    ]
    if target in {"shadowrocket", "sing-box"}:
        if SUBSCRIPTION_PLACEHOLDER in text:
            raise ValidationError(f"{target}: must not contain subscription templates")
        return
    if target == "qx":
        if SUBSCRIPTION_PLACEHOLDER in text:
            raise ValidationError("qx: must not contain a private subscription template")
        headers = _section_headers(text)
        for section in QX_REQUIRED_SECTIONS:
            if section not in headers:
                raise ValidationError(f"QX complete profile must include {section}")
        return
    expected_active = 1
    if len(active) != expected_active:
        raise ValidationError(
            f"{target}: exactly {expected_active} active subscription placeholder(s) required"
        )
    if any(f"{quote}{SUBSCRIPTION_PLACEHOLDER}{quote}" in text for quote in ('"', "'")):
        raise ValidationError(f"{target}: subscription placeholders must not be quoted")
    optional_templates = {
        "stash": f"  # Subscription2:\n  #   url: {SUBSCRIPTION_PLACEHOLDER}\n",
        "loon": f"# Subscription2 = {SUBSCRIPTION_PLACEHOLDER}\n",
        "surge": f"# Subscription2 = select,policy-path={SUBSCRIPTION_PLACEHOLDER},",
        "egern": f"    # - {SUBSCRIPTION_PLACEHOLDER}\n",
        "flclash": f"  # Subscription2:\n  #   type: http\n  #   url: {SUBSCRIPTION_PLACEHOLDER}\n",
        "clash-verge-rev": f"  # Subscription2:\n  #   type: http\n  #   url: {SUBSCRIPTION_PLACEHOLDER}\n",
    }
    if optional_templates[target] not in text:
        raise ValidationError(f"{target}: a commented second subscription template is required")


def _active_rule_ids(root: Path, entries: list[dict[str, Any]]) -> list[str]:
    output: list[str] = []
    for entry in entries:
        if entry.get("omit_if_empty"):
            custom = entry.get("custom")
            if custom and not parse_custom_file(root / custom):
                continue
        output.append(entry["id"])
    return output


def _active_generated_lines(path: Path) -> list[str]:
    return [
        line
        for line in path.read_text(encoding="utf-8").splitlines()
        if line and not line.startswith("#")
    ]


def _stash_payloads_from_classical(path: Path) -> dict[str, list[str]]:
    payloads: dict[str, list[str]] = {
        behavior: [] for behavior in STASH_BEHAVIOR_ORDER
    }
    for line in _active_generated_lines(path):
        kind, separator, remainder = line.partition(",")
        if not separator:
            raise ValidationError(f"Malformed canonical Stash rule: {path}: {line}")
        if kind == "DOMAIN":
            payloads["domain"].append(remainder)
        elif kind == "DOMAIN-SUFFIX":
            payloads["domain"].append(f"+.{remainder}")
        elif kind in {"IP-CIDR", "IP-CIDR6"}:
            payloads["ipcidr"].append(remainder.split(",", 1)[0])
        else:
            payloads["classical"].append(line)
    return payloads


def _validate_specialized_and_mrs_files(
    dist: Path,
    directory: str,
    rule_ids: list[str],
) -> list[tuple[str, str, str]]:
    stash_rules_dir = dist / "stash" / directory
    shared_rules_dir = dist / SHARED_MIHOMO_DIR / directory
    if not shared_rules_dir.is_dir():
        raise ValidationError(f"Missing shared Mihomo rules directory: {shared_rules_dir}")
    expected_stash_names: set[str] = set()
    expected_shared_names: set[str] = set()
    parts: list[tuple[str, str, str]] = []
    for rule_id in rule_ids:
        canonical = stash_rules_dir / f"{rule_id}.list"
        if not canonical.is_file():
            raise ValidationError(f"Missing canonical Stash rule file: {canonical}")
        expected_stash_names.add(canonical.name)
        payloads = _stash_payloads_from_classical(canonical)
        for behavior in STASH_BEHAVIOR_ORDER:
            expected_payload = payloads[behavior]
            if not expected_payload:
                continue
            provider_id = stash_provider_id(rule_id, behavior)
            stash_specialized = stash_rules_dir / f"{provider_id}.list"
            shared_text = shared_rules_dir / f"{provider_id}.list"
            expected_stash_names.add(stash_specialized.name)
            expected_shared_names.add(shared_text.name)
            for specialized in (stash_specialized, shared_text):
                if not specialized.is_file():
                    raise ValidationError(
                        f"Missing specialized rule file: {specialized}"
                    )
                if _active_generated_lines(specialized) != expected_payload:
                    raise ValidationError(
                        f"{provider_id} payload differs from canonical semantics: {specialized}"
                    )
            if behavior in {"domain", "ipcidr"}:
                mrs_path = shared_rules_dir / f"{provider_id}.mrs"
                expected_shared_names.add(mrs_path.name)
                if not mrs_path.is_file() or mrs_path.stat().st_size == 0:
                    raise ValidationError(f"Missing or empty MRS binary rule file: {mrs_path}")
            parts.append((rule_id, behavior, provider_id))

    actual_stash = {
        path.name for path in stash_rules_dir.iterdir()
        if path.is_file() and path.suffix == ".list"
    }
    if actual_stash != expected_stash_names:
        raise ValidationError(
            f"Stash {directory} contains missing or stale generated rule files"
        )
    actual_shared = {
        path.name for path in shared_rules_dir.iterdir()
        if path.is_file() and path.suffix in {".list", ".mrs"}
    }
    if actual_shared != expected_shared_names:
        raise ValidationError(
            f"Shared {SHARED_MIHOMO_DIR}/{directory} contains missing or stale generated rule files"
        )
    return parts


def _expected_shared_mrs_providers_and_routes(
    raw_base: str,
    rule_interval: int,
    entries_by_id: dict[str, dict[str, Any]],
    parts: list[tuple[str, str, str]],
    *,
    cache_dir_prefix: str,
) -> tuple[dict[str, dict[str, Any]], list[str]]:
    expected_providers: dict[str, dict[str, Any]] = {}
    expected_routes: list[str] = []
    for rule_id, behavior, provider_id in parts:
        use_mrs = behavior in {"domain", "ipcidr"}
        ext = "mrs" if use_mrs else "list"
        fmt = "mrs" if use_mrs else "text"
        expected_providers[provider_id] = {
            "type": "http",
            "behavior": behavior,
            "format": fmt,
            "url": f"{raw_base}/dist/{SHARED_MIHOMO_DIR}/{RULES_DIR}/{provider_id}.{ext}",
            "path": f"./{cache_dir_prefix}/{provider_id}.{ext}",
            "interval": rule_interval,
        }
        entry = entries_by_id[rule_id]
        no_resolve = (
            ",no-resolve"
            if behavior == "ipcidr" and entry.get("no_resolve") is True
            else ""
        )
        expected_routes.append(f"RULE-SET,{provider_id},{entry['policy']}{no_resolve}")
    return expected_providers, expected_routes


def validate_generated(root: Path, config: dict[str, Any]) -> None:
    _validate_policy_graph(config["policies"])
    dist = root / "dist"
    required = [
        *(dist / target / filename for target, filename in CONFIG_FILENAMES.items()),
        *(
            dist / target / filename
            for target, filenames in CONFIG_COMPAT_FILENAMES.items()
            for filename in filenames
        ),
        dist / "metadata.json",
        dist / "report.json",
        dist / "cn-ip-window.json",
        dist / "cn-ip-validation.json",
    ]
    missing = [str(path.relative_to(root)) for path in required if not path.is_file()]
    if missing:
        raise ValidationError(f"Missing generated files: {', '.join(missing)}")

    texts = {target: (dist / target / filename).read_text(encoding="utf-8")
             for target, filename in CONFIG_FILENAMES.items()}
    for target, filenames in CONFIG_COMPAT_FILENAMES.items():
        for filename in filenames:
            compatibility_text = (dist / target / filename).read_text(encoding="utf-8")
            if compatibility_text != texts[target]:
                raise ValidationError(
                    f"{target}: compatibility profile differs from preferred profile"
                )
    stash = yaml.safe_load(texts["stash"])
    mihomo_profiles = {
        target: yaml.safe_load(texts[target]) for target in MIHOMO_TARGETS
    }
    sing_box = json.loads(texts["sing-box"])
    expected_groups = (
        {item["name"] for item in config["policies"]["base_groups"]}
        | {item["auto_name"] for item in config["policies"]["regions"]}
        | set(config["policies"]["service_groups"])
    )
    stash_groups = {entry["name"] for entry in stash.get("proxy-groups", [])}
    if stash_groups != expected_groups:
        raise ValidationError("Stash strategy groups do not match the policy manifest")
    for target, profile in mihomo_profiles.items():
        groups = {entry["name"] for entry in profile.get("proxy-groups", [])}
        if groups != expected_groups:
            raise ValidationError(
                f"{target}: strategy groups do not match the policy manifest"
            )

    rulesets = config["rulesets"]["rulesets"]
    expected_rule_ids = _active_rule_ids(root, rulesets)
    expected_policies = {entry["id"]: entry["policy"] for entry in rulesets}
    shared_parts = _validate_specialized_and_mrs_files(
        dist, RULES_DIR, expected_rule_ids
    )
    expected_shared_provider_ids = [part[2] for part in shared_parts]
    if list(stash.get("rule-providers", {})) != expected_shared_provider_ids:
        raise ValidationError("Stash rule-provider order differs from the manifest")
    if stash.get("rules", [])[-2:] != ["GEOIP,CN,DIRECT", "MATCH,Final"]:
        raise ValidationError("Stash final routing rules are invalid")

    loon_text = texts["loon"]
    shadow_text = texts["shadowrocket"]
    loon_groups = {line.split("=", 1)[0].strip() for line in _section(loon_text, "Proxy Group")}
    shadow_groups = {
        line.split("=", 1)[0].strip()
        for line in _section(shadow_text, "Proxy Group")
    }
    shadow_expected_groups = expected_groups - {BASE_GROUP_NAME}
    if loon_groups != expected_groups or shadow_groups != shadow_expected_groups:
        raise ValidationError("Loon or Shadowrocket strategy groups differ from the manifest")
    if BASE_GROUP_NAME in shadow_groups or SHADOWROCKET_MANUAL_POLICY not in shadow_text:
        raise ValidationError("Shadowrocket must follow the built-in PROXY policy")

    for service in config["policies"]["service_groups"]:
        if f"{service} = select,{BASE_GROUP_NAME}," not in loon_text:
            raise ValidationError(f"{service} must default to Proxy")
        if f"{service} = select,{SHADOWROCKET_MANUAL_POLICY}," not in shadow_text:
            raise ValidationError(f"{service} must default to PROXY on Shadowrocket")

    policies = config["policies"]
    node_interval = config["project"]["updates"]["node_interval"]
    expected_order = [
        BASE_GROUP_NAME,
        *policies["service_groups"],
        *[region["auto_name"] for region in policies["regions"]],
    ]
    icon_config = config["icons"]
    icon_base = icon_config["base"].rstrip("/")
    icon_urls = {
        name: f"{icon_base}/{relative}"
        for name, relative in icon_config["icons"].items()
    }
    for name, relative in icon_config["icons"].items():
        path = root / "assets/icons" / relative
        try:
            data = path.read_bytes()
        except OSError as exc:
            raise ValidationError(f"Missing self-hosted icon for {name}: {path}") from exc
        if (data[:8] != b"\x89PNG\r\n\x1a\n"
                or len(data) < 24
                or int.from_bytes(data[16:20], "big") != 144
                or int.from_bytes(data[20:24], "big") != 144):
            raise ValidationError(f"Policy icon must be a 144x144 PNG: {path}")
    for target in ("stash", "loon", "qx", "egern", *MIHOMO_TARGETS):
        for name, url in icon_urls.items():
            if target != "egern" and name == NODE_GROUP_NAME:
                continue
            if url not in texts[target]:
                raise ValidationError(f"{target}: missing self-hosted icon for {name}")
    for name, url in icon_urls.items():
        if name == NODE_GROUP_NAME:
            continue
        if url not in texts["surge"]:
            raise ValidationError(f"surge: missing self-hosted icon for {name}")
    if icon_base in texts["shadowrocket"]:
        raise ValidationError(
            "shadowrocket: icons must remain omitted; it has no policy-group icon parameter"
        )
    if any(
        "raw.githubusercontent.com/Koolson/Qure" in text or "third-party/qure" in text
        for text in texts.values()
    ):
        raise ValidationError("Generated profiles must not depend on external or legacy Qure icons")

    filters = build_filters(policies)
    exclude_filter = filters["exclude"]
    options = list(policies["service_options"])
    auto_names = [region["auto_name"] for region in policies["regions"]]
    stash_by_name = {group["name"]: group for group in stash["proxy-groups"]}
    stash_order = list(expected_order)
    if list(stash_by_name) != stash_order:
        raise ValidationError("Stash groups must be Proxy, services, then regions")
    for name in expected_order:
        if stash_by_name[name].get("icon") != icon_urls[name]:
            raise ValidationError(f"Stash {name} uses the wrong self-hosted icon")
    if (list(stash.get("proxy-providers", {})) != [STASH_PROVIDER_NAME]
            or stash["proxy-providers"][STASH_PROVIDER_NAME]["url"]
            != SUBSCRIPTION_PLACEHOLDER):
        raise ValidationError("Stash must contain the public subscription placeholder")
    proxy_group = stash_by_name[BASE_GROUP_NAME]
    if (proxy_group.get("type") != "select"
            or proxy_group.get("proxies") != auto_names
            or proxy_group.get("include-all") is not True
            or proxy_group.get("exclude-filter") != exclude_filter
            or proxy_group.get("use")):
        raise ValidationError(
            "Stash Proxy must mix regional smart groups with include-all filtered nodes"
        )
    for service in policies["service_groups"]:
        if stash_by_name[service].get("proxies") != options:
            raise ValidationError(f"Stash {service} options differ from the manifest")

    for target, profile in mihomo_profiles.items():
        display_name = "FlClash" if target == "flclash" else "Clash Verge Rev"
        groups_by_name = {group["name"]: group for group in profile["proxy-groups"]}
        if list(groups_by_name) != expected_order:
            raise ValidationError(
                f"{display_name} groups must be Proxy, services, then regions"
            )
        provider = profile.get("proxy-providers", {}).get(STASH_PROVIDER_NAME, {})
        if (
            list(profile.get("proxy-providers", {})) != [STASH_PROVIDER_NAME]
            or provider.get("type") != "http"
            or provider.get("url") != SUBSCRIPTION_PLACEHOLDER
            or provider.get("path") != f"./proxy_providers/{STASH_PROVIDER_NAME}.yaml"
            or provider.get("interval") != node_interval
        ):
            raise ValidationError(
                f"{display_name} must contain one editable HTTP proxy-provider template"
            )
        proxy_group = groups_by_name[BASE_GROUP_NAME]
        if (
            proxy_group.get("type") != "select"
            or proxy_group.get("proxies") != auto_names
            or proxy_group.get("include-all-providers") is not True
            or proxy_group.get("exclude-filter") != exclude_filter
            or proxy_group.get("use")
        ):
            raise ValidationError(
                f"{display_name} Proxy must mix regional Auto groups with include-all-providers filtered nodes"
            )
        for name in expected_order:
            if groups_by_name[name].get("icon") != icon_urls[name]:
                raise ValidationError(
                    f"{display_name} {name} uses the wrong self-hosted icon"
                )
        for service in policies["service_groups"]:
            if groups_by_name[service].get("proxies") != options:
                raise ValidationError(
                    f"{display_name} {service} options differ from the manifest"
                )
        for region in policies["regions"]:
            name = region["auto_name"]
            group = groups_by_name[name]
            if (
                group.get("type") != "url-test"
                or group.get("include-all-providers") is not True
                or group.get("filter") != filters["regions_positive"][region["name"]]
                or group.get("exclude-filter") != exclude_filter
            ):
                raise ValidationError(
                    f"Invalid {display_name} region group: {name}"
                )
        dns = profile.get("dns", {})
        if (
            dns.get("enable") is not True
            or dns.get("respect-rules") is not True
            or dns.get("cache-algorithm") != "arc"
            or dns.get("fake-ip-filter") != list(MIHOMO_FAKE_IP_FILTER)
            or not dns.get("proxy-server-nameserver")
            or not dns.get("direct-nameserver")
            or not dns.get("fallback")
            or dns.get("fallback-filter", {}).get("geoip") is not True
        ):
            raise ValidationError(
                f"{display_name} must configure anti-pollution Mihomo DNS with fallback"
            )
        sniffer = profile.get("sniffer", {})
        if (
            sniffer.get("enable") is not True
            or sniffer.get("force-dns-mapping") is not True
            or sniffer.get("parse-pure-ip") is not True
        ):
            raise ValidationError(f"{display_name} must enable Mihomo domain sniffing")

    loon_groups_by_name = {
        line.split("=", 1)[0].strip(): line.split("=", 1)[1].strip()
        for line in _section(loon_text, "Proxy Group")
    }
    if list(loon_groups_by_name) != expected_order:
        raise ValidationError("loon: invalid group order or missing groups")
    if not loon_groups_by_name[BASE_GROUP_NAME].startswith(
        f"select,{','.join(auto_names)},{NODE_GROUP_NAME},"
    ):
        raise ValidationError("loon: Proxy must expose regional Auto groups and 我的节点")
    remote_filters = {
        line.split("=", 1)[0].strip(): line.split("=", 1)[1].strip()
        for line in _section(loon_text, "Remote Filter")
    }
    if remote_filters.get(NODE_GROUP_NAME) != f'NameRegex, FilterKey = "{filters["manual"]}"':
        raise ValidationError("loon: 我的节点 must exclude informational subscription entries")
    for service in policies["service_groups"]:
        if not loon_groups_by_name[service].startswith(f"select,{','.join(options)}"):
            raise ValidationError(f"loon: {service} must default to Proxy")

    shadow_groups_by_name = {
        line.split("=", 1)[0].strip(): line.split("=", 1)[1].strip()
        for line in _section(shadow_text, "Proxy Group")
    }
    shadow_order = [name for name in expected_order if name != BASE_GROUP_NAME]
    if list(shadow_groups_by_name) != shadow_order:
        raise ValidationError("shadowrocket: invalid group order or missing groups")
    shadow_options = shadowrocket_options(policies)
    for service in policies["service_groups"]:
        expected = (
            f"select,{','.join(shadow_options)},"
            f"policy-select-name={SHADOWROCKET_MANUAL_POLICY}"
        )
        if shadow_groups_by_name[service] != expected:
            raise ValidationError(f"shadowrocket: {service} options differ from the manifest")
    for region in policies["regions"]:
        if not shadow_groups_by_name[region["auto_name"]].startswith("url-test,"):
            raise ValidationError(
                f"shadowrocket: {region['auto_name']} must stay a url-test group"
            )
    if _section(loon_text, "Remote Proxy") != [f"Subscription1 = {SUBSCRIPTION_PLACEHOLDER}"]:
        raise ValidationError("Loon subscription template must be enabled")
    surge_groups = {
        line.split("=", 1)[0].strip(): line.split("=", 1)[1].strip()
        for line in _section(texts["surge"], "Proxy Group")
    }
    smart_names = [region["surge_smart_name"] for region in policies["regions"]]
    surge_order = [
        "Subscription1",
        NODE_GROUP_NAME,
        BASE_GROUP_NAME,
        *policies["service_groups"],
        *smart_names,
    ]
    if list(surge_groups) != surge_order:
        raise ValidationError("surge: invalid hidden pool, service or region group order")
    if surge_groups["Subscription1"] != (
        f"select,policy-path={SUBSCRIPTION_PLACEHOLDER},update-interval={node_interval},hidden=true"
    ):
        raise ValidationError("Surge must load subscriptions through a hidden source group")
    if 'policy-regex-filter="' in texts["surge"]:
        raise ValidationError("Surge policy-regex-filter must not be quoted")
    if surge_groups[NODE_GROUP_NAME] != (
        f"select,include-other-group=Subscription1,include-all-proxies=true,"
        f"policy-regex-filter={filters['manual']},hidden=true"
    ):
        raise ValidationError("Surge 我的节点 must expand raw proxies as a hidden filtered pool")
    if "exclude-simple-hostnames = true" not in _section(texts["surge"], "General"):
        raise ValidationError("Surge must enable exclude-simple-hostnames")
    for target, text in texts.items():
        if target == "sing-box":
            continue
        headers = _section_headers(text)
        mitm_headers = [header for header in headers if header.lower() == "mitm"]
        if _section(text, "MITM") or _section(text, "mitm"):
            raise ValidationError(f"{target}: profiles must not configure HTTPS decryption")
        if target != "qx" and mitm_headers:
            raise ValidationError(f"{target}: profiles must not include a MitM section")

    def surge_icon(name: str) -> str:
        return f",icon-url={icon_urls[name]}"

    if surge_groups[BASE_GROUP_NAME] != (
        f"select,{','.join(smart_names)},"
        f"include-other-group={NODE_GROUP_NAME},policy-regex-filter={filters['manual']}"
        f"{surge_icon(BASE_GROUP_NAME)}"
    ):
        raise ValidationError("Surge Proxy must mix Smart groups with filtered nodes from 我的节点")
    surge_options = [BASE_GROUP_NAME, "DIRECT", *smart_names]
    for service in policies["service_groups"]:
        expected = f"select,{','.join(surge_options)}{surge_icon(service)}"
        if surge_groups[service] != expected:
            raise ValidationError(f"Surge {service} options differ from the Smart manifest")
    for region in policies["regions"]:
        name = region["auto_name"]
        group = stash_by_name[name]
        if (group["type"] != "smart" or not group.get("include-all")
                or group.get("filter") != filters["regions_positive"][region["name"]]
                or group.get("exclude-filter") != exclude_filter):
            raise ValidationError(f"Invalid Stash region group: {name}")
        if any(k in group for k in ("interval", "tolerance", "lazy")):
            raise ValidationError(f"Stash smart group must not set url-test fields: {name}")
        suffix = (
            f"include-other-group={NODE_GROUP_NAME},"
            f"policy-regex-filter={filters['regions'][region['name']]}"
        )
        if surge_groups[region["surge_smart_name"]] != (
            f"smart,{suffix}{surge_icon(region['auto_name'])}"
        ):
            raise ValidationError(f"Surge {region['surge_smart_name']} must be a Smart group")

    egern = yaml.safe_load(texts["egern"])
    egern_groups = {next(iter(group.values()))["name"]: group for group in egern["policy_groups"]}
    if list(egern_groups) != [NODE_GROUP_NAME, *expected_order]:
        raise ValidationError("Egern group order differs from the manifest")
    egern_pool = egern_groups[NODE_GROUP_NAME]["select"]
    egern_proxy = egern_groups[BASE_GROUP_NAME]["select"]
    if (egern_pool.get("urls") != [SUBSCRIPTION_PLACEHOLDER]
            or egern_pool.get("filter") != filters["manual"]
            or egern_pool.get("hidden") is not None):
        raise ValidationError("Egern 我的节点 must be the single visible subscription source")
    if ("urls" in egern_proxy
            or egern_proxy.get("policies") != [NODE_GROUP_NAME, *auto_names]):
        raise ValidationError("Egern Proxy must expose regional Auto groups and 我的节点")
    if any(token in texts["egern"] for token in ("&id", "*id")):
        raise ValidationError("Egern subscription URLs must not use YAML anchors or aliases")
    egern_dns = egern.get("dns", {})
    if (
        egern_dns.get("bootstrap") != ["system"]
        or not egern_dns.get("proxy_nameservers")
        or egern_dns.get("forward") != [{"domain_wildcard": {"match": "*", "value": "bootstrap"}}]
    ):
        raise ValidationError("Egern DNS must use current domain_wildcard and proxy_nameservers syntax")
    for service in policies["service_groups"]:
        if egern_groups[service]["select"]["policies"] != options:
            raise ValidationError(f"Egern {service} options differ from the manifest")
    for region in policies["regions"]:
        name = region["auto_name"]
        if "smart" not in egern_groups[name]:
            raise ValidationError(f"Egern {name} must use native smart group type")
        group = egern_groups[name]["smart"]
        if (group.get("policies") != [NODE_GROUP_NAME] or not group.get("flatten")
                or group.get("filter") != filters["regions"][region["name"]]):
            raise ValidationError(f"Egern {name} must flatten and filter 我的节点")
        if any(k in group for k in ("interval", "tolerance", "timeout")):
            raise ValidationError(f"Egern smart group must not set auto_test tuning keys: {name}")
    if egern["rules"][-2:] != [{"geoip": {"match": "CN", "policy": "DIRECT"}},
                               {"default": {"policy": "Final"}}]:
        raise ValidationError("Egern final routing rules are invalid")
    if "auto_update" in egern:
        raise ValidationError("Egern must not automatically replace the local profile")

    qx_groups = {}
    qx_headers = _section_headers(texts["qx"])
    for marker in QX_SUBSCRIPTION_GUIDANCE_MARKERS:
        if marker not in texts["qx"]:
            raise ValidationError(f"QX subscription guidance must include: {marker}")
    for section in QX_REQUIRED_SECTIONS:
        if section not in qx_headers:
            raise ValidationError(f"QX complete profile must include {section}")
    if qx_headers != QX_REQUIRED_SECTIONS:
        raise ValidationError("QX complete profile sections must follow the official order")
    for line in _section(texts["qx"], "policy"):
        kind, value = line.split("=", 1)
        name = value.split(",", 1)[0].strip()
        qx_groups[name] = (kind.strip(), value.strip())
    qx_expected_order = [
        QX_BASE_GROUP_NAME,
        *policies["service_groups"],
        *auto_names,
    ]
    if list(qx_groups) != qx_expected_order:
        raise ValidationError("QX group order differs from the manifest")
    if NODE_GROUP_NAME in qx_groups:
        raise ValidationError("QX must omit the redundant 我的节点 group")
    qx_proxy_kind, qx_proxy_value = qx_groups[QX_BASE_GROUP_NAME]
    qx_proxy_prefix = (
        f"{QX_BASE_GROUP_NAME}, {', '.join(auto_names)}, "
        f"server-tag-regex={filters['manual']}"
    )
    if qx_proxy_kind != "static" or not qx_proxy_value.startswith(qx_proxy_prefix):
        raise ValidationError("QX 代理选择 must expose regional Auto groups and filtered nodes directly")
    qx_options = ", ".join(
        "direct" if option == "DIRECT" else QX_BASE_GROUP_NAME
        if option == BASE_GROUP_NAME else option
        for option in options
    )
    for service in policies["service_groups"]:
        kind, value = qx_groups[service]
        if kind != "static" or not value.startswith(f"{service}, {qx_options}"):
            raise ValidationError(f"QX {service} must default to 代理选择")
    if f"static = {BASE_GROUP_NAME}," in texts["qx"]:
        raise ValidationError("QX must not redefine its reserved proxy policy token")
    for region in policies["regions"]:
        name = region["auto_name"]
        actual, value = qx_groups[name]
        if (actual != "url-latency-benchmark"
                or f"server-tag-regex={filters['regions'][region['name']]}" not in value):
            raise ValidationError(f"Invalid QX region group: {name}")
    ipv4_routes = ", ".join(IPV4_EXCLUDED_ROUTES)
    for target, key in (("qx", "excluded_routes"), ("surge", "tun-excluded-routes")):
        if f"{key} = {ipv4_routes}" not in texts[target].splitlines():
            raise ValidationError(f"{target}: {key} must list the IPv4 ranges only")
    raw_base = config["project"]["project"]["raw_base"].rstrip("/")
    for section in QX_REQUIRED_EMPTY_SECTIONS:
        if _section(texts["qx"], section):
            raise ValidationError(f"QX {section} must remain empty")
    if _section(texts["qx"], "filter_local") != ["final,Final"]:
        raise ValidationError(
            "QX [filter_local] must contain only final,Final; geoip,cn belongs in final remote cn-region.list"
        )

    # Validate sing-box profile structure and .srs rule-sets.
    sb_outbounds = {entry["tag"]: entry for entry in sing_box.get("outbounds", [])}
    expected_sb_tags = [
        BASE_GROUP_NAME,
        *policies["service_groups"],
        *auto_names,
        "DIRECT",
        SING_BOX_PLACEHOLDER_TAG,
    ]
    if list(sb_outbounds) != expected_sb_tags:
        raise ValidationError("sing-box outbound tags or order differ from the manifest")
    if sb_outbounds[BASE_GROUP_NAME].get("outbounds") != [*auto_names, SING_BOX_PLACEHOLDER_TAG]:
        raise ValidationError("sing-box Proxy must mix regional Auto groups and outbound nodes")
    sb_route = sing_box.get("route", {})
    if sb_route.get("final") != "Final" or not sb_route.get("default_domain_resolver"):
        raise ValidationError("sing-box route final or default_domain_resolver is invalid")
    if "independent_cache" in sing_box.get("dns", {}):
        raise ValidationError("sing-box DNS must not emit deprecated independent_cache")
    sb_rule_sets = sb_route.get("rule_set", [])
    expected_sb_urls = [
        f"{raw_base}/dist/sing-box/{RULES_DIR}/{rule_id}.srs"
        for rule_id in expected_rule_ids
    ]
    if [item.get("tag") for item in sb_rule_sets] != expected_rule_ids:
        raise ValidationError("sing-box rule_set tags or order differ from the manifest")
    if [item.get("url") for item in sb_rule_sets] != expected_sb_urls:
        raise ValidationError("sing-box remote rule URLs or order differ from the manifest")
    if any(item.get("format") != "binary" or item.get("type") != "remote" for item in sb_rule_sets):
        raise ValidationError("sing-box rule_set entries must be remote binary .srs sets")
    sb_route_rule_sets = [
        (rule["rule_set"], rule["outbound"])
        for rule in sb_route.get("rules", [])
        if "rule_set" in rule
    ]
    if sb_route_rule_sets != [(rid, expected_policies[rid]) for rid in expected_rule_ids]:
        raise ValidationError("sing-box routing policies or order differ from the manifest")
    sb_rules_list = sb_route.get("rules", [])
    cn_ip_rule_idx = next(
        idx for idx, r in enumerate(sb_rules_list) if r.get("rule_set") == "cn-ip"
    )
    if sb_rules_list[cn_ip_rule_idx - 1].get("action") != "resolve":
        raise ValidationError("sing-box must resolve unmatched domains immediately before cn-ip")

    rule_interval = config["project"]["updates"]["rule_interval"]
    entries_by_id = {entry["id"]: entry for entry in rulesets}
    expected_stash_providers, expected_stash_routes = _expected_shared_mrs_providers_and_routes(
        raw_base, rule_interval, entries_by_id, shared_parts, cache_dir_prefix="rulesets"
    )
    if stash.get("rule-providers") != expected_stash_providers:
        raise ValidationError("Stash rule-provider settings differ from generated payloads")
    expected_mihomo_providers, expected_mihomo_routes = _expected_shared_mrs_providers_and_routes(
        raw_base, rule_interval, entries_by_id, shared_parts, cache_dir_prefix="rule_providers"
    )
    for target, profile in mihomo_profiles.items():
        display_name = "FlClash" if target == "flclash" else "Clash Verge Rev"
        if profile.get("rule-providers") != expected_mihomo_providers:
            raise ValidationError(
                f"{display_name} rule-provider settings differ from the manifest"
            )
        if profile.get("rules") != expected_mihomo_routes + ["GEOIP,CN,DIRECT", "MATCH,Final"]:
            raise ValidationError(
                f"{display_name} routing policies or priority differ from the manifest"
            )
    if any(
        route.startswith("RULE-SET,cn-ip-ipcidr,") and route.endswith(",no-resolve")
        for route in expected_mihomo_routes
    ):
        raise ValidationError("Mihomo CN IP must allow DNS resolution")

    for target, text in texts.items():
        _validate_subscription_template(target, text)
        if target != "sing-box" and "# Last updated: " not in text:
            raise ValidationError(f"{target}: missing update timestamp")
        target_rule_ids = [
            *expected_rule_ids,
            *([LOON_CN_REGION_RULE_ID] if target == "loon" else []),
            *([QX_CN_REGION_RULE_ID] if target == "qx" else []),
        ]
        if target == "stash":
            actual_urls = [entry["url"] for entry in stash["rule-providers"].values()]
            expected_urls = [
                expected_stash_providers[provider_id]["url"]
                for provider_id in expected_shared_provider_ids
            ]
        elif target in MIHOMO_TARGETS:
            actual_urls = [
                entry["url"]
                for entry in mihomo_profiles[target]["rule-providers"].values()
            ]
            expected_urls = [
                expected_mihomo_providers[provider_id]["url"]
                for provider_id in expected_shared_provider_ids
            ]
        elif target == "sing-box":
            actual_urls = [item["url"] for item in sb_rule_sets]
            expected_urls = expected_sb_urls
        elif target == "egern":
            actual_urls = [entry["rule_set"]["match"] for entry in egern["rules"] if "rule_set" in entry]
            expected_urls = [
                f"{raw_base}/dist/{target}/{RULES_DIR}/{rule_filename(target, rule_id)}"
                for rule_id in target_rule_ids
            ]
        elif target == "qx":
            actual_urls = [line.split(",", 1)[0] for line in _section(text, "filter_remote")]
            expected_urls = [
                f"{raw_base}/dist/{target}/{RULES_DIR}/{rule_filename(target, rule_id)}"
                for rule_id in target_rule_ids
            ]
        elif target == "loon":
            actual_urls = [line.split(",", 1)[0] for line in _section(text, "Remote Rule")]
            expected_urls = [
                f"{raw_base}/dist/{target}/{RULES_DIR}/{rule_filename(target, rule_id)}"
                for rule_id in target_rule_ids
            ]
        else:
            actual_urls = [line.split(",")[1] for line in _section(text, "Rule") if line.startswith("RULE-SET,")]
            expected_urls = [
                f"{raw_base}/dist/{target}/{RULES_DIR}/{rule_filename(target, rule_id)}"
                for rule_id in target_rule_ids
            ]
        if actual_urls != expected_urls:
            raise ValidationError(f"{target}: remote rule URLs or order differ from the manifest")
        expected_policy_list = [expected_policies[rule_id] for rule_id in expected_rule_ids]
        if target == "stash":
            if stash["rules"] != expected_stash_routes + ["GEOIP,CN,DIRECT", "MATCH,Final"]:
                raise ValidationError("Stash routing policies or priority differ from the manifest")
        elif target in MIHOMO_TARGETS:
            if mihomo_profiles[target]["rules"] != expected_mihomo_routes + ["GEOIP,CN,DIRECT", "MATCH,Final"]:
                raise ValidationError(f"{target}: Mihomo routing policies or priority differ from the manifest")
        elif target == "sing-box":
            pass
        elif target == "egern":
            actual_policies = [entry["rule_set"]["policy"] for entry in egern["rules"] if "rule_set" in entry]
            if actual_policies != expected_policy_list:
                raise ValidationError("Egern routing policies differ from the manifest")
        elif target in {"surge", "shadowrocket"}:
            actual_policies = [line.split(",")[2].strip() for line in _section(text, "Rule")
                               if line.startswith("RULE-SET,")]
            target_expected_policies = (
                [
                    SHADOWROCKET_MANUAL_POLICY
                    if policy == BASE_GROUP_NAME else policy
                    for policy in expected_policy_list
                ]
                if target == "shadowrocket"
                else expected_policy_list
            )
            if actual_policies != target_expected_policies:
                raise ValidationError(f"{target}: routing policies differ from the manifest")
            if _section(text, "Rule")[-2:] != ["GEOIP,CN,DIRECT", "FINAL,Final"]:
                raise ValidationError(f"{target}: final routing rules are invalid")
        else:
            section = "Remote Rule" if target == "loon" else "filter_remote"
            key = "policy" if target == "loon" else "force-policy"
            actual_policies = []
            for line in _section(text, section):
                settings = dict(part.strip().split("=", 1) for part in line.split(",")[1:] if "=" in part)
                settings = {name.strip(): value.strip() for name, value in settings.items()}
                actual_policies.append(settings.get(key))
            expected_native = [
                (
                    "direct"
                    if p == "DIRECT"
                    else QX_BASE_GROUP_NAME
                    if p == BASE_GROUP_NAME
                    else p
                )
                if target == "qx"
                else p
                for p in expected_policy_list
            ]
            if target == "loon":
                expected_native.append(LOON_CN_REGION_RULE_POLICY)
            elif target == "qx":
                expected_native.append(QX_CN_REGION_RULE_POLICY)
            if actual_policies != expected_native:
                raise ValidationError(f"{target}: routing policies differ from the manifest")
            if target == "loon" and _section(text, "Rule") != ["FINAL,Final"]:
                raise ValidationError(
                    "Loon local rules must only contain FINAL; GEOIP,CN belongs in "
                    "the final remote rule"
                )
        for rule_id in target_rule_ids:
            path = dist / target / RULES_DIR / rule_filename(target, rule_id)
            if not path.is_file() or path.stat().st_size == 0:
                raise ValidationError(f"Missing or empty referenced rule file: {path}")
            for compatibility_name in rule_filenames(target, rule_id)[1:]:
                compatibility_path = dist / target / RULES_DIR / compatibility_name
                if not compatibility_path.is_file():
                    raise ValidationError(
                        f"Missing compatibility rule file: {compatibility_path}"
                    )
                if target == "loon" and compatibility_path.read_bytes() != path.read_bytes():
                    raise ValidationError(
                        f"{target}: compatibility rule differs from preferred rule: "
                        f"{compatibility_path}"
                    )
                if target == "sing-box":
                    parsed_sb = json.loads(compatibility_path.read_text(encoding="utf-8"))
                    if parsed_sb.get("version") != 2 or not isinstance(parsed_sb.get("rules"), list):
                        raise ValidationError(f"Invalid sing-box JSON source: {compatibility_path}")
            if (
                target == "loon"
                and rule_id == LOON_CN_REGION_RULE_ID
                and path.read_text(encoding="utf-8") != LOON_CN_REGION_RULE_CONTENT
            ):
                raise ValidationError(
                    "Loon cn-region remote rule must contain only GEOIP,CN"
                )
            if (
                target == "qx"
                and rule_id == QX_CN_REGION_RULE_ID
                and path.read_text(encoding="utf-8") != QX_CN_REGION_RULE_CONTENT
            ):
                raise ValidationError(
                    "QX cn-region remote rule must contain only geoip,cn,direct"
                )
            if target == "egern" and not isinstance(yaml.safe_load(path.read_text()), dict):
                raise ValidationError(f"Invalid Egern rule set: {path}")
        if target != "stash":
            expected_target_files = {
                filename
                for rule_id in target_rule_ids
                for filename in rule_filenames(target, rule_id)
            }
            actual_target_files = {
                item.name
                for item in (dist / target / RULES_DIR).iterdir()
                if item.is_file()
                and item.suffix in {".list", ".lsr", ".yaml", ".json", ".srs", ".mrs"}
            }
            if actual_target_files != expected_target_files:
                raise ValidationError(
                    f"{target}: {RULES_DIR} contains missing or stale generated rule files"
                )
        for legacy_name in ("rules-full", "rules-profile"):
            if (dist / target / legacy_name).exists():
                raise ValidationError(
                    f"{target}: legacy {legacy_name} directory must be removed"
                )

    udp_fallback = {
        "loon": "udp-fallback-mode = REJECT",
        "shadowrocket": "udp-policy-not-supported-behaviour = REJECT",
        "surge": "udp-policy-not-supported-behaviour = REJECT",
        "qx": "fallback_udp_policy = reject",
    }
    for target, setting in udp_fallback.items():
        if texts[target].count(setting) != 1:
            raise ValidationError(f"{target}: invalid UDP unsupported-policy fallback")
    loon_general = _section(texts["loon"], "General")
    if (
        "ip-mode = v4-only" not in loon_general
        or "ipv6-vif = off" not in loon_general
        or "sni-sniffing = true" not in loon_general
        or any(line.startswith("ipv6 =") for line in loon_general)
        or "ip-mode = ipv4-only" in loon_general
    ):
        raise ValidationError("Loon must use the current v4-only / ipv6-vif / sni-sniffing syntax")
    forbidden_udp_controls = (
        "block-quic", "udp_drop_list", "disable-udp-ports"
    )
    if any(
        value in text.lower()
        for text in texts.values()
        for value in forbidden_udp_controls
    ):
        raise ValidationError("Global QUIC blocking is outside Lane's UDP fallback scope")
    allowed_reject_lines = {setting.upper() for setting in udp_fallback.values()}
    for path in dist.rglob("*"):
        if not path.is_file() or path.suffix not in {
            ".yaml", ".conf", ".lcf", ".list", ".lsr", ".json"
        }:
            continue
        if path.parent == dist and path.suffix == ".json":
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            stripped = line.strip()
            if (stripped and not stripped.startswith(("#", ";", "//"))
                    and "REJECT" in stripped.upper()
                    and stripped.upper() not in allowed_reject_lines):
                raise ValidationError(
                    f"Generated routing contains an unexpected REJECT policy: {path}"
                )

    forbidden_ids = {"ads", "adblock", "advertising", "reject", "game-download", "download"}
    if forbidden_ids.intersection(expected_rule_ids):
        raise ValidationError("Ad blocking and special download routing are out of scope")

    metadata = json.loads((dist / "metadata.json").read_text())
    report = json.loads((dist / "report.json").read_text())
    window = json.loads((dist / "cn-ip-window.json").read_text())
    comparison = json.loads((dist / "cn-ip-validation.json").read_text())
    if (comparison.get("primary_ruleset") != "cn-ip" or comparison.get("independent") is not True
            or comparison.get("status") not in {"match", "differs", "unavailable"}):
        raise ValidationError("Invalid CN IP comparison report")
    comparison_sources = comparison.get("sources", {})
    for role, source_ids in (("primary", ["cn_ip_primary"]),
                             ("reference", ["cn_ipv4_reference"])):
        if comparison_sources.get(role) != {key: metadata["sources"][key] for key in source_ids}:
            raise ValidationError("CN IP comparison source digests differ from build metadata")
    primary_metadata = metadata["sources"]["cn_ip_primary"]
    snapshots = window.get("snapshots", [])
    recovery = window.get("recovery", {})
    try:
        published_values = [
            line.split(",", 2)[1]
            for line in (
                dist / "stash" / RULES_DIR / "cn-ip.list"
            ).read_text(encoding="utf-8").splitlines()
            if line.startswith(("IP-CIDR,", "IP-CIDR6,"))
        ]
        published_rules = tuple(
            parse_cidr_text("\n".join(published_values), "published_cn_ip")
        )
    except (OSError, DomainListError, IndexError) as exc:
        raise ValidationError(f"Invalid published CN IP output: {exc}") from exc
    published_digest = hashlib.sha256(
        canonical_cidr_text(published_rules).encode("utf-8")
    ).hexdigest()
    window_output = window.get("output", {})
    recovery_valid = (
        window.get("schema") == 2
        and recovery.get("confirmation_days") == 7
        and recovery.get("threshold_percent") == 1.0
        and recovery.get("maximum_snapshot_age_days") == 3
        and recovery.get("minimum_coverage_ratio") == 0.5
    )
    partial = False
    observed_files = {item["date"]: item.get("files", {}) for item in snapshots}
    for version, kind in ((4, "ipcidr"), (6, "ipcidr6")):
        family = recovery.get("families", {}).get(f"ipv{version}", {})
        status = family.get("status")
        dates = family.get("observation_dates", [])
        family_rules = tuple(rule for rule in published_rules if rule.kind == kind)
        family_digest = hashlib.sha256(canonical_cidr_text(family_rules).encode()).hexdigest()
        recovery_valid = recovery_valid and (
            status in {"normal", "confirmed", "observing", "retained"}
            and isinstance(dates, list) and len(dates) == len(set(dates))
            and dates == sorted(dates, reverse=True) and len(dates) <= 7
            and family.get("output_sha256") == family_digest
            and all(observed_files.get(day, {}).get(f"ipv{version}", {}).get("sha256")
                    and "error" not in observed_files[day][f"ipv{version}"] for day in dates)
        )
        if status == "retained":
            recovery_valid = recovery_valid and bool(family.get("reason")) and (
                family.get("baseline_sha256") == family_digest)
        else:
            recovery_valid = recovery_valid and len(dates) >= 5
            if status in {"observing", "confirmed"}:
                recovery_valid = recovery_valid and family.get("threshold_exceeded") is True
            if status == "confirmed":
                recovery_valid = recovery_valid and len(dates) == 7
            if status == "normal":
                recovery_valid = recovery_valid and family.get("threshold_exceeded") is False
            if status in {"normal", "confirmed"}:
                recovery_valid = recovery_valid and family.get("candidate_sha256") == family_digest
        partial = partial or status in {"observing", "retained"}
    recovery_valid = recovery_valid and (
        window.get("status") == ("partial" if partial else "updated")
        and primary_metadata.get("update_status") == window.get("status")
        and primary_metadata.get("confirmation_days") == 7
        and primary_metadata.get("maximum_snapshot_age_days") == 3
        and primary_metadata.get("minimum_coverage_ratio") == 0.5
    )
    metadata_ids = [entry.get("id") for entry in metadata.get("rulesets", [])]
    exact_removed_total = sum(
        entry.get("exact_duplicates_removed", -1)
        for entry in metadata.get("rulesets", [])
    )
    candidate_total = sum(
        entry.get("redundancy_audit", {}).get("total_candidates", -1)
        for entry in metadata.get("rulesets", [])
    )
    optimization = metadata.get("rule_optimization", {})
    redundancy = metadata.get("redundancy_audit", {})
    if (metadata.get("schema") != 4
            or metadata.get("artifacts") != {
                "rules": RULES_DIR,
                "default_profiles_use": RULES_DIR,
                "deduplication": "exact-only",
                "binary_rules": {
                    "mrs": f"{SHARED_MIHOMO_DIR}/{RULES_DIR}",
                    "srs": f"sing-box/{RULES_DIR}",
                },
            }
            or metadata_ids != expected_rule_ids
            or "full_only_rulesets" in metadata
            or "google_cn" in metadata.get("sources", {})
            or optimization != {
                "exact_duplicate_removal": {
                    "enabled": True,
                    "removed": exact_removed_total,
                },
                "parent_suffix_removal": False,
                "cross_ruleset_residual_removal": False,
            }
            or redundancy.get("mode") != "report-only"
            or redundancy.get("total_candidates") != candidate_total
            or report.get("schema") != 4
            or set(report.get("unsupported_rules", {})) != set(CONFIG_FILENAMES)):
        raise ValidationError("Invalid single-tier rule artifact metadata")
    metadata_by_id = {entry["id"]: entry for entry in metadata["rulesets"]}
    for rule_id in expected_rule_ids:
        entry = metadata_by_id[rule_id]
        rule_count = sum(
            1 for line in (
                dist / "stash" / RULES_DIR / f"{rule_id}.list"
            ).read_text().splitlines() if line and not line.startswith("#")
        )
        audit = entry.get("redundancy_audit", {})
        audit_sum = sum(
            audit.get(key, -1)
            for key in (
                "within_parent_suffix_candidates",
                "previous_ruleset_exact_candidates",
                "previous_ruleset_parent_suffix_candidates",
            )
        )
        if (entry.get("rules") != rule_count
                or entry.get("exact_duplicates_removed", -1) < 0
                or audit.get("total_candidates") != audit_sum):
            raise ValidationError(f"Invalid single-tier counts for {rule_id}")
        declared_components = entries_by_id[rule_id].get("components")
        if declared_components:
            meta_components = entry.get("components")
            expected_comp_ids = [comp["id"] for comp in declared_components]
            if (
                not isinstance(meta_components, list)
                or [item.get("id") for item in meta_components] != expected_comp_ids
                or any(
                    not isinstance(item.get("rules"), int)
                    or item["rules"] < 0
                    or not isinstance(item.get("exact_duplicates_removed"), int)
                    or item["exact_duplicates_removed"] < 0
                    for item in meta_components
                )
            ):
                raise ValidationError(f"Invalid component metadata for {rule_id}")
        elif "components" in entry:
            raise ValidationError(f"Unexpected component metadata for {rule_id}")
    if (window.get("source", {}).get("id") != "cn_ip_primary"
            or window.get("window") != {
                "snapshot_days": 5,
                "minimum_presence_days": 3,
                "selection": "latest commit for each distinct UTC date",
            }
            or len(snapshots) > 32
            or len({snapshot.get("date") for snapshot in snapshots}) != len(snapshots)
            or primary_metadata.get("snapshot_dates") != [item.get("date") for item in snapshots]
            or window_output.get("sha256") != primary_metadata.get("sha256")
            or window_output.get("sha256") != published_digest
            or window_output.get("coverage") != coverage_stats(published_rules)
            or primary_metadata.get("window_report") != "cn-ip-window.json"
            or not recovery_valid):
        raise ValidationError("Invalid CN IP stable-window report")
    cn_metadata = next(entry for entry in metadata["rulesets"] if entry["id"] == "cn-ip")
    for version, kind in ((4, "ipcidr"), (6, "ipcidr6")):
        family = comparison.get("families", {}).get(f"ipv{version}", {})
        if not family.get("primary_rule_count") or family["primary_rule_count"] != cn_metadata["kinds"].get(kind):
            raise ValidationError(f"CN IPv{version} rules differ from the comparison report")
        expected_reference = version == 4 and comparison.get("status") != "unavailable"
        if family.get("reference_available") is not expected_reference:
            raise ValidationError(f"Invalid CN IPv{version} reference availability")

    _validate_integrations(root, config, raw_base=raw_base)


def _validate_integrations(
    root: Path,
    config: dict[str, Any],
    *,
    raw_base: str,
) -> None:
    dist = root / "dist"
    policies = config["policies"]
    exclude_json = json.dumps(policies["exclude_pattern"], ensure_ascii=False)
    region_pattern_jsons = [
        json.dumps(region["pattern"], ensure_ascii=False)
        for region in policies["regions"]
    ]

    for filename in SUB_STORE_SCRIPT_FILENAMES:
        path = dist / SUB_STORE_DIR / filename
        if not path.is_file() or path.stat().st_size == 0:
            raise ValidationError(f"Missing or empty Sub-Store integration script: {path}")
        text = path.read_text(encoding="utf-8")
        if not text.startswith(GENERATED_JS_HEADER):
            raise ValidationError(f"Sub-Store script missing generated header: {path}")
        if "async function operator(input)" not in text:
            raise ValidationError(f"Sub-Store script missing async operator entry: {path}")
        if exclude_json not in text:
            raise ValidationError(f"Sub-Store script out of sync with exclude_pattern: {path}")
        for pattern_json in region_pattern_jsons:
            if pattern_json not in text:
                raise ValidationError(f"Sub-Store script out of sync with region regex: {path}")

    override_path = dist / MIHOMO_INTEGRATION_DIR / MIHOMO_OVERRIDE_FILENAME
    if not override_path.is_file() or override_path.stat().st_size == 0:
        raise ValidationError(f"Missing or empty Mihomo override script: {override_path}")
    override_text = override_path.read_text(encoding="utf-8")
    if not override_text.startswith(GENERATED_JS_HEADER):
        raise ValidationError(f"Mihomo override script missing generated header: {override_path}")
    if "function main(config," not in override_text:
        raise ValidationError(f"Mihomo override script missing main(config) entry: {override_path}")
    if exclude_json not in override_text:
        raise ValidationError("Mihomo override script out of sync with exclude_pattern")
    for pattern_json in region_pattern_jsons:
        if pattern_json not in override_text:
            raise ValidationError("Mihomo override script out of sync with region regex")
    if f"{raw_base}/dist/{SHARED_MIHOMO_DIR}/{RULES_DIR}/" not in override_text:
        raise ValidationError("Mihomo override script must reference shared .mrs rule URLs")
    if f"{raw_base}/assets/icons/" not in override_text:
        raise ValidationError("Mihomo override script must reference self-hosted icons")
    if SUBSCRIPTION_PLACEHOLDER in override_text:
        raise ValidationError("Mihomo override script must not embed subscription placeholders")


def validate_mirror_profiles(
    root: Path,
    config: dict[str, Any],
    *,
    mirror_raw_base: str,
    mirror_dir: str = "dist-cn",
) -> None:
    """Validate profile-only CDN mirror outputs under root/<mirror_dir>."""

    cleaned_base = mirror_raw_base.rstrip("/")
    mirror_root = root / mirror_dir
    if not mirror_root.is_dir():
        raise ValidationError(f"Missing mirror directory: {mirror_root}")

    expected_rule_ids = _active_rule_ids(root, config["rulesets"]["rulesets"])
    for target, filename in CONFIG_FILENAMES.items():
        path = mirror_root / target / filename
        if not path.is_file():
            raise ValidationError(f"Missing mirror profile: {path}")
        text = path.read_text(encoding="utf-8")
        if "raw.githubusercontent.com" in text:
            raise ValidationError(f"Mirror profile {path} must not reference raw.githubusercontent.com")
        if cleaned_base not in text:
            raise ValidationError(f"Mirror profile {path} must reference {cleaned_base}")
        for compat in CONFIG_COMPAT_FILENAMES.get(target, ()):
            compat_path = mirror_root / target / compat
            if not compat_path.is_file():
                raise ValidationError(f"Missing mirror compatibility profile: {compat_path}")
            if compat_path.read_text(encoding="utf-8") != text:
                raise ValidationError(f"Mirror compatibility profile {compat_path} differs from {path}")

    shadowrocket_text = (
        mirror_root / "shadowrocket" / CONFIG_FILENAMES["shadowrocket"]
    ).read_text(encoding="utf-8")
    expected_update = f"update-url = {cleaned_base}/{mirror_dir}/shadowrocket/{CONFIG_FILENAMES['shadowrocket']}"
    if expected_update not in shadowrocket_text:
        raise ValidationError("Shadowrocket mirror update-url must point to the mirror profile")

    sing_box_data = json.loads(
        (mirror_root / "sing-box" / CONFIG_FILENAMES["sing-box"]).read_text(encoding="utf-8")
    )
    expected_srs_urls = [
        f"{cleaned_base}/dist/sing-box/{RULES_DIR}/{rule_id}.srs"
        for rule_id in expected_rule_ids
    ]
    actual_srs_urls = [item.get("url") for item in sing_box_data.get("route", {}).get("rule_set", [])]
    if actual_srs_urls != expected_srs_urls:
        raise ValidationError("sing-box mirror profile rule_set URLs do not match mirror_raw_base")

    mirror_override = mirror_root / MIHOMO_INTEGRATION_DIR / MIHOMO_OVERRIDE_FILENAME
    if not mirror_override.is_file() or mirror_override.stat().st_size == 0:
        raise ValidationError(f"Missing mirror Mihomo override script: {mirror_override}")
    mirror_override_text = mirror_override.read_text(encoding="utf-8")
    if "raw.githubusercontent.com" in mirror_override_text:
        raise ValidationError(
            f"Mirror Mihomo override {mirror_override} must not reference raw.githubusercontent.com"
        )
    if f"{cleaned_base}/dist/{SHARED_MIHOMO_DIR}/{RULES_DIR}/" not in mirror_override_text:
        raise ValidationError(
            f"Mirror Mihomo override {mirror_override} must reference {cleaned_base}"
        )
    if f"{cleaned_base}/assets/icons/" not in mirror_override_text:
        raise ValidationError(
            f"Mirror Mihomo override {mirror_override} must reference mirrored icons"
        )
