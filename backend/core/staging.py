"""Safe, manifest-tracked MOD staging and clean vanilla restoration."""
from pathlib import Path
import shutil

from .models import ManagerError, atomic_write_json, ensure_no_symlink, read_json, sha256_file, utc_now_iso

MANAGED_STATE_FILE = ".mod-manager-managed.json"
MANAGED_SCHEMA = "omm.managed.v1"


def read_managed_state(target_dir: Path) -> dict:
    tdir = Path(target_dir)
    if not tdir.exists():
        return {"managed_files": [], "applied_mods": [], "updated_utc": ""}
    ensure_no_symlink(tdir, "target mod dir")
    state_path = tdir / MANAGED_STATE_FILE
    if not state_path.exists():
        return {"managed_files": [], "applied_mods": [], "updated_utc": ""}
    ensure_no_symlink(state_path, "managed state")
    doc = read_json(state_path)
    files = doc.get("managed_files", [])
    if not isinstance(files, list):
        raise ManagerError("托管记录文件格式损坏")
    return doc


def restore_managed_target(target_dir: Path) -> dict:
    """Remove ONLY files previously recorded by the manager; never touch vanilla/unmanaged files."""
    tdir = Path(target_dir)
    if not tdir.exists():
        return {"removed": [], "target_dir": str(tdir)}
    ensure_no_symlink(tdir, "target mod dir")
    resolved_dir = tdir.resolve(strict=True)
    state_path = resolved_dir / MANAGED_STATE_FILE
    if not state_path.exists():
        return {"removed": [], "target_dir": str(resolved_dir)}

    doc = read_managed_state(resolved_dir)
    removed: list[str] = []
    for rel in doc.get("managed_files", []):
        if not isinstance(rel, str) or not rel.strip():
            continue
        candidate = (resolved_dir / rel).resolve()
        if not candidate.is_relative_to(resolved_dir):
            raise ManagerError(f"托管文件记录越界: {rel}")
        if candidate.exists():
            if candidate.is_symlink() or not candidate.is_file():
                raise ManagerError(f"拒绝删除非普通文件: {candidate}")
            candidate.unlink()
            removed.append(rel)
    state_path.unlink()
    return {"removed": removed, "target_dir": str(resolved_dir)}


def stage_file_plan(target_dir: Path, file_plan: list[tuple[Path, str, str]], applied_meta: list[dict]) -> dict:
    """Cleanly replace previously managed files with `file_plan` = [(src, rel_dest, expected_sha256)]."""
    tdir = Path(target_dir)
    ensure_no_symlink(tdir, "target mod dir")
    tdir.mkdir(parents=True, exist_ok=True)
    resolved_dir = tdir.resolve(strict=True)

    prev_doc = read_managed_state(resolved_dir)
    prev_managed = set(prev_doc.get("managed_files", []))

    # Pre-flight check: refuse to overwrite any unmanaged file
    planned_rels = set()
    for src, rel_dest, expected_sha in file_plan:
        if Path(rel_dest).is_absolute() or ".." in Path(rel_dest).parts:
            raise ManagerError(f"非法部署相对路径: {rel_dest}")
        if rel_dest in planned_rels:
            raise ManagerError(f"部署目标路径冲突: {rel_dest}")
        planned_rels.add(rel_dest)
        dest = (resolved_dir / rel_dest).resolve()
        if not dest.is_relative_to(resolved_dir):
            raise ManagerError(f"部署路径越界: {rel_dest}")
        if dest.exists():
            ensure_no_symlink(dest, f"target {rel_dest}")
            if rel_dest not in prev_managed:
                raise ManagerError(f"目标目录已存在未托管文件 {rel_dest}，拒绝覆盖")
        if sha256_file(src) != expected_sha.lower():
            raise ManagerError(f"源文件哈希在部署前发生变化: {src.name}")

    # Remove previously managed files no longer in the new plan
    for old_rel in sorted(prev_managed - planned_rels):
        old_path = (resolved_dir / old_rel).resolve()
        if old_path.is_relative_to(resolved_dir) and old_path.is_file() and not old_path.is_symlink():
            old_path.unlink()

    staged_files: list[str] = []
    for src, rel_dest, expected_sha in file_plan:
        dest = (resolved_dir / rel_dest).resolve()
        dest.parent.mkdir(parents=True, exist_ok=True)
        if not dest.exists() or sha256_file(dest) != expected_sha.lower():
            shutil.copyfile(src, dest)
        if sha256_file(dest) != expected_sha.lower():
            raise ManagerError(f"部署后哈希校验失败: {dest.name}")
        staged_files.append(rel_dest)

    state_doc = {
        "schema": MANAGED_SCHEMA,
        "updated_utc": utc_now_iso(),
        "managed_files": sorted(staged_files),
        "applied_mods": applied_meta,
    }
    atomic_write_json(resolved_dir / MANAGED_STATE_FILE, state_doc)
    return state_doc
