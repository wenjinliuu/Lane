from __future__ import annotations

import argparse
import json
from pathlib import Path

from .build import build_project
from .config import load_project_config, validate_config
from .validate import validate_generated, validate_mirror_profiles


def _default_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="lane",
        description="Generate Lane routing configurations for nine clients.",
    )
    parser.add_argument("--root", type=Path, default=_default_root())
    commands = parser.add_subparsers(dest="command", required=True)

    build = commands.add_parser("build", help="Fetch sources and generate dist/")
    build.add_argument("--cache-dir", type=Path)
    build.add_argument("--upstream-dir", type=Path)
    build.add_argument("--refresh", action="store_true")
    build.add_argument("--offline", action="store_true")
    build.add_argument(
        "--reset-cn-ip-baseline",
        action="store_true",
        help=(
            "Rebuild the CN-IP baseline from current upstream 3-of-5 consensus "
            "(for audited upstream regime shifts only)."
        ),
    )
    build.add_argument(
        "--raw-base",
        type=str,
        help="Optional override for the published raw/CDN base URL.",
    )
    build.add_argument(
        "--mirror-raw-base",
        type=str,
        help="Optional CDN base URL for rendering profile-only mirror copies (e.g. jsDelivr).",
    )
    build.add_argument(
        "--mirror-dir",
        type=str,
        default="dist-cn",
        help="Output directory for profile-only mirror copies (default: dist-cn).",
    )

    check = commands.add_parser("check", help="Validate the manifest and generated files")
    check.add_argument(
        "--mirror-raw-base",
        type=str,
        help="Optional CDN base URL to also validate profile-only mirror outputs.",
    )
    check.add_argument(
        "--mirror-dir",
        type=str,
        default="dist-cn",
        help="Directory for profile-only mirror outputs (default: dist-cn).",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    root = args.root.resolve()
    if args.command == "build":
        result = build_project(
            root,
            cache_dir=args.cache_dir,
            upstream_dir=args.upstream_dir,
            refresh=args.refresh,
            offline=args.offline,
            reset_cn_ip_baseline=args.reset_cn_ip_baseline,
            raw_base=args.raw_base,
            mirror_raw_base=args.mirror_raw_base,
            mirror_dir=args.mirror_dir,
        )
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0

    config = load_project_config(root)
    validate_config(config)
    validate_generated(root, config)
    if args.mirror_raw_base:
        validate_mirror_profiles(
            root,
            config,
            mirror_raw_base=args.mirror_raw_base,
            mirror_dir=args.mirror_dir,
        )
    print("Lane configuration and generated outputs are valid.")
    return 0
