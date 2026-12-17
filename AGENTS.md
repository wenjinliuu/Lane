# Lane agent instructions

Before changing this repository, read `docs/maintenance.md`. Treat `config/*.yaml`, the generator,
validator, tests, and checked-in `dist/` artifacts as one atomic system.

## Required workflow

1. Change the declarative source or generator; do not patch generated behavior only in `dist/`.
2. Update validation and regression tests for every behavior change.
3. Regenerate all affected client profiles, binary `.mrs`/`.srs` rule-sets, and text compatibility artifacts.
4. Run `python -m pytest`, `lane check`, `sing-box check -c dist/sing-box/Lane_sing_box.json`, and `git diff --check` before committing.
5. Keep the root README short and user-facing. Put implementation rationale in
   `docs/maintenance.md`; keep incident timelines in separate historical documents.

## Hard constraints

- Preserve nine-client routing semantics while using client-native syntax.
- Loon must publish `.lcf`/`.lsr` as preferred artifacts, retain byte-identical `.conf`/`.list`
  compatibility aliases, use `ip-mode = v4-only` + `ipv6-vif = off` + `sni-sniffing = true`, and
  keep `GEOIP,CN` in the final `cn-region` remote rule with local `[Rule]` containing only `FINAL,Final`.
- Quantumult X must use `代理选择`, must not define a custom `Proxy` or redundant `我的节点`, must keep
  app-managed node resources plus the complete 12-section skeleton, and must place `geoip,cn,direct` in
  the final remote `cn-region.list` so `[filter_local]` contains only `final,Final`.
- Preserve the routing order, `exclude_pattern` info-node filtering, and client-specific policy-group
  behavior documented in `docs/maintenance.md`.
- Never add private subscription URLs, credentials, sample live nodes, MitM hosts, certificates,
  remote scripts, or rewrites to generated profiles.
- Shadowrocket uses built-in `PROXY`; Surge, Stash (5.1+), and Egern use native `smart` region groups;
  Stash (5.1+) mixes regional `smart` groups with `include-all` filtered nodes directly in `Proxy`
  using native `exclude-filter` (no standalone `我的节点`); Egern uses `domain_wildcard` DNS
  forwarding and single-load `我的节点` with `flatten`.
- Stash, FlClash, and Clash Verge Rev share compiled `.mrs` binary `domain`/`ipcidr` rule-providers
  (with classical `.list` only for regex sets) under `dist/mihomo/rules/`, while keeping legacy `.list`
  compatibility files under each client directory.
- FlClash and Clash Verge Rev must enable anti-pollution Mihomo DNS (`respect-rules`, `proxy-server-nameserver`,
  `direct-nameserver`, `fallback`, `+.` `fake-ip-filter`) and `sniffer`. Clash Verge Rev publishes one
  portable YAML for Windows, macOS and Linux.
- sing-box must publish `version: 2` headless JSON sources + compiled `.srs` binary rule-sets and a
  `sing-box check` clean `Lane_sing_box.json` (no deprecated `independent_cache`, resolving only before `cn-ip`).
- Keep third-party provenance and license notices when changing upstream data or icons.
- CN-IP uses pure-BGP `gaoyifan/china-operator-ip` (`china.txt` / `china6.txt`). Changes above 1%
  must use per-family seven-date confirmation; `--reset-cn-ip-baseline` is reserved exclusively for
  audited upstream regime shifts, never unattended daily runs.
