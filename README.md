# Lane 规则发布产物（`release`）

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/status-card-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="assets/status-card-light.svg">
  <img alt="Lane 规则自动更新状态卡片" src="assets/status-card-light.svg" width="100%">
</picture>

本分支由 GitHub Actions 每日自动构建并以单提交 orphan 方式发布，请勿直接向本分支提交 PR；源码、声明式配置与完整文档位于 [`main`](https://github.com/wenjinliuu/Lane)。

- `dist/` — 九端配置与规则集（引用 GitHub Raw `release` 分支）
- `dist-cn/` — 国内加速版配置（内置规则与图标均指向 `fastly.jsdelivr.net/gh/wenjinliuu/Lane@release`）
- `assets/` — 自托管策略组图标与实时状态卡片

## 上游快照

- **最近同步**：`2026-12-26 19:05 (北京时间)`
- **域名上游 `v2fly/domain-list-community`**：[`2c22408`](https://github.com/v2fly/domain-list-community/commit/2c22408bf551d648cad456c14499ca7a508e8952)
- **中国 IP 上游 `gaoyifan/china-operator-ip`**：`2026-12-26` · [`d3b9d8d`](https://github.com/gaoyifan/china-operator-ip/commit/d3b9d8d54f1394aa66e73f422cb9a2cb6e1c8687) · 上游提交 `2026-12-26T09:12:20Z`
- **CN-IP 稳定窗**：`updated`（IPv4：`normal`, 4,109 段；IPv6：`normal`, 1,289 段）
- **详细报告**：[`dist/metadata.json`](dist/metadata.json) · [`dist/cn-ip-window.json`](dist/cn-ip-window.json) · [`dist/report.json`](dist/report.json)

## 规则集汇总

| 规则集 | 策略 | 规则条数 |
| --- | --- | ---: |
| `lan` | `DIRECT` | 151 |
| `apple-cn` | `DIRECT` | 469 |
| `ai` | `AI` | 254 |
| `schwab` | `Brokerage` | 10 |
| `brokerage` | `Brokerage` | 60 |
| `crypto` | `Crypto` | 79 |
| `tiktok` | `TikTok` | 40 |
| `streaming` | `Streaming` | 582 |
| `gaming` | `Gaming` | 912 |
| `proxy-services` | `Proxy` | 1,510 |
| `google` | `Google` | 1,139 |
| `microsoft` | `Microsoft` | 765 |
| `apple` | `Apple` | 1,708 |
| `brokerage-ip` | `Brokerage` | 63 |
| `china` | `DIRECT` | 8,704 |
| `proxy` | `Final` | 26,159 |
| `cn-ip` | `DIRECT` | 5,398 |
| **合计** | — | **48,003** |
