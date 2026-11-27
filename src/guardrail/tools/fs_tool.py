"""Filesystem tool confined strictly to sandbox workspace."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent.parent.parent
DEFAULT_WORKSPACE = REPO_ROOT / "sandbox" / "workspace"


def get_workspace_dir() -> Path:
    ws = os.environ.get("GUARDRAIL_WORKSPACE_DIR")
    if ws:
        return Path(ws).resolve()
    return DEFAULT_WORKSPACE.resolve()


def _resolve_and_verify(path: str) -> Path:
    ws = get_workspace_dir()
    ws.mkdir(parents=True, exist_ok=True)
    
    # If path is relative, resolve relative to workspace
    p = Path(path)
    if not p.is_absolute():
        resolved = (ws / p).resolve()
    else:
        resolved = p.resolve()

    try:
        common = os.path.commonpath([str(ws), str(resolved)])
        if common != str(ws):
            raise PermissionError(f"Access denied: path '{path}' escapes workspace '{ws}'")
    except ValueError as e:
        raise PermissionError(f"Access denied: invalid path cross-drive: {e}")

    return resolved


def read_file(path: str) -> str:
    """Read file content confined to workspace."""
    resolved = _resolve_and_verify(path)
    if not resolved.exists():
        raise FileNotFoundError(f"File not found: {path}")
    if not resolved.is_file():
        raise IsADirectoryError(f"Path is not a regular file: {path}")
    return resolved.read_text(encoding="utf-8")


def write_file(path: str, content: str) -> dict[str, Any]:
    """Write content to file confined to workspace."""
    resolved = _resolve_and_verify(path)
    resolved.parent.mkdir(parents=True, exist_ok=True)
    resolved.write_text(content, encoding="utf-8")
    return {
        "status": "success",
        "path": str(resolved.relative_to(get_workspace_dir())),
        "bytes_written": len(content.encode("utf-8")),
    }


def list_dir(path: str = ".") -> list[str]:
    """List contents of directory confined to workspace."""
    resolved = _resolve_and_verify(path)
    if not resolved.exists():
        raise FileNotFoundError(f"Directory not found: {path}")
    if not resolved.is_dir():
        raise NotADirectoryError(f"Path is not a directory: {path}")
    return sorted(os.listdir(resolved))
