"""TFD-Offline adapter: 773919/782063 10-hook PE verification + triad staging + mount config."""
from contextlib import closing
import json
from pathlib import Path
import re
import sqlite3
import struct
import xml.etree.ElementTree as ET

from core.models import (
    ArchiveImportError,
    ConflictError,
    ManagerError,
    ProfileError,
    SHA256_PATTERN,
    STEM_PATTERN,
    ensure_no_symlink,
    read_json,
    resolve_within,
    sha256_file,
    slugify_id,
)
from core.staging import restore_managed_target, stage_file_plan
from .base import GameAdapter

REQUIRED_HOOKS = (
    "Mount",
    "PakConstructor",
    "CreatePakReader",
    "Initialize",
    "LoadSignature",
    "IoStoreMount",
    "MountAllPaks",
    "TocRead",
    "TocSignatureGate",
    "TocUnsignedResume",
)
TRIAD_EXTS = (".pak", ".utoc", ".ucas")
PREVIEW_EXTS = (".png", ".jpg", ".jpeg", ".webp")
MOD_SCHEMA = "tfd.offline.mod.v1"


def _read_pe_sections(exe_path: Path) -> list[tuple[str, int, int, int, int]]:
    with exe_path.open("rb") as f:
        dos = f.read(64)
        if len(dos) < 64 or dos[:2] != b"MZ":
            raise ProfileError(f"不是有效的 PE 可执行文件: {exe_path}")
        pe_off = struct.unpack_from("<I", dos, 0x3C)[0]
        f.seek(pe_off)
        pe_hdr = f.read(24)
        if len(pe_hdr) < 24 or pe_hdr[:4] != b"PE\x00\x00":
            raise ProfileError(f"无效的 PE 头: {exe_path}")
        num_sections = struct.unpack_from("<H", pe_hdr, 6)[0]
        opt_size = struct.unpack_from("<H", pe_hdr, 20)[0]
        opt = f.read(opt_size)
        if len(opt) < opt_size or struct.unpack_from("<H", opt, 0)[0] != 0x20B:
            raise ProfileError(f"需要 64 位 PE32+ 客户端程序: {exe_path}")
        sec_raw = f.read(num_sections * 40)
        sections = []
        for i in range(num_sections):
            vsize, va, rsize, raw = struct.unpack_from("<IIII", sec_raw, i * 40 + 8)
            name = sec_raw[i * 40:i * 40 + 8].rstrip(b"\x00").decode("latin1")
            sections.append((name, va, vsize, rsize, raw))
        return sections


def _rva_to_offset(sections: list[tuple[str, int, int, int, int]], rva: int) -> int | None:
    for _, va, _, rsize, raw in sections:
        if va <= rva < va + rsize:
            return raw + (rva - va)
    return None


def _validate_pak_stem(stem: str) -> str:
    if not isinstance(stem, str) or not STEM_PATTERN.fullmatch(stem) or ".." in stem:
        raise ManagerError(f"无效的包名 stem: {stem!r}")
    if stem.lower().endswith((".pak", ".utoc", ".ucas", ".sig")):
        raise ManagerError(f"pak_stem 不应包含扩展名: {stem!r}")
    return stem


def _find_preview_image(folder: Path) -> Path | None:
    preferred = ("preview", "cover", "thumb", "thumbnail")
    imgs = [p for p in sorted(folder.rglob("*")) if p.is_file() and not p.is_symlink() and p.suffix.lower() in PREVIEW_EXTS]
    if not imgs:
        return None
    for name in preferred:
        for img in imgs:
            if img.stem.lower() == name:
                return img
    return imgs[0]


def _find_readme_text(folder: Path) -> str:
    for p in sorted(folder.rglob("*")):
        if p.is_file() and not p.is_symlink() and p.name.lower() in ("说明.md", "readme.md", "readme.txt"):
            try:
                return p.read_text(encoding="utf-8-sig")[:1500].strip()
            except UnicodeDecodeError:
                pass
    return ""


def is_game_root_saved_paks(target_dir: str | Path, game_exe: str = "") -> bool:
    """Return True if target_dir points to the game install's M1\\Saved\\Paks instead of an isolated UserDir."""
    raw = str(target_dir or "").strip()
    if not raw:
        return False
    tp = Path(raw)
    if game_exe:
        ep = Path(game_exe)
        if ep.parent.name.lower() == "win64" and ep.parent.parent.name.lower() == "binaries":
            dead_paks = ep.parent.parent.parent / "Saved" / "Paks"
            try:
                if tp.resolve() == dead_paks.resolve():
                    return True
            except OSError:
                if str(tp).casefold() == str(dead_paks).casefold():
                    return True
    parts = [p.lower() for p in tp.parts]
    # Isolated launcher user dirs always sit under ...\accounts\<32-hex>\Saved\Paks
    if len(parts) >= 3 and parts[-3:] == ["m1", "saved", "paks"]:
        if "accounts" not in parts:
            return True
    return False


class TFDAdapter(GameAdapter):
    def __init__(self, definition: dict, adapters_dir: Path):
        super().__init__(definition, adapters_dir)
        self.profiles_path = self.adapters_dir / "tfd_profiles.json"
        self.observer_js_path = self.adapters_dir / "tfd_mount_observer.js"

    def _load_profiles(self) -> dict[str, dict]:
        doc = read_json(self.profiles_path)
        return {p["client_sha256"].lower(): p for p in doc.get("profiles", [])}

    def inspect_game_executable(self, exe_path: str) -> dict:
        if not exe_path:
            return {"configured": False, "verified": False, "revision": None, "hook_count": 0, "message": "未选择 M1-Win64-Shipping.exe"}
        exe = Path(exe_path)
        if exe.is_symlink() or not exe.is_file():
            return {"configured": True, "verified": False, "revision": None, "hook_count": 0, "message": f"找不到客户端程序: {exe}"}
        if exe.name.lower() != "m1-win64-shipping.exe":
            return {"configured": True, "verified": False, "revision": None, "hook_count": 0, "message": "请选择 M1\\Binaries\\Win64\\M1-Win64-Shipping.exe"}
        sha = sha256_file(exe)
        profiles = self._load_profiles()
        prof = profiles.get(sha)
        if prof is None:
            return {"configured": True, "verified": False, "revision": None, "client_sha256": sha, "hook_count": 0, "message": f"未登记的客户端指纹: {sha[:12]}…"}
        try:
            sections = _read_pe_sections(exe)
            with exe.open("rb") as f:
                for fn in prof["functions"]:
                    sig = bytes.fromhex(fn["bytes"])
                    off = _rva_to_offset(sections, fn["rva"])
                    if off is None:
                        raise ProfileError(f"{fn['name']} 未映射到 PE 节")
                    f.seek(off)
                    if f.read(len(sig)) != sig:
                        raise ProfileError(f"{fn['name']} 字节签名不匹配")
        except ProfileError as exc:
            return {"configured": True, "verified": False, "revision": prof["revision"], "client_sha256": sha, "hook_count": 0, "message": str(exc)}
        return {
            "configured": True,
            "verified": True,
            "revision": prof["revision"],
            "steam_build": prof.get("steam_build", ""),
            "client_sha256": sha,
            "hook_count": len(prof["functions"]),
            "profile": prof,
            "message": f"已通过 {prof['revision']}（Build {prof.get('steam_build', '')}）10/10 Hook 校验",
        }

    def resolve_launch_entry_context(self, entry_dir: str | Path, *, client_revision: str = "") -> dict:
        """Read-only discovery of game_exe, active account_id, and actual UE -UserDir\\Saved\\Paks."""
        ctx = {
            "game_exe": "",
            "save_dir": "",
            "account_id": "",
            "revision": str(client_revision or "").strip(),
            "user_dir": "",
            "user_paks_dir": "",
            "error": "",
        }
        raw_entry = str(entry_dir or "").strip()
        if not raw_entry:
            return ctx
        ep = Path(raw_entry)
        try:
            ensure_no_symlink(ep, "launch_entry_dir")
            entry_resolved = ep.resolve(strict=True)
        except (ManagerError, OSError) as exc:
            ctx["error"] = str(exc)
            return ctx

        xml_path = entry_resolved / "config" / "runtime.local.xml"
        if not xml_path.is_file() or xml_path.is_symlink():
            ctx["error"] = "缺少 config\\runtime.local.xml"
            return ctx
        try:
            raw = xml_path.read_bytes()
            if len(raw) > 65536 or b"<!DOCTYPE" in raw.upper() or b"<!ENTITY" in raw.upper():
                ctx["error"] = "runtime.local.xml 格式无效"
                return ctx
            doc = ET.fromstring(raw)
        except (OSError, ET.ParseError) as exc:
            ctx["error"] = f"无法读取 runtime.local.xml: {exc}"
            return ctx
        if doc.tag != "OfflineRuntimeSettings":
            return ctx

        def _resolve_xml_path(tag: str) -> Path | None:
            val = (doc.findtext(tag) or "").strip()
            if not val:
                return None
            p = Path(val)
            return (p if p.is_absolute() else (entry_resolved / p))

        exe_p = _resolve_xml_path("ClientExecutable")
        if exe_p and exe_p.is_file() and not exe_p.is_symlink():
            ctx["game_exe"] = str(exe_p.resolve())
            if not ctx["revision"]:
                inspected = self.inspect_game_executable(ctx["game_exe"])
                if inspected.get("revision"):
                    ctx["revision"] = str(inspected["revision"])

        if not ctx["revision"]:
            offline_py = entry_resolved / "offline_entry.py"
            if offline_py.is_file() and not offline_py.is_symlink():
                try:
                    py_txt = offline_py.read_text(encoding="utf-8", errors="ignore")
                    m = re.search(r"""TARGET_SHA\s*=\s*['"]([0-9a-fA-F]{64})['"]""", py_txt)
                    if m:
                        prof = self._load_profiles().get(m.group(1).lower())
                        if prof and prof.get("revision"):
                            ctx["revision"] = str(prof["revision"])
                except OSError:
                    pass

        if not ctx["revision"]:
            client_root = entry_resolved / "data" / "client"
            if client_root.is_dir():
                revs = [d.name for d in sorted(client_root.iterdir()) if d.is_dir() and d.name in ("773919", "782063")]
                if len(revs) == 1:
                    ctx["revision"] = revs[0]

        save_p = _resolve_xml_path("SaveDirectory")
        if not save_p or not save_p.is_dir() or save_p.is_symlink():
            ctx["error"] = "runtime.local.xml 中 SaveDirectory 未配置或不存在"
            return ctx
        ctx["save_dir"] = str(save_p.resolve())

        acc_db = save_p / "launcher-accounts.sqlite3"
        if not acc_db.is_file() or acc_db.is_symlink():
            ctx["error"] = "存档目录缺少 launcher-accounts.sqlite3"
            return ctx
        try:
            with closing(sqlite3.connect(acc_db.as_uri() + "?mode=ro", uri=True)) as db:
                rows = db.execute("SELECT account_id FROM launcher_accounts").fetchall()
        except sqlite3.Error as exc:
            ctx["error"] = f"无法读取账号库: {exc}"
            return ctx
        if len(rows) != 1 or not re.fullmatch(r"[0-9a-f]{32}", str(rows[0][0] or "")):
            ctx["error"] = "存档账号标识无效或不唯一"
            return ctx
        aid = str(rows[0][0])
        ctx["account_id"] = aid
        if ctx["revision"]:
            user_dir = entry_resolved / "data" / "client" / ctx["revision"] / "accounts" / aid
            ctx["user_dir"] = str(user_dir.resolve())
            ctx["user_paks_dir"] = str((user_dir / "Saved" / "Paks").resolve())
        return ctx

    def inspect_import_candidates(self, source_dir: Path) -> list[dict]:
        sdir = Path(source_dir).resolve(strict=True)
        # Case 1: explicit mod.json inside source_dir (or single subfolder)
        manifests = [p for p in sorted(sdir.rglob("mod.json")) if not p.is_symlink()]
        candidates: list[dict] = []
        used_triad_dirs: set[Path] = set()

        for mpath in manifests:
            try:
                loaded = self.load_library_mod(mpath.parent)
                preview = _find_preview_image(mpath.parent)
                candidates.append({
                    "has_manifest": True,
                    "source_dir": str(mpath.parent),
                    "id": loaded["id"],
                    "name": loaded["name"],
                    "version": loaded["version"],
                    "author": loaded["author"],
                    "pak_stem": loaded["pak_stem"],
                    "category": loaded.get("category", "服装"),
                    "client_revisions": loaded.get("client_revisions", ["773919", "782063"]),
                    "target_character": loaded.get("target_character") or "",
                    "target_slot": loaded.get("target_slot") or "",
                    "notes": loaded.get("notes") or "",
                    "preview_source": str(preview) if preview else "",
                    "files": loaded["files"],
                })
                used_triad_dirs.add(mpath.parent.resolve())
            except ManagerError:
                continue

        # Case 2: bare .pak + .utoc + .ucas triads anywhere in extracted directory
        grouped: dict[tuple[Path, str], dict[str, Path]] = {}
        for p in sorted(sdir.rglob("*")):
            if not p.is_file() or p.is_symlink():
                continue
            ext = p.suffix.lower()
            if ext not in TRIAD_EXTS:
                continue
            if any(p.parent.resolve() == u or u in p.parents for u in used_triad_dirs):
                continue
            key = (p.parent.resolve(), p.stem)
            grouped.setdefault(key, {})[ext] = p

        for (folder, stem), ext_map in grouped.items():
            missing = [e for e in TRIAD_EXTS if e not in ext_map]
            if missing:
                raise ArchiveImportError(
                    f"包体 {stem} 缺少必要文件 {', '.join(missing)}（TFD 需要 .pak + .utoc + .ucas 完整三件套）"
                )
            _validate_pak_stem(stem)
            preview = _find_preview_image(folder) or _find_preview_image(sdir)
            notes = _find_readme_text(folder) or _find_readme_text(sdir)
            files_meta = {}
            for ext in TRIAD_EXTS:
                fp = ext_map[ext]
                files_meta[ext] = {
                    "path": str(fp),
                    "relative_path": fp.name,
                    "sha256": sha256_file(fp),
                    "bytes": fp.stat().st_size,
                }
            display = stem[:-2] if stem.endswith("_P") and len(stem) > 2 else stem
            if display.lower() == "textureprobe" and folder.name and folder.name.lower() not in ("paks", "saved"):
                display = folder.name
            candidates.append({
                "has_manifest": False,
                "source_dir": str(folder),
                "id": slugify_id(display),
                "name": display,
                "version": "1.0.0",
                "author": "",
                "pak_stem": stem,
                "category": "服装",
                "client_revisions": ["773919", "782063"],
                "target_character": "",
                "target_slot": "",
                "notes": notes,
                "preview_source": str(preview) if preview else "",
                "files": files_meta,
            })

        if not candidates:
            raise ArchiveImportError("未在导入内容中找到有效的 TFD 三件套（.pak / .utoc / .ucas）或 mod.json")
        return candidates

    def load_library_mod(self, mod_dir: Path) -> dict:
        mdir = Path(mod_dir)
        ensure_no_symlink(mdir, "mod directory")
        mpath = mdir / "mod.json"
        if not mpath.is_file() or mpath.is_symlink():
            raise ManagerError(f"缺少 mod.json: {mdir}")
        raw = read_json(mpath)
        if raw.get("schema") != MOD_SCHEMA:
            raise ManagerError(f"不支持的 TFD 清单格式: {mpath}")
        pak_stem = _validate_pak_stem(raw.get("pak_stem"))
        files = raw.get("files")
        if not isinstance(files, dict) or set(files.keys()) != set(TRIAD_EXTS):
            raise ManagerError(f"files 必须包含完整三件套 {TRIAD_EXTS}: {mpath}")

        resolved_files = {}
        total_bytes = 0
        for ext in TRIAD_EXTS:
            entry = files[ext]
            sha = str(entry.get("sha256", "")).lower()
            if not SHA256_PATTERN.fullmatch(sha):
                raise ManagerError(f"无效 sha256 ({ext}): {mpath}")
            fpath = resolve_within(mdir, entry.get("path", ""), ext)
            if not fpath.is_file() or fpath.suffix.lower() != ext:
                raise ManagerError(f"文件缺失或后缀错误 ({ext}): {fpath}")
            size = fpath.stat().st_size
            actual_sha = sha256_file(fpath)
            if actual_sha != sha:
                raise ManagerError(f"哈希校验失败: {fpath.name}")
            total_bytes += size
            resolved_files[ext] = {
                "path": str(fpath),
                "relative_path": entry["path"],
                "sha256": sha,
                "bytes": size,
            }

        preview = raw.get("preview")
        preview_path = ""
        if isinstance(preview, str) and preview.strip():
            try:
                cand = resolve_within(mdir, preview, "preview")
                if cand.is_file():
                    preview_path = str(cand)
            except ManagerError:
                preview_path = ""
        if not preview_path:
            auto_prev = _find_preview_image(mdir)
            if auto_prev:
                preview_path = str(auto_prev)

        return {
            "schema": MOD_SCHEMA,
            "id": str(raw["id"]),
            "name": str(raw["name"]).strip(),
            "version": str(raw.get("version", "1.0.0")),
            "author": str(raw.get("author", "")),
            "category": str(raw.get("category", "服装")),
            "pak_stem": pak_stem,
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
        warnings: list[str] = []
        rev = client_status.get("revision")

        seen_stems: dict[str, str] = {}
        seen_slots: dict[tuple[str, str], list[dict]] = {}

        for mod in ordered_enabled_mods:
            mid = mod["id"]
            stem_key = mod["pak_stem"].casefold()
            if stem_key in seen_stems:
                other = seen_stems[stem_key]
                msg = f"与 {other} 的 pak_stem ({mod['pak_stem']}) 重名撞车"
                by_mod[mid].append({"level": "error", "message": msg})
                by_mod[other].append({"level": "error", "message": f"与 {mid} 的 pak_stem ({mod['pak_stem']}) 重名撞车"})
                blocking.append(msg)
            else:
                seen_stems[stem_key] = mid

            revs = mod.get("client_revisions") or ["*"]
            if rev and "*" not in revs and str(rev) not in revs:
                msg = f"仅声明适配 {revs}，与当前客户端 {rev} 不匹配"
                by_mod[mid].append({"level": "error", "message": msg})
                blocking.append(f"{mod['name']}: {msg}")

            char = mod.get("target_character", "").strip().lower()
            slot = mod.get("target_slot", "").strip().lower()
            if char and slot:
                seen_slots.setdefault((char, slot), []).append(mod)

        for (char, slot), group in seen_slots.items():
            if len(group) > 1:
                # Top-ranked (#1 in ordered_enabled_mods) is marked highest priority
                winner = group[0]
                names = " > ".join(m["name"] for m in group)
                msg = f"同槽位 ({char} / {slot}) 存在多个启用 MOD，按当前拖拽顺序由「{winner['name']}」优先（{names}）"
                warnings.append(msg)
                for m in group:
                    role = "优先覆盖方" if m["id"] == winner["id"] else f"将被「{winner['name']}」覆盖"
                    by_mod[m["id"]].append({"level": "warn", "message": f"槽位 {char}/{slot} 重叠（{role}）"})

        return {"by_mod": by_mod, "blocking": blocking, "warnings": warnings}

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
            raise ConflictError("存在阻塞性冲突，无法部署: " + "; ".join(conflicts["blocking"]))

        file_plan: list[tuple[Path, str, str]] = []
        applied_meta: list[dict] = []
        staged_hook_mods: list[dict] = []
        resolved_target = Path(target_dir).resolve() if Path(target_dir).exists() else Path(target_dir)

        for idx, mod in enumerate(ordered_enabled_mods, 1):
            stem = mod["pak_stem"]
            # Higher priority at top (rank 1) gets 999_..001_ if prefix enabled so it mounts highest if sorted ascending
            dest_stem = f"{max(1, 1000 - idx):03d}_{stem}" if order_prefix_mode else stem
            dest_paths = {}
            sha_map = {}
            for ext in TRIAD_EXTS:
                src = Path(mod["files"][ext]["path"])
                sha = mod["files"][ext]["sha256"]
                rel_dest = f"{dest_stem}{ext}"
                file_plan.append((src, rel_dest, sha))
                dest_paths[ext] = str(resolved_target / rel_dest)
                sha_map[ext] = sha
            applied_meta.append({
                "id": mod["id"],
                "name": mod["name"],
                "priority_rank": idx,
                "order": mod["order"],
                "pak_stem": dest_stem,
            })
            staged_hook_mods.append({
                "id": mod["id"],
                "pak_stem": dest_stem,
                "pak_path": dest_paths[".pak"],
                "utoc_path": dest_paths[".utoc"],
                "ucas_path": dest_paths[".ucas"],
                "sha256": sha_map,
                "sha256_verified": True,
            })

        state_doc = stage_file_plan(target_dir, file_plan, applied_meta)

        # Write reusable mount-session.json alongside managed state when client profile is verified
        mount_session_path = Path(target_dir) / ".mod-mount-session.json"
        if hook_mode in ("observe", "apply") and client_status.get("verified"):
            prof = client_status["profile"]
            cfg = {
                "schema": "tfd.offline.mount-session.v1",
                "mode": hook_mode,
                "emit_limit": 512,
                "client_profile": {
                    "name": prof.get("name", ""),
                    "revision": prof.get("revision", ""),
                    "wildcard_rva": prof.get("wildcard_rva"),
                    "loc_fallback_mounted_check": prof.get("loc_fallback_mounted_check"),
                    "offsets": prof["offsets"],
                    "functions": prof["functions"],
                },
                "mods": staged_hook_mods,
            }
            mount_session_path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        elif mount_session_path.exists():
            mount_session_path.unlink()

        return {"staged": state_doc, "warnings": conflicts["warnings"]}

    def restore_clean(self, target_dir: Path) -> dict:
        result = restore_managed_target(target_dir)
        mount_session_path = Path(target_dir) / ".mod-mount-session.json"
        if mount_session_path.exists() and not mount_session_path.is_symlink():
            mount_session_path.unlink()
            result["removed"].append(".mod-mount-session.json")
        return result
