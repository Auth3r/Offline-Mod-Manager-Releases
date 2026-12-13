"""Shared exceptions, safe path guards, hashing, and atomic JSON helpers."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import uuid

DEFAULT_CATEGORIES = ["服装", "贴图", "角色", "武器", "界面", "动作", "工具", "其他"]
ID_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")
STEM_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$")
SHA256_PATTERN = re.compile(r"^[0-9a-f]{64}$")


class ManagerError(ValueError):
    """Base user-facing validation or state error."""


class ProfileError(ManagerError):
    """Raised on invalid client executable or profile state."""


class ArchiveImportError(ManagerError):
    """Raised when importing an archive or package fails validation."""


class ConflictError(ManagerError):
    """Raised on blocking MOD conflicts."""


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def ensure_no_symlink(path: Path, label: str = "path") -> None:
    p = Path(path)
    for item in (p, *p.parents):
        if item.exists() and item.is_symlink():
            raise ManagerError(f"不允许使用符号链接 ({label}): {item}")


def resolve_within(root: Path, rel_path: str, label: str = "file") -> Path:
    if not isinstance(rel_path, str) or not rel_path.strip():
        raise ManagerError(f"缺少相对路径 ({label})")
    candidate = Path(rel_path)
    if candidate.is_absolute():
        raise ManagerError(f"禁止使用绝对路径 ({label}): {rel_path}")
    resolved_root = Path(root).resolve(strict=True)
    cur = resolved_root
    for part in candidate.parts:
        if part in ("", "."):
            continue
        if part == "..":
            raise ManagerError(f"禁止路径穿越 ({label}): {rel_path}")
        cur = cur / part
        if cur.exists() and cur.is_symlink():
            raise ManagerError(f"禁止符号链接 ({label}): {cur}")
    resolved = (resolved_root / candidate).resolve()
    if not resolved.is_relative_to(resolved_root):
        raise ManagerError(f"路径越界 ({label}): {rel_path}")
    return resolved


def sha256_file(path: Path) -> str:
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def atomic_write_json(path: Path, payload: dict) -> None:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(f"{target.name}.{uuid.uuid4().hex}.tmp")
    try:
        tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        tmp.replace(target)
    finally:
        tmp.unlink(missing_ok=True)


def read_json(path: Path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def slugify_id(raw: str, fallback: str = "mod-item") -> str:
    cleaned = re.sub(r"[^a-z0-9_-]+", "-", raw.lower()).strip("-_")
    if not cleaned:
        cleaned = fallback
    if not cleaned[0].isalnum():
        cleaned = "m-" + cleaned
    return cleaned[:64]
