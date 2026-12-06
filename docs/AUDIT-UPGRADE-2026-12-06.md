# 2026-12-06 全面审计与 v0.3.0 九端现代化升级

- 审计与实施日期：2026-12-06
- 升级前基线：`main` @ `4c7d61d`（最近人工提交 `eb932de`，`2026-10-20`）
- 目标版本：`0.3.0`（metadata / report schema 4）

## 1. P0 紧急修复

### 1.1 CN-IP 纯 BGP 双栈基线迁移与死锁解除
- **根因**：`gaoyifan/china-operator-ip` 于 `2026-11-29`（PR #68 / Issue #67）将 `china.txt` / `china6.txt` 恢复为纯 BGP 列表以剔除含 GFW DNS 污染黑洞的未宣告 RIR 地址，导致 IPv4 缩减 17.16%、IPv6 缩减 62.63%。Lane 原有基线为含 RIR 版本，触发 `minimum_coverage_ratio: 0.5` 使 IPv6 永久卡死在 `retained`，而 IPv4 将在 7 日确认后自动切纯 BGP 造成双栈裂脑。
- **方案**：
  - 在 `lane build` 新增仅限人工审计口径变更使用的 `--reset-cn-ip-baseline` 开关，完成双栈纯 BGP 3-of-5 共识基线重建（IPv4 4,133 条 / 285,230,845 地址；IPv6 1,286 条 / `2.03×10^33` 地址；`status: updated`）。
  - 在 `.github/workflows/update.yml` 增加 `[CN-IP Alert]` 自动开/关 Issue 守望脚本，杜绝静默绿灯掩盖长期 `retained` 或大幅口径变动。

### 1.2 Quantumult X `geoip,cn` 优先级修复
- **根因**：QX 中 `[filter_local]` 优先级高于 `[filter_remote]`，本地 `geoip,cn,direct` 会抢在远程 `brokerage-ip.list` 与 `cn-ip.list` 之前截胡纯 IP 请求。
- **方案**：参照 Loon 做法，将 `geoip,cn,direct` 发布为末位远程规则 `dist/qx/rules/cn-region.list`（紧跟 `cn-ip.list`），`[filter_local]` 仅保留 `final,Final`。

### 1.3 Mihomo（FlClash / Clash Verge Rev）DNS 防污染与域名嗅探
- **根因**：旧配置仅有国内 DoH `nameserver`，无 `fallback` / `proxy-server-nameserver` / `direct-nameserver` / `sniffer`，且 `fake-ip-filter` 使用了单级 `*.` 而非多级 `+.`。
- **方案**：启用 `respect-rules: true`、`cache-algorithm: arc`、`proxy-server-nameserver`、`direct-nameserver`、`fallback`（Cloudflare/Google DoH）+ `fallback-filter`（GeoIP CN + bogon CIDR）、`+.` `fake-ip-filter`、`sniffer`（HTTP/TLS/QUIC）与 `geo-auto-update`。

## 2. P1 客户端演进与二进制规则集

- **共享 `.mrs` 二进制规则集**：在 `dist/mihomo/rules/` 通过 `mihomo v1.19.34` 编译全部 `domain` / `ipcidr` 规则为 `.mrs`（总量 ~416 KB，相较纯文本缩减 57%～75%），供 **Stash / FlClash / Clash Verge Rev** 三端共用，同时保留各自原 `rules/*.list` 路径确保旧配置零 404。
- **新增第 9 端 `sing-box`（`.srs`）**：在 `dist/sing-box/rules/` 发布 `version: 2` JSON 与 `sing-box v1.14.8` 编译的 `.srs` 二进制规则集，并提供通过 `sing-box check` 零警告校验的 `Lane_sing_box.json`。
- **Stash**：`rule-providers` 切换为共享 `.mrs`；修正 `STASH_REAL_IP_DOMAINS` 为统一 `+.` 语法；核验发现 App Store 正式版当前为 `v5.0.0` 而 `smart` / `exclude-filter` 仍为 `5.1+ Beta`，因此地区自动组保持 `url-test` 并暂缓 `exclude-filter` 以确保正式版开箱兼容。
- **Egern 2026+**：修正 `dns.forward` 已弃用的 `wildcard` 为官方 `domain_wildcard`；补充 `proxy_nameservers` 与 `bypass_tunnel_proxy`；地区自动组升级为原生 `smart`。
- **Loon 3.5+**：修正 `ip-mode = ipv4-only` 为官方标准 `ip-mode = v4-only`；补齐 `ipv6-vif = off`、`dns-server = system`、`sni-sniffing = true`、`interface-mode = auto`、`skip-proxy`、`internet-test-url`。
- **Surge 6**：补齐 `exclude-simple-hostnames = true`、`skip-proxy`、`internet-test-url`。

## 3. P2 规则质量与节点过滤

- **全端机场信息节点过滤**：在 `config/policies.yaml` 声明统一 `exclude_pattern`，Mihomo/Stash 采用原生 `exclude-filter`（Go RE2 安全），Loon/Surge/Egern/QX/Shadowrocket 采用负向前瞻 `(?!...)`。
- **白名单式正则降级挽救**：对 11 条人工核验的非 `proxy` 核心正则（覆盖 AI、Streaming、Gaming、Developer、China），为 Loon（Build 1008+ `DOMAIN-WILDCARD`）与 QX（`host-wildcard`）提供精准通配转换，将两端的忽略规则从 175 条降至 154 条。
- **服务覆盖补齐**：新增 `rules/custom/ai.list`（`suno.com`、`v0.dev`、`lovable.dev`、`bolt.new`）；`Streaming` 增补 v2fly 现成海外/东亚流媒体清单（`bahamut`、`dazn`、`niconico`、`abema`、`tver`、`viu`、`mytvsuper`、`soundcloud`、`tidal`）。
- **国内镜像支持**：新增 `lane build --raw-base` 参数并在 `docs/usage.md` 补充 jsDelivr 加速与双栈启用指南。

## 4. P3 仓库治理与 CI 强化

- CI 接入真实 `mihomo v1.19.34` 与 `sing-box v1.14.8` 二进制校验（`tests/test_kernel_validation.py` + `sing-box check`）。
- 将 `.github/workflows/ci.yml` 与 `.github/workflows/update.yml` 的 `actions/checkout`、`actions/setup-python`、`actions/upload-artifact` 全部升级至原生 Node 24 的 `@v7`，消除 GitHub Actions 的 Node 20 弃用告警。
- 更新 FlClash 链接至 `concord-net/FlClash`，移除未使用配置键（`updates.schedule` / `timezone_note`）、死代码 `coverage_change()` 与陈旧注释，更新 GitHub 仓库简介/Topics 并清理 13 个历史遗留远端分支。

## 5. 文档规范复核与真机冒烟验收清单

截至 `2026-12-06`，服务端自动化已完成 260 项单元/结构测试、`lane check`、真实 `mihomo -t` 与 `sing-box check` 内核校验，并对照各客户端官方文档及 App Store 实发版本完成语法核验：

| 客户端 | App Store 实测版本（2026-12-06） | 本次改动语法核验结论 | 真机冒烟检查项 |
| --- | --- | --- | --- |
| Quantumult X | `v1.9.0` | 官方 `filter.snippet` 确认 `[filter_remote]` 支持 `geoip, cn, direct`；`host-wildcard` 合规；`[filter_local]` 仅剩 `final,Final` | ① 规则资源页确认 `cn-region.list` 正常拉取无报错；② 访问富途 IP 或纯 IP 请求（如 `1.14.242.1`）确认命中 `Brokerage` / `cn-ip.list` 而非被提前截胡 |
| Loon | `v3.5.3`（Build 1008+） | 官方文档确认 `DOMAIN-WILDCARD`（Build 1008+）、`ip-mode = v4-only`、`ipv6-vif = off`、`sni-sniffing = true` 与负向前瞻 `^(?!...)` 合规 | ① 导入 `Lane_loon.lcf` 无解析报错；② 节点列表确认“剩余流量/到期/官网”等公告条已被过滤；③ 查看 `ai.lsr` / `streaming.lsr` 中 `DOMAIN-WILDCARD` 规则正常加载 |
| Egern | `v2.21.0` | 官方文档确认 `smart` + `flatten: true` + `filter`、`dns.forward[].domain_wildcard`、`dns.proxy_nameservers`、`bypass_tunnel_proxy` 全部合规 | ① 导入 `Lane_egern.yaml` 无 schema 告警；② 填入订阅后确认 `US/JP/HK/TW/SG Auto` 均展示 `smart` 且已滤除信息节点；③ 局域网地址直连正常、国内外网站解析无回环 |
| Stash | `v5.0.0`（正式版） | `stash.wiki` 确认 `format: mrs`（`domain`/`ipcidr`）、`classical` `DOMAIN-REGEX`、单正则 `filter`、`url-test` 全部兼容正式版；已回退 5.1 Beta 专属的 `smart` 与 `exclude-filter` | ① 导入 `Lane_stash.yaml` 确认 5.0 正式版无解析报错；② 规则集页确认 `.mrs` 正常拉取、地区 `url-test` 组测速切换正常 |

## 6. 后续运维与发布架构升级（同日完成）

- **工具链自动化巡检**：新增 `.github/dependabot.yml`（每周检查 Actions 与 Python 依赖）及 `.github/workflows/check-compilers.yml`（每周核对 `mihomo` / `sing-box` 稳定版发布并自动开/关 `[Toolchain]` Issue）。
- **上游反哺减负**：已向 `v2fly/domain-list-community` 提交 [PR #4373](https://github.com/v2fly/domain-list-community/pull/4373) 补充 `Lovable`（`lovable.dev`/`lovable.app`）、`Suno`（`suno.com`/`suno.ai`）、`v0`（`v0.dev`/`v0.app`）和 `bolt.new`，同时补齐本地 `rules/custom/ai.list` 跳转域名待上游合入后清理。
- **国内加速入口与 `release` 分支解耦**：将 `config/project.yaml` 指向独立单提交 orphan 产物分支 `release`；新增 `lane build --mirror-raw-base` / `dist-cn/` 输出开箱即用的 `fastly.jsdelivr.net/gh/wenjinliuu/Lane@release` 国内加速配置；`update.yml` 改为从 `origin/release` 衔接 CN-IP 基线并仅向 `release` 推送每日产物，彻底停止每日 bot 向 `main` 提交，`main/dist/` 保留冻结兼容快照确保旧链接零 404。
