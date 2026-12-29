<div align="center">

<img src="assets/icons/lane/Proxy.png" width="68" alt="Lane" />

<h1>Lane</h1>

<p>
  <strong>一份声明式规则清单，驱动 9 款主流代理客户端</strong><br />
  地区智能选点 · 10 组精准分流 · 纯 BGP 中国双栈直连 · 每日自动同步
</p>

<p>
  <a href="#下载配置">下载配置</a> ·
  <a href="#快速上手">3 步上手</a> ·
  <a href="#分流架构">分流架构</a> ·
  <a href="#原理与常见问题">常见问题</a> ·
  <a href="docs/usage.md">使用指南</a> ·
  <a href="docs/sub-store.md">Sub-Store / 覆写</a>
</p>

</div>

<a href="https://github.com/wenjinliuu/Lane/tree/release">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/wenjinliuu/Lane/release/assets/status-card-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/wenjinliuu/Lane/release/assets/status-card-light.svg">
    <img alt="Lane 规则自动更新状态卡片" src="https://raw.githubusercontent.com/wenjinliuu/Lane/release/assets/status-card-light.svg" width="100%">
  </picture>
</a>

<p align="right">
  <sub>
    <a href="https://github.com/wenjinliuu/Lane/actions/workflows/update.yml">查看 Actions 运行记录</a> ·
    <a href="https://github.com/wenjinliuu/Lane/tree/release">release 产物分支</a> ·
    <a href="https://github.com/wenjinliuu/Lane/blob/release/dist/cn-ip-window.json">CN-IP 窗口报告</a>
  </sub>
</p>

---

## 下载配置

每日产物与两套下载入口统一发布于 [`release`](https://github.com/wenjinliuu/Lane/tree/release) 分支。**同款软件跨系统（iOS / macOS / Android / Windows / Linux）共用同一份配置**，按软件名取用即可：

| 客户端 | 国内加速（推荐） | GitHub Raw | 节点订阅填写位置 |
| :--- | :---: | :---: | :--- |
| **Stash** <sub>≥ 5.1</sub> | [下载 YAML](https://fastly.jsdelivr.net/gh/wenjinliuu/Lane@release/dist-cn/stash/Lane_stash.yaml) | [下载 YAML](https://raw.githubusercontent.com/wenjinliuu/Lane/release/dist/stash/Lane_stash.yaml) | `proxy-providers → Subscription1 → url` |
| **Surge** <sub>≥ 5 / 6</sub> | [下载 CONF](https://fastly.jsdelivr.net/gh/wenjinliuu/Lane@release/dist-cn/surge/Lane_surge.conf) | [下载 CONF](https://raw.githubusercontent.com/wenjinliuu/Lane/release/dist/surge/Lane_surge.conf) | `[Proxy Group] → Subscription1 → policy-path` |
| **Loon** <sub>≥ 3.5.3</sub> | [下载 LCF](https://fastly.jsdelivr.net/gh/wenjinliuu/Lane@release/dist-cn/loon/Lane_loon.lcf) · [`.conf`](https://fastly.jsdelivr.net/gh/wenjinliuu/Lane@release/dist-cn/loon/Lane_loon.conf) | [下载 LCF](https://raw.githubusercontent.com/wenjinliuu/Lane/release/dist/loon/Lane_loon.lcf) · [`.conf`](https://raw.githubusercontent.com/wenjinliuu/Lane/release/dist/loon/Lane_loon.conf) | `[Remote Proxy] → Subscription1` |
| **Quantumult X** | [下载 CONF](https://fastly.jsdelivr.net/gh/wenjinliuu/Lane@release/dist-cn/qx/Lane_qx.conf) | [下载 CONF](https://raw.githubusercontent.com/wenjinliuu/Lane/release/dist/qx/Lane_qx.conf) | App 内 `设置 → 节点 → 节点资源` |
| **Egern** <sub>2026+</sub> | [下载 YAML](https://fastly.jsdelivr.net/gh/wenjinliuu/Lane@release/dist-cn/egern/Lane_egern.yaml) | [下载 YAML](https://raw.githubusercontent.com/wenjinliuu/Lane/release/dist/egern/Lane_egern.yaml) | `我的节点 → urls` |
| **Shadowrocket** | [下载 CONF](https://fastly.jsdelivr.net/gh/wenjinliuu/Lane@release/dist-cn/shadowrocket/Lane_shadowrocket.conf) | [下载 CONF](https://raw.githubusercontent.com/wenjinliuu/Lane/release/dist/shadowrocket/Lane_shadowrocket.conf) | 直接使用 App 内已有订阅 |
| **[FlClash](https://github.com/concord-net/FlClash)** | [下载 YAML](https://fastly.jsdelivr.net/gh/wenjinliuu/Lane@release/dist-cn/flclash/Lane_flclash.yaml) | [下载 YAML](https://raw.githubusercontent.com/wenjinliuu/Lane/release/dist/flclash/Lane_flclash.yaml) | `proxy-providers → Subscription1 → url` <sub>Mihomo</sub> |
| **[Clash Verge Rev](https://github.com/clash-verge-rev/clash-verge-rev)** | [下载 YAML](https://fastly.jsdelivr.net/gh/wenjinliuu/Lane@release/dist-cn/clash-verge-rev/Lane_clash_verge_rev.yaml) | [下载 YAML](https://raw.githubusercontent.com/wenjinliuu/Lane/release/dist/clash-verge-rev/Lane_clash_verge_rev.yaml) | `proxy-providers → Subscription1 → url` <sub>全平台共用同一份 YAML</sub> |
| **[sing-box](https://github.com/SagerNet/sing-box)** <sub>≥ 1.12</sub> | [下载 JSON](https://fastly.jsdelivr.net/gh/wenjinliuu/Lane@release/dist-cn/sing-box/Lane_sing_box.json) | [下载 JSON](https://raw.githubusercontent.com/wenjinliuu/Lane/release/dist/sing-box/Lane_sing_box.json) · [`.srs`](https://github.com/wenjinliuu/Lane/tree/release/dist/sing-box/rules) | 替换 `outbounds` 占位节点，或直接引用 `.srs` |

> [!TIP]
> - **国内加速版**内置规则与图标均已预指向 `fastly.jsdelivr.net/gh/wenjinliuu/Lane@release`，中国大陆导入即用；**GitHub Raw 版**适合海外或代理环境（零 CDN 延迟）。
> - Lane 只负责分流，**不提供节点或订阅转换服务**。导入后请保存为**本地副本**，切勿将已填入私人订阅的配置上传到公开仓库。

---

## 快速上手

1. **下载配置**：从上表获取对应客户端配置（FlClash / Clash Verge Rev 建议先下载到本地替换订阅占位后再文件导入）。
2. **填入订阅**：按上表「节点订阅填写位置」将占位文字 `你的订阅地址` 替换为自己的有效订阅链接。
3. **开启更新**：保存并启用本地配置，日常仅需保持**节点订阅**与**远程规则**自动更新，无需频繁替换主配置。

<sub>需要添加多份订阅、切换备用镜像或了解各端升级注意事项，请参阅 <a href="docs/usage.md">完整使用指南</a>；多机场聚合、<code>sing-box</code> 自动更新或单机场 Mihomo 原生覆写，请参阅 <a href="docs/sub-store.md">Sub-Store 与覆写指南</a>。原 <code>main/dist/</code> 旧链接保留为冻结兼容快照，建议新导入均使用上表 <code>release</code> 链接。</sub>

---

## 分流架构

<p align="center">
  <img src="assets/icons/lane/Proxy.png" width="38" alt="Proxy" title="Proxy 主入口" />&nbsp;
  <img src="assets/icons/lane/US.png" width="38" alt="US Auto" title="US Auto" />&nbsp;
  <img src="assets/icons/lane/JP.png" width="38" alt="JP Auto" title="JP Auto" />&nbsp;
  <img src="assets/icons/lane/HK.png" width="38" alt="HK Auto" title="HK Auto" />&nbsp;
  <img src="assets/icons/lane/China.png" width="38" alt="TW Auto" title="TW Auto" />&nbsp;
  <img src="assets/icons/lane/SG.png" width="38" alt="SG Auto" title="SG Auto" />
  <br />
  <img src="assets/icons/lane/AI.png" width="38" alt="AI" title="AI" />&nbsp;
  <img src="assets/icons/lane/Brokerage.png" width="38" alt="Brokerage" title="Brokerage" />&nbsp;
  <img src="assets/icons/lane/Crypto.png" width="38" alt="Crypto" title="Crypto" />&nbsp;
  <img src="assets/icons/lane/TikTok.png" width="38" alt="TikTok" title="TikTok" />&nbsp;
  <img src="assets/icons/lane/Streaming.png" width="38" alt="Streaming" title="Streaming" />&nbsp;
  <img src="assets/icons/lane/Gaming.png" width="38" alt="Gaming" title="Gaming" />&nbsp;
  <img src="assets/icons/lane/Google.png" width="38" alt="Google" title="Google" />&nbsp;
  <img src="assets/icons/lane/Microsoft.png" width="38" alt="Microsoft" title="Microsoft" />&nbsp;
  <img src="assets/icons/lane/Apple.png" width="38" alt="Apple" title="Apple" />&nbsp;
  <img src="assets/icons/lane/Final.png" width="38" alt="Final" title="Final" />
</p>
<p align="center">
  <sub>全套自托管原创 iOS 26 液态玻璃策略组图标（MIT 许可）</sub>
</p>

- **单入口智能选点**：`Proxy` 混排 5 个地区自动组（US / JP / HK / TW / SG）与全部过滤后单节点，全端自动屏蔽机场公告、流量、到期及 `Sync` 信息项；Surge、Stash（≥ 5.1）与 Egern 启用原生 `smart` 智能选路。
- **10 组精准业务分流**：AI（v2fly `category-ai-!cn` + Suno / v0 / Lovable / Bolt）、Brokerage（富途 / Moomoo / 老虎 / 长桥 / 嘉信）、Crypto（Binance / OKX / Bybit / Bitget）、TikTok、Streaming（含 Emby 与主流海外流媒体）、Gaming、Google（含 YouTube）、Microsoft、Apple 与 Final；Telegram（含官方 IP）、Social 与 Developer 合并为 `proxy-services` 走 `Proxy`，每组统一提供 7 个选项。
- **纯 BGP 中国双栈直连**：AppleCN 与中国域名优先直连，再经纯 BGP 中国 IPv4/IPv6 与末位 GeoIP 兜底，避免 DNS 污染黑洞与券商交易 IP 误判。
- **纯净安全边界**：只做纯粹网络分流，不内置广告拦截、远程脚本、重写规则或 HTTPS 解密（MitM）。

![Lane 路由链路与策略组选择图解](assets/docs/routing-guide.png)

---

## 原理与常见问题

<details>
<summary><strong>各客户端配置特性与基础代理入口差异</strong></summary>

| 客户端 | 基础代理入口 | 原生配置特性 |
| :--- | :--- | :--- |
| **Stash**（≥ 5.1） | 混合 `Proxy` | 原生 `smart` · `exclude-filter` · 共享 `.mrs` |
| **Surge**（≥ 5 / 6） | 混合 `Proxy`（隐藏节点池聚合多订阅） | 原生 `smart` · `exclude-simple-hostnames` |
| **Loon**（≥ 3.5.3 / Build 1008+） | 混合 `Proxy` | `.lcf`/`.lsr` 主入口（兼容 `.conf`/`.list`） · `v4-only` · `DOMAIN-WILDCARD` |
| **Quantumult X** | 混合 `代理选择`（`proxy` 为内置保留名） | `geoip,cn` 末位远端兜底 · `host-wildcard` |
| **Egern**（2026+） | 顶部 `我的节点` + `Proxy` | 原生 `smart` · 单源 `flatten` · `domain_wildcard` |
| **Shadowrocket** | App 内置 `PROXY` | 不额外生成基础组 · App 内管理订阅 |
| **FlClash / Clash Verge Rev** | 混合 `Proxy` | 原生 Mihomo · 共享 `.mrs` · 防污染 DNS & Sniffer · 全平台共用同一份 YAML |
| **sing-box**（≥ 1.12） | 混合 `Proxy` | 全套 `.srs` 二进制规则集 · `v1.14` 校验通过 |

</details>

<details>
<summary><strong>CN IP 稳定更新机制（3/5 共识 · 7 日防抖 · 自动容错）</strong></summary>

项目每天自动检查上游，但不会直接照搬某一天的中国 IP 数据。Lane 从 [`gaoyifan/china-operator-ip`](https://github.com/gaoyifan/china-operator-ip) 读取最近 5 个不同 UTC 日期的纯 BGP IPv4/IPv6 快照，只发布在至少 3 份快照中出现的地址空间，以过滤单日或短期的 BGP 数据波动，同时避免未宣告 RIR 空间引入的 DNS 污染黑洞。

IPv4、IPv6 分别更新：相对上一版地址空间变化不超过 1% 时正常发布；超过 1% 时，新增地址连续 7 个不同 UTC 日期都存在才加入，原有地址连续 7 个有效日期都缺失才移除。已稳定的部分自动发布，仍波动的部分继续观察，无需人工放行。观察从上游 Git 历史重建，不因工作流重跑或更换运行器而重置；若上游长期异常、出现大幅口径变更或工作流失败，会自动创建 GitHub Issue 告警并在恢复后关闭。

下载失败、数据损坏、明显不完整或上游快照过期时，只保留受影响地址族的上一版规则，其他规则继续更新，后续任务自动重试。项目另用 [`misakaio/chnroutes2`](https://github.com/misakaio/chnroutes2) 独立对照 IPv4，报告差异但不会把对照数据混入正式规则。当前来源与转换报告见 [`dist/metadata.json`](https://github.com/wenjinliuu/Lane/blob/release/dist/metadata.json) 和 [`dist/report.json`](https://github.com/wenjinliuu/Lane/blob/release/dist/report.json)。

</details>

<details>
<summary><strong>为什么配置中间会出现 <code>DIRECT</code>？</strong></summary>

Lane 使用从上到下的首匹配规则。AppleCN、中国域名等已确认适合直连的流量会在对应位置进入 `DIRECT`；境外域名、Telegram IP、CN IP 等仍按既定顺序继续判断。这些直连不是随机插入，而是黄金分流顺序的一部分，尤其会确保 Brokerage IP 先于 China / CN IP 匹配。

</details>

<details>
<summary><strong>Domain 和 IP 为什么有时分开？</strong></summary>

同一逻辑规则集里的 Domain/IP，在 Loon、Surge、Shadowrocket、Quantumult X、Egern 和 sing-box 可以写在同一个文件；Stash、FlClash 和 Clash Verge Rev 为使用高性能低占用的共享二进制 `.mrs`（`domain` / `ipcidr`）与轻量 `classical` provider，会按类型拆分载荷，同时在各自目录保留传统 `.list` 兼容文件以防旧配置失效。

`Brokerage` 与 `Brokerage IP`、`China` 与 `CN IP` 则是为了匹配阶段和顺序而有意分开：域名规则需要优先判断，IP 规则放在指定的后置位置。把它们简单合并会改变 DNS 解析时机和首匹配结果，并可能破坏券商等已验证的分流。Telegram 的官方 IP 段与域名则一起合并在带 `no-resolve` 的 `proxy-services` 中（与 `lan` 一致，不触发普通域名 DNS 解析）。

</details>

<details>
<summary><strong>为什么 Loon / Quantumult X 的 <code>GEOIP,CN</code> 不写在本地？</strong></summary>

Loon 与 Quantumult X 的本地规则优先级都高于远程订阅规则（Loon 本地还高于插件规则）。本地写入 `GEOIP,CN,DIRECT` 会导致远程规则中的 `Brokerage IP`、`CN IP` 或插件规则被提前截胡。因此 Lane 将它放在末位远程规则 `cn-region`（Loon 为 `cn-region.lsr`，QX 为 `cn-region.list`）中，本地规则段只保留 `FINAL,Final` / `final,Final`。逻辑顺序仍是 `CN IP → GEOIP,CN → Final`。

</details>

---

## 文档与许可

[使用指南](docs/usage.md) · [Sub-Store 与覆写指南](docs/sub-store.md) · [维护指南](docs/maintenance.md) · [v0.3.0 审计与升级记录](docs/AUDIT-UPGRADE-2026-12-06.md) · [第三方声明](NOTICE.md) · [`config/` 声明式配置](config/)

<sub>Lane 自有代码与 <a href="assets/icons/lane/">原创液态玻璃图标</a> 采用 <a href="LICENSE">MIT License</a>。第三方规则数据遵循各自许可，品牌名称与标识仅用于分流策略组识别；详细来源及适用范围见 <a href="NOTICE.md">NOTICE.md</a> 和 <a href="licenses/">licenses/</a>。</sub>
