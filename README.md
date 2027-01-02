# Lane 规则发布产物（`release`）

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/status-card-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="assets/status-card-light.svg">
  <img alt="Lane 规则自动更新状态卡片" src="assets/status-card-light.svg" width="100%">
</picture>

本分支由 GitHub Actions 每日自动构建并以单提交 orphan 方式发布，请勿直接向本分支提交 PR；源码、声明式配置与完整文档位于 [`main`](https://github.com/wenjinliuu/Lane)。

- `dist/` — 九端配置、规则集与 `integrations/` 生态脚本（引用 GitHub Raw `release` 分支）
- `dist-cn/` — 国内加速版配置与覆写脚本（内置规则与图标均指向 `fastly.jsdelivr.net/gh/wenjinliuu/Lane@release`）
- `assets/` — 自托管策略组图标与实时状态卡片

## 上游快照

- **最近同步**：`2027-01-02 19:36 (北京时间)`
- **域名上游 `v2fly/domain-list-community`**：[`5d526cd`](https://github.com/v2fly/domain-list-community/commit/5d526cdba0b04c91c4324bf258c25025ac2dbae7)
- **中国 IP 上游 `gaoyifan/china-operator-ip`**：`2027-01-02` · [`2d601a3`](https://github.com/gaoyifan/china-operator-ip/commit/2d601a364656b16c8eca04c0284229802a6a4db8) · 上游提交 `2027-01-02T09:42:51Z`
- **CN-IP 稳定窗**：`updated`（IPv4：`normal`, 4,102 段；IPv6：`normal`, 1,304 段）
- **详细报告**：[`dist/metadata.json`](dist/metadata.json) · [`dist/cn-ip-window.json`](dist/cn-ip-window.json) · [`dist/report.json`](dist/report.json)

## 规则集汇总

| 规则集 | 策略 | 规则条数 |
| --- | --- | ---: |
| `lan` | `DIRECT` | 151 |
| `apple-cn` | `DIRECT` | 470 |
| `ai` | `AI` | 258 |
| `schwab` | `Brokerage` | 10 |
| `brokerage` | `Brokerage` | 60 |
| `crypto` | `Crypto` | 79 |
| `tiktok` | `TikTok` | 44 |
| `streaming` | `Streaming` | 583 |
| `gaming` | `Gaming` | 914 |
| `proxy-services` | `Proxy` | 1,500 |
| `google` | `Google` | 1,159 |
| `microsoft` | `Microsoft` | 747 |
| `apple` | `Apple` | 1,709 |
| `brokerage-ip` | `Brokerage` | 63 |
| `china` | `DIRECT` | 8,887 |
| `proxy` | `Final` | 26,186 |
| `cn-ip` | `DIRECT` | 5,406 |
| **合计** | — | **48,226** |
