from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import tempfile


class BinaryCompilerError(RuntimeError):
    pass


def find_binary(name: str, env_var: str) -> Path | None:
    """Locate an external rule compiler (mihomo or sing-box)."""

    if configured := os.environ.get(env_var):
        path = Path(configured).expanduser()
        if path.is_file() and os.access(path, os.X_OK):
            return path
        raise BinaryCompilerError(f"{env_var} points to an unusable binary: {path}")

    if found := shutil.which(name):
        return Path(found)

    local_bin = Path.home() / ".local" / "bin" / name
    if local_bin.is_file() and os.access(local_bin, os.X_OK):
        return local_bin
    return None


def _run_compiler(command: list[str]) -> None:
    try:
        subprocess.run(
            command,
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=120,
        )
    except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        detail = getattr(exc, "stderr", "") or getattr(exc, "stdout", "") or str(exc)
        raise BinaryCompilerError(
            f"Binary compiler failed: {' '.join(command)}\n{detail.strip()}"
        ) from exc


def _write_bytes_if_changed(path: Path, data: bytes) -> bool:
    if path.exists() and path.read_bytes() == data:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return True


def compile_mrs(
    behavior: str,
    source_list: Path,
    target_mrs: Path,
    *,
    mihomo_bin: Path | None = None,
) -> bool:
    """Compile a domain/ipcidr text payload into a Mihomo/Stash .mrs binary."""

    if behavior not in {"domain", "ipcidr"}:
        raise ValueError(f"Unsupported MRS behavior: {behavior}")
    binary = mihomo_bin or find_binary("mihomo", "LANE_MIHOMO_BIN")
    if binary is None:
        raise BinaryCompilerError(
            "mihomo binary not found; install mihomo or set LANE_MIHOMO_BIN"
        )
    target_mrs.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="lane-mrs-") as tmp:
        staged = Path(tmp) / target_mrs.name
        _run_compiler(
            [str(binary), "convert-ruleset", behavior, "text", str(source_list), str(staged)]
        )
        data = staged.read_bytes()
    if not data:
        raise BinaryCompilerError(f"Empty MRS output produced for {source_list}")
    return _write_bytes_if_changed(target_mrs, data)


def compile_srs(
    source_json: Path,
    target_srs: Path,
    *,
    sing_box_bin: Path | None = None,
) -> bool:
    """Compile a sing-box headless JSON rule-set into a binary .srs file."""

    binary = sing_box_bin or find_binary("sing-box", "LANE_SING_BOX_BIN")
    if binary is None:
        raise BinaryCompilerError(
            "sing-box binary not found; install sing-box or set LANE_SING_BOX_BIN"
        )
    target_srs.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="lane-srs-") as tmp:
        staged = Path(tmp) / target_srs.name
        _run_compiler(
            [str(binary), "rule-set", "compile", str(source_json), "-o", str(staged)]
        )
        data = staged.read_bytes()
    if not data:
        raise BinaryCompilerError(f"Empty SRS output produced for {source_json}")
    return _write_bytes_if_changed(target_srs, data)
