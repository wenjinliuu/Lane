from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .model import Rule
from .text_sources import parse_text_source, text_source_ids
from .v2fly import DomainListRepository, parse_custom_file


@dataclass(frozen=True)
class CompiledComponent:
    id: str
    title: str
    rules: int
    exact_duplicates_removed: int = 0


@dataclass(frozen=True)
class CompiledRuleset:
    id: str
    title: str
    policy: str
    rules: tuple[Rule, ...]
    no_resolve: bool = False
    source_notices: tuple[str, ...] = ()
    exact_duplicates_removed: int = 0
    components: tuple[CompiledComponent, ...] = ()


@dataclass(frozen=True)
class RedundancyAudit:
    """Potential routing redundancies reported without changing rule payloads."""

    within_parent_suffix: int = 0
    previous_exact: int = 0
    previous_parent_suffix: int = 0

    @property
    def total(self) -> int:
        return (
            self.within_parent_suffix
            + self.previous_exact
            + self.previous_parent_suffix
        )


def _deduplicate(rules: list[Rule]) -> tuple[Rule, ...]:
    by_routing_key: dict[tuple[str, str], Rule] = {}
    for rule in rules:
        by_routing_key.setdefault(rule.routing_key, rule)
    return tuple(sorted(by_routing_key.values(), key=lambda rule: rule.sort_key))


def _semantic_key(rule: Rule) -> tuple[str, str]:
    value = rule.value.lower().rstrip(".") if rule.kind in {"full", "domain"} else rule.value
    return rule.kind, value


def _domain_suffixes(value: str, *, proper: bool = False) -> tuple[str, ...]:
    labels = value.lower().rstrip(".").split(".")
    start = 1 if proper else 0
    return tuple(".".join(labels[index:]) for index in range(start, len(labels)))


def _covered_by_suffix(rule: Rule, suffixes: set[str], *, same_ruleset: bool) -> bool:
    if rule.kind == "full":
        candidates = _domain_suffixes(rule.value)
    elif rule.kind == "domain":
        # A suffix rule must not remove itself. Exact duplicates were already
        # removed by _deduplicate; only a proper parent is relevant here.
        candidates = _domain_suffixes(rule.value, proper=same_ruleset)
    else:
        return False
    return any(candidate in suffixes for candidate in candidates)


def audit_rule_redundancy(
    rulesets: list[CompiledRuleset],
) -> dict[str, RedundancyAudit]:
    """Report potential redundancies while preserving every compiled rule.

    The audit mirrors the relationships that the former profile-residual pass
    attempted to remove, but never mutates a ruleset. Parent-suffix coverage is
    deliberately labelled as a candidate because apex and single-label suffix
    semantics are not documented equally across all eight clients. Keyword,
    regular-expression and IP containment are not inferred.
    """

    output: dict[str, RedundancyAudit] = {}
    prior_exact: set[tuple[str, str]] = set()
    prior_suffixes: set[str] = set()
    for ruleset in rulesets:
        own_suffixes = {
            rule.value.lower().rstrip(".")
            for rule in ruleset.rules
            if rule.kind == "domain"
        }
        semantic = tuple(
            rule
            for rule in ruleset.rules
            if not _covered_by_suffix(rule, own_suffixes, same_ruleset=True)
        )
        previous_exact = sum(
            1
            for rule in semantic
            if rule.kind not in {"ipcidr", "ipcidr6"}
            and _semantic_key(rule) in prior_exact
        )
        previous_parent_suffix = sum(
            1
            for rule in semantic
            if rule.kind not in {"ipcidr", "ipcidr6"}
            and _semantic_key(rule) not in prior_exact
            and _covered_by_suffix(rule, prior_suffixes, same_ruleset=False)
        )
        output[ruleset.id] = RedundancyAudit(
            within_parent_suffix=len(ruleset.rules) - len(semantic),
            previous_exact=previous_exact,
            previous_parent_suffix=previous_parent_suffix,
        )
        # For audit classification only, a child covered within an earlier set
        # does not need to become an additional cross-set coverage source.
        prior_exact.update(_semantic_key(rule) for rule in semantic)
        prior_suffixes.update(
            rule.value.lower().rstrip(".")
            for rule in semantic
            if rule.kind == "domain"
        )
    return output


def _collect_entry_rules(
    root: Path,
    entry: dict[str, Any],
    repository: DomainListRepository,
    text_sources: dict[str, str],
    source_specs: dict[str, dict[str, Any]] | None = None,
) -> tuple[list[Rule], list[str]]:
    rules: list[Rule] = []
    notices: list[str] = []
    required_attributes = frozenset(entry.get("v2fly_require", []))
    for name in entry.get("v2fly", []):
        resolved = repository.resolve(name)
        if required_attributes:
            resolved = tuple(
                rule
                for rule in resolved
                if required_attributes.issubset(rule.attributes)
            )
        rules.extend(resolved)
    if custom := entry.get("custom"):
        rules.extend(parse_custom_file(root / custom))
    for source_id in text_source_ids(entry):
        if source_id not in text_sources:
            raise ValueError(f"Missing text source {source_id}")
        spec = (source_specs or {}).get(source_id, {})
        if spec.get("role") == "validation-only":
            raise ValueError(f"Validation-only source {source_id} cannot be routed")
        if spec.get("role") == "full-only":
            raise ValueError(f"Full-only source {source_id} is not publishable")
        rules.extend(parse_text_source(text_sources[source_id], source_id, spec))
        if license_name := spec.get("license"):
            for line in (f"Source: {spec['url']}", f"License: {license_name}"):
                if line not in notices:
                    notices.append(line)
    return rules, notices


def compile_rulesets(
    root: Path,
    entries: list[dict[str, Any]],
    repository: DomainListRepository,
    text_sources: dict[str, str],
    source_specs: dict[str, dict[str, Any]] | None = None,
) -> list[CompiledRuleset]:
    output: list[CompiledRuleset] = []
    for entry in entries:
        rules: list[Rule] = []
        notices: list[str] = []
        compiled_components: list[CompiledComponent] = []
        raw_components = entry.get("components")
        if raw_components:
            for component in raw_components:
                comp_rules, comp_notices = _collect_entry_rules(
                    root, component, repository, text_sources, source_specs
                )
                comp_dedup = _deduplicate(comp_rules)
                compiled_components.append(
                    CompiledComponent(
                        id=component["id"],
                        title=component["title"],
                        rules=len(comp_dedup),
                        exact_duplicates_removed=len(comp_rules) - len(comp_dedup),
                    )
                )
                rules.extend(comp_rules)
                for line in comp_notices:
                    if line not in notices:
                        notices.append(line)
        else:
            rules, notices = _collect_entry_rules(
                root, entry, repository, text_sources, source_specs
            )
        if notices:
            notices.append(
                "Adapted by Lane: extraction, normalization, deduplication and client format conversion."
            )
        compiled_rules = _deduplicate(rules)
        if entry.get("omit_if_empty") and not compiled_rules:
            continue
        output.append(
            CompiledRuleset(
                id=entry["id"],
                title=entry["title"],
                policy=entry["policy"],
                rules=compiled_rules,
                no_resolve=bool(entry.get("no_resolve")),
                source_notices=tuple(notices),
                exact_duplicates_removed=len(rules) - len(compiled_rules),
                components=tuple(compiled_components),
            )
        )
    return output
