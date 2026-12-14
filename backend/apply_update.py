"""Standalone, stdlib-only out-of-process transactional update applier for Offline MOD Manager.

Executed from %TEMP% via bundled runtime\\python.exe -I -B -X utf8 so it has ZERO imports
from the replaceable application tree (`backend/`, `ui/`, `games/`, `ModManager.exe`).
NEVER reads, writes, enumerates, or deletes anything inside `data/` or `runtime/`.
"""
from __future__ import annotations

import argparse
import ctypes
from ctypes import wintypes
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import stat
import subprocess
import sys
import time

UPDATE_WORKSPACE_NAME = ".omm-update"
STAGE_SCHEMA = "omm.update-stage.v1"
JOURNAL_SCHEMA = "omm.update-journal.v1"
RESULT_SCHEMA = "omm.update-result.v1"
RETRY_DELAYS_SECONDS = (0.1, 0.2, 0.4, 0.8, 1.6, 2.0)

ROOT_FILES = frozenset({"ModManager.exe", "ModManager.exe.config", "README.md"})
ROOT_DIRECTORIES = frozenset({"backend", "ui", "games"})
HEX64_RE = re.compile(r"^[0-9a-f]{64}$")
TX_RE = re.compile(r"^[0-9a-f]{32}$")
SEMVER_RE = re.compile(r"^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$")

SYNCHRONIZE = 0x00100000
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
WAIT_OBJECT_0 = 0x00000000
WAIT_TIMEOUT = 0x00000102
FILE_ATTRIBUTE_REPARSE_POINT = 0x0400
ERROR_ALREADY_EXISTS = 183


class _FILETIME(ctypes.Structure):
    _fields_ = [("dwLowDateTime", wintypes.DWORD), ("dwHighDateTime", wintypes.DWORD)]


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            b = f.read(65536)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def _is_reparse_point(path: Path) -> bool:
    if os.name == "nt":
        try:
            attrs = ctypes.windll.kernel32.GetFileAttributesW(str(path))
            if attrs != 0xFFFFFFFF and (attrs & FILE_ATTRIBUTE_REPARSE_POINT):
                return True
        except Exception:
            pass
    try:
        return stat.S_ISLNK(os.lstat(path).st_mode)
    except OSError:
        return False


def _ensure_safe_rel_path(rel: str) -> list[str]:
    if not isinstance(rel, str) or not rel or "\\" in rel or rel.startswith("/") or "//" in rel:
        raise ValueError(f"Unsafe relative path: {rel!r}")
    parts = rel.split("/")
    for p in parts:
        if not p or p in (".", "..") or ":" in p:
            raise ValueError(f"Unsafe path component: {rel!r}")
    top = parts[0]
    if top.lower() in ("data", "runtime", UPDATE_WORKSPACE_NAME.lower()):
        raise ValueError(f"Forbidden path: {rel!r}")
    if len(parts) == 1:
        if top not in ROOT_FILES:
            raise ValueError(f"Disallowed root file: {rel!r}")
    else:
        if top not in ROOT_DIRECTORIES:
            raise ValueError(f"Disallowed root dir: {rel!r}")
    return parts


def _ensure_ancestors_safe(app_root: Path, target: Path) -> None:
    root = app_root.resolve()
    if _is_reparse_point(root):
        raise RuntimeError(f"Unsafe root reparse point: {root}")
    cur = root
    for part in target.relative_to(root).parts:
        cur = cur / part
        if cur.exists() or cur.is_symlink():
            if _is_reparse_point(cur):
                raise RuntimeError(f"Refusing reparse point/symlink: {cur}")


def _atomic_write_json(path: Path, obj: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = (json.dumps(obj, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    tmp = path.with_name(f".{path.name}.{secrets.token_hex(6)}.tmp")
    with tmp.open("wb") as f:
        f.write(raw)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def _acquire_writer_mutex(app_root: Path):
    if os.name != "nt":
        return None
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateMutexW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR]
    k32.CreateMutexW.restype = wintypes.HANDLE
    k32.CloseHandle.argtypes = [wintypes.HANDLE]
    k32.CloseHandle.restype = wintypes.BOOL
    key = hashlib.sha256(str(app_root.resolve()).lower().encode("utf-8")).hexdigest()[:24]
    name = f"Local\\OfflineModManager_UpdateWriter_{key}"
    ctypes.set_last_error(0)
    handle = k32.CreateMutexW(None, True, name)
    err = ctypes.get_last_error()
    if not handle:
        raise RuntimeError(f"Failed to create writer mutex: {err}")
    if err == ERROR_ALREADY_EXISTS:
        k32.CloseHandle(handle)
        raise RuntimeError("Another update applier is already running for this installation")
    return handle


def _release_mutex(handle) -> None:
    if os.name == "nt" and handle:
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        try:
            k32.ReleaseMutex(handle)
        except Exception:
            pass
        try:
            k32.CloseHandle(handle)
        except Exception:
            pass


def open_parent_process(pid: int, expected_creation_time: int | None) -> int | None:
    if os.name != "nt" or pid <= 0:
        return None
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    k32.OpenProcess.restype = wintypes.HANDLE
    k32.GetProcessTimes.argtypes = [
        wintypes.HANDLE,
        ctypes.POINTER(_FILETIME),
        ctypes.POINTER(_FILETIME),
        ctypes.POINTER(_FILETIME),
        ctypes.POINTER(_FILETIME),
    ]
    k32.GetProcessTimes.restype = wintypes.BOOL
    k32.CloseHandle.argtypes = [wintypes.HANDLE]
    k32.CloseHandle.restype = wintypes.BOOL

    handle = k32.OpenProcess(SYNCHRONIZE | PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        return None

    if expected_creation_time is not None and expected_creation_time > 0:
        ct, et, kt, ut = _FILETIME(), _FILETIME(), _FILETIME(), _FILETIME()
        if not k32.GetProcessTimes(handle, ctypes.byref(ct), ctypes.byref(et), ctypes.byref(kt), ctypes.byref(ut)):
            k32.CloseHandle(handle)
            return None
        actual = (ct.dwHighDateTime << 32) | ct.dwLowDateTime
        if actual != expected_creation_time:
            k32.CloseHandle(handle)
            raise RuntimeError(f"Parent PID creation time mismatch: {actual} != {expected_creation_time}")
    return int(handle)


def wait_for_parent(process_handle: int | None, timeout_ms: int = 20_000) -> None:
    if os.name != "nt" or not process_handle:
        return
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    k32.WaitForSingleObject.restype = wintypes.DWORD
    k32.CloseHandle.argtypes = [wintypes.HANDLE]
    k32.CloseHandle.restype = wintypes.BOOL
    try:
        rc = k32.WaitForSingleObject(wintypes.HANDLE(process_handle), int(timeout_ms))
        if rc == WAIT_TIMEOUT:
            raise TimeoutError("parent_timeout")
        if rc != WAIT_OBJECT_0:
            raise RuntimeError(f"WaitForSingleObject failed: {rc}")
    finally:
        k32.CloseHandle(wintypes.HANDLE(process_handle))


def validate_stage(app_root: Path, transaction_id: str, target_version: str, expected_stage_sha256: str) -> dict:
    if not TX_RE.fullmatch(transaction_id):
        raise ValueError("Invalid transaction_id")
    if not SEMVER_RE.fullmatch(target_version):
        raise ValueError("Invalid target_version")
    if not HEX64_RE.fullmatch(expected_stage_sha256):
        raise ValueError("Invalid stage_sha256")

    tx_dir = app_root / UPDATE_WORKSPACE_NAME / "stage" / target_version / transaction_id
    manifest_path = tx_dir / "stage-manifest.json"
    payload_dir = tx_dir / "payload"
    if not manifest_path.is_file() or not payload_dir.is_dir():
        raise FileNotFoundError(f"Missing stage files in {tx_dir}")
    _ensure_ancestors_safe(app_root, manifest_path)
    _ensure_ancestors_safe(app_root, payload_dir)

    raw = manifest_path.read_bytes()
    actual_sha = hashlib.sha256(raw).hexdigest()
    if actual_sha != expected_stage_sha256:
        raise ValueError(f"Stage manifest SHA-256 mismatch: {actual_sha} != {expected_stage_sha256}")

    doc = json.loads(raw.decode("utf-8"))
    if doc.get("schema") != STAGE_SCHEMA:
        raise ValueError("Unexpected stage manifest schema")
    if doc.get("transaction_id") != transaction_id or doc.get("to_version") != target_version:
        raise ValueError("Stage manifest metadata mismatch")

    files = doc.get("files")
    if not isinstance(files, list) or not files:
        raise ValueError("Stage manifest has no files")

    for rec in files:
        rel = rec["path"]
        parts = _ensure_safe_rel_path(rel)
        src = payload_dir.joinpath(*parts)
        if not src.is_file() or _is_reparse_point(src):
            raise FileNotFoundError(f"Missing staged payload file: {rel}")
        if _sha256_file(src) != rec["sha256"]:
            raise ValueError(f"Staged payload hash mismatch: {rel}")

    doc["_tx_dir"] = str(tx_dir)
    doc["_payload_dir"] = str(payload_dir)
    return doc


def _replacement_sort_key(rel: str) -> tuple[int, str]:
    if rel == "ModManager.exe":
        return (7, rel)
    if rel == "backend/core/version.json":
        return (6, rel)
    if rel == "ModManager.exe.config":
        return (5, rel)
    if rel == "README.md":
        return (4, rel)
    if rel.startswith("games/"):
        return (3, rel)
    if rel.startswith("ui/"):
        return (2, rel)
    return (1, rel)


def _is_retryable_win_error(exc: OSError) -> bool:
    winerr = getattr(exc, "winerror", None)
    # 5=Access Denied (transient lock during AV scan/exe close), 32=Sharing Violation, 33=Lock Violation
    return winerr in (5, 32, 33)


def replace_verified(source: Path, destination: Path, expected_sha256: str, retry_delays=RETRY_DELAYS_SECONDS) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    tmp = destination.with_name(f".{destination.name}.omm-{secrets.token_hex(4)}.tmp")
    try:
        with source.open("rb") as sf, tmp.open("wb") as df:
            shutil.copyfileobj(sf, df, 65536)
            df.flush()
            os.fsync(df.fileno())
        if _sha256_file(tmp) != expected_sha256:
            raise RuntimeError(f"Temporary copy hash mismatch for {destination.name}")

        last_exc: OSError | None = None
        for attempt, delay in enumerate((0.0, *retry_delays)):
            if delay > 0:
                time.sleep(delay)
            try:
                os.replace(tmp, destination)
                last_exc = None
                break
            except OSError as exc:
                last_exc = exc
                if not _is_retryable_win_error(exc) or attempt == len(retry_delays):
                    raise
        if last_exc is not None:
            raise last_exc

        if _sha256_file(destination) != expected_sha256:
            raise RuntimeError(f"Post-replace verification failed for {destination.name}")
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass


def write_result(app_root: Path, result: dict) -> None:
    _atomic_write_json(app_root / UPDATE_WORKSPACE_NAME / "result.json", result)


def _cleanup_old_backups(app_root: Path, keep_tx_id: str) -> None:
    broot = app_root / UPDATE_WORKSPACE_NAME / "backup"
    if not broot.is_dir():
        return
    for ver_dir in list(broot.iterdir()):
        if not ver_dir.is_dir():
            continue
        for tx_dir in list(ver_dir.iterdir()):
            if tx_dir.name != keep_tx_id:
                shutil.rmtree(tx_dir, ignore_errors=True)
        try:
            if not any(ver_dir.iterdir()):
                ver_dir.rmdir()
        except OSError:
            pass


def rollback_transaction(app_root: Path, journal: dict, retry_delays=RETRY_DELAYS_SECONDS) -> dict:
    journal_path = app_root / UPDATE_WORKSPACE_NAME / "journal.json"
    backup_root = app_root / UPDATE_WORKSPACE_NAME / "backup" / journal["from_version"] / journal["transaction_id"]
    journal["phase"] = "ROLLING_BACK"
    _atomic_write_json(journal_path, journal)

    recovery_required = False
    for entry in reversed(journal["files"]):
        st = entry.get("state")
        if st not in ("replacing", "replaced"):
            continue
        rel = entry["path"]
        parts = _ensure_safe_rel_path(rel)
        dst = app_root.joinpath(*parts)
        try:
            _ensure_ancestors_safe(app_root, dst)
            if entry["existed"]:
                old_sha = entry["old_sha256"]
                if dst.is_file():
                    cur_sha = _sha256_file(dst)
                    if cur_sha == old_sha:
                        entry["state"] = "restored"
                        continue
                    if cur_sha != entry["new_sha256"]:
                        # Unexpected third hash: preserve file, require manual recovery
                        recovery_required = True
                        entry["state"] = "conflict"
                        continue
                bak = backup_root.joinpath(*parts)
                if not bak.is_file() or _sha256_file(bak) != old_sha:
                    recovery_required = True
                    entry["state"] = "backup_missing"
                    continue
                replace_verified(bak, dst, old_sha, retry_delays=retry_delays)
                entry["state"] = "restored"
            else:
                if dst.is_file():
                    cur_sha = _sha256_file(dst)
                    if cur_sha == entry["new_sha256"]:
                        dst.unlink()
                    else:
                        recovery_required = True
                        entry["state"] = "conflict"
                        continue
                entry["state"] = "removed"
        except Exception:
            recovery_required = True
            entry["state"] = "rollback_failed"

    # Remove only empty directories created by this transaction (in reverse depth order)
    for rel_dir in reversed(journal.get("created_dirs", [])):
        try:
            parts = _ensure_safe_rel_path(rel_dir)
            d = app_root.joinpath(*parts)
            if d.is_dir() and not any(d.iterdir()):
                d.rmdir()
        except Exception:
            pass

    journal["phase"] = "RECOVERY_REQUIRED" if recovery_required else "ROLLED_BACK"
    _atomic_write_json(journal_path, journal)
    if not recovery_required:
        try:
            journal_path.unlink()
        except OSError:
            pass
    return journal


def apply_transaction(app_root: Path, stage: dict, retry_delays=RETRY_DELAYS_SECONDS) -> dict:
    app_root = app_root.resolve()
    tx_id = stage["transaction_id"]
    from_ver = stage["from_version"]
    to_ver = stage["to_version"]
    payload_dir = Path(stage["_payload_dir"])
    journal_path = app_root / UPDATE_WORKSPACE_NAME / "journal.json"
    backup_root = app_root / UPDATE_WORKSPACE_NAME / "backup" / from_ver / tx_id

    ordered = sorted(stage["files"], key=lambda r: _replacement_sort_key(r["path"]))
    journal_files = []
    created_dirs: list[str] = []

    for rec in ordered:
        rel = rec["path"]
        parts = _ensure_safe_rel_path(rel)
        dst = app_root.joinpath(*parts)
        _ensure_ancestors_safe(app_root, dst)
        existed = dst.is_file()
        old_sha = _sha256_file(dst) if existed else None
        if existed and old_sha == rec["sha256"]:
            continue
        # Track newly created parent directories (excluding root dirs that already exist)
        cur = app_root
        for i in range(len(parts) - 1):
            cur = cur / parts[i]
            rel_d = "/".join(parts[: i + 1])
            if not cur.exists() and rel_d not in created_dirs:
                created_dirs.append(rel_d)
        journal_files.append({
            "path": rel,
            "existed": existed,
            "old_sha256": old_sha,
            "new_sha256": rec["sha256"],
            "state": "pending",
        })

    journal = {
        "schema": JOURNAL_SCHEMA,
        "transaction_id": tx_id,
        "from_version": from_ver,
        "to_version": to_ver,
        "phase": "BACKING_UP",
        "created_dirs": created_dirs,
        "files": journal_files,
    }
    _atomic_write_json(journal_path, journal)

    # Phase 1: Backup all existing files that will change
    try:
        for entry in journal["files"]:
            if not entry["existed"]:
                continue
            parts = _ensure_safe_rel_path(entry["path"])
            src = app_root.joinpath(*parts)
            bak = backup_root.joinpath(*parts)
            bak.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, bak)
            if _sha256_file(bak) != entry["old_sha256"]:
                raise RuntimeError(f"Backup hash verification failed for {entry['path']}")
        journal["phase"] = "BACKUP_COMPLETE"
        _atomic_write_json(journal_path, journal)
    except Exception as exc:
        try:
            journal_path.unlink()
        except OSError:
            pass
        result = {
            "schema": RESULT_SCHEMA,
            "transaction_id": tx_id,
            "status": "failed",
            "from_version": from_ver,
            "to_version": to_ver,
            "completed_at": _utc_now(),
            "error_code": "backup_failed",
            "error_detail": str(exc),
            "recovery_required": False,
        }
        write_result(app_root, result)
        return result

    # Phase 2: Replace files in deterministic order
    journal["phase"] = "APPLYING"
    _atomic_write_json(journal_path, journal)
    try:
        for entry in journal["files"]:
            parts = _ensure_safe_rel_path(entry["path"])
            src = payload_dir.joinpath(*parts)
            dst = app_root.joinpath(*parts)
            entry["state"] = "replacing"
            _atomic_write_json(journal_path, journal)
            replace_verified(src, dst, entry["new_sha256"], retry_delays=retry_delays)
            entry["state"] = "replaced"
            _atomic_write_json(journal_path, journal)

        # Phase 3: Final verification of all replaced files
        journal["phase"] = "VERIFYING"
        _atomic_write_json(journal_path, journal)
        for entry in journal["files"]:
            parts = _ensure_safe_rel_path(entry["path"])
            dst = app_root.joinpath(*parts)
            if not dst.is_file() or _sha256_file(dst) != entry["new_sha256"]:
                raise RuntimeError(f"Final verification failed for {entry['path']}")

        journal["phase"] = "COMMITTED"
        _atomic_write_json(journal_path, journal)
        try:
            journal_path.unlink()
        except OSError:
            pass
        shutil.rmtree(Path(stage["_tx_dir"]), ignore_errors=True)
        _cleanup_old_backups(app_root, tx_id)

        result = {
            "schema": RESULT_SCHEMA,
            "transaction_id": tx_id,
            "status": "ok",
            "from_version": from_ver,
            "to_version": to_ver,
            "completed_at": _utc_now(),
            "error_code": None,
            "recovery_required": False,
        }
        write_result(app_root, result)
        return result
    except Exception as exc:
        rb = rollback_transaction(app_root, journal, retry_delays=retry_delays)
        rec_req = rb["phase"] == "RECOVERY_REQUIRED"
        result = {
            "schema": RESULT_SCHEMA,
            "transaction_id": tx_id,
            "status": "failed" if rec_req else "rolled_back",
            "from_version": from_ver,
            "to_version": to_ver,
            "completed_at": _utc_now(),
            "error_code": "apply_failed",
            "error_detail": str(exc),
            "recovery_required": rec_req,
        }
        write_result(app_root, result)
        return result


def recover_transaction(app_root: Path, retry_delays=RETRY_DELAYS_SECONDS) -> dict:
    app_root = app_root.resolve()
    journal_path = app_root / UPDATE_WORKSPACE_NAME / "journal.json"
    if not journal_path.is_file():
        return {
            "schema": RESULT_SCHEMA,
            "transaction_id": "",
            "status": "ok",
            "from_version": "",
            "to_version": "",
            "completed_at": _utc_now(),
            "error_code": None,
            "recovery_required": False,
        }

    journal = json.loads(journal_path.read_bytes().decode("utf-8"))
    phase = journal.get("phase")
    tx_id = str(journal.get("transaction_id") or "")
    from_ver = str(journal.get("from_version") or "")
    to_ver = str(journal.get("to_version") or "")

    if phase in ("PREPARED", "BACKING_UP", "BACKUP_COMPLETE"):
        try:
            journal_path.unlink()
        except OSError:
            pass
        result = {
            "schema": RESULT_SCHEMA,
            "transaction_id": tx_id,
            "status": "rolled_back",
            "from_version": from_ver,
            "to_version": to_ver,
            "completed_at": _utc_now(),
            "error_code": "interrupted_before_apply",
            "recovery_required": False,
        }
        write_result(app_root, result)
        return result

    if phase == "COMMITTED":
        try:
            journal_path.unlink()
        except OSError:
            pass
        result = {
            "schema": RESULT_SCHEMA,
            "transaction_id": tx_id,
            "status": "ok",
            "from_version": from_ver,
            "to_version": to_ver,
            "completed_at": _utc_now(),
            "error_code": None,
            "recovery_required": False,
        }
        write_result(app_root, result)
        return result

    # Interrupted during APPLYING / VERIFYING / ROLLING_BACK / RECOVERY_REQUIRED -> roll back conservatively
    rb = rollback_transaction(app_root, journal, retry_delays=retry_delays)
    rec_req = rb["phase"] == "RECOVERY_REQUIRED"
    result = {
        "schema": RESULT_SCHEMA,
        "transaction_id": tx_id,
        "status": "failed" if rec_req else "rolled_back",
        "from_version": from_ver,
        "to_version": to_ver,
        "completed_at": _utc_now(),
        "error_code": "interrupted_recovery",
        "recovery_required": rec_req,
    }
    write_result(app_root, result)
    return result


def restart_manager(app_root: Path) -> None:
    exe = app_root / "ModManager.exe"
    if not exe.is_file():
        return
    subprocess.Popen(
        [str(exe), "--post-update"],
        cwd=str(app_root),
        close_fds=True,
        shell=False,
    )


def _cleanup_self_script() -> None:
    try:
        me = Path(__file__).resolve()
        if me.name.startswith("omm-apply-update-") and me.suffix == ".py":
            me.unlink(missing_ok=True)
    except Exception:
        pass


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Offline MOD Manager out-of-process update applier")
    parser.add_argument("--root", required=True)
    parser.add_argument("--parent-pid", type=int, default=0)
    parser.add_argument("--parent-created", type=int, default=0)
    parser.add_argument("--transaction-id", default="")
    parser.add_argument("--target-version", default="")
    parser.add_argument("--stage-sha256", default="")
    parser.add_argument("--recover", action="store_true")
    parser.add_argument("--handshake", action="store_true")
    parser.add_argument("--no-restart", action="store_true")
    parser.add_argument("--wait-timeout-ms", type=int, default=20_000)
    args = parser.parse_args(argv)

    app_root = Path(args.root).resolve()
    mutex = None
    parent_handle = None
    try:
        mutex = _acquire_writer_mutex(app_root)
        if args.parent_pid > 0:
            parent_handle = open_parent_process(
                args.parent_pid, args.parent_created if args.parent_created > 0 else None
            )

        stage = None
        if not args.recover:
            stage = validate_stage(app_root, args.transaction_id, args.target_version, args.stage_sha256)

        if args.handshake:
            sys.stdout.write("READY\n")
            sys.stdout.flush()
            cmd = sys.stdin.readline().strip()
            if cmd != "GO":
                return 0

        if parent_handle is not None:
            try:
                wait_for_parent(parent_handle, timeout_ms=args.wait_timeout_ms)
            except TimeoutError:
                write_result(app_root, {
                    "schema": RESULT_SCHEMA,
                    "transaction_id": args.transaction_id,
                    "status": "failed",
                    "from_version": stage["from_version"] if stage else "",
                    "to_version": args.target_version,
                    "completed_at": _utc_now(),
                    "error_code": "parent_timeout",
                    "recovery_required": False,
                })
                return 3

        if args.recover:
            result = recover_transaction(app_root)
        else:
            assert stage is not None
            result = apply_transaction(app_root, stage)

        if not args.no_restart and not result.get("recovery_required"):
            restart_manager(app_root)
        return 0 if result["status"] in ("ok", "rolled_back") else 1
    except Exception as exc:
        if args.handshake:
            try:
                sys.stdout.write(f"ERROR:{exc}\n")
                sys.stdout.flush()
            except Exception:
                pass
        return 2
    finally:
        _release_mutex(mutex)
        _cleanup_self_script()


if __name__ == "__main__":
    raise SystemExit(main())
