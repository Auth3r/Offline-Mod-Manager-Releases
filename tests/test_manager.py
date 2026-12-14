"""Automated unit tests for Offline-Mod-Manager backend and security invariants."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile

APP_ROOT = Path(__file__).resolve().parents[1]
BACKEND_ROOT = APP_ROOT / "backend"
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from manager_service import ModManagerService  # noqa: E402
from core.models import ArchiveImportError, ManagerError  # noqa: E402

REAL_782063 = Path(r"E:\SteamLibrary\steamapps\common\The First Descendant\M1\Binaries\Win64\M1-Win64-Shipping.exe")
REAL_773919 = Path(r"E:\codex\TFD-Offline-backups\773919-20261130-03\runtime-copy\M1\Binaries\Win64\M1-Win64-Shipping.exe")


def make_tfd_zip(dest_zip: Path, stem: str, *, with_preview: bool = True, readme_text: str = "") -> None:
    with zipfile.ZipFile(dest_zip, "w") as zf:
        for ext in (".pak", ".utoc", ".ucas"):
            zf.writestr(f"Saved/Paks/{stem}{ext}", f"{stem}-{ext}".encode())
        if with_preview:
            zf.writestr("preview.png", b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDRfake")
        if readme_text:
            zf.writestr("说明.md", readme_text.encode("utf-8"))


class OfflineModManagerTests(unittest.TestCase):
    def _create_isolated_root(self, tmp: str) -> Path:
        root = Path(tmp) / "mgr"
        shutil.copytree(APP_ROOT / "games", root / "games")
        return root

    def test_multi_game_switching_and_profile_drag_reorder_persistence(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self._create_isolated_root(tmp)
            svc = ModManagerService(root)

            st = svc.handle("get-state")["state"]
            self.assertEqual(st["active_game_id"], "tfd-offline")
            st_vd = svc.handle("select-game", {"game_id": "vd-offline"})["state"]
            self.assertEqual(st_vd["active_game_id"], "vd-offline")
            svc.handle("select-game", {"game_id": "tfd-offline"})

            z1 = Path(tmp) / "ModOne.zip"
            z2 = Path(tmp) / "ModTwo.zip"
            make_tfd_zip(z1, "Alpha_P", readme_text="第一套测试服装")
            make_tfd_zip(z2, "Beta_P", readme_text="第二套测试服装")

            imp1 = svc.handle("inspect-import", {"paths": [str(z1)]})
            c1 = imp1["candidates"][0]
            c1.update(name="Alpha Outfit", category="服装", target_character="蕾雯", target_slot="056")
            svc.handle("commit-import", {"stage_dir": imp1["stage_dir"], "items": [c1]})

            imp2 = svc.handle("inspect-import", {"paths": [str(z2)]})
            c2 = imp2["candidates"][0]
            c2.update(name="Beta Outfit", category="服装", target_character="蕾雯", target_slot="056")
            st = svc.handle("commit-import", {"stage_dir": imp2["stage_dir"], "items": [c2]})["state"]

            self.assertEqual([m["id"] for m in st["mods"]], ["alpha", "beta"])
            self.assertTrue(any("Alpha Outfit" in w for w in st["conflicts"]["warnings"]))

            svc.handle("reorder-mods", {"ordered_ids": ["beta", "alpha"]})
            svc.handle("toggle-mod", {"id": "alpha", "enabled": False})
            svc.handle("add-category", {"category": "特殊外观"})

            svc2 = ModManagerService(root)
            st2 = svc2.handle("get-state")["state"]
            self.assertEqual([m["id"] for m in st2["mods"]], ["beta", "alpha"])
            self.assertTrue(st2["mods"][0]["enabled"])
            self.assertFalse(st2["mods"][1]["enabled"])
            self.assertIn("特殊外观", st2["categories"])

            st3 = svc2.handle("create-profile", {"name": "对比配置", "clone": True})["state"]
            self.assertEqual(st3["active_profile"]["name"], "对比配置")
            svc2.handle("toggle-mod", {"id": "alpha", "enabled": True})
            st_back = svc2.handle("switch-profile", {"profile_id": "default"})["state"]
            self.assertFalse(next(m for m in st_back["mods"] if m["id"] == "alpha")["enabled"])

    def test_zip_slip_rejected_and_apply_restore_preserves_vanilla(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self._create_isolated_root(tmp)
            svc = ModManagerService(root)

            bad_zip = Path(tmp) / "evil.zip"
            with zipfile.ZipFile(bad_zip, "w") as zf:
                zf.writestr("../escape.pak", b"evil")
            with self.assertRaises(ArchiveImportError):
                svc.handle("inspect-import", {"paths": [str(bad_zip)]})

            good_zip = Path(tmp) / "Good.zip"
            make_tfd_zip(good_zip, "RavenLook_P")
            imp = svc.handle("inspect-import", {"paths": [str(good_zip)]})
            svc.handle("commit-import", {"stage_dir": imp["stage_dir"], "items": imp["candidates"]})

            paks_dir = Path(tmp) / "UserDir" / "Saved" / "Paks"
            paks_dir.mkdir(parents=True)
            vanilla = paks_dir / "M1-Windows.pak"
            vanilla.write_bytes(b"original-game-pak")

            svc.handle("set-game-paths", {"target_mod_dir": str(paks_dir)})
            svc.handle("apply-mods")
            self.assertTrue((paks_dir / "RavenLook_P.pak").is_file())
            self.assertTrue((paks_dir / ".mod-manager-managed.json").is_file())

            svc.handle("restore-clean")
            self.assertFalse((paks_dir / "RavenLook_P.pak").exists())
            self.assertFalse((paks_dir / ".mod-manager-managed.json").exists())
            self.assertTrue(vanilla.is_file())
            self.assertEqual(vanilla.read_bytes(), b"original-game-pak")

    def test_commit_import_rejects_traversal_outside_stage_and_rolls_back(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self._create_isolated_root(tmp)
            svc = ModManagerService(root)
            svc.handle("select-game", {"game_id": "vd-offline"})

            # Prepare outside secret file
            outside = Path(tmp) / "secret.pak"
            outside.write_bytes(b"do-not-copy")

            pak_src = Path(tmp) / "vd_mod.pak"
            pak_src.write_bytes(b"valid-vd-pak")
            imp = svc.handle("inspect-import", {"paths": [str(pak_src)]})
            stage_dir = imp["stage_dir"]
            cand = imp["candidates"][0]

            # Case 1: relative_path traversal (../escape)
            bad_rel = json.loads(json.dumps(cand))
            bad_rel["files"]["vd_mod.pak"]["relative_path"] = "../escape.pak"
            with self.assertRaises(ManagerError):
                svc.handle("commit-import", {"stage_dir": stage_dir, "items": [bad_rel]})

            # Case 2: absolute or UNC relative_path
            bad_unc = json.loads(json.dumps(cand))
            bad_unc["files"]["vd_mod.pak"]["relative_path"] = r"\\server\share\evil.pak"
            with self.assertRaises(ManagerError):
                svc.handle("commit-import", {"stage_dir": stage_dir, "items": [bad_unc]})

            # Case 3: source path outside stage_dir
            bad_src = json.loads(json.dumps(cand))
            bad_src["files"]["vd_mod.pak"]["path"] = str(outside)
            with self.assertRaises(ManagerError):
                svc.handle("commit-import", {"stage_dir": stage_dir, "items": [bad_src]})

            # Case 4: multi-item rollback if second item fails
            item_ok = json.loads(json.dumps(cand))
            item_ok["id"] = "first-ok"
            with self.assertRaises(ManagerError):
                svc.handle("commit-import", {"stage_dir": stage_dir, "items": [item_ok, bad_src]})
            lib_dir = root / "data" / "library" / "vd-offline"
            self.assertFalse((lib_dir / "first-ok").exists())

    def test_preview_deleted_during_get_state_does_not_crash(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self._create_isolated_root(tmp)
            svc = ModManagerService(root)
            z = Path(tmp) / "WithPrev.zip"
            make_tfd_zip(z, "PrevTest_P", with_preview=True)
            imp = svc.handle("inspect-import", {"paths": [str(z)]})
            st = svc.handle("commit-import", {"stage_dir": imp["stage_dir"], "items": imp["candidates"]})["state"]
            prev_file = Path(st["mods"][0]["preview_path"])
            self.assertTrue(prev_file.is_file())
            prev_file.unlink()
            st2 = svc.handle("get-state")["state"]
            self.assertEqual(st2["mods"][0]["preview_url"], "")

    def test_concurrent_mutations_preserve_updates(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self._create_isolated_root(tmp)
            svc = ModManagerService(root)
            z = Path(tmp) / "Conc.zip"
            make_tfd_zip(z, "Conc_P")
            imp = svc.handle("inspect-import", {"paths": [str(z)]})
            svc.handle("commit-import", {"stage_dir": imp["stage_dir"], "items": imp["candidates"]})

            def worker(idx: int):
                svc.handle("add-category", {"category": f"Cat-{idx}"})

            with ThreadPoolExecutor(max_workers=6) as pool:
                list(pool.map(worker, range(8)))

            st = svc.handle("get-state")["state"]
            for i in range(8):
                self.assertIn(f"Cat-{i}", st["categories"])

    def test_cli_rejects_external_app_root_and_invalid_json_exits_nonzero(self):
        script = BACKEND_ROOT / "manager_service.py"
        with tempfile.TemporaryDirectory() as external:
            p1 = subprocess.run(
                [sys.executable, "-B", "-X", "utf8", str(script)],
                input=json.dumps({"app_root": external, "action": "get-state"}),
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(p1.returncode, 0)
            self.assertIn("ok", p1.stdout)

        p2 = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", str(script)],
            input="{broken-json",
            capture_output=True,
            text=True,
        )
        self.assertNotEqual(p2.returncode, 0)

    def test_tfd_unsigned_toc_flags(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("Node.js required for observer regression")
        script = r"""
const fs = require('fs'), vm = require('vm'), assert = require('assert/strict');
const src = fs.readFileSync('tfd_mount_observer.js', 'utf8');
const {profiles} = JSON.parse(fs.readFileSync('tfd_profiles.json', 'utf8'));
const ok = [0, 1, 8, 9];
const ptr = x => ({
  v: BigInt(x), equals(y) { return this.v === y.v; },
  and(y) { return ptr(this.v & y.v); },
  toInt32() { return Number(BigInt.asIntN(32, this.v)); },
  toString() { return '0x' + this.v.toString(16); }
});
function load(p, mode = 'apply', verified = true) {
  const hooks = {}, events = [], path = 'X:/M1-Windows_2_P.utoc';
  const mods = [{id: 'm', utoc_path: path, sha256_verified: verified}];
  const base = {add(rva) {
    const f = p.functions.find(x => x.rva === rva) || p.loc_fallback_mounted_check;
    return {name: f.name, readByteArray: () => Buffer.from(f.bytes, 'hex')};
  }};
  vm.runInNewContext(src, {
    modMountConfig: {mode, mods, client_profile: p}, ptr, send: e => events.push(e),
    Process: {mainModule: {base}}, Module: {getGlobalExportByName: () => ({name:'file'})},
    Interceptor: {attach(a, cb) { hooks[a.name] = cb; }, flush() {}}
  });
  if (mode === 'observe') return assert.equal(hooks.TocSignatureGate, undefined);
  const name = {isNull: () => false, add: i => ({readU16: () => path.charCodeAt(i/2) || 0})};
  hooks.TocRead.onEnter.call({threadId: 1, context: {sp: 20}}, [ptr(1), name, 0, ptr(2)]);
  return (n, allow, extra = {}) => {
    events.length = 0;
    const context = {sp: {compare: x => 10-x}, r12: ptr(1), r15: ptr(2),
                     r14: ptr(n), rax: ptr(0x123401), ...extra};
    hooks.TocSignatureGate.call({threadId: 1, context});
    assert.equal(context.rax.v, allow ? 0x123400n : 0x123401n, String(n));
    if (allow === null) return assert.equal(events.length, 0);
    assert.equal(events.length, 1);
    const e = events[0];
    assert.equal(e.stage, allow ? 'exact_custom_toc_unsigned_policy_result'
                                : 'exact_custom_toc_unsigned_flags_rejected');
    assert.equal(e.mod_id, 'm');
    assert.equal(e.flags, Number(BigInt(n) & 255n));
    if (!allow) assert.equal(e.r14, ptr(n).toString());
  };
}
assert.deepEqual(profiles.map(p => p.revision).sort(), ['773919', '782063']);
for (const p of profiles) {
  const check = load(p);
  check(8, true);
  assert.equal(p.offsets.toc_unsigned_flags, 9);
  assert.deepEqual(p.offsets.toc_unsigned_flags_allowed, ok);
  for (let n = 0; n < 256; n++) check(n, ok.includes(n));
  for (const n of [0x108, 0x100000009n, 0x8000000000000008n]) check(n, false);
  check(8, null, {r12: ptr(3)});
  check(2, null, {r15: ptr(3)});
  check(8, null, {sp: {compare: () => 0}});
  load(p, 'observe');
  load(p, 'apply', false)(8, null);
  const withList = list => load({...p, offsets: {...p.offsets, toc_unsigned_flags_allowed: list}});
  withList(undefined)(8, true);
  withList([9])(8, false);
  withList([2, 4])(2, false);
  withList(null)(9, false);
}
"""
        subprocess.run([node, "-e", script], cwd=BACKEND_ROOT / "adapters",
                       check=True, timeout=20)

    def test_real_tfd_client_detection_if_present(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self._create_isolated_root(tmp)
            svc = ModManagerService(root)
            checked = 0
            for rev, exe in (("773919", REAL_773919), ("782063", REAL_782063)):
                if exe.is_file():
                    st = svc.handle("set-game-paths", {"game_exe": str(exe)})["state"]
                    self.assertTrue(st["client_status"]["verified"])
                    self.assertEqual(st["client_status"]["revision"], rev)
                    self.assertEqual(st["client_status"]["hook_count"], 10)
                    checked += 1
            if checked == 0:
                self.skipTest("No local TFD executable on disk")

    def test_launch_entry_validation_and_prepare_launch(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self._create_isolated_root(tmp)
            svc = ModManagerService(root)
            bad_entry = Path(tmp) / "not-an-entry"
            bad_entry.mkdir()
            with self.assertRaises(ManagerError):
                svc.handle("set-game-paths", {"launch_entry_dir": str(bad_entry)})

            if not REAL_782063.is_file():
                self.skipTest("No local 782063 executable on disk")

            good_entry = Path(tmp) / "fake-entry"
            (good_entry / "runtime").mkdir(parents=True)
            (good_entry / "config").mkdir(parents=True)
            (good_entry / "offline_entry.py").write_text("# stub\n", encoding="utf-8")
            (good_entry / "runtime" / "python.exe").write_bytes(b"MZ")
            (good_entry / "config" / "runtime.local.xml").write_text("<x/>\n", encoding="utf-8")

            z = Path(tmp) / "LMod.zip"
            make_tfd_zip(z, "LMod_P")
            imp = svc.handle("inspect-import", {"paths": [str(z)]})
            svc.handle("commit-import", {"stage_dir": imp["stage_dir"], "items": imp["candidates"]})
            target_dir = Path(tmp) / "UserDir" / "Saved" / "Paks"
            svc.handle("set-game-paths", {
                "game_exe": str(REAL_782063),
                "target_mod_dir": str(target_dir),
                "launch_entry_dir": str(good_entry),
                "hook_mode": "apply",
            })

            # Missing .mod-mount-session.json before apply-mods must reject
            with self.assertRaises(ManagerError):
                svc.handle("prepare-launch")

            svc.handle("apply-mods")
            session_doc = json.loads((target_dir / ".mod-mount-session.json").read_text(encoding="utf-8"))
            self.assertEqual(
                (session_doc.get("client_profile") or {}).get("loc_fallback_mounted_check", {}).get("rva"),
                69897678,
            )
            prep = svc.handle("prepare-launch")
            self.assertTrue(prep["ok"])
            self.assertEqual(prep["launch"]["mod_count"], 1)
            self.assertEqual(prep["launch"]["client_revision"], "782063")
            self.assertTrue(Path(prep["launch"]["runner_script"]).is_file())

    def test_language_preference_persistence(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self._create_isolated_root(tmp)
            svc = ModManagerService(root)
            st0 = svc.handle("get-state")["state"]
            self.assertEqual(st0["language"], "zh-CN")

            st1 = svc.handle("set-ui-prefs", {"language": "en"})["state"]
            self.assertEqual(st1["language"], "en")

            st2 = svc.handle("set-ui-prefs", {"language": "fr"})["state"]
            self.assertEqual(st2["language"], "en")

            svc2 = ModManagerService(root)
            self.assertEqual(svc2.handle("get-state")["state"]["language"], "en")

            st3 = svc2.handle("set-ui-prefs", {"language": "zh-CN"})["state"]
            self.assertEqual(st3["language"], "zh-CN")

    def test_tfd_entry_auto_resolves_userdir_and_heals_dead_m1_saved_paks(self):
        from contextlib import closing
        import sqlite3
        with tempfile.TemporaryDirectory() as tmp:
            root = self._create_isolated_root(tmp)
            svc = ModManagerService(root)
            fake_exe = Path(tmp) / "GameRoot" / "M1" / "Binaries" / "Win64" / "M1-Win64-Shipping.exe"
            fake_exe.parent.mkdir(parents=True)
            fake_exe.write_bytes(b"MZ")

            # Picking M1-Win64-Shipping.exe for TFD must NOT auto-fill dead M1\Saved\Paks
            st_exe = svc.handle("set-game-paths", {"game_exe": str(fake_exe)})["state"]
            self.assertEqual(st_exe["game_state"]["target_mod_dir"], "")

            # Simulate an already-broken old config with dead M1\Saved\Paks and stale managed files
            dead_paks = fake_exe.parent.parent.parent / "Saved" / "Paks"
            dead_paks.mkdir(parents=True)
            stale_pak = dead_paks / "Broken_P.pak"
            stale_pak.write_bytes(b"stale")
            vanilla_keep = dead_paks / "VanillaMarker.txt"
            vanilla_keep.write_text("keep", encoding="utf-8")
            (dead_paks / ".mod-manager-managed.json").write_text(
                json.dumps({"schema": "omm.managed.v1", "managed_files": ["Broken_P.pak"]}),
                encoding="utf-8",
            )
            svc.handle("set-game-paths", {"target_mod_dir": str(dead_paks)})

            # apply-mods to dead M1\Saved\Paks must reject instead of silently mis-deploying
            with self.assertRaises(ManagerError):
                svc.handle("apply-mods")

            # Setting a real TFD launcher entry resolves UserDir\Saved\Paks and heals stale M1\Saved\Paks
            aid = "a" * 32
            entry = Path(tmp) / "TFD-Offline"
            (entry / "runtime").mkdir(parents=True)
            (entry / "config").mkdir(parents=True)
            save_dir = Path(tmp) / "Saves" / "Slot1"
            save_dir.mkdir(parents=True)
            with closing(sqlite3.connect(save_dir / "launcher-accounts.sqlite3")) as db:
                db.execute("CREATE TABLE launcher_accounts (account_id TEXT, username TEXT)")
                db.execute("INSERT INTO launcher_accounts VALUES (?, ?)", (aid, "Player"))
                db.commit()
            (entry / "runtime" / "python.exe").write_bytes(b"MZ")
            (entry / "offline_entry.py").write_text(
                "TARGET_SHA='afac4167bf8cb66ad17695795c083bf979fe9db736748c8dd14d1a2b14933919'\n",
                encoding="utf-8",
            )
            (entry / "config" / "runtime.local.xml").write_text(
                f"<OfflineRuntimeSettings><ClientExecutable>{fake_exe}</ClientExecutable>"
                f"<SaveDirectory>{save_dir}</SaveDirectory></OfflineRuntimeSettings>",
                encoding="utf-8",
            )

            st_entry = svc.handle("set-game-paths", {"launch_entry_dir": str(entry)})["state"]
            expected_paks = (entry / "data" / "client" / "782063" / "accounts" / aid / "Saved" / "Paks").resolve()
            self.assertEqual(Path(st_entry["game_state"]["target_mod_dir"]).resolve(), expected_paks)
            self.assertFalse(stale_pak.exists())
            self.assertTrue(vanilla_keep.is_file())


if __name__ == "__main__":
    unittest.main()
