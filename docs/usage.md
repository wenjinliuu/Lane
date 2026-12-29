# Lane 使用指南

本文补充 README 中不适合放在项目首页的详细使用说明。Lane 不提供节点，也不会转换、
上传或收集用户的私人订阅。

## 保存为本地配置

完整配置包含策略组、DNS、规则引用和客户端兼容设置。首次导入后建议复制或保存为本地
配置，不要让远程完整配置自动覆盖已经填写的订阅地址和个人修改。

Loon 推荐下载 `.lcf` 完整配置，配置内优先引用 `.lsr` 规则。原有 `.conf` 完整配置和
`.list` 规则地址仍会同步发布且内容一致，旧用户无需为了后缀变化重新导入。

- Stash（≥ 5.1）使用单入口混合 `Proxy`（5 个原生 `smart` 地区组 + 全部过滤后单节点）、`exclude-filter` 与共享二进制 `.mrs` 规则集；原有 `dist/stash/rules/*.list` 地址继续保留更新，旧配置不会失效。
- Loon 重新导入时，应选择保留已有节点或订阅。
- Surge 托管配置需要先创建普通本地副本，再填写 `policy-path`。
- Quantumult X 的 `[server_remote]` 故意保持为空，订阅从 App 的节点资源页面添加。
- Shadowrocket 直接使用 App 内已有订阅，不在 Lane 配置中提供订阅模板。
- FlClash 下载 YAML 后，使用文本编辑器替换
  `proxy-providers → Subscription1 → url` 的占位文字，再导入为本地配置。
- Clash Verge Rev 在 Windows、macOS、Linux 上共用同一份 YAML。下载后替换
  `proxy-providers → Subscription1 → url`，再通过本地配置导入；不要按系统复制三份配置。
- sing-box 提供全套预编译 `.srs` 二进制规则集与 `Lane_sing_box.json` 参考配置；由于 sing-box 原生不拉取机场订阅，请在 `outbounds` 中替换占位节点 `请替换为你的节点`，或按 [Sub-Store 与覆写指南](sub-store.md) 使用官方 `lane-singbox.js` 脚本自动合成完整配置。

## Sub-Store 联动与 Mihomo 原生覆写

如果你需要**多机场聚合、跨协议转换、`sing-box` 单链自动更新**，或希望在 **Clash Verge Rev / FlClash** 中直接保留机场原订阅并原地注入 Lane 分流，请参阅 [Sub-Store 联动与 Mihomo 原生覆写指南](sub-store.md)。所有配套脚本均由 Lane 声明式配置同源生成并在用户本地运行，绝不经手或上传任何私人订阅。

## 国内访问加速（开箱即用加速版 & 镜像替换）

每日规则产物发布在独立单提交分支 [`release`](https://github.com/wenjinliuu/Lane/tree/release)，并同步提供两套开箱即用的配置入口：

- **国内加速版（`dist-cn/`）**：所有内置规则与图标均已预编译指向 `https://fastly.jsdelivr.net/gh/wenjinliuu/Lane@release`，中国大陆网络直接导入即可，无需手动替换链接。
- **GitHub Raw 标准版（`dist/`）**：直指 `https://raw.githubusercontent.com/wenjinliuu/Lane/release`，适合海外或全局代理环境。

如果已导入标准版或想切换到备用 jsDelivr 节点，也可在本地配置中批量替换前缀：

```text
GitHub Raw：https://raw.githubusercontent.com/wenjinliuu/Lane/release
主加速镜像：https://fastly.jsdelivr.net/gh/wenjinliuu/Lane@release
备用镜像：https://cdn.jsdelivr.net/gh/wenjinliuu/Lane@release
```

自托管维护者也可在构建时直接生成镜像版：`lane build --offline --mirror-raw-base https://fastly.jsdelivr.net/gh/wenjinliuu/Lane@release`。

> 原先指向 `main/dist/` 的老链接会继续保留作为冻结兼容快照（不会 404），但每日自动更新仅推送到 `release` 分支；建议在方便时换用 `release` 分支配置。

## 添加多份订阅

| 客户端 | 第二份及更多订阅 |
| --- | --- |
| Stash | 取消 `Subscription2` 整块注释并填写 `url`；继续复制时使用不同名称 |
| Loon | 取消 `Subscription2 =` 的注释并填写；更多订阅复制该行并使用不同别名 |
| Surge | 启用隐藏的 `Subscription2`，并把隐藏节点池 `我的节点` 改为引用 `Subscription1,Subscription2`；更多订阅继续加入引用列表 |
| Quantumult X | 在 `设置 → 节点 → 节点资源` 中继续添加 |
| Egern | 在 `我的节点 → urls` 下逐行追加 |
| Shadowrocket | 在 App 内继续添加 |
| FlClash | 取消 `Subscription2` 整块注释并填写 `url`；复制更多订阅时名称和 `path` 必须唯一 |
| Clash Verge Rev | 与 FlClash 相同：取消 `Subscription2` 整块注释；名称和 `path` 必须唯一 |

取消注释时要保留 YAML 缩进，不要把多个订阅地址拼进同一个 URL 字段。FlClash 和
Clash Verge Rev 的 `Proxy` 与地区组会通过 `include-all-providers` 自动纳入新增订阅，
无需修改策略组。Surge 和 Egern
可能按节点名称去重，多份订阅尽量避免使用完全相同的节点名称。

## 策略组怎么选

![Lane 路由链路与策略组选择图解](../assets/docs/routing-guide.png)

- `Proxy`：默认代理入口，直接混排五个地区自动组与全部过滤后的真实单节点（已自动过滤“剩余流量”“到期时间”“官网”“`Sync`”等非节点公告条目）；QX 中显示为 `代理选择`，Shadowrocket 使用首页内置 `PROXY`，仅 Egern 暂保留独立的顶部 `我的节点` 供单节点选择。
- `XX Auto`：自动选择该地区表现最佳的节点；Surge（`XX Auto Smart`）、Stash（≥ 5.1）与 Egern 采用原生 `smart` 智能选路，其余客户端使用 `url-test` / 测速组。已移除冗余的地区手动组 `XX Manual`。
- 服务组（10 组）：默认跟随基础代理入口，共 7 个选项（`Proxy`、`DIRECT` 与 5 个地区 Auto）。Emby 已并入 `Streaming`，YouTube 已并入 `Google`，Telegram（含 IP）、Social 与 Developer 合并为 `proxy-services` 走 `Proxy`。

`Brokerage` 和 `Crypto` 只控制网络路径，不保证登录、入金或交易成功。Crypto 当前只包含
Binance、OKX、Bybit 和 Bitget；网络能够正常访问时，可以手动选择 `DIRECT`。

## 哪些内容会自动更新

| 内容 | 更新方式 | 是否需要更换主配置 |
| --- | --- | --- |
| 节点列表 | 客户端更新服务提供商订阅 | 否 |
| 域名与 IP 规则（`.mrs` / `.srs` / `.lsr` / `.list` / `.yaml`） | 客户端更新 Lane 远程规则 | 否 |
| 策略组、DNS、引用顺序和兼容性修复 | 下载新版完整配置 | 是 |

升级完整配置前请备份节点订阅和个人修改。升级后重新填入订阅地址；不要把含私人链接的
配置提交到公开仓库。

## 常见问题

### 地区组为空或看不到部分节点

先确认订阅内确实有对应地区节点，并检查节点名称是否包含地区国旗、中文全称、英文全称
或 US / JP / HK / TW / SG 代码（新加坡还接受 `狮` / `獅`）。此外，名称中包含“官网”“流量”“到期”“剩余”“套餐”“重置”“过期”“群组”“邀请”“`Sync`”等机场公告词的条目会被自动过滤，避免污染测速与节点列表。

### 外区 Apple ID 的 Apple Music 为什么默认走直连？

Lane 的 `AppleCN` 位于 `Streaming` 之前，确保中国大陆账号的 App Store、iCloud 与 Apple Music 走大陆高速 CDN。如果你使用美区/日区 Apple ID 并希望 Apple Music 走代理，可在本地主配置或自定义规则（`rules/custom/proxy.list`）的 `AppleCN` 之前添加 `DOMAIN-SUFFIX,music.apple.com,Streaming`。

### 如何安全开启 IPv6 双栈？

Lane 默认生成 IPv4-only 配置以规避国内部分网络与代理节点的 IPv6 兼容问题，但远端 `cn-ip`、`lan` 与 `proxy-services`（含 Telegram IP）规则始终保持纯 BGP IPv4+IPv6 双栈同步更新。如需开启双栈，可在本地配置中按客户端调整：

- Loon：`ip-mode = prefer-v4`、`ipv6-vif = auto`
- Stash / FlClash / Clash Verge Rev：`ipv6: true`（Mihomo 另设 `dns.ipv6: true`）
- Surge / Shadowrocket / Egern：`ipv6 = true`（Egern 为 `ipv6: true`）
- Quantumult X：删除 `[dns]` 下的 `no-ipv6`
- sing-box：将 `strategy` 改为 `prefer_ipv4`

### QX 为什么叫“代理选择” / 为什么没有“我的节点”

Quantumult X 将 `proxy` 用作内置策略名，因此 Lane 将基础代理组命名为 `代理选择`，并通过 `server-tag-regex` 直接纳入过滤后的全部节点及五个地区 Auto，不再建立重复的 `我的节点`。

### 更新配置后订阅不见了

通常是远程完整配置覆盖了本地修改。恢复备份后，将完整配置保存为本地副本；日常只更新
节点订阅和远程规则。Stash 也可以使用 Override 单独添加私人 proxy provider。

### FlClash / Clash Verge Rev 应该填写哪种订阅？

填写机场提供的 Clash、Clash Meta 或 Mihomo 节点订阅。下载的 Lane YAML 是本地主配置，
用户节点由 `proxy-providers` 独立更新；Lane 的 Domain/IP 规则由共享远程 `.mrs` 二进制
`rule-providers` 独立更新。Clash Verge Rev 的 Windows、macOS、Linux 版本使用相同的配置语法和同一份
Lane 文件。不要把 V2Ray/Base64 专用订阅直接当作 Mihomo Provider，也不要把填写了私人
Token 的本地配置上传到公开仓库。

### Surge 出现大量 HTTPS 或 TLS 失败

Lane 不配置 MitM。先检查 Surge 的“HTTP 捕获”是否开启；该设置独立于配置文件，切换
配置不会自动关闭它。
