# Lane policy icons

Lane ships its own original **iOS 26 Liquid Glass** policy-group icon set under
`assets/icons/lane/`. The published base URL is:

```text
https://raw.githubusercontent.com/wenjinliuu/Lane/release/assets/icons
```

All runtime icon paths are declared in `config/icons.yaml`; generated profiles
never depend on external third-party icon repositories (legacy
`third-party/qure/` assets have been removed).

## Icon format & design

- Format: `144×144` 8-bit RGBA PNG (`optimize=True`), exported with an Apple
  continuous-style rounded square (`22.5%` squircle) mask and subtle optical
  glass hairline rim for both Light Mode and Dark Mode across Egern, Surge,
  Stash, Loon, Quantumult X, FlClash, and Clash Verge Rev.
- Hybrid Liquid Glass scheme:
  - **Color gradient + layered white glass**: `Nodes.png`, `Proxy.png`,
    `AI.png`, `Brokerage.png`, `Crypto.png`, `Streaming.png`, `Gaming.png`,
    `Final.png` (and archived `Emby.png`, `Telegram.png`).
  - **Pearl-white glass + colored/quartz glass**: `TikTok.png`, `Google.png`,
    `Microsoft.png`, `Apple.png` (and archived `YouTube.png`, `Social.png`,
    `Developer.png`).
  - **Region Liquid Glass flags**: `US.png`, `JP.png`, `HK.png`, `China.png`
    (also mapped to `TW Auto` as the settled repository convention), `SG.png`.

## Active vs. archived reserve icons (22 total)

- **Active (17)**: mapped 1:1 in `config/icons.yaml` to the visible icon-capable
  policy groups.
- **Archived reserve (5)**: `YouTube.png`, `Emby.png`, `Telegram.png`,
  `Social.png`, and `Developer.png` were rendered in the same batch for merged
  `config/rulesets.yaml` components so any group can be promoted back without
  visual drift.

## License & trademark notice

Lane's original icon artwork in `assets/icons/lane/` is distributed under the
repository's [MIT License](../../LICENSE).

Apple, Google, Microsoft, TikTok, YouTube, Emby, Telegram, X, Bitcoin, and any
related names or marks belong to their respective owners. They are used solely
for nominative identification of user-selected routing policy groups; Lane is
not affiliated with or endorsed by those owners.
