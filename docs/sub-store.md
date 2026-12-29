# Sub-Store 联动与 Mihomo 原生覆写指南

本文介绍如何在**完全不经手第三方云端中转**的前提下，将 Lane 与 [Sub-Store](https://github.com/sub-store-org/Sub-Store)（iOS 本机免服务器模块或自建 Node / Docker）以及 Mihomo 原生 JS 覆写脚本结合使用，覆盖多机场聚合、跨协议转换、`sing-box` 自动更新与参数化开关。

> **隐私与边界**：Lane 不提供、不中转也不收集任何私人节点或订阅链接。本文所有脚本均由 Lane 声明式配置自动同步生成并开源发布，全部运行在用户自己的 Sub-Store 或本地客户端内存之中。

---

## 脚本地址总览

以下脚本随每日构建同步发布于 `release` 分支，并与 [`config/policies.yaml`](../config/policies.yaml) 的地区正则、公告节点过滤词及规则集保持严格同源（零漂移）：

| 脚本 | 适用场景 | 国内加速（推荐） | GitHub Raw |
| :--- | :--- | :---: | :---: |
| **`lane-singbox.js`** | Sub-Store「文件」直出 `sing-box` 完整配置 | [复制链接](https://fastly.jsdelivr.net/gh/wenjinliuu/Lane@release/dist/integrations/sub-store/lane-singbox.js) | [复制链接](https://raw.githubusercontent.com/wenjinliuu/Lane/release/dist/integrations/sub-store/lane-singbox.js) |
| **`lane-mihomo.js`** | Sub-Store「文件」直出 FlClash / Clash Verge Rev / Stash 完整配置 | [复制链接](https://fastly.jsdelivr.net/gh/wenjinliuu/Lane@release/dist/integrations/sub-store/lane-mihomo.js) | [复制链接](https://raw.githubusercontent.com/wenjinliuu/Lane/release/dist/integrations/sub-store/lane-mihomo.js) |
| **`lane-profile.js`** | Sub-Store「文件」参数化注入 Surge / Loon / Egern / Shadowrocket / QX | [复制链接](https://fastly.jsdelivr.net/gh/wenjinliuu/Lane@release/dist/integrations/sub-store/lane-profile.js) | [复制链接](https://raw.githubusercontent.com/wenjinliuu/Lane/release/dist/integrations/sub-store/lane-profile.js) |
| **`lane-override.js`** | Clash Verge Rev / FlClash / Clash Party 单机场原生 JS 覆写（亦兼容 Sub-Store `mihomoConfig`） | [复制链接](https://fastly.jsdelivr.net/gh/wenjinliuu/Lane@release/dist-cn/integrations/mihomo/lane-override.js) | [复制链接](https://raw.githubusercontent.com/wenjinliuu/Lane/release/dist/integrations/mihomo/lane-override.js) |

> **说明**：`lane-override.js` 内嵌规则与图标地址，因此区分 `dist-cn/`（国内加速）与 `dist/`（GitHub Raw）两份产物；其余三份 Sub-Store 脚本读取你指定的模板文件内容，可任意搭配国内加速或 Raw 模板。

---

## 方案一：零 Sub-Store · 单机场原生 JS 覆写（桌面 / Android 最快上手）

适合使用 **Clash Verge Rev**、**FlClash** 或 **Clash Party（Mihomo Party）** 且直接订阅机场 Clash 链接的用户：

1. 在客户端内正常导入你的**机场原版订阅链接**（保留机场原生的流量、到期时间显示与自动更新）。
2. 将上表 **`lane-override.js`**（国内环境优先用 `dist-cn` 加速版）设为该订阅的扩展/覆写脚本，或设为全局覆写脚本。
3. 刷新订阅即可生效：脚本保留你原有的 `proxies`、`proxy-providers`、`mixed-port` 与 `tun` 设置，原地注入 Lane 的单入口 `Proxy`、5 个地区 Auto、10 组业务分流、防污染 DNS、Sniffer 与共享 `.mrs` 规则集；若机场只有内联节点且缺少某地区（如无台湾节点），会自动裁剪空地区组避免校验报错。

如需开启 IPv6 双栈或将外区 Apple Music 指向 `Streaming`，可在本地副本顶部修改：

```js
const DEFAULTS = {
  ipv6: false,            // 改为 true 开启双栈
  appleMusicProxy: false, // 改为 true 让 music.apple.com 走 Streaming
};
```

> 同份 `lane-override.js` 也原生兼容 Sub-Store 的 **`mihomoConfig` 文件**，在 Sub-Store 里无需改代码，直接给脚本链接追加 `#ipv6=1&apple_music=proxy` 即可。

---

## 方案二：Sub-Store 纯节点订阅接入（最简多机场聚合）

如果你已经在手机（Loon / Surge / Stash / Egern / QX / Shadowrocket 均支持 Sub-Store 零服务器本机模块）或 Docker 中运行 Sub-Store，最简单的用法是不需要任何脚本：

1. 在 Sub-Store 中添加各家机场订阅与自建裸节点，合并为一条「组合订阅」（建议在节点处理里给各机场加简短前缀，防止 Surge / Egern 重名节点覆盖）。
2. 复制该组合订阅对应目标客户端的链接，按 [README](../README.md#下载配置) 填入 Lane 模板的订阅占位位置即可：

| 客户端 | Sub-Store 导出 `target` | 填入位置 |
| :--- | :--- | :--- |
| **Stash** | `Stash` | `proxy-providers → Subscription1 → url` |
| **Surge** | `Surge` | `[Proxy Group] → Subscription1 → policy-path` |
| **Loon** | `Loon` | `[Remote Proxy] → Subscription1` |
| **Quantumult X** | `QX` | App 内 `设置 → 节点 → 节点资源` |
| **Egern** | `Egern` | `我的节点 → urls` |
| **Shadowrocket** | `Shadowrocket` | App 内直接添加订阅 |
| **FlClash / Clash Verge Rev** | `ClashMeta` | `proxy-providers → Subscription1 → url` |
| **sing-box** | 不支持远程 provider | 请使用下方 **方案三 A（`lane-singbox.js`）** |

---

## 方案三：Sub-Store「文件（File）」直出完整配置

通过 Sub-Store 的「文件」功能，可将 Lane 远程模板与你的节点池实时合成为一条可直接导入并自动更新的完整配置链接，尤其适合 **`sing-box`**、**多设备换机**与**统一参数开关**。

### A. `sing-box` 完整自动合成（`lane-singbox.js`）

彻底解决 `sing-box` 原生不支持远程订阅拉取的问题：

1. 在 Sub-Store 进入 **文件 → 新建文件**（类型为常规文件）。
2. **来源**选择 **远程链接**，填入 `Lane_sing_box.json` 地址：
   - 国内加速：`https://fastly.jsdelivr.net/gh/wenjinliuu/Lane@release/dist-cn/sing-box/Lane_sing_box.json`
   - GitHub Raw：`https://raw.githubusercontent.com/wenjinliuu/Lane/release/dist/sing-box/Lane_sing_box.json`
3. 在文件处理中添加 **脚本操作**（远程链接），填入：
   ```text
   https://fastly.jsdelivr.net/gh/wenjinliuu/Lane@release/dist/integrations/sub-store/lane-singbox.js#collection=你的组合订阅名
   ```
   - 若引用的是单条订阅，改用 `#sub=你的单条订阅名`（或标准写法 `#type=collection&name=...` / `#type=subscription&name=...`）。
4. 保存并复制该文件的订阅链接，直接导入 **SFI / SFM / SFA / sing-box** 即可自动同步规则与节点。

**脚本内置特性**：
- 自动按 `config/policies.yaml` 过滤机场公告节点，按 US / JP / HK / TW / SG 五地区自动装填 `urltest` 组；
- 自动把 WireGuard / Tailscale / MASQUE 归入 `sing-box 1.11+` 标准的 `endpoints` 段，同时保留在 `Proxy` 与地区组内可选；
- 自动保留 `shadowtls` 跳板出站供 `detour` 引用而不污染可选节点列表；
- 某地区无节点时自动移除空 `urltest` 组并清理所有策略组引用，保证 `sing-box check` 零报错零警告。

---

### B. FlClash / Clash Verge Rev / Stash 完整配置（`lane-mihomo.js`）

1. 在 Sub-Store 新建 **文件**，来源填对应的 Lane YAML 模板（`Lane_clash_verge_rev.yaml`、`Lane_flclash.yaml` 或 `Lane_stash.yaml`，支持 `dist-cn/` 国内加速版）。
2. 添加 **脚本操作**，填入 `lane-mihomo.js` 链接并按模式附加参数：
   - **内联模式（默认，推荐单链全自动）**：
     ```text
     https://fastly.jsdelivr.net/gh/wenjinliuu/Lane@release/dist/integrations/sub-store/lane-mihomo.js#collection=你的组合订阅名
     ```
     脚本自动识别 Stash（保留 `type: smart` 与 `include-all: true`）或 Mihomo（转为 `include-all-proxies: true`），内联写入全部节点并裁剪空地区组；在 Sub-Store 文件设置中填写流量来源链接即可直接向客户端透传剩余流量与到期时间。
   - **独立节点池模式（`mode=provider`）**：
     ```text
     https://fastly.jsdelivr.net/gh/wenjinliuu/Lane@release/dist/integrations/sub-store/lane-mihomo.js#mode=provider&urls=订阅链接1|订阅链接2
     ```
     保留 `proxy-providers` 架构，自动替换 `Subscription1` 并按顺序展开多份订阅。

---

### C. Surge / Loon / Egern / Shadowrocket / Quantumult X（`lane-profile.js`）

1. 在 Sub-Store 新建 **文件**，来源填对应客户端的 Lane 配置模板。
2. 添加 **脚本操作**，填入 `lane-profile.js` 链接并附加参数：
   - **Provider 模式（Surge / Loon / Egern 推荐）**：
     ```text
     https://fastly.jsdelivr.net/gh/wenjinliuu/Lane@release/dist/integrations/sub-store/lane-profile.js#urls=你的Sub-Store节点链接1|节点链接2
     ```
     自动替换订阅占位并展开多订阅（Surge 自动更新 `我的节点` 的 `include-other-group`；QX 如显式传 `#url=...` 会写入 `[server_remote]`）。
   - **内联模式（Surge / Loon / Egern）**：
     ```text
     https://fastly.jsdelivr.net/gh/wenjinliuu/Lane@release/dist/integrations/sub-store/lane-profile.js#collection=你的组合订阅名
     ```
     直接内联节点并同步改写对应策略组（Loon 内联模式自动将本地节点写入 `[Proxy]` 与 `[Proxy Group]` 并裁剪空地区组）。
   - **仅应用开关（Shadowrocket / QX 等）**：可不传订阅参数，直接传 `#ipv6=1&apple_music=proxy`。

---

## 通用参数速查表

所有参数均通过 `#key=value&key2=value2` 附加在脚本链接末尾（中文名称会自动做 URL 解码）：

| 参数 | 适用脚本 | 说明 |
| :--- | :--- | :--- |
| `collection` / `col` | 全部 Sub-Store 脚本 | 指定 Sub-Store「组合订阅」名称（简写） |
| `sub` / `subscription` | 全部 Sub-Store 脚本 | 指定 Sub-Store「单条订阅」名称（简写） |
| `type` + `name` | 全部 Sub-Store 脚本 | 标准写法：`type=collection` 或 `type=subscription` 配合 `name=...` |
| `mode` | `lane-mihomo.js` / `lane-profile.js` | `inline`（内联节点）或 `provider`（写入远程订阅 URL） |
| `url` / `urls` | `lane-mihomo.js` / `lane-profile.js` | 远程节点订阅链接；多条使用 `\|` 分隔 |
| `ipv6=1` | 全部 4 个脚本 | 按各客户端规范开启 IPv6 双栈（如 Loon 切 `prefer-v4` + `ipv6-vif = auto`、sing-box 切 `prefer_ipv4`） |
| `apple_music=proxy` | 全部 4 个脚本 | 在 `AppleCN` 之前插入 `music.apple.com → Streaming`，适配外区 Apple ID |
| `include_unsupported=1` | 全部 Sub-Store 脚本 | 透传给 Sub-Store `produceArtifact`，保留标记为未验证/实验性的协议节点 |

---

## 使用建议与避坑

- **iOS 免服务器版防超时**：如果聚合了多家机场且节点总数较多，建议在 Sub-Store 中开启「定时处理订阅」或将缓存 TTL 调大，避免客户端拉取时超出 iOS App 脚本执行时限。
- **重名节点消歧**：Surge 与 Egern 可能按节点名去重，在 Sub-Store 组合订阅中建议用「正则重命名 / 节点前缀」为不同机场加短标签（保留国旗或地区代码以便命中 Lane 5 个地区组）。
- **保持本地配置意识**：客户端导入完整配置后，若仅在局域网或手机本机运行 Sub-Store，建议关闭不受控的远程覆盖，仅在需要更新节点或规则时主动刷新。
