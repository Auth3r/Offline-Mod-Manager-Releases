"""Offline automated tests for Offline MOD Manager v1.1.0 self-updater."""
from __future__ import annotations

import base64
import ctypes
from ctypes import wintypes
import hashlib
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import zipfile

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives import serialization

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_ROOT = REPO_ROOT / "backend"
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from core import updater  # noqa: E402
import apply_update  # noqa: E402
import manager_service  # noqa: E402


def _sha_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha_file(path: Path) -> str:
    return _sha_bytes(path.read_bytes())


def _make_keypair() -> tuple[Ed25519PrivateKey, str]:
    priv = Ed25519PrivateKey.generate()
    pub_raw = priv.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    return priv, base64.b64encode(pub_raw).decode("ascii")


def _build_minimal_patch_zip(dest: Path, version: str, *, extra_files: dict[str, bytes] | None = None, mod_exe_bytes: bytes = b"MZ-NEW-EXE") -> bytes:
    ver_cfg = {
        "schema": "omm.version.v1",
        "version": version,
        "manifest_urls": ["https://echoworks.fun/resources/tfd-mod-manager/update-manifest.json"],
        "allowed_download_hosts": ["echoworks.fun", "github.com"],
        "nexus_url": "https://www.nexusmods.com/thefirstdescendant/mods/10",
        "github_releases_url": "https://github.com/Auth3r/Offline-Mod-Manager-Releases/releases",
        "author": {"zh-CN": "狗屁王", "en": "Auth3r"},
        "signing_keys": {"k1": "A" * 44},
    }
    files: dict[str, bytes] = {
        "ModManager.exe": mod_exe_bytes,
        "ModManager.exe.config": b"<configuration/>",
        "README.md": f"# OMM {version}\n".encode("utf-8"),
        "backend/manager_service.py": f"# svc {version}\n".encode("utf-8"),
        "backend/apply_update.py": f"# applier {version}\n".encode("utf-8"),
        "backend/core/version.json": (json.dumps(ver_cfg, indent=2) + "\n").encode("utf-8"),
        "backend/core/updater.py": f"# updater {version}\n".encode("utf-8"),
        "backend/core/models.py": f"# models {version}\n".encode("utf-8"),
        "ui/index.html": f"<html>{version}</html>".encode("utf-8"),
        "ui/app.js": f"// app {version}\n".encode("utf-8"),
        "ui/styles.css": f"/* css {version} */\n".encode("utf-8"),
        "games/tfd-offline.json": b'{"game_id":"tfd-offline"}\n',
        "games/vd-offline.json": b'{"game_id":"vd-offline"}\n',
    }
    if extra_files:
        files.update(extra_files)
    with zipfile.ZipFile(dest, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for rel, content in files.items():
            zf.writestr(rel, content)
    return dest.read_bytes()


def _sign_manifest(manifest: dict, priv: Ed25519PrivateKey, key_id: str = "test-key") -> dict:
    sig = priv.sign(updater.canonical_manifest_bytes(manifest))
    out = dict(manifest)
    out["signature"] = {
        "algorithm": "Ed25519",
        "key_id": key_id,
        "value": base64.b64encode(sig).decode("ascii"),
    }
    return out


class UpdaterTests(unittest.TestCase):
    def test_semver_parsing_and_comparison(self):
        self.assertEqual(updater.compare_versions("1.1.0", "1.1.0"), 0)
        self.assertEqual(updater.compare_versions("1.1.1", "1.1.0"), 1)
        self.assertEqual(updater.compare_versions("1.1.10", "1.1.9"), 1)
        self.assertEqual(updater.compare_versions("1.1.9", "1.2.0"), -1)
        for bad in ("01.1.1", "1.1.1-beta.1", "1.1", "v1.1.0", "65535.0.0", ""):
            with self.assertRaises(updater.UpdateError):
                updater.parse_version(bad)

    def test_url_allowlist_and_strict_validation(self):
        hosts = frozenset({"echoworks.fun", "github.com"})
        self.assertEqual(
            updater.validate_download_url("https://echoworks.fun/a/b.json", hosts),
            "https://echoworks.fun/a/b.json",
        )
        for bad in (
            "http://echoworks.fun/a.json",
            "https://evil.example.com/a.json",
            "https://user:pass@echoworks.fun/a.json",
            "https://echoworks.fun:8443/a.json",
            "https://echoworks.fun/a.json#frag",
            "https://echoworks.fun/a\\b.json",
            "https://echoworks.fun/a b.json",
        ):
            with self.assertRaises(updater.UpdateError, msg=bad):
                updater.validate_download_url(bad, hosts)

    def test_manifest_ed25519_verification_and_tamper_rejection(self):
        priv, pub_b64 = _make_keypair()
        cfg = {
            "schema": "omm.version.v1",
            "version": "1.1.0",
            "manifest_urls": ["https://echoworks.fun/update-manifest.json"],
            "allowed_download_hosts": ["echoworks.fun", "github.com"],
            "nexus_url": "https://www.nexusmods.com/thefirstdescendant/mods/10",
            "github_releases_url": "https://github.com/Auth3r/Offline-Mod-Manager-Releases/releases",
            "signing_keys": {"test-key": pub_b64},
        }
        base_manifest = {
            "schema": "omm.update-manifest.v1",
            "version": "1.1.1",
            "released_at": "2026-12-20T12:00:00Z",
            "notes_zh": "修复问题",
            "notes_en": "Fixed issue",
            "release_url": "https://github.com/Auth3r/Offline-Mod-Manager-Releases/releases/tag/v1.1.1",
            "nexus_url": "https://www.nexusmods.com/thefirstdescendant/mods/10",
            "app_patch": {
                "filename": "Offline-Mod-Manager-v1.1.1-app-patch.zip",
                "urls": ["https://echoworks.fun/Offline-Mod-Manager-v1.1.1-app-patch.zip"],
                "bytes": 12345,
                "sha256": "a" * 64,
            },
            "full_zip": {
                "filename": "Offline-Mod-Manager-v1.1.1-win-x64.zip",
                "urls": ["https://github.com/Auth3r/Offline-Mod-Manager-Releases/releases/download/v1.1.1/Offline-Mod-Manager-v1.1.1-win-x64.zip"],
                "bytes": 61000000,
                "sha256": "b" * 64,
            },
        }
        signed = _sign_manifest(base_manifest, priv)
        updater.validate_manifest(signed, cfg)

        # Tampering with hash must fail signature verification
        tampered = json.loads(json.dumps(signed))
        tampered["app_patch"]["sha256"] = "c" * 64
        with self.assertRaises(updater.UpdateError) as ctx:
            updater.validate_manifest(tampered, cfg)
        self.assertEqual(ctx.exception.code, "invalid_signature")

        # Unknown key id must fail
        bad_key = json.loads(json.dumps(signed))
        bad_key["signature"]["key_id"] = "unknown"
        with self.assertRaises(updater.UpdateError) as ctx2:
            updater.validate_manifest(bad_key, cfg)
        self.assertEqual(ctx2.exception.code, "invalid_signature")

    def test_local_http_check_fallback_redirect_rejection_and_prepare(self):
        priv, pub_b64 = _make_keypair()
        with tempfile.TemporaryDirectory(prefix="omm-upd-http-") as tmp:
            tmp_p = Path(tmp)
            patch_file = tmp_p / "patch.zip"
            patch_bytes = _build_minimal_patch_zip(patch_file, "1.1.1")
            patch_sha = _sha_bytes(patch_bytes)

            routes: dict[str, tuple[int, dict[str, str], bytes]] = {}

            class Handler(BaseHTTPRequestHandler):
                def do_GET(self):  # noqa: N802
                    st, hdrs, body = routes.get(self.path, (404, {}, b"not found"))
                    self.send_response(st)
                    for k, v in hdrs.items():
                        self.send_header(k, v)
                    if st == 200:
                        self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    if body:
                        self.wfile.write(body)

                def log_message(self, format, *args):  # noqa: A002
                    pass

            srv = HTTPServer(("127.0.0.1", 0), Handler)
            port = srv.server_address[1]
            t = threading.Thread(target=srv.serve_forever, daemon=True)
            t.start()
            try:
                base_url = f"http://127.0.0.1:{port}"
                manifest = _sign_manifest({
                    "schema": "omm.update-manifest.v1",
                    "version": "1.1.1",
                    "released_at": "2026-12-20T12:00:00Z",
                    "notes_zh": "中文日志",
                    "notes_en": "English notes",
                    "release_url": "https://github.com/Auth3r/Offline-Mod-Manager-Releases/releases/tag/v1.1.1",
                    "nexus_url": "https://www.nexusmods.com/thefirstdescendant/mods/10",
                    "app_patch": {
                        "filename": "Offline-Mod-Manager-v1.1.1-app-patch.zip",
                        "urls": [
                            f"{base_url}/bad-redirect",
                            f"{base_url}/good-patch",
                        ],
                        "bytes": len(patch_bytes),
                        "sha256": patch_sha,
                    },
                    "full_zip": {
                        "filename": "Offline-Mod-Manager-v1.1.1-win-x64.zip",
                        "urls": [f"{base_url}/full.zip"],
                        "bytes": 61000000,
                        "sha256": "b" * 64,
                    },
                }, priv)
                mf_bytes = json.dumps(manifest).encode("utf-8")

                routes["/m1"] = (503, {}, b"down")
                routes["/m2"] = (200, {"Content-Type": "application/json"}, mf_bytes)
                routes["/bad-redirect"] = (302, {"Location": "https://evil.example.com/patch.zip"}, b"")
                routes["/good-patch"] = (200, {"Content-Type": "application/zip"}, patch_bytes)

                cfg = {
                    "schema": "omm.version.v1",
                    "version": "1.1.0",
                    "manifest_urls": [f"{base_url}/m1", f"{base_url}/m2"],
                    "allowed_download_hosts": ["127.0.0.1"],
                    "nexus_url": "https://www.nexusmods.com/thefirstdescendant/mods/10",
                    "github_releases_url": "https://github.com/Auth3r/Offline-Mod-Manager-Releases/releases",
                    "signing_keys": {"test-key": pub_b64},
                }

                # 1. check_update falls back from /m1 (503) to /m2 (200)
                chk = updater.check_update(config=cfg, allow_http_loopback=True)
                self.assertTrue(chk["ok"])
                self.assertEqual(chk["update"]["status"], "update_available")
                self.assertEqual(chk["update"]["latest_version"], "1.1.1")

                # 2. Direct redirect to disallowed host must fail
                with self.assertRaises(updater.UpdateError) as rctx:
                    updater.fetch_https(
                        f"{base_url}/bad-redirect",
                        allowed_hosts=frozenset({"127.0.0.1"}),
                        max_bytes=1024 * 1024,
                        timeout_seconds=5,
                        allow_http_loopback=True,
                    )
                self.assertEqual(rctx.exception.code, "disallowed_host")

                # 3. prepare_update skips /bad-redirect, downloads /good-patch, verifies SHA, stages under .omm-update/
                app_root = tmp_p / "install"
                app_root.mkdir()
                prep = updater.prepare_update(
                    app_root,
                    expected_version="1.1.1",
                    expected_manifest_sha256=chk["update"]["manifest_sha256"],
                    config=cfg,
                    allow_http_loopback=True,
                )
                self.assertTrue(prep["ok"])
                self.assertFalse((app_root / "data").exists(), "Updater must NEVER create or touch data/")
                self.assertTrue((app_root / ".omm-update" / "stage" / "1.1.1" / prep["stage"]["transaction_id"] / "stage-manifest.json").is_file())

                # 4. Bad SHA on server must be rejected
                routes["/good-patch"] = (200, {"Content-Type": "application/zip"}, patch_bytes[:-1] + b"X")
                with self.assertRaises(updater.UpdateError) as hctx:
                    updater.prepare_update(
                        app_root,
                        expected_version="1.1.1",
                        expected_manifest_sha256=chk["update"]["manifest_sha256"],
                        config=cfg,
                        allow_http_loopback=True,
                    )
                self.assertEqual(hctx.exception.code, "hash_mismatch")
            finally:
                srv.shutdown()
                srv.server_close()

    def test_zip_security_rejects_traversal_data_runtime_reserved_and_symlinks(self):
        bad_cases = [
            ("../escape.exe", b"x"),
            ("data/manager-config.json", b"{}"),
            ("DATA/library/a.pak", b"x"),
            ("runtime/python.exe", b"MZ"),
            ("backend/CON.py", b"x"),
            ("backend/__pycache__/a.pyc", b"x"),
            ("unexpected.dll", b"MZ"),
            ("backend/bad:ads.py", b"x"),
        ]
        with tempfile.TemporaryDirectory(prefix="omm-zip-sec-") as tmp:
            tmp_p = Path(tmp)
            for idx, (bad_name, bad_data) in enumerate(bad_cases):
                zpath = tmp_p / f"bad_{idx}.zip"
                _build_minimal_patch_zip(zpath, "1.1.1", extra_files={bad_name: bad_data})
                with self.assertRaises(updater.UpdateError, msg=bad_name):
                    updater.extract_patch(zpath, tmp_p / f"out_{idx}", "1.1.1")

            # Also test Unix symlink entry in ZIP external_attr
            sym_zip = tmp_p / "bad_sym.zip"
            _build_minimal_patch_zip(sym_zip, "1.1.1")
            with zipfile.ZipFile(sym_zip, "a") as zf:
                zi = zipfile.ZipInfo("backend/link.py")
                zi.external_attr = (stat.S_IFLNK | 0o777) << 16
                zf.writestr(zi, "../data/manager-config.json")
            with self.assertRaises(updater.UpdateError):
                updater.extract_patch(sym_zip, tmp_p / "out_sym", "1.1.1")

    def test_real_applier_handoff_preserves_data_and_updates_files(self):
        priv, pub_b64 = _make_keypair()
        with tempfile.TemporaryDirectory(prefix="omm-apply-ok-") as tmp:
            tmp_p = Path(tmp)
            app_root = tmp_p / "app"
            _build_minimal_patch_zip(tmp_p / "v110.zip", "1.1.0", mod_exe_bytes=b"MZ-OLD-110")
            with zipfile.ZipFile(tmp_p / "v110.zip", "r") as zf:
                zf.extractall(app_root)

            # Create user data/ that MUST NEVER be touched
            data_cfg = app_root / "data" / "manager-config.json"
            data_mod = app_root / "data" / "library" / "tfd-offline" / "sample" / "x.pak"
            data_cfg.parent.mkdir(parents=True)
            data_mod.parent.mkdir(parents=True)
            data_cfg.write_text('{"keep":"yes"}\n', encoding="utf-8")
            data_mod.write_bytes(b"USER-MOD-PAYLOAD")
            cfg_sha = _sha_file(data_cfg)
            mod_sha = _sha_file(data_mod)

            patch_zip = tmp_p / "v111.zip"
            patch_bytes = _build_minimal_patch_zip(
                patch_zip, "1.1.1",
                extra_files={"backend/core/brand_new.py": b"# new\n"},
                mod_exe_bytes=b"MZ-NEW-111",
            )
            stage_dir = app_root / ".omm-update" / "stage" / "1.1.1" / ("a" * 32)
            payload_dir = stage_dir / "payload"
            files = updater.extract_patch(patch_zip, payload_dir, "1.1.1")
            stage_doc = {
                "schema": "omm.update-stage.v1",
                "transaction_id": "a" * 32,
                "from_version": "1.1.0",
                "to_version": "1.1.1",
                "manifest_sha256": "1" * 64,
                "patch_sha256": _sha_bytes(patch_bytes),
                "created_at": "2026-12-20T12:00:00Z",
                "files": files,
            }
            stage_sha = updater._atomic_write_json(stage_dir / "stage-manifest.json", stage_doc)

            # Spawn a short-lived dummy parent process so applier waits on real PID + creation time
            dummy_parent = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(0.4)"])
            try:
                applier_copy = tmp_p / "temp_applier.py"
                shutil.copy2(BACKEND_ROOT / "apply_update.py", applier_copy)
                applier = subprocess.Popen(
                    [
                        sys.executable, "-I", "-B", "-X", "utf8", str(applier_copy),
                        "--root", str(app_root),
                        "--parent-pid", str(dummy_parent.pid),
                        "--transaction-id", "a" * 32,
                        "--target-version", "1.1.1",
                        "--stage-sha256", stage_sha,
                        "--handshake",
                        "--no-restart",
                    ],
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                )
                try:
                    ready = applier.stdout.readline().strip()
                    self.assertEqual(ready, "READY")
                    applier.stdin.write("GO\n")
                    applier.stdin.flush()
                    applier.stdin.close()
                    dummy_parent.wait(timeout=10)
                    rc = applier.wait(timeout=20)
                    err_txt = applier.stderr.read()
                    self.assertEqual(rc, 0, err_txt)
                finally:
                    if applier.stdout:
                        applier.stdout.close()
                    if applier.stderr:
                        applier.stderr.close()
            finally:
                if dummy_parent.poll() is None:
                    dummy_parent.kill()

            # Verify files updated & data/ 100% untouched
            self.assertEqual((app_root / "ModManager.exe").read_bytes(), b"MZ-NEW-111")
            self.assertEqual((app_root / "backend" / "core" / "brand_new.py").read_bytes(), b"# new\n")
            self.assertEqual(updater.load_version_info(app_root / "backend" / "core" / "version.json")["version"], "1.1.1")
            self.assertEqual(_sha_file(data_cfg), cfg_sha)
            self.assertEqual(_sha_file(data_mod), mod_sha)

            res = updater.consume_update_result(app_root)
            self.assertIsNotNone(res)
            self.assertEqual(res["status"], "ok")
            self.assertEqual(res["to_version"], "1.1.1")
            self.assertIsNone(updater.consume_update_result(app_root))

    def test_locked_exe_triggers_full_rollback_of_earlier_replaced_files(self):
        if os.name != "nt":
            self.skipTest("Windows file-lock rollback test")
        with tempfile.TemporaryDirectory(prefix="omm-rollback-") as tmp:
            tmp_p = Path(tmp)
            app_root = tmp_p / "app"
            _build_minimal_patch_zip(tmp_p / "v110.zip", "1.1.0", mod_exe_bytes=b"MZ-OLD-110")
            with zipfile.ZipFile(tmp_p / "v110.zip", "r") as zf:
                zf.extractall(app_root)

            orig_svc_sha = _sha_file(app_root / "backend" / "manager_service.py")
            orig_ver_sha = _sha_file(app_root / "backend" / "core" / "version.json")
            orig_exe_sha = _sha_file(app_root / "ModManager.exe")

            patch_zip = tmp_p / "v111.zip"
            patch_bytes = _build_minimal_patch_zip(
                patch_zip, "1.1.1",
                extra_files={"backend/core/new_only_in_111.py": b"# new\n"},
                mod_exe_bytes=b"MZ-NEW-111",
            )
            stage_dir = app_root / ".omm-update" / "stage" / "1.1.1" / ("b" * 32)
            payload_dir = stage_dir / "payload"
            files = updater.extract_patch(patch_zip, payload_dir, "1.1.1")
            stage_doc = {
                "schema": "omm.update-stage.v1",
                "transaction_id": "b" * 32,
                "from_version": "1.1.0",
                "to_version": "1.1.1",
                "manifest_sha256": "1" * 64,
                "patch_sha256": _sha_bytes(patch_bytes),
                "created_at": "2026-12-20T12:00:00Z",
                "files": files,
            }
            stage_sha = updater._atomic_write_json(stage_dir / "stage-manifest.json", stage_doc)
            stage = apply_update.validate_stage(app_root, "b" * 32, "1.1.1", stage_sha)

            # Lock ModManager.exe exclusively via Win32 CreateFileW(dwShareMode=0) so earlier files replace, then exe fails!
            k32 = ctypes.WinDLL("kernel32", use_last_error=True)
            k32.CreateFileW.argtypes = [
                wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                wintypes.LPVOID, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE,
            ]
            k32.CreateFileW.restype = wintypes.HANDLE
            k32.CloseHandle.argtypes = [wintypes.HANDLE]
            k32.CloseHandle.restype = wintypes.BOOL
            # Lock ModManager.exe with FILE_SHARE_READ (1) just like a running Windows EXE:
            # readable during Phase 1 backup so earlier files genuinely replace, then os.replace fails on ModManager.exe!
            h = k32.CreateFileW(str(app_root / "ModManager.exe"), 0x80000000, 1, None, 3, 0x80, None)
            self.assertNotEqual(h, wintypes.HANDLE(-1).value)
            try:
                res = apply_update.apply_transaction(app_root, stage, retry_delays=(0.01, 0.02))
            finally:
                k32.CloseHandle(h)

            self.assertEqual(res["status"], "rolled_back")
            self.assertFalse(res["recovery_required"])
            # Earlier replaced files must be 100% restored and newly added file removed!
            self.assertEqual(_sha_file(app_root / "backend" / "manager_service.py"), orig_svc_sha)
            self.assertEqual(_sha_file(app_root / "backend" / "core" / "version.json"), orig_ver_sha)
            self.assertEqual(_sha_file(app_root / "ModManager.exe"), orig_exe_sha)
            self.assertFalse((app_root / "backend" / "core" / "new_only_in_111.py").exists())
            self.assertFalse((app_root / ".omm-update" / "journal.json").exists())

    def test_interrupted_journal_crash_recovery(self):
        with tempfile.TemporaryDirectory(prefix="omm-recover-") as tmp:
            tmp_p = Path(tmp)
            app_root = tmp_p / "app"
            _build_minimal_patch_zip(tmp_p / "v110.zip", "1.1.0")
            with zipfile.ZipFile(tmp_p / "v110.zip", "r") as zf:
                zf.extractall(app_root)

            orig_path = app_root / "backend" / "manager_service.py"
            orig_bytes = orig_path.read_bytes()
            orig_sha = _sha_bytes(orig_bytes)
            new_bytes = b"# partially applied 1.1.1\n"
            new_sha = _sha_bytes(new_bytes)

            tx_id = "c" * 32
            bak_path = app_root / ".omm-update" / "backup" / "1.1.0" / tx_id / "backend" / "manager_service.py"
            bak_path.parent.mkdir(parents=True)
            bak_path.write_bytes(orig_bytes)
            orig_path.write_bytes(new_bytes)

            journal = {
                "schema": "omm.update-journal.v1",
                "transaction_id": tx_id,
                "from_version": "1.1.0",
                "to_version": "1.1.1",
                "phase": "APPLYING",
                "created_dirs": [],
                "files": [
                    {
                        "path": "backend/manager_service.py",
                        "existed": True,
                        "old_sha256": orig_sha,
                        "new_sha256": new_sha,
                        "state": "replacing",
                    }
                ],
            }
            apply_update._atomic_write_json(app_root / ".omm-update" / "journal.json", journal)

            res = apply_update.recover_transaction(app_root, retry_delays=(0.01,))
            self.assertEqual(res["status"], "rolled_back")
            self.assertEqual(orig_path.read_bytes(), orig_bytes)
            self.assertFalse((app_root / ".omm-update" / "journal.json").exists())

    def test_manager_service_rpc_boundaries(self):
        with tempfile.TemporaryDirectory(prefix="omm-rpc-") as tmp:
            app_root = Path(tmp)
            r_apply = manager_service.dispatch_request("apply-update", {}, app_root)
            self.assertFalse(r_apply["ok"])
            self.assertEqual(r_apply["error_code"], "host_only_action")

            r_prep = manager_service.dispatch_request("prepare-update", {"extra": 1}, app_root)
            self.assertFalse(r_prep["ok"])
            self.assertEqual(r_prep["error_code"], "invalid_request")

            r_res = manager_service.dispatch_request("consume-update-result", {}, app_root)
            self.assertTrue(r_res["ok"])
            self.assertIsNone(r_res["result"])
            self.assertFalse((app_root / "data").exists())


if __name__ == "__main__":
    unittest.main()
