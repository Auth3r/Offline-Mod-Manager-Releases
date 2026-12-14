"""Isolated TFD launch runner driven by Offline-Mod-Manager via stdout JSON lines."""
import argparse
import ctypes as c
from ctypes import wintypes as w
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import threading

k32 = c.WinDLL("kernel32", use_last_error=True)

for _fn, _res, _args in (
    ("CreateJobObjectW", w.HANDLE, [c.c_void_p, w.LPCWSTR]),
    ("SetInformationJobObject", w.BOOL, [w.HANDLE, c.c_int, c.c_void_p, w.DWORD]),
    ("AssignProcessToJobObject", w.BOOL, [w.HANDLE, w.HANDLE]),
    ("TerminateJobObject", w.BOOL, [w.HANDLE, w.UINT]),
    ("OpenProcess", w.HANDLE, [w.DWORD, w.BOOL, w.DWORD]),
    ("CloseHandle", w.BOOL, [w.HANDLE]),
):
    _f = getattr(k32, _fn)
    _f.restype = _res
    _f.argtypes = _args


class _JobBasic(c.Structure):
    _fields_ = [
        ("p", c.c_int64), ("j", c.c_int64), ("flags", w.DWORD),
        ("min", c.c_size_t), ("max", c.c_size_t), ("active", w.DWORD),
        ("affinity", c.c_size_t), ("priority", w.DWORD), ("schedule", w.DWORD),
    ]


class _JobExtended(c.Structure):
    _fields_ = [("basic", _JobBasic), ("io", c.c_uint64 * 6), ("limits", c.c_size_t * 4)]


class OwnedJob:
    def __init__(self):
        self.handle = k32.CreateJobObjectW(None, None)
        info = _JobExtended()
        info.basic.flags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if not self.handle or not k32.SetInformationJobObject(self.handle, 9, c.byref(info), c.sizeof(info)):
            raise c.WinError(c.get_last_error())

    def add(self, pid: int) -> None:
        h = k32.OpenProcess(0x0101, False, pid)
        try:
            if not h or not k32.AssignProcessToJobObject(self.handle, h):
                raise c.WinError(c.get_last_error())
        finally:
            if h:
                k32.CloseHandle(h)

    def close(self) -> None:
        if self.handle:
            k32.TerminateJobObject(self.handle, 0)
            k32.CloseHandle(self.handle)
            self.handle = None


_EMIT_LOCK = threading.Lock()


def emit(event_type: str, **fields) -> None:
    payload = {"type": event_type}
    payload.update(fields)
    with _EMIT_LOCK:
        print(json.dumps(payload, ensure_ascii=False), flush=True)


def verify_staged_session(session_path: Path) -> dict:
    if session_path.is_symlink() or not session_path.is_file():
        raise RuntimeError(f"挂载会话文件缺失: {session_path}")
    doc = json.loads(session_path.read_text(encoding="utf-8"))
    if doc.get("schema") != "tfd.offline.mount-session.v1":
        raise RuntimeError(f"不支持的挂载会话版本: {doc.get('schema')}")
    for mod in doc.get("mods") or []:
        for key, ext in (("pak_path", ".pak"), ("utoc_path", ".utoc"), ("ucas_path", ".ucas")):
            p = Path(str(mod.get(key) or ""))
            if p.is_symlink() or not p.is_file():
                raise RuntimeError(f"已部署 MOD 文件缺失: {p}")
            expected = str((mod.get("sha256") or {}).get(ext) or "").lower()
            actual = hashlib.file_digest(p.open("rb"), "sha256").hexdigest()
            if expected and actual != expected:
                raise RuntimeError(f"已部署 MOD 文件 SHA256 不一致: {p.name}")
    return doc


def build_bootstrap(
    entry_dir: Path,
    run_dir: Path,
    mount_session: Path | None,
    observer_js: Path | None,
    hook_mode: str,
    deadline: int,
) -> str:
    return f"""
import asyncio, ctypes as c, hashlib, json, os, subprocess, sys, threading
from ctypes import wintypes as w
from datetime import datetime, timedelta, timezone
from pathlib import Path

entry_dir = Path({str(entry_dir)!r}).resolve(strict=True)
run_dir = Path({str(run_dir)!r}).resolve(strict=True)
hook_mode = {hook_mode!r}
mount_session_str = {str(mount_session) if mount_session else ""!r}
observer_js_str = {str(observer_js) if observer_js else ""!r}
deadline = {int(deadline)}

sys.path.insert(0, str(entry_dir))
import offline_entry
import launcher_runtime

prefs = offline_entry.preferences()
target_exe = Path(prefs["game"]).resolve(strict=True)
allowed_user_root = (entry_dir / "data").resolve(strict=True)
mount_log = run_dir / "mod-mount-events.jsonl"
identity_path = run_dir / "owned-game.json"
lock = threading.Lock()
pins = []

def emit_runner(kind, **kw):
    payload = {{"type": kind}}
    payload.update(kw)
    with lock:
        print(json.dumps(payload, ensure_ascii=False), flush=True)

def record_mount(ev):
    row = {{"host_utc": datetime.now(timezone.utc).isoformat(), **ev}}
    with lock:
        with mount_log.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\\n")
    stage = ev.get("stage")
    if stage in ("observer_ready", "mount_leave", "iostore_leave", "toc_read_leave", "observer_error"):
        emit_runner("mount-event", stage=stage, mod_id=ev.get("mod_id", ""), accepted=ev.get("accepted"), status_code=ev.get("status_code"))

def close_pins():
    while pins:
        h = pins.pop()
        try:
            h.close()
        except OSError:
            pass

orig_run = launcher_runtime.run

if hook_mode in ("observe", "apply") and mount_session_str and observer_js_str:
    session_doc = json.loads(Path(mount_session_str).read_text(encoding="utf-8"))
    observer_src = Path(observer_js_str).read_text(encoding="utf-8")
    script_source = "const modMountConfig = " + json.dumps(session_doc, ensure_ascii=False) + ";\\n" + observer_src
    mods = session_doc.get("mods") or []

    import frida
    import frida.core

    k = c.WinDLL("kernel32", use_last_error=True)
    nt = c.WinDLL("ntdll")
    k.GetProcessTimes.argtypes = [w.HANDLE, c.POINTER(w.FILETIME), c.POINTER(w.FILETIME), c.POINTER(w.FILETIME), c.POINTER(w.FILETIME)]
    k.QueryFullProcessImageNameW.argtypes = [w.HANDLE, w.DWORD, w.LPWSTR, c.POINTER(w.DWORD)]
    nt.NtResumeProcess.argtypes = [w.HANDLE]
    nt.NtResumeProcess.restype = w.LONG

    orig_popen = subprocess.Popen
    orig_attach = frida.attach
    orig_create = frida.core.Session.create_script
    orig_load = frida.core.Script.load
    bundle_ready = threading.Event()
    state = {{"proc": None, "session": None, "main": None, "mount_script": None, "resumed": False}}

    def hooked_popen(args, *pos, **kwargs):
        if not isinstance(args, (list, tuple)) or not args or Path(args[0]).resolve() != target_exe:
            return orig_popen(args, *pos, **kwargs)
        if state["proc"] is not None:
            raise RuntimeError("At most one owned game process allowed")
        userdirs = [s.split("=", 1)[1] for s in args[1:] if isinstance(s, str) and s.startswith("-UserDir=")]
        if len(userdirs) != 1 or not Path(userdirs[0]).resolve().is_relative_to(allowed_user_root):
            raise RuntimeError("Game -UserDir must sit inside isolated launcher data root")
        if mods:
            actual_user_paks = (Path(userdirs[0]).resolve() / "Saved" / "Paks").resolve()
            mismatched = [Path(m["pak_path"]).resolve().parent for m in mods if Path(m["pak_path"]).resolve().parent != actual_user_paks]
            if mismatched:
                record_mount({{"stage": "userdir_mismatch", "actual_user_paks": str(actual_user_paks), "staged_pak_dir": str(mismatched[0])}})
                raise RuntimeError(f"MOD 部署目录与启动器实际 -UserDir 不一致，游戏不会读取当前部署文件。请将部署目录设为: {{actual_user_paks}}")
        if hook_mode == "apply":
            for mod in mods:
                for key, ext in (("pak_path", ".pak"), ("utoc_path", ".utoc"), ("ucas_path", ".ucas")):
                    fp = Path(mod[key])
                    if fp.is_symlink() or not fp.is_file():
                        raise RuntimeError(f"Missing staged mod file: {{fp}}")
                    fh = fp.open("rb")
                    pins.append(fh)
                    actual = hashlib.file_digest(fh, "sha256").hexdigest()
                    expected = mod["sha256"][ext].lower()
                    if actual != expected:
                        raise RuntimeError(f"Staged SHA256 mismatch: {{fp.name}}")
        kwargs["creationflags"] = kwargs.get("creationflags", 0) | 0x00000004  # CREATE_SUSPENDED
        proc = orig_popen(args, *pos, **kwargs)
        state["proc"] = proc
        times = [w.FILETIME() for _ in range(4)]
        k.GetProcessTimes(int(proc._handle), *(c.byref(t) for t in times))
        buf = c.create_unicode_buffer(32768)
        n = w.DWORD(len(buf))
        k.QueryFullProcessImageNameW(int(proc._handle), 0, buf, c.byref(n))
        ticks = (times[0].dwHighDateTime << 32) | times[0].dwLowDateTime
        created = datetime(1601, 1, 1, tzinfo=timezone.utc) + timedelta(microseconds=ticks // 10)
        identity_path.write_text(json.dumps({{
            "pid": proc.pid,
            "parentPid": os.getpid(),
            "creation": created.isoformat(),
            "image": buf.value,
            "revision": (session_doc.get("client_profile") or {{}}).get("revision", ""),
        }}, indent=2) + "\\n", encoding="utf-8")
        record_mount({{"stage": "owned_game_created_suspended", "pid": proc.pid}})
        emit_runner("game-started", pid=proc.pid)
        return proc

    def hooked_attach(target, *pos, **kwargs):
        sess = orig_attach(target, *pos, **kwargs)
        if state["proc"] is not None and target == state["proc"].pid:
            state["session"] = sess
        return sess

    def hooked_create(sess, source, *pos, **kwargs):
        main = orig_create(sess, source, *pos, **kwargs)
        if sess is state["session"] and "LauncherEventRouter.start();" in source:
            state["main"] = main
            def _ready(msg, data):
                if msg.get("type") == "send" and msg.get("payload", {{}}).get("event") == "native_bridge_bundle_ready":
                    bundle_ready.set()
            main.on("message", _ready)
        return main

    def hooked_load(script, *pos, **kwargs):
        res = orig_load(script, *pos, **kwargs)
        if script is state["main"] and not state["resumed"]:
            if not bundle_ready.wait(5):
                raise RuntimeError("Native bridge did not report ready before mount hook")
            ms = orig_create(state["session"], script_source, name="tfd-mod-mount")
            state["mount_script"] = ms
            def _on_msg(msg, data):
                if msg.get("type") == "send":
                    record_mount(msg.get("payload", {{}}))
                else:
                    record_mount({{"stage": "observer_error", "detail": msg}})
            ms.on("message", _on_msg)
            orig_load(ms)
            proc = state["proc"]
            if proc.poll() is not None:
                raise RuntimeError("Owned game exited before startup resume")
            status = nt.NtResumeProcess(int(proc._handle))
            record_mount({{"stage": "owned_game_resume", "ntstatus": int(status), "pid": proc.pid}})
            if status != 0:
                raise RuntimeError(f"NtResumeProcess failed: {{status}}")
            state["resumed"] = True
        return res

    subprocess.Popen = hooked_popen
    frida.attach = hooked_attach
    frida.core.Session.create_script = hooked_create
    frida.core.Script.load = hooked_load

async def hooked_run(run_cfg, stop, **kwargs):
    kwargs["visible"] = True
    if deadline > 0:
        kwargs["deadline"] = deadline
    try:
        return await orig_run(run_cfg, stop, **kwargs)
    finally:
        close_pins()

launcher_runtime.run = hooked_run
record_mount({{"stage": "runner_installed", "hook_mode": hook_mode}})
sys.exit(offline_entry.main("launch", str(run_dir), ""))
"""


def run(args) -> int:
    entry_dir = Path(args.entry_dir).resolve(strict=True)
    if entry_dir.is_symlink() or not (entry_dir / "offline_entry.py").is_file():
        raise RuntimeError(f"无效启动入口: {entry_dir}")
    runtime_py = entry_dir / "runtime" / "python.exe"
    if not runtime_py.is_file():
        raise RuntimeError(f"缺少启动器内置 Python: {runtime_py}")
    if not re.fullmatch(r"[a-z0-9-]+", args.run_id):
        raise RuntimeError(f"非法 run_id: {args.run_id}")

    run_dir = entry_dir / "logs" / "runs" / args.run_id
    if run_dir.exists():
        raise RuntimeError(f"运行目录已存在: {run_dir}")
    run_dir.mkdir(parents=True)

    mount_session_p = Path(args.mount_session).resolve(strict=True) if args.mount_session else None
    observer_p = Path(args.observer_js).resolve(strict=True) if args.observer_js else None
    if args.hook_mode in ("observe", "apply"):
        if mount_session_p is None:
            raise RuntimeError("挂载模式需要 .mod-mount-session.json")
        verify_staged_session(mount_session_p)
        if observer_p is None:
            raise RuntimeError("缺少 tfd_mount_observer.js")

    bootstrap = build_bootstrap(entry_dir, run_dir, mount_session_p, observer_p, args.hook_mode, args.deadline)
    env = os.environ.copy()
    env.pop("PYTHONPATH", None)
    env.pop("PYTHONHOME", None)
    env.update(PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")

    job = OwnedJob()
    child = None
    try:
        with (run_dir / "host-console.txt").open("wb") as log_fh:
            child = subprocess.Popen(
                [str(runtime_py), "-B", "-X", "utf8", "-"],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=log_fh,
                cwd=run_dir,
                env=env,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
            job.add(child.pid)
            (run_dir / "owned-host.json").write_text(
                json.dumps({
                    "run_id": args.run_id,
                    "host_pid": child.pid,
                    "entry_dir": str(entry_dir),
                    "hook_mode": args.hook_mode,
                    "started_utc": datetime.now(timezone.utc).isoformat(),
                }, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
            child.stdin.write(bootstrap.encode("utf-8"))
            child.stdin.close()
            emit("launch-started", run_id=args.run_id, host_pid=child.pid, hook_mode=args.hook_mode)

            def watch_stop():
                while True:
                    line = sys.stdin.readline()
                    if not line:
                        break
                    if line.strip().lower() == "stop":
                        emit("stop-requested", run_id=args.run_id)
                        try:
                            (run_dir / "stop-requested").write_text("stop\n", encoding="utf-8")
                        except OSError:
                            pass
                        break

            t = threading.Thread(target=watch_stop, daemon=True)
            t.start()

            for raw_line in iter(child.stdout.readline, b""):
                text = raw_line.decode("utf-8", errors="replace").strip()
                if not text:
                    continue
                if text.startswith("{"):
                    try:
                        ev = json.loads(text)
                        emit(ev.get("type", "event"), **{k: v for k, v in ev.items() if k != "type"})
                        continue
                    except ValueError:
                        pass
                log_fh.write((text + "\n").encode("utf-8"))
                log_fh.flush()

            rc = child.wait()
            emit("exited", run_id=args.run_id, exit_code=rc)
            return rc
    finally:
        job.close()


def main() -> int:
    parser = argparse.ArgumentParser(description="Isolated TFD-Offline mount launch runner")
    parser.add_argument("--entry-dir", required=True)
    parser.add_argument("--hook-mode", choices=("off", "observe", "apply"), default="apply")
    parser.add_argument("--mount-session", default="")
    parser.add_argument("--observer-js", default="")
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--deadline", type=int, default=0)
    args = parser.parse_args()
    try:
        return run(args)
    except Exception as exc:
        emit("launch-error", message=str(exc), error_type=type(exc).__name__)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
