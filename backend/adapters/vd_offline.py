"""Reserved extensible adapter for VD-Offline and generic folder/file MOD games."""
from pathlib import Path

from core.models import (
    ArchiveImportError,
    ConflictError,
    ManagerError,
    SHA256_PATTERN,
    ensure_no_symlink,
    read_json,
    resolve_within,
    sha256_file,
    slugify_id,
)
from core.staging import restore_managed_target, stage_file_plan
from .base import GameAdapter

GENERIC_SCHEMA = "omm.generic-mod.v1"
PREVIEW_EXTS = (".png", ".jpg", ".jpeg", ".webp")


def _find_preview(folder: Path) -> Path | None:
    imgs = [p for p in sorted(folder.rglob("*")) if p.is_file() and not p.is_symlink() and p.suffix.lower() in PREVIEW_EXTS]
    return imgs[0] if imgs else None


class VDAdapter(GameAdapter):
    def inspect_game_executable(self, exe_path: str) -> dict:
        if not exe_path:
            return {"configured": False, "verified": False, "revision": "generic", "hook_count": 0, "message": "未配置游戏路径（已预留独立路径配置）"}
        exe = Path(exe_path)
        if exe.is_symlink() or not exe.is_file():
            return {"configured": True, "verified": False, "revision": None, "hook_count": 0, "message": f"找不到目标程序: {exe}"}
        return {
            "configured": True,
            "verified": True,
            "revision": "generic",
            "client_sha256": sha256_file(exe),
            "hook_count": 0,
            "message": f"已就绪（{exe.name}，通用目录挂载模式）",
        }

    def inspect_import_candidates(self, source_dir: Path) -> list[dict]:
        sdir = Path(source_dir).resolve(strict=True)
        allowed_exts = set(self.definition.get("mod_formats") or [".pak"])
        matched = [
            p for p in sorted(sdir.rglob("*"))
            if p.is_file() and not p.is_symlink() and p.suffix.lower() in allowed_exts
        ]
        if not matched:
            raise ArchiveImportError(f"未找到支持的 MOD 文件（{', '.join(sorted(allowed_exts))}）")
        files_meta = {}
        for fp in matched:
            rel = fp.relative_to(sdir).as_posix()
            files_meta[rel] = {
                "path": str(fp),
                "relative_path": rel,
                "sha256": sha256_file(fp),
                "bytes": fp.stat().st_size,
            }
        preview = _find_preview(sdir)
        name = matched[0].stem if len(matched) == 1 else sdir.name
        return [{
            "has_manifest": False,
            "source_dir": str(sdir),
            "id": slugify_id(name),
            "name": name,
            "version": "1.0.0",
            "author": "",
            "pak_stem": slugify_id(name),
            "category": "其他",
            "client_revisions": ["*"],
            "target_character": "",
            "target_slot": "",
            "notes": "",
            "preview_source": str(preview) if preview else "",
            "files": files_meta,
        }]

    def load_library_mod(self, mod_dir: Path) -> dict:
        mdir = Path(mod_dir)
        ensure_no_symlink(mdir, "mod directory")
        mpath = mdir / "mod.json"
        if not mpath.is_file():
            raise ManagerError(f"缺少 mod.json: {mdir}")
        raw = read_json(mpath)
        if raw.get("schema") != GENERIC_SCHEMA:
            raise ManagerError(f"无效通用清单 schema: {mpath}")
        files = raw.get("files", {})
        resolved_files = {}
        total_bytes = 0
        for rel, entry in files.items():
            sha = str(entry.get("sha256", "")).lower()
            if not SHA256_PATTERN.fullmatch(sha):
                raise ManagerError(f"无效哈希: {rel}")
            fpath = resolve_within(mdir, entry.get("path", ""), rel)
            if sha256_file(fpath) != sha:
                raise ManagerError(f"文件哈希变化: {fpath.name}")
            size = fpath.stat().st_size
            total_bytes += size
            resolved_files[rel] = {
                "path": str(fpath),
                "relative_path": entry["path"],
                "sha256": sha,
                "bytes": size,
            }
        preview_path = ""
        if isinstance(raw.get("preview"), str) and raw["preview"]:
            cand = resolve_within(mdir, raw["preview"], "preview")
            if cand.is_file():
                preview_path = str(cand)
        return {
            "schema": GENERIC_SCHEMA,
            "id": str(raw["id"]),
            "name": str(raw["name"]),
            "version": str(raw.get("version", "1.0.0")),
            "author": str(raw.get("author", "")),
            "category": str(raw.get("category", "其他")),
            "pak_stem": str(raw.get("pak_stem", raw["id"])),
            "enabled": bool(raw.get("enabled", True)),
            "order": int(raw.get("order", 100)),
            "client_revisions": list(raw.get("client_revisions") or ["*"]),
            "target_character": str(raw.get("target_character") or ""),
            "target_slot": str(raw.get("target_slot") or ""),
            "notes": str(raw.get("notes") or ""),
            "preview_path": preview_path,
            "mod_dir": str(mdir.resolve()),
            "files": resolved_files,
            "total_bytes": total_bytes,
            "hashes_verified": True,
        }

    def detect_conflicts(self, ordered_enabled_mods: list[dict], client_status: dict) -> dict:
        by_mod: dict[str, list[dict]] = {m["id"]: [] for m in ordered_enabled_mods}
        blocking: list[str] = []
        seen_rel: dict[str, str] = {}
        for mod in ordered_enabled_mods:
            for rel in mod["files"]:
                key = rel.casefold()
                if key in seen_rel:
                    other = seen_rel[key]
                    msg = f"目标文件 {rel} 与 {other} 冲突"
                    by_mod[mod["id"]].append({"level": "error", "message": msg})
                    blocking.append(msg)
                else:
                    seen_rel[key] = mod["id"]
        return {"by_mod": by_mod, "blocking": blocking, "warnings": []}

    def apply_mods(
        self,
        ordered_enabled_mods: list[dict],
        target_dir: Path,
        *,
        hook_mode: str,
        order_prefix_mode: bool,
        client_status: dict,
    ) -> dict:
        conflicts = self.detect_conflicts(ordered_enabled_mods, client_status)
        if conflicts["blocking"]:
            raise ConflictError("; ".join(conflicts["blocking"]))
        file_plan = []
        applied_meta = []
        for idx, mod in enumerate(ordered_enabled_mods, 1):
            for rel, meta in mod["files"].items():
                dest_rel = f"{idx:03d}_{rel}" if order_prefix_mode and "/" not in rel else rel
                file_plan.append((Path(meta["path"]), dest_rel, meta["sha256"]))
            applied_meta.append({"id": mod["id"], "name": mod["name"], "priority_rank": idx, "order": mod["order"]})
        return {"staged": stage_file_plan(target_dir, file_plan, applied_meta), "warnings": []}

    def restore_clean(self, target_dir: Path) -> dict:
        return restore_managed_target(target_dir)
