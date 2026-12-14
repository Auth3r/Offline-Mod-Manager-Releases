"""Stateless JSON command service for the standalone Offline MOD Manager."""
from contextlib import contextmanager
import json
import msvcrt
from pathlib import Path
import shutil
import sys
import uuid

BACKEND_ROOT = Path(__file__).resolve().parent
EXPECTED_APP_ROOT = BACKEND_ROOT.parent.resolve()
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from adapters import build_adapter  # noqa: E402
from adapters.tfd_offline import is_game_root_saved_paks  # noqa: E402
from core.archive_importer import prepare_import_workspace  # noqa: E402
from core.models import (  # noqa: E402
    DEFAULT_CATEGORIES,
    ManagerError,
    atomic_write_json,
    ensure_no_symlink,
    read_json,
    resolve_within,
    sha256_file,
    slugify_id,
)
from core.profiles_store import ProfileStore  # noqa: E402
from core.registry import ManagerConfigStore  # noqa: E402
from core.staging import read_managed_state  # noqa: E402

PREVIEW_EXTS = {".png", ".jpg", ".jpeg", ".webp"}


@contextmanager
def _data_lock(data_dir: Path):
    data_dir.mkdir(parents=True, exist_ok=True)
    lock_path = data_dir / ".manager.lock"
    with lock_path.open("a+b") as fh:
        fh.seek(0)
        msvcrt.locking(fh.fileno(), msvcrt.LK_LOCK, 1)
        try:
            yield
        finally:
            fh.seek(0)
            msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)


class ModManagerService:
    def __init__(self, app_root: Path):
        self.app_root = Path(app_root).resolve()
        self.games_dir = self.app_root / "games"
        self.data_dir = self.app_root / "data"
        self.work_dir = self.data_dir / "temp"
        self.config_store = ManagerConfigStore(self.data_dir, self.games_dir)
        self.profile_store = ProfileStore(self.data_dir)

    def _adapter(self, game_id: str):
        return build_adapter(self.config_store.games[game_id], BACKEND_ROOT / "adapters")

    def _discover_library(self, game_id: str, lib_dir: Path, adapter) -> tuple[list[dict], list[dict]]:
        lib_dir.mkdir(parents=True, exist_ok=True)
        mods: list[dict] = []
        load_errors: list[dict] = []
        for child in sorted(lib_dir.iterdir(), key=lambda p: p.name):
            if child.is_symlink() or not child.is_dir():
                continue
            if not (child / "mod.json").exists():
                continue
            try:
                mods.append(adapter.load_library_mod(child))
            except ManagerError as exc:
                load_errors.append({"dir": child.name, "error": str(exc)})
        return mods, load_errors

    def _ordered_mods(self, library_mods: list[dict], profile: dict) -> list[dict]:
        by_id = {m["id"]: dict(m) for m in library_mods}
        ordered: list[dict] = []
        for entry in profile.get("entries", []):
            mid = entry["id"]
            if mid in by_id:
                mod = by_id.pop(mid)
                mod["enabled"] = bool(entry.get("enabled", True))
                mod["order"] = int(entry.get("order", 100))
                mod["priority_rank"] = len(ordered) + 1
                ordered.append(mod)
        for mod in by_id.values():
            mod["priority_rank"] = len(ordered) + 1
            ordered.append(mod)
        return ordered

    def _sync_tfd_entry(
        self,
        cfg: dict,
        gid: str,
        gstate: dict,
        adapter,
        *,
        force_replace_stale: bool = False,
    ) -> dict:
        if not hasattr(adapter, "resolve_launch_entry_context"):
            return {}
        entry_raw = str(gstate.get("launch_entry_dir") or "").strip()
        if not entry_raw:
            return {}
        client_rev = ""
        if gstate.get("game_exe"):
            st = adapter.inspect_game_executable(gstate.get("game_exe", ""))
            client_rev = str(st.get("revision") or "")
        ctx = adapter.resolve_launch_entry_context(entry_raw, client_revision=client_rev)
        changed = False
        if ctx.get("game_exe") and not str(gstate.get("game_exe") or "").strip():
            gstate["game_exe"] = ctx["game_exe"]
            changed = True

        user_paks = str(ctx.get("user_paks_dir") or "").strip()
        cur_target = str(gstate.get("target_mod_dir") or "").strip()
        if user_paks:
            should_switch = not cur_target or is_game_root_saved_paks(cur_target, str(gstate.get("game_exe") or ""))
            if not should_switch and force_replace_stale and cur_target:
                try:
                    entry_resolved = Path(entry_raw).resolve()
                    cur_resolved = Path(cur_target).resolve()
                    if not cur_resolved.is_relative_to(entry_resolved):
                        should_switch = True
                except OSError:
                    should_switch = True
            if should_switch and cur_target != user_paks:
                if cur_target:
                    old_p = Path(cur_target)
                    try:
                        same_dest = old_p.resolve() == Path(user_paks).resolve()
                    except OSError:
                        same_dest = False
                    if not same_dest and old_p.is_dir() and not old_p.is_symlink() and (old_p / ".mod-manager-managed.json").is_file():
                        adapter.restore_clean(old_p)
                gstate["target_mod_dir"] = user_paks
                changed = True

        if changed:
            self.config_store.save(cfg)
        return ctx

    def get_state(self) -> dict:
        cfg = self.config_store.load()
        gid = cfg["active_game_id"]
        gdef = self.config_store.games[gid]
        gstate = self.config_store.game_state(cfg, gid)
        adapter = self._adapter(gid)
        self._sync_tfd_entry(cfg, gid, gstate, adapter)

        lib_dir = Path(gstate["mod_library_dir"])
        library_mods, load_errors = self._discover_library(gid, lib_dir, adapter)
        profile_id = gstate.get("active_profile") or "default"
        profile = self.profile_store.load_or_create(gid, profile_id, library_mods)
        profiles_list = self.profile_store.list_profiles(gid)
        ordered_mods = self._ordered_mods(library_mods, profile)

        client_status = adapter.inspect_game_executable(gstate.get("game_exe", ""))
        client_public = {k: v for k, v in client_status.items() if k != "profile"}

        enabled_mods = [m for m in ordered_mods if m["enabled"]]
        conflicts = adapter.detect_conflicts(enabled_mods, client_status)
        for mod in ordered_mods:
            mod["conflicts"] = conflicts["by_mod"].get(mod["id"], [])
            mod["preview_url"] = ""
            if mod.get("preview_path"):
                try:
                    mtime = int(Path(mod["preview_path"]).stat().st_mtime_ns)
                    mod["preview_url"] = f"https://mod-manager.invalid/preview/{gid}/{mod['id']}?v={mtime}"
                except OSError:
                    mod["preview_path"] = ""

        target_dir = gstate.get("target_mod_dir", "")
        managed_state = read_managed_state(Path(target_dir)) if target_dir else {"managed_files": [], "applied_mods": []}
        categories = list(dict.fromkeys([*(gstate.get("custom_categories") or []), *(gdef.get("default_categories") or DEFAULT_CATEGORIES)]))

        app_version = ""
        try:
            from core import updater as _updater
            app_version = str(_updater.load_version_info().get("version") or "")
        except Exception:
            app_version = ""

        return {
            "app_version": app_version,
            "active_game_id": gid,
            "theme": cfg.get("theme", "dark"),
            "zoom": float(cfg.get("zoom", 1.0)),
            "language": cfg.get("language", "zh-CN"),
            "games": [
                {
                    "game_id": g["game_id"],
                    "display_name": g["display_name"],
                    "short_name": g["short_name"],
                    "subtitle": g.get("subtitle", ""),
                    "mod_formats": g.get("mod_formats", []),
                    "supports_runtime_hook": bool(g.get("supports_runtime_hook")),
                    "supports_launch": bool(g.get("supports_launch", False)),
                    "supports_order_prefix": bool(g.get("supports_order_prefix")),
                    "default_mod_subdir": g.get("default_mod_subdir", ""),
                    "executable_names": g.get("executable_names", []),
                    "notes": g.get("notes", ""),
                }
                for g in self.config_store.games.values()
            ],
            "game_state": gstate,
            "client_status": client_public,
            "profiles": profiles_list,
            "active_profile": profile,
            "categories": categories,
            "mods": ordered_mods,
            "load_errors": load_errors,
            "conflicts": {
                "blocking": conflicts["blocking"],
                "warnings": conflicts["warnings"],
            },
            "managed_status": {
                "target_dir": target_dir,
                "managed_count": len(managed_state.get("managed_files", [])),
                "applied_mods": managed_state.get("applied_mods", []),
                "updated_utc": managed_state.get("updated_utc", ""),
            },
        }

    def _validate_stage_dir(self, raw_stage: str | None) -> Path:
        if not raw_stage or not isinstance(raw_stage, str):
            raise ManagerError("缺少有效的 stage_dir")
        work_resolved = self.work_dir.resolve()
        stage_p = Path(raw_stage)
        ensure_no_symlink(stage_p, "stage_dir")
        resolved = stage_p.resolve(strict=True)
        if not resolved.is_relative_to(work_resolved) or resolved == work_resolved:
            raise ManagerError("stage_dir 不在临时导入工作区内")
        return resolved

    def _commit_import(self, gid: str, gstate: dict, data: dict) -> list[str]:
        stage_root = self._validate_stage_dir(data.get("stage_dir"))
        lib_dir = Path(gstate["mod_library_dir"])
        ensure_no_symlink(lib_dir.parent if not lib_dir.exists() else lib_dir, "mod_library_dir")
        lib_dir.mkdir(parents=True, exist_ok=True)
        lib_resolved = lib_dir.resolve(strict=True)

        items = data.get("items") or []
        if not items:
            raise ManagerError("没有可导入的 MOD 条目")

        # Build atomically inside lib_dir staging folder (same volume for rename)
        txn_dir = lib_resolved / f".import-txn-{uuid.uuid4().hex}"
        txn_dir.mkdir(parents=True, exist_ok=True)
        moved_dests: list[Path] = []
        imported_ids: list[str] = []
        reserved_ids: set[str] = set()

        try:
            for item in items:
                base_id = slugify_id(str(item.get("id") or item.get("name") or "mod"))
                mod_id = base_id
                idx = 2
                while mod_id in reserved_ids or (lib_resolved / mod_id).exists():
                    mod_id = f"{base_id}-{idx}"
                    idx += 1
                reserved_ids.add(mod_id)

                staging_mod = txn_dir / mod_id
                staging_mod.mkdir(parents=True, exist_ok=True)
                staging_resolved = staging_mod.resolve(strict=True)

                files_out = {}
                files_map = item.get("files") or {}
                if not files_map:
                    raise ManagerError(f"导入条目 {mod_id} 缺少文件列表")
                for ext_key, meta in files_map.items():
                    src_raw = Path(str(meta.get("path", "")))
                    ensure_no_symlink(src_raw, ext_key)
                    src = src_raw.resolve(strict=True)
                    if not src.is_relative_to(stage_root) or not src.is_file():
                        raise ManagerError(f"导入源文件不在临时工作区内: {src_raw.name}")

                    raw_rel = str(meta.get("relative_path") or "")
                    if gid == "tfd-offline":
                        rel_name = Path(raw_rel).name
                        if not rel_name or rel_name in (".", ".."):
                            raise ManagerError("无效 TFD 文件名")
                    else:
                        rel_name = resolve_within(staging_resolved, raw_rel, ext_key).relative_to(staging_resolved).as_posix()

                    dst = (staging_resolved / rel_name).resolve()
                    if not dst.is_relative_to(staging_resolved):
                        raise ManagerError(f"导入目标路径越界: {raw_rel}")
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(src, dst)
                    files_out[ext_key] = {
                        "path": Path(rel_name).as_posix(),
                        "sha256": sha256_file(dst),
                        "bytes": dst.stat().st_size,
                    }

                preview_rel = ""
                prev_raw = str(item.get("preview_source") or "").strip()
                if prev_raw:
                    prev_p = Path(prev_raw)
                    ensure_no_symlink(prev_p, "preview")
                    prev_src = prev_p.resolve(strict=True)
                    if not prev_src.is_relative_to(stage_root) or not prev_src.is_file():
                        raise ManagerError("预览图文件不在临时工作区内")
                    if prev_src.suffix.lower() not in PREVIEW_EXTS:
                        raise ManagerError("不支持的预览图格式")
                    preview_rel = f"preview{prev_src.suffix.lower()}"
                    shutil.copy2(prev_src, staging_resolved / preview_rel)

                schema = "tfd.offline.mod.v1" if gid == "tfd-offline" else "omm.generic-mod.v1"
                manifest = {
                    "schema": schema,
                    "id": mod_id,
                    "name": str(item.get("name") or mod_id).strip(),
                    "version": str(item.get("version") or "1.0.0"),
                    "author": str(item.get("author") or ""),
                    "category": str(item.get("category") or "服装"),
                    "pak_stem": str(item.get("pak_stem") or mod_id),
                    "enabled": True,
                    "order": 9999,
                    "client_revisions": list(item.get("client_revisions") or ["*"]),
                    "target_character": str(item.get("target_character") or ""),
                    "target_slot": str(item.get("target_slot") or ""),
                    "notes": str(item.get("notes") or ""),
                    "preview": preview_rel,
                    "files": files_out,
                }
                atomic_write_json(staging_resolved / "mod.json", manifest)

                final_dest = lib_resolved / mod_id
                staging_resolved.rename(final_dest)
                moved_dests.append(final_dest)
                imported_ids.append(mod_id)
        except Exception:
            for d in moved_dests:
                shutil.rmtree(d, ignore_errors=True)
            raise
        finally:
            shutil.rmtree(txn_dir, ignore_errors=True)

        shutil.rmtree(stage_root, ignore_errors=True)
        return imported_ids

    def handle(self, action: str, payload: dict | None = None) -> dict:
        with _data_lock(self.data_dir):
            return self._handle_locked(action, payload)

    def _handle_locked(self, action: str, payload: dict | None = None) -> dict:
        data = payload or {}
        if action == "get-state":
            return {"ok": True, "state": self.get_state()}

        cfg = self.config_store.load()
        gid = cfg["active_game_id"]
        gstate = self.config_store.game_state(cfg, gid)
        adapter = self._adapter(gid)

        if action == "select-game":
            next_gid = data.get("game_id", "")
            if next_gid not in self.config_store.games:
                raise ManagerError(f"不支持的游戏: {next_gid}")
            cfg["active_game_id"] = next_gid
            self.config_store.save(cfg)
            return {"ok": True, "state": self.get_state()}

        if action == "set-ui-prefs":
            if data.get("theme") in ("dark", "light"):
                cfg["theme"] = data["theme"]
            if "zoom" in data:
                z = float(data["zoom"])
                if 0.7 <= z <= 1.6:
                    cfg["zoom"] = z
            if data.get("language") in ("zh-CN", "en"):
                cfg["language"] = data["language"]
            self.config_store.save(cfg)
            return {"ok": True, "state": self.get_state()}

        if action == "set-game-paths":
            if "game_exe" in data:
                exe_val = str(data["game_exe"] or "").strip()
                gstate["game_exe"] = exe_val
                if exe_val and not gstate.get("target_mod_dir") and not self.config_store.games[gid].get("supports_launch"):
                    exe_p = Path(exe_val)
                    if exe_p.parent.name.lower() == "win64" and exe_p.parent.parent.name.lower() == "binaries":
                        m1_dir = exe_p.parent.parent.parent
                        gstate["target_mod_dir"] = str(m1_dir / self.config_store.games[gid]["default_mod_subdir"])
            if "target_mod_dir" in data:
                gstate["target_mod_dir"] = str(data["target_mod_dir"] or "").strip()
            if "launch_entry_dir" in data:
                entry_val = str(data["launch_entry_dir"] or "").strip()
                if entry_val:
                    ep = Path(entry_val)
                    ensure_no_symlink(ep, "launch_entry_dir")
                    if not ep.is_dir() or not (ep / "offline_entry.py").is_file() or not (ep / "runtime" / "python.exe").is_file():
                        raise ManagerError("无效的启动入口目录：需包含 offline_entry.py 与 runtime\\python.exe")
                    gstate["launch_entry_dir"] = str(ep.resolve())
                else:
                    gstate["launch_entry_dir"] = ""
            if "mod_library_dir" in data and str(data["mod_library_dir"]).strip():
                gstate["mod_library_dir"] = str(Path(data["mod_library_dir"]).resolve())
            if data.get("hook_mode") in ("off", "observe", "apply"):
                gstate["hook_mode"] = data["hook_mode"]
            if "order_prefix_mode" in data:
                gstate["order_prefix_mode"] = bool(data["order_prefix_mode"])
            self.config_store.save(cfg)
            self._sync_tfd_entry(cfg, gid, gstate, adapter, force_replace_stale=("launch_entry_dir" in data))
            return {"ok": True, "state": self.get_state()}

        if action == "inspect-import":
            raw_paths = [Path(p) for p in data.get("paths", []) if str(p).strip()]
            stage_dir = prepare_import_workspace(raw_paths, self.work_dir)
            try:
                candidates = adapter.inspect_import_candidates(stage_dir)
            except Exception:
                shutil.rmtree(stage_dir, ignore_errors=True)
                raise
            return {"ok": True, "stage_dir": str(stage_dir), "candidates": candidates}

        if action == "cancel-import":
            stage_dir = data.get("stage_dir")
            if stage_dir:
                p = Path(stage_dir).resolve()
                if p.is_relative_to(self.work_dir.resolve()) and p != self.work_dir.resolve():
                    shutil.rmtree(p, ignore_errors=True)
            return {"ok": True}

        if action == "commit-import":
            imported_ids = self._commit_import(gid, gstate, data)
            return {"ok": True, "imported_ids": imported_ids, "state": self.get_state()}

        if action == "update-mod":
            lib_dir = Path(gstate["mod_library_dir"])
            mod_id = str(data.get("id", ""))
            mdir = (lib_dir / mod_id).resolve()
            if not mdir.is_relative_to(lib_dir.resolve()) or not (mdir / "mod.json").is_file():
                raise ManagerError(f"找不到 MOD: {mod_id}")
            doc = read_json(mdir / "mod.json")
            for field in ("name", "category", "author", "version", "target_character", "target_slot", "notes"):
                if field in data:
                    doc[field] = str(data[field] or "")
            if isinstance(data.get("client_revisions"), list):
                doc["client_revisions"] = [str(x) for x in data["client_revisions"] if str(x).strip()] or ["*"]
            prev_src = str(data.get("preview_source") or "").strip()
            if prev_src:
                ps = Path(prev_src)
                ensure_no_symlink(ps, "preview")
                if not ps.is_file() or ps.suffix.lower() not in PREVIEW_EXTS:
                    raise ManagerError("无效的预览图文件")
                preview_rel = f"preview{ps.suffix.lower()}"
                shutil.copy2(ps, mdir / preview_rel)
                doc["preview"] = preview_rel
            atomic_write_json(mdir / "mod.json", doc)
            return {"ok": True, "state": self.get_state()}

        if action == "delete-mod":
            lib_dir = Path(gstate["mod_library_dir"])
            mod_id = str(data.get("id", ""))
            mdir = (lib_dir / mod_id).resolve()
            if not mdir.is_relative_to(lib_dir.resolve()) or not mdir.is_dir():
                raise ManagerError(f"找不到 MOD: {mod_id}")
            shutil.rmtree(mdir)
            return {"ok": True, "state": self.get_state()}

        lib_mods, _ = self._discover_library(gid, Path(gstate["mod_library_dir"]), adapter)
        profile_id = gstate.get("active_profile") or "default"
        profile = self.profile_store.load_or_create(gid, profile_id, lib_mods)

        if action == "toggle-mod":
            self.profile_store.toggle_mod(gid, profile, str(data.get("id", "")), bool(data.get("enabled", True)))
            return {"ok": True, "state": self.get_state()}

        if action == "reorder-mods":
            ordered_ids = [str(x) for x in data.get("ordered_ids", [])]
            self.profile_store.set_order(gid, profile, ordered_ids)
            return {"ok": True, "state": self.get_state()}

        if action == "create-profile":
            clone = profile if data.get("clone", True) else None
            created = self.profile_store.create(gid, str(data.get("name", "")), lib_mods, clone_from=clone)
            gstate["active_profile"] = created["id"]
            self.config_store.save(cfg)
            return {"ok": True, "state": self.get_state()}

        if action == "switch-profile":
            next_pid = str(data.get("profile_id", ""))
            self.profile_store.load_or_create(gid, next_pid, lib_mods)
            gstate["active_profile"] = next_pid
            self.config_store.save(cfg)
            return {"ok": True, "state": self.get_state()}

        if action == "delete-profile":
            del_pid = str(data.get("profile_id", ""))
            self.profile_store.delete(gid, del_pid)
            if gstate.get("active_profile") == del_pid:
                gstate["active_profile"] = "default"
                self.config_store.save(cfg)
            return {"ok": True, "state": self.get_state()}

        if action == "add-category":
            cat = str(data.get("category", "")).strip()
            if not cat:
                raise ManagerError("分类名称不能为空")
            cats = list(gstate.get("custom_categories") or [])
            if cat not in cats:
                cats.append(cat)
                gstate["custom_categories"] = cats
                self.config_store.save(cfg)
            return {"ok": True, "state": self.get_state()}

        if action == "prepare-launch":
            if not self.config_store.games[gid].get("supports_launch"):
                raise ManagerError(f"{self.config_store.games[gid]['display_name']} 尚未接入一键启动驱动")
            entry_raw = str(gstate.get("launch_entry_dir") or "").strip()
            if not entry_raw:
                raise ManagerError("请先在“路径与配置”中选择隔离启动入口目录")
            entry_p = Path(entry_raw)
            ensure_no_symlink(entry_p, "launch_entry_dir")
            entry_resolved = entry_p.resolve(strict=True)
            runtime_py = entry_resolved / "runtime" / "python.exe"
            if not (entry_resolved / "offline_entry.py").is_file() or not runtime_py.is_file():
                raise ManagerError("启动入口目录缺少 offline_entry.py 或 runtime\\python.exe")
            if not (entry_resolved / "config" / "runtime.local.xml").is_file():
                raise ManagerError("启动入口缺少 config\\runtime.local.xml，请先在独立启动器中完成首次配置")

            client_status = adapter.inspect_game_executable(gstate.get("game_exe", ""))
            if not client_status.get("verified"):
                raise ManagerError(client_status.get("message") or "请先在配置中选择已通过校验的游戏主程序")

            entry_ctx = self._sync_tfd_entry(cfg, gid, gstate, adapter)
            hook_mode = gstate.get("hook_mode", "off")
            target_dir = str(gstate.get("target_mod_dir") or "").strip()
            if not target_dir:
                raise ManagerError("请先配置当前游戏的 MOD 部署目录")
            target_p = Path(target_dir)
            ensure_no_symlink(target_p, "target_mod_dir")
            expected_user_paks = str(entry_ctx.get("user_paks_dir") or "").strip()
            if hook_mode in ("observe", "apply"):
                if is_game_root_saved_paks(target_p, str(gstate.get("game_exe") or "")):
                    raise ManagerError(
                        "当前 MOD 部署目录指向游戏本体 M1\\Saved\\Paks，但 TFD 离线启动器使用 -UserDir 隔离目录，游戏不会从此目录读包。"
                        + (f"请改设为: {expected_user_paks}" if expected_user_paks else "请在“路径与配置”重新选择隔离启动入口自动识别。")
                    )
                if expected_user_paks and target_p.resolve() != Path(expected_user_paks).resolve():
                    raise ManagerError(
                        f"MOD 部署目录与启动器当前 -UserDir 不一致！启动器实际读取: {expected_user_paks}，当前部署目录为: {target_dir}。请更新部署目录后重新点击“应用部署”。"
                    )

            mount_session_str = ""
            mod_count = 0
            if hook_mode in ("observe", "apply"):
                ordered = self._ordered_mods(lib_mods, profile)
                enabled = [m for m in ordered if m["enabled"]]
                conflicts = adapter.detect_conflicts(enabled, client_status)
                if conflicts["blocking"]:
                    raise ConflictError("存在阻塞性冲突，无法启动: " + "; ".join(conflicts["blocking"]))
                session_p = target_p / ".mod-mount-session.json"
                if not session_p.is_file() or session_p.is_symlink():
                    raise ManagerError("请先点击“应用部署”生成挂载会话后再启动")
                session_doc = read_json(session_p)
                if session_doc.get("schema") != "tfd.offline.mount-session.v1":
                    raise ManagerError("挂载会话格式不受支持，请重新点击“应用部署”")
                for mod in session_doc.get("mods") or []:
                    for k_path, ext in (("pak_path", ".pak"), ("utoc_path", ".utoc"), ("ucas_path", ".ucas")):
                        fp = Path(str(mod.get(k_path) or ""))
                        ensure_no_symlink(fp, ext)
                        if not fp.is_file():
                            raise ManagerError(f"已部署文件缺失，请重新“应用部署”: {fp.name}")
                        expected_sha = str((mod.get("sha256") or {}).get(ext) or "").lower()
                        if expected_sha and sha256_file(fp) != expected_sha:
                            raise ManagerError(f"已部署文件摘要校验失败，请重新“应用部署”: {fp.name}")
                mount_session_str = str(session_p.resolve())
                mod_count = len(session_doc.get("mods") or [])

            return {
                "ok": True,
                "launch": {
                    "game_id": gid,
                    "entry_dir": str(entry_resolved),
                    "runtime_python": str(runtime_py),
                    "runner_script": str((BACKEND_ROOT / "tfd_launch_runner.py").resolve()),
                    "target_mod_dir": str(target_p.resolve()),
                    "mount_session_json": mount_session_str,
                    "observer_js": str(adapter.observer_js_path.resolve()),
                    "hook_mode": hook_mode,
                    "client_revision": str(client_status.get("revision") or ""),
                    "mod_count": mod_count,
                },
            }

        if action == "apply-mods":
            self._sync_tfd_entry(cfg, gid, gstate, adapter)
            target_dir = str(gstate.get("target_mod_dir") or "").strip()
            if not target_dir:
                raise ManagerError("请先在“路径与配置”中选择当前游戏的 MOD 部署目录或隔离启动入口")
            ordered = self._ordered_mods(lib_mods, profile)
            enabled = [m for m in ordered if m["enabled"]]
            client_status = adapter.inspect_game_executable(gstate.get("game_exe", ""))
            if hasattr(adapter, "resolve_launch_entry_context") and is_game_root_saved_paks(target_dir, str(gstate.get("game_exe") or "")):
                raise ManagerError("TFD 离线版使用独立 UserDir，不能将 MOD 部署到游戏本体 M1\\Saved\\Paks；请先选择下方的“隔离启动入口”自动定位 UserDir\\Saved\\Paks")
            result = adapter.apply_mods(
                enabled,
                Path(target_dir),
                hook_mode=gstate.get("hook_mode", "off"),
                order_prefix_mode=bool(gstate.get("order_prefix_mode", False)),
                client_status=client_status,
            )
            return {"ok": True, "result": result, "state": self.get_state()}

        if action == "restore-clean":
            target_dir = str(gstate.get("target_mod_dir") or "").strip()
            if not target_dir:
                raise ManagerError("尚未配置目标 MOD 目录")
            result = adapter.restore_clean(Path(target_dir))
            return {"ok": True, "result": result, "state": self.get_state()}

        raise ManagerError(f"未知操作: {action}")


UPDATE_ACTIONS = frozenset({
    "check-update",
    "prepare-update",
    "consume-update-result",
})


def dispatch_request(action: str, payload: dict | None, app_root: Path) -> dict:
    payload = payload or {}
    if not isinstance(payload, dict):
        raise ManagerError("请求参数必须为 JSON 对象")

    if action == "apply-update":
        return {"ok": False, "error_code": "host_only_action", "error": "apply-update 仅允许由宿主协调执行"}

    if action in UPDATE_ACTIONS:
        from core import updater

        try:
            if action == "check-update":
                if any(k not in ("manual",) for k in payload.keys()):
                    raise updater.UpdateError("invalid_request", "Unexpected fields in check-update payload")
                return updater.check_update()
            if action == "prepare-update":
                if set(payload.keys()) != {"expected_version", "expected_manifest_sha256"}:
                    raise updater.UpdateError("invalid_request", "prepare-update requires exact expected_version and expected_manifest_sha256")
                return updater.prepare_update(
                    app_root,
                    expected_version=str(payload["expected_version"]),
                    expected_manifest_sha256=str(payload["expected_manifest_sha256"]),
                )
            if action == "consume-update-result":
                if payload:
                    raise updater.UpdateError("invalid_request", "consume-update-result takes no payload fields")
                return {"ok": True, "result": updater.consume_update_result(app_root)}
        except updater.UpdateError as exc:
            return {"ok": False, "error_code": exc.code, "error": exc.message, "error_type": "UpdateError"}

    svc = ModManagerService(app_root)
    return svc.handle(action, payload)


def main(argv=None) -> int:
    try:
        raw = sys.stdin.read()
        req = json.loads(raw) if raw.strip() else {}
        if not isinstance(req, dict):
            raise ValueError("请求格式必须为 JSON 对象")
        requested_root = req.get("app_root")
        if requested_root is not None and Path(str(requested_root)).resolve() != EXPECTED_APP_ROOT:
            raise PermissionError("拒绝访问非当前管理器根目录")
        resp = dispatch_request(str(req.get("action") or "get-state"), req.get("payload"), EXPECTED_APP_ROOT)
        print(json.dumps(resp, ensure_ascii=False))
        return 0
    except ManagerError as exc:
        print(json.dumps({"ok": False, "error": str(exc), "error_type": type(exc).__name__}, ensure_ascii=False))
        return 0
    except Exception as exc:
        print(json.dumps({"ok": False, "error": str(exc), "error_type": type(exc).__name__}, ensure_ascii=False))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
