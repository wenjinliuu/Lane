# Lane 维护指南

本文面向项目维护者和代码代理。用户入口、下载地址和基础用法只放在根目录 README；
历史排查过程与实现细节不得重新堆回项目首页。

## 权威来源

声明式配置是策略语义的权威来源：

- `config/project.yaml`：仓库地址、测试地址和更新间隔
- `config/policies.yaml`：服务组、地区组、筛选表达式与非节点排除正则（`exclude_pattern`）
- `config/rulesets.yaml`：规则来源、策略和首匹配顺序
- `config/sources.yaml`：上游数据、许可和校验角色
- `config/icons.yaml`：自托管图标映射
- `rules/custom/`：Lane 自行维护的最小补充规则（含 `ai.list`、`brokerage-domain.list`、`brokerage-ip.list`、`crypto.list`、`lan.list`、`schwab.list` 等）

`src/proxyrules/` 负责解析、编译、二进制转换（`.mrs` / `.srs`）与校验；`dist/` 是生成产物，不是独立编辑源。
修改策略时必须同步生成器、验证器、测试、文档和全部受影响产物。

## 构建流程

1. 从 `v2fly/domain-list-community` 解析域名分类及其 `include`、属性和归属关系。
2. 合并声明的自定义规则和文本 / CIDR 数据源。
3. 按“规则类型 + 规范值”删除同一逻辑规则集内的精确重复。
4. 保留父后缀覆盖和跨规则集覆盖候选，只在 `dist/metadata.json` 中报告。
5. 生成共享 Mihomo/Stash 拆分载荷，并调用 `mihomo convert-ruleset` 编译 `dist/mihomo/rules/*-{domain,ipcidr}.mrs`。
6. 生成 sing-box `version: 2` JSON 规则源，并调用 `sing-box rule-set compile` 编译 `dist/sing-box/rules/*.srs`。
7. 将同一逻辑规则转换为九个客户端的原生格式并写入 `dist/<client>/rules/`（保留 Stash/FlClash/Clash Verge Rev 旧 `.list` 与 Loon `.list` 兼容路径）。
8. 生成九端主配置、配套生态脚本（`dist/integrations/` 与镜像版 `dist-cn/integrations/mihomo/lane-override.js`）、元数据（schema 4）、转换报告（schema 4）和 CN-IP 校验报告。

## 规则来源

- 域名主源：`v2fly/domain-list-community`
- Telegram IP：Telegram 官方 CIDR
- 中国 IPv4/IPv6：`gaoyifan/china-operator-ip`（纯 BGP `china.txt` / `china6.txt`）的 3-of-5 稳定窗口
- 中国 IPv4 独立对照：`misakaio/chnroutes2`，只验证，不并入规则
- AppleCN：`felixonmars/dnsmasq-china-list` 的 Apple 数据与 v2fly `apple@cn`
- 图标：仓库内自托管原创 iOS 26 液态玻璃图标（`assets/icons/lane/`，17 枚启用 + 5 枚归档备用，MIT 许可）

GoogleCN 不得恢复。DNS 加速名单不等于网络直连可达；Google 流量统一交给 Google 策略组。
AppleCN 保留，因为其大陆 CDN 例外具有独立路由意义。

## 不可破坏的规则顺序

整体采用首匹配：

1. LAN 与用户自定义规则
2. AppleCN 与各业务服务规则（含合并后的 `streaming`、`proxy-services` 与 `google`）
3. Brokerage IP
4. China 域名
5. 完整的 `geolocation-!cn` / General Proxy
6. CN IP
7. 客户端 `GEOIP,CN`（Loon 与 Quantumult X 均通过末位远程 `cn-region` 规则承载；sing-box 由 `cn-ip.srs` 前置 `action: resolve` 承担）
8. Final

关键原因：

- `proxy-services` 必须位于 `google`、`microsoft`、`apple` 与 `china` 之前，保留原 `developer` 优先于大厂组、`social`/`developer` 的 `.cn` 条目不回落 `china` 的首匹配语义，并启用 `no_resolve: true` 确保其内 `telegram-ip` CIDR 不触发普通域名解析。
- Brokerage IP 必须位于 China / CN IP 之前；真机交易测试已证明顺序反转会使富途交易失败。
- China 必须位于 General Proxy 之前，让已知中国域名优先直连。
- General Proxy 必须位于 CN IP 之前，保护已知境外域名不被临时解析到的中国 IP 误判。
- CN IP 不得加 `no-resolve`；否则域名请求会跳过 Lane 的 CN-IP 快照。
- Loon 与 Quantumult X 的本地规则优先级均高于远程规则，因此 `GEOIP,CN` 必须放在末位远程规则 `cn-region` 中，本地规则段只保留 `FINAL,Final` / `final,Final`。

## 业务范围与声明式分类合并

- **可见策略组（精简后）**：主入口统一为单层混合 `Proxy`（Stash 5.1+、Loon、Surge、FlClash、Clash Verge Rev、sing-box 均为 16 组，QX 为 `代理选择` 16 组，Shadowrocket 为首页内置 `PROXY` 15 组；仅 Egern 因单源加载下全组 `flatten` 限制暂保留顶部独立 `我的节点` 共 17 组）；地区仅保留 US/JP/HK/TW/SG 5 个 `Auto`（Surge 为 `Auto Smart`），移除 5 个 `XX Manual`；业务组 10 个（`AI`、`Brokerage`、`Crypto`、`TikTok`、`Streaming`、`Gaming`、`Google`、`Microsoft`、`Apple`、`Final`），每组固定 7 个选项（`Proxy`、`DIRECT` + 5 个地区自动组）。
- **`components` 声明式合并（源码保分类、远端零碎片）**：已合并的分类不在 `dist/` 发布独立规则文件，但在 `config/rulesets.yaml` 以 `components` 子项独立维护并在 `dist/metadata.json` 记录各子分类规则数；原 `rules/custom/emby.list` 与同批次生成的 5 枚备用图标（`assets/icons/lane/{YouTube,Emby,Telegram,Social,Developer}.png`）均保留在仓库中。日后如需将任一分类拆回独立策略组，只需把对应 `component` 提为顶层 ruleset，并在 `config/policies.yaml` 与 `config/icons.yaml` 重新登记即可。
  - `streaming`：`emby` + `streaming-core`（Netflix、Disney、HBO/Max、Prime Video、Hulu、Spotify、Twitch、Apple TV+、Apple Music、Bahamut、DAZN、Niconico、Abema、TVer、Viu、myTV SUPER、SoundCloud、Tidal）。
  - `proxy-services`（策略 `Proxy`，`no_resolve: true`）：`telegram` + `social` + `developer` + `telegram-ip`（Telegram 官方 14 条双栈 CIDR，与 `lan` / `brokerage-ip` / `cn-ip` 零重叠）。
  - `google`：`youtube` + `google-core`（178 条 `youtube` 与 `google` 精确去重，但保留 `youtube` 子项便于拆回）。
- AI：`v2fly` `category-ai-!cn` + `rules/custom/ai.list`（仅补充 `v2fly` 尚未覆盖的 `suno.com`、`v0.dev`、`lovable.dev`、`bolt.new`）。
- Brokerage：Futu / Moomoo 使用上游、补充域名和 63 个 CIDR；Tiger 仅保留
  `skytigris.cn`；Longbridge 仅保留 `geotest.lbkrs.com`；Schwab 例外保留独立规则文件并路由到 Brokerage。
- Crypto：仅 Binance、OKX、Bybit、Bitget。
- 不内置广告拦截、业务 Reject、脚本、重写或 MitM。

## 客户端约束

### Stash（≥ 5.1）

- `Proxy` 直接利用 Stash 5.1+ 的混合成员组装能力：显式 `proxies` 保留五个地区原生 `smart` 自动组在前，`include-all: true` 追加全部代理集节点，`exclude-filter` 排除机场信息条目；不再生成单独的 `我的节点`。
- 地区自动组升级为 Stash 5.1+ 原生 `type: smart`（不写 `url-test` 的 `interval` / `tolerance` / `lazy`）并配 `exclude-filter`。
- 主配置引用共享 `dist/mihomo/rules/` 的 `format: mrs`（`domain` / `ipcidr`）与 `format: text`（`classical`）；`dist/stash/rules/` 继续保留传统 `.list` 审计与兼容文件。
- `dns.fake-ip-filter` 统一使用 `+.` 多级通配语义。

### Loon（≥ 3.5.3 / Build 1008+）

- `我的节点` 是无图标的 Remote Filter，使用官方支持的负向前瞻正则过滤机场信息节点。
- 使用官方现行 `ip-mode = v4-only`、`ipv6-vif = off`、`dns-server = system`、`sni-sniffing = true`、`skip-proxy`、`interface-mode = auto`；不要恢复 `ipv6 = false` 或非标准的 `ip-mode = ipv4-only`。
- 经人工核验的 11 条非 `proxy` 核心正则规则通过 `VERIFIED_WILDCARD_FALLBACKS` 转为 `DOMAIN-WILDCARD`；其余未核验正则继续省略。
- 完整配置以 `Lane_loon.lcf` 为主入口，远程规则引用 `.lsr`，并同步发布字节一致的 `Lane_loon.conf` 与 `.list` 兼容文件。
- `GEOIP,CN` 必须由末位远程 `cn-region.lsr` 承载；本地 `[Rule]` 只保留 `FINAL,Final`。

### Surge（≥ 5 / 6）

- 订阅先进入隐藏的 `Subscription1`，再经隐藏节点池 `我的节点`（`hidden=true`、无图标）统一聚合多订阅和本地节点并通过无引号 `policy-regex-filter` 过滤信息条目。
- `Proxy` 直接混排五个 `XX Auto Smart` 与 `include-other-group=我的节点` 过滤后的全部真实单节点（添加多订阅仍只需修改 `我的节点` 一处）。
- 启用 `exclude-simple-hostnames = true` 弥补 Surge 不支持单标签主机名正则的空白；`policy-regex-filter` 不加引号；`tun-excluded-routes` 只写 IPv4；不写 `[MITM]`。

### Quantumult X

- `代理选择` 替代保留名 `Proxy`，并通过负向前瞻 `server-tag-regex` 排除信息节点；不生成重复的 `我的节点`。
- `[server_remote]` 保持为空，保留官方顺序的 12 个完整模块骨架，未使用的模块必须为空。
- 经核验的 11 条非 `proxy` 正则转为原生 `host-wildcard`。
- `geoip,cn,direct` 必须放在末位远程 `[filter_remote]` 的 `cn-region.list` 中（紧跟 `cn-ip.list`）；`[filter_local]` 只保留 `final,Final`，避免本地规则抢先截胡远程 `brokerage-ip` 与 `cn-ip`。

### Egern（2026+）

- 订阅只在 `我的节点.urls` 加载一次，并配 `filter` 过滤信息节点；地区组从该组 `flatten` 后筛选。
- 地区自动组升级为 Egern 原生 `smart` 类型（不写 `auto_test` 的 `interval` / `tolerance` / `timeout`）。
- `dns` 使用当前官方 `domain_wildcard`（不再使用已弃用的 `wildcard`）与 `proxy_nameservers`。

### Shadowrocket

- 不生成 `我的节点` 或 `Proxy` 基础组；服务组使用 App 内置 `PROXY`，不输出策略组图标。
- 地区 `url-test` 组通过负向前瞻 `policy-regex-filter` 排除信息节点。

### FlClash（Android）与 Clash Verge Rev（Windows / macOS / Linux）

- 输出原生 Mihomo YAML，Clash Verge Rev 三桌面系统共用同一份 YAML。
- 主配置使用共享 `dist/mihomo/rules/` 的 `format: mrs`（`domain` / `ipcidr`）与 `format: text`（`classical`），同时在各自 `rules/` 目录保留传统 `.list` 兼容文件。
- `Proxy` 与地区组均使用 `include-all-providers` + 原生 `exclude-filter`（`Proxy` 先列五个地区 Auto 再展开全部过滤后真实节点，不再生成独立 `我的节点`；地区组另配纯正向 RE2 `filter`）。
- 启用防污染 DNS（`respect-rules: true`、`cache-algorithm: arc`、`proxy-server-nameserver`、`direct-nameserver`、`nameserver`、`fallback`、`fallback-filter`、`+.` `fake-ip-filter`）、`sniffer`（HTTP/TLS/QUIC）与 `geo-auto-update`。
- 兼容依据：`concord-net/FlClash`、`clash-verge-rev/clash-verge-rev` 与 `wiki.metacubex.one`，CI 使用真实 `mihomo -t` 干跑校验。

### sing-box（≥ 1.12 / 1.14）

- 在 `dist/sing-box/rules/` 发布 `version: 2` 无头 JSON 规则源与 `sing-box rule-set compile` 编译的 `.srs` 二进制文件。
- `dist/sing-box/Lane_sing_box.json` 提供通过真实 `sing-box check` 零警告校验的参考配置：不输出已弃用的 `independent_cache`，仅在 `cn-ip` 之前执行 `{"action": "resolve", "strategy": "ipv4_only"}`，确保前置 IP 规则默认 `no-resolve`。

## 节点过滤与图标

- 地区只保留 US、JP、HK、TW、SG，规则正向项保持国旗、中文全称、英文全称与带边界代码（新加坡含 `狮`/`獅`）。
- 信息节点过滤统一声明在 `config/policies.yaml` 的 `exclude_pattern`（不含逗号，确保 Surge 无引号语法安全）：Mihomo（FlClash / Clash Verge Rev）与 Stash（5.1+）使用原生 `exclude-filter`（Go RE2 安全）；Loon / Surge / Egern / QX / Shadowrocket 使用负向前瞻 `(?!...)`。
- 策略图标统一自托管于 `assets/icons/lane/`（原创 `144×144` RGBA Apple 连续圆角液态玻璃 PNG，随仓库采用 MIT 许可；`TW Auto` 继续映射 `China.png`；原 `third-party/qure/` 已移除）。

## CN-IP 无人值守更新与告警

- 主源为 `gaoyifan/china-operator-ip` `ip-lists` 分支的纯 BGP `china.txt` / `china6.txt`（2026-12-06 已随上游 PR #68 完成纯 BGP 双栈基线迁移）。
- 常规 3-of-5 共识，超过 `breaker_percent: 1` 触发 7 日逐地址自动确认；单日截断下限仍为 `minimum_coverage_ratio: 0.5`，超时上限 `maximum_snapshot_age_days: 3`。
- `.github/workflows/update.yml` 内置健康守望：任一地址族连续 `retained` ≥ 3 个无效快照、过期或出现 ≥ 10% 大幅口径变动时，自动创建/更新 `[CN-IP Alert]` GitHub Issue，并在恢复 `updated` 后自动关闭。
- 仅在经人工核验确认上游发生永久口径变更时，才可由维护者显式执行 `lane build --refresh --reset-cn-ip-baseline` 重建基线，严禁在无人值守定时任务中使用该参数。

## 发布分支、国内镜像与工具链巡检

- **产物分支解耦**：每日定时更新与源码变更触发的构建产物（`dist/` + 国内加速版 `dist-cn/` + `assets/`）以单提交 orphan 分支形式发布至 `release`，彻底避免每日规则提交污染 `main` 历史或造成 `.git` 膨胀。`python -m proxyrules.release --synced-at now` 根据 `dist/metadata.json` 与 `dist/cn-ip-window.json` 生成 `release/README.md`、浅色/深色简体中文状态卡片（`assets/status-card-{light,dark}.svg`）及版本化提交说明；每次运行成功都会刷新精确到分钟的北京时间心跳（单提交 orphan 分支不累积历史）。
- **向后兼容**：`main/dist/` 作为冻结兼容基线与 CI 静态校验样本保留（仅随源码/配置改动手工更新，不再由每日 bot 提交），原有 `main/dist/...` 链接不会 404。
- **Sub-Store 与 Mihomo 覆写同源构建**：`src/proxyrules/integrations.py` 直接读取 `config/policies.yaml`、图标与编译规则集，自动生成 `dist/integrations/sub-store/{lane-singbox,lane-mihomo,lane-profile}.js` 与双镜像版 `{dist,dist-cn}/integrations/mihomo/lane-override.js`，随 `dist/`、`dist-cn/` 一并发布至 `release` 分支；生成的九端主配置仍严格保持纯净，不包含任何脚本或重写。`tests/test_integrations.py` 通过 Node.js 沙箱与真实 `sing-box check`、`mihomo -t` 回归验证全部脚本行为。
- **CN-IP 基线衔接**：`update.yml` 每次运行前会先从 `origin/release` 还原上一版 `dist/`（含 `cn-ip-window.json`、`stash/rules/cn-ip.list`、`metadata.json`）与 `dist-cn/`，确保 7 日确认窗连续、未变更文件不抖动时间戳。
- **可观测与失败兜底**：根 `README.md` 顶部通过 `<picture>` 引入 `release` 分支的明暗双主题简体中文状态卡片 SVG（并附 Actions 运行记录与 CN-IP 报告直达链接）；`update.yml` 末步内置失败/恢复守望（`if: success() || failure()`），工作流任一步骤失败时自动开/更新 `[Update Failed]` Issue（附失败步骤与日志尾部），恢复成功后自动关闭。
- **工具链自动巡检**：`.github/dependabot.yml` 每周检查 GitHub Actions 与 Python 依赖更新；`.github/workflows/check-compilers.yml` 每周检查 `MetaCubeX/mihomo` 与 `SagerNet/sing-box` 稳定版发布并在发现新版或配置漂移时自动开/关 `[Toolchain]` Issue。

## 验证命令

需要 Python 3.11+、Git、`mihomo` 与 `sing-box` 二进制：

```bash
python -m pip install -e '.[dev]'
lane build --refresh --mirror-raw-base https://fastly.jsdelivr.net/gh/wenjinliuu/Lane@release --mirror-dir dist-cn
python -m pytest
lane check --mirror-raw-base https://fastly.jsdelivr.net/gh/wenjinliuu/Lane@release --mirror-dir dist-cn
sing-box check -c dist/sing-box/Lane_sing_box.json
sing-box check -c dist-cn/sing-box/Lane_sing_box.json
```

提交前必须确保全部生成物（含 `.mrs` / `.srs`）与源一致、`pytest`（含真实内核校验）与 `lane check` 全绿，并检查 `git diff --check`。

## 历史记录

`docs/AUDIT-UPGRADE-2026-12-06.md`、`docs/CN-IP-RECOVERY-2026-10-20.md`、`docs/DECISIONS-*.md`、`docs/BROKERAGE-UPSTREAM-AUDIT-2026-08-31.md` 和 `docs/SURGE-MITM-HANDOFF-2026-09-01.md` 保存历次审计与演进依据；如发生冲突，以当前 `config/`、生成器、测试和本文为准。
