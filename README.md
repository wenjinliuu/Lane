# Lane

[![Update upstream rules](https://github.com/wenjinliuu/Lane/actions/workflows/update.yml/badge.svg?branch=main)](https://github.com/wenjinliuu/Lane/actions/workflows/update.yml)
[![Rules updated](https://img.shields.io/github/last-commit/wenjinliuu/Lane/release?label=rules%20updated)](https://github.com/wenjinliuu/Lane/tree/release)
[![CN-IP status](https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fraw.githubusercontent.com%2Fwenjinliuu%2FLane%2Frelease%2Fdist%2Fcn-ip-window.json&query=%24.status&label=CN-IP)](https://github.com/wenjinliuu/Lane/blob/release/dist/cn-ip-window.json)
[![CN-IP snapshot](https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fraw.githubusercontent.com%2Fwenjinliuu%2FLane%2Frelease%2Fdist%2Fcn-ip-window.json&query=%24.snapshots%5B0%5D.date&label=CN-IP%20snapshot)](https://github.com/wenjinliuu/Lane/blob/release/dist/cn-ip-window.json)

一套跨客户端的声明式代理分流配置。Lane 基于同一份规则清单，为 9 款主流代理软件生成原生配置与二进制规则集（`.mrs` / `.srs`），
提供地区智能选点、服务分类、中国大陆直连与 IPv4/IPv6 兜底。项目只负责分流，
**不提供节点或订阅转换服务**。

## 下载配置

> 每日规则产物与两套入口均发布在独立单提交分支 [`release`](https://github.com/wenjinliuu/Lane/tree/release)：
> - **国内加速版（jsDelivr CDN）**：内置全部规则与图标均指向 `fastly.jsdelivr.net/gh/wenjinliuu/Lane@release`，中国大陆导入即用，无需手动替换链接。
> - **GitHub Raw 标准版**：直连 `raw.githubusercontent.com/wenjinliuu/Lane/release`（海外或代理环境零缓存延迟）。
> - 原 `main/dist/` 旧链接保留为冻结兼容快照（不会 404），不再随每日任务更新；建议新导入或升级时使用下表 `release` 链接。

| 软件 | 国内加速版（jsDelivr，推荐） | GitHub Raw 标准版 | 配置特性 |
| --- | --- | --- | --- |
| **Stash**（≥ 5.1） | [Lane_stash.yaml](https://fastly.jsdelivr.net/gh/wenjinliuu/Lane@release/dist-cn/stash/Lane_stash.yaml) | [Lane_stash.yaml](https://raw.githubusercontent.com/wenjinliuu/Lane/release/dist/stash/Lane_stash.yaml) | 混合 `Proxy` · 原生 `smart` · `exclude-filter` · 共享 `.mrs` |
| **Surge**（≥ 5 / 6） | [Lane_surge.conf](https://fastly.jsdelivr.net/gh/wenjinliuu/Lane@release/dist-cn/surge/Lane_surge.conf) | [Lane_surge.conf](https://raw.githubusercontent.com/wenjinliuu/Lane/release/dist/surge/Lane_surge.conf) | 混合 `Proxy` · 原生 `smart` · `exclude-simple-hostnames` |
| **Loon**（≥ 3.5.3 / Build 1008+） | [Lane_loon.lcf（推荐）](https://fastly.jsdelivr.net/gh/wenjinliuu/Lane@release/dist-cn/loon/Lane_loon.lcf) · [`.conf`](https://fastly.jsdelivr.net/gh/wenjinliuu/Lane@release/dist-cn/loon/Lane_loon.conf) | [Lane_loon.lcf（推荐）](https://raw.githubusercontent.com/wenjinliuu/Lane/release/dist/loon/Lane_loon.lcf) · [`.conf`](https://raw.githubusercontent.com/wenjinliuu/Lane/release/dist/loon/Lane_loon.conf) | 混合 `Proxy` · `.lcf`/`.lsr` 主入口 · `v4-only` · `DOMAIN-WILDCARD` |
| **Quantumult X** | [Lane_qx.conf](https://fastly.jsdelivr.net/gh/wenjinliuu/Lane@release/dist-cn/qx/Lane_qx.conf) | [Lane_qx.conf](https://raw.githubusercontent.com/wenjinliuu/Lane/release/dist/qx/Lane_qx.conf) | 混合 `代理选择` · `geoip,cn` 末位远端兜底 · `host-wildcard` |
| **Egern**（2026+） | [Lane_egern.yaml](https://fastly.jsdelivr.net/gh/wenjinliuu/Lane@release/dist-cn/egern/Lane_egern.yaml) | [Lane_egern.yaml](https://raw.githubusercontent.com/wenjinliuu/Lane/release/dist/egern/Lane_egern.yaml) | 原生 `smart` · 单源 `我的节点` + `flatten` · `domain_wildcard` |
| **Shadowrocket** | [Lane_shadowrocket.conf](https://fastly.jsdelivr.net/gh/wenjinliuu/Lane@release/dist-cn/shadowrocket/Lane_shadowrocket.conf) | [Lane_shadowrocket.conf](https://raw.githubusercontent.com/wenjinliuu/Lane/release/dist/shadowrocket/Lane_shadowrocket.conf) | 跟随内置 `PROXY` · App 内管理订阅 |
| **[FlClash](https://github.com/concord-net/FlClash)** | [Lane_flclash.yaml](https://fastly.jsdelivr.net/gh/wenjinliuu/Lane@release/dist-cn/flclash/Lane_flclash.yaml) | [Lane_flclash.yaml](https://raw.githubusercontent.com/wenjinliuu/Lane/release/dist/flclash/Lane_flclash.yaml) | 混合 `Proxy` · 原生 Mihomo · 共享 `.mrs` · 防污染 DNS & Sniffer |
| **[Clash Verge Rev](https://github.com/clash-verge-rev/clash-verge-rev)** | [Lane_clash_verge_rev.yaml](https://fastly.jsdelivr.net/gh/wenjinliuu/Lane@release/dist-cn/clash-verge-rev/Lane_clash_verge_rev.yaml) | [Lane_clash_verge_rev.yaml](https://raw.githubusercontent.com/wenjinliuu/Lane/release/dist/clash-verge-rev/Lane_clash_verge_rev.yaml) | 混合 `Proxy` · 原生 Mihomo · 全平台共用同一份 YAML · 共享 `.mrs` |
| **[sing-box](https://github.com/SagerNet/sing-box)**（≥ 1.12） | [Lane_sing_box.json](https://fastly.jsdelivr.net/gh/wenjinliuu/Lane@release/dist-cn/sing-box/Lane_sing_box.json) | [Lane_sing_box.json](https://raw.githubusercontent.com/wenjinliuu/Lane/release/dist/sing-box/Lane_sing_box.json) · [`.srs` 规则集](https://github.com/wenjinliuu/Lane/tree/release/dist/sing-box/rules) | 混合 `Proxy` · 全套 `.srs` 二进制规则集 · `v1.14` 校验通过 |

> - 同款软件在不同操作系统（如 iOS / macOS / Android / Windows / Linux）均**共用同一份配置**，直接按软件名取用即可。
> - 导入前请保存为**本地配置**，不要把已填入私人订阅地址的配置上传到公开仓库。
> - **Loon** 推荐 `.lcf` 配置与 `.lsr` 规则，旧 `.conf` / `.list` 地址继续兼容；**FlClash / Clash Verge Rev** 建议先下载到本地替换订阅占位，再通过文件导入（避免 URL 导入丢失配置名或被自动更新覆盖订阅）。
> - 更多多订阅、镜像切换与自托管构建说明见 [使用指南](docs/usage.md)。

## 首次使用

1. 从上表下载对应软件的配置文件（或复制链接后保存为本地副本）。
2. 按下表添加自己的节点订阅。`你的订阅地址` 只是占位文字，不是有效 URL。
3. 保存并启用本地配置，再开启节点订阅和远程规则的自动更新。

| 软件 | 节点订阅位置 |
| --- | --- |
| Stash | `proxy-providers → Subscription1 → url` |
| Surge | `[Proxy Group] → Subscription1 → policy-path` |
| Loon | `[Remote Proxy] → Subscription1` |
| Quantumult X | 导入配置后，在 App 的 `设置 → 节点 → 节点资源` 中添加 |
| Egern | `我的节点 → urls` |
| Shadowrocket | 直接使用 App 内已有的节点订阅 |
| FlClash | `proxy-providers → Subscription1 → url`（Clash / Mihomo 订阅） |
| Clash Verge Rev | `proxy-providers → Subscription1 → url`（Clash / Mihomo 订阅） |
| sing-box | 在 `outbounds` 中替换占位节点 `请替换为你的节点`，或直接引用 `dist/sing-box/rules/*.srs` |

不同客户端支持的订阅格式并不完全相同，同一条订阅链接不保证九端通用。多订阅设置、
配置升级和常见问题见 [使用指南](docs/usage.md)。

## 主要功能

![Lane 路由链路与策略组选择图解](assets/docs/routing-guide.png)

- 地区策略：美国、日本、香港、台湾、新加坡，仅保留自动选点组 `Auto`（Surge `XX Auto Smart`、Stash 5.1+ 与 Egern 采用原生 `smart`，其余采用测速自动选点），不再生成冗余的地区手动组；需要手选单节点时直接在主入口 `Proxy` 内展开（QX 为 `代理选择`，Shadowrocket 为首页节点，仅 Egern 因单源加载限制保留顶部独立 `我的节点`）。全端自动过滤机场流量/到期/官网/`Sync` 等信息条目。
- 服务策略（10 组）：AI、Brokerage、Crypto、TikTok、Streaming、Gaming、Google、Microsoft、Apple 和 Final；每组提供 7 个选项（`Proxy`、`DIRECT` 与 5 个地区自动组）。
- 规则合并：Emby 并入 `Streaming`，YouTube 并入 `Google`，Telegram（含 IP）、Social 与 Developer 合并为 `proxy-services` 走 `Proxy`；远端不发布冗余的拆分规则文件，但仓库 `config/rulesets.yaml` 保留独立 `components` 分类便于维护与日后拆回。
- 中国分流：AppleCN 与中国域名优先直连，并使用纯 BGP 中国 IPv4/IPv6 数据和客户端 GeoIP
  作为后续兜底。
- 专项规则：富途 / Moomoo、老虎、长桥和嘉信统一进入 Brokerage（嘉信保留独立规则文件）；Binance、OKX、
  Bybit、Bitget 进入 Crypto；AI 覆盖 v2fly `category-ai-!cn` 及 Suno、v0、Lovable、Bolt 等补充平台；Streaming 覆盖 Emby 及 Netflix、Disney+、HBO/Max、Prime Video、Hulu、Spotify、Twitch、Apple TV+/Music、Bahamut、DAZN、Niconico、Abema、TVer、Viu、myTV SUPER、SoundCloud、Tidal。
- 安全边界：不内置广告拦截、脚本、HTTPS 解密或 MitM 配置，也不收集私人订阅。

所有服务组默认跟随基础代理入口，也可手动选择 `DIRECT` 或某个地区策略。各客户端因
能力不同会保持少量界面差异：

| 客户端 | 基础代理入口 |
| --- | --- |
| Stash（≥ 5.1） / Loon / Surge / FlClash / Clash Verge Rev / sing-box | `Proxy` 直接混排五个地区 Auto/Smart 与全部过滤后单节点（不再显示独立的 `我的节点`） |
| Quantumult X | 使用 `代理选择`（混排地区 Auto 与全部过滤后节点）；QX 的 `proxy` 是内置保留名，因此不能建立同名 `Proxy` 组 |
| Shadowrocket | 使用 App 内置 `PROXY`，不额外生成基础代理组 |
| Egern | `我的节点` 汇总单源订阅节点，`Proxy` 列出 `我的节点` 与五个地区 `smart`（待 Egern 支持选择性 `flatten` 后合并） |

## 更新说明

节点列表和远程规则可以独立更新，不需要频繁替换本地主配置。只有策略组、DNS、规则顺序
或客户端兼容性发生变化时，才需要重新下载完整配置，并重新填入订阅地址及个人修改。

### CN IP 稳定更新

项目每天自动检查上游，但不会直接照搬某一天的中国 IP 数据。Lane 从
[`gaoyifan/china-operator-ip`](https://github.com/gaoyifan/china-operator-ip) 读取最近 5 个
不同 UTC 日期的纯 BGP IPv4/IPv6 快照，只发布在至少 3 份快照中出现的地址空间，以过滤单日或
短期的 BGP 数据波动，同时避免未宣告 RIR 空间引入的 DNS 污染黑洞。

IPv4、IPv6 分别更新：相对上一版地址空间变化不超过 1% 时正常发布；超过 1% 时，
新增地址连续 7 个不同 UTC 日期都存在才加入，原有地址连续 7 个有效日期都缺失才移除。
已稳定的部分自动发布，仍波动的部分继续观察，无需人工放行。观察从上游 Git 历史重建，
不因工作流重跑或更换运行器而重置；若上游长期异常或出现大幅口径变更，工作流会自动发出
GitHub Issue 告警。

下载失败、数据损坏、明显不完整或上游快照过期时，只保留受影响地址族的上一版规则，
其他规则继续更新，后续任务自动重试。项目另用
[`misakaio/chnroutes2`](https://github.com/misakaio/chnroutes2) 独立对照 IPv4，报告差异但
不会把对照数据混入正式规则。

当前来源、快照日期和规则数量记录在
[`dist/metadata.json`](dist/metadata.json)，客户端转换差异记录在
[`dist/report.json`](dist/report.json)。

## 常见疑问

### 为什么配置中间会出现 `DIRECT`？

Lane 使用从上到下的首匹配规则。AppleCN、中国域名等已确认适合直连的流量会在对应位置
进入 `DIRECT`；境外域名、Telegram IP、CN IP 等仍按既定顺序继续判断。这些直连不是随机
插入，而是黄金分流顺序的一部分，尤其会确保 Brokerage IP 先于 China / CN IP 匹配。

### Domain 和 IP 为什么有时分开？

同一逻辑规则集里的 Domain/IP，在 Loon、Surge、Shadowrocket、Quantumult X、Egern 和 sing-box
可以写在同一个文件；Stash、FlClash 和 Clash Verge Rev 为使用高性能低占用的共享二进制 `.mrs`
（`domain` / `ipcidr`）与轻量 `classical` provider，会按类型拆分载荷，同时在各自目录保留传统
`.list` 兼容文件以防旧配置失效。

`Brokerage` 与 `Brokerage IP`、`China` 与 `CN IP` 则是为了
匹配阶段和顺序而有意分开：域名规则需要优先判断，IP 规则放在指定的后置位置。把它们简单
合并会改变 DNS 解析时机和首匹配结果，并可能破坏券商等已验证的分流。Telegram 的官方 IP 段与域名则一起合并在带 `no-resolve` 的 `proxy-services` 中（与 `lan` 一致，不触发普通域名 DNS 解析）。

### 为什么 Loon / Quantumult X 的 `GEOIP,CN` 不写在本地？

Loon 与 Quantumult X 的本地规则优先级都高于远程订阅规则（Loon 本地还高于插件规则）。本地写入
`GEOIP,CN,DIRECT` 会导致远程规则中的 `Brokerage IP`、`CN IP` 或插件规则被提前截胡。因此 Lane
将它放在末位远程规则 `cn-region`（Loon 为 `cn-region.lsr`，QX 为 `cn-region.list`）中，本地规则段只
保留 `FINAL,Final` / `final,Final`。逻辑顺序仍是 `CN IP → GEOIP,CN → Final`。

## 文档

- [使用指南](docs/usage.md)：多订阅、镜像加速、双栈说明、更新方式和常见问题
- [维护指南](docs/maintenance.md)：规则来源、生成流程、客户端约束与测试方法
- [2026-12 全面审计与升级记录](docs/AUDIT-UPGRADE-2026-12-06.md)：v0.3.0 九端升级与 CN-IP 纯 BGP 迁移说明
- [第三方声明](NOTICE.md)：数据、图标来源及许可边界
- [`config/`](config/)：策略、规则顺序、地区筛选和图标的声明式配置

## 许可

Lane 自有代码与 [`assets/icons/lane/`](assets/icons/lane/) 原创液态玻璃图标采用 [MIT License](LICENSE)。第三方规则数据遵循各自许可，品牌名称与标识仅用于分流策略组识别；详细来源及适用范围见 [NOTICE.md](NOTICE.md) 和 [`licenses/`](licenses/)。
