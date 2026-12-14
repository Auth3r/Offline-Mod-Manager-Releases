"""Release packager & version resource emitter for Offline MOD Manager.

Modes:
  --emit-version   Stdlib-only pre-build hook: generates obj/GeneratedVersion.cs & obj/app.manifest
                   from backend/core/version.json.
  --verify-only    Independently verifies dist/ release archives and Ed25519-signed update-manifest.json.
  (default)        Rebuilds ModManager.exe, packs Offline-Mod-Manager-v<ver>-app-patch.zip and
                   Offline-Mod-Manager-v<ver>-win-x64.zip, signs update-manifest.json, and verifies all outputs.
"""
from __future__ import annotations

import argparse
import base64
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import zipfile

ROOT_DIR = Path(__file__).resolve().parents[1]
VERSION_JSON = ROOT_DIR / "backend" / "core" / "version.json"
MANIFEST_TEMPLATE = ROOT_DIR / "src" / "app.manifest"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            b = f.read(65536)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def load_release_config(root: Path = ROOT_DIR) -> dict:
    vp = root / "backend" / "core" / "version.json"
    doc = json.loads(vp.read_text(encoding="utf-8"))
    ver = str(doc["version"])
    if not re.fullmatch(r"^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$", ver):
        raise ValueError(f"Invalid version in version.json: {ver!r}")
    return doc


def generate_version_resources(root: Path = ROOT_DIR) -> None:
    cfg = load_release_config(root)
    ver = cfg["version"]
    win_ver = f"{ver}.0"
    obj_dir = root / "obj"
    obj_dir.mkdir(parents=True, exist_ok=True)

    cs_text = (
        "using System.Reflection;\n\n"
        f'[assembly: AssemblyVersion("{win_ver}")]\n'
        f'[assembly: AssemblyFileVersion("{win_ver}")]\n'
        f'[assembly: AssemblyInformationalVersion("{ver}")]\n'
        '[assembly: AssemblyTitle("Offline MOD Manager")]\n'
        '[assembly: AssemblyProduct("Offline MOD Manager")]\n'
    )
    cs_path = obj_dir / "GeneratedVersion.cs"
    if not cs_path.exists() or cs_path.read_text(encoding="utf-8") != cs_text:
        cs_path.write_text(cs_text, encoding="utf-8")

    tpl = (root / "src" / "app.manifest").read_text(encoding="utf-8")
    manifest_text = re.sub(
        r'(<assemblyIdentity\s+version=")[^"]+(")',
        rf"\g<1>{win_ver}\g<2>",
        tpl,
        count=1,
    )
    if win_ver not in manifest_text:
        raise RuntimeError("Failed to inject assemblyIdentity version into app.manifest")
    mf_path = obj_dir / "app.manifest"
    if not mf_path.exists() or mf_path.read_text(encoding="utf-8") != manifest_text:
        mf_path.write_text(manifest_text, encoding="utf-8")


def build_host(root: Path = ROOT_DIR, out_dir: Path | None = None) -> Path:
    cmd = ["cmd.exe", "/c", str(root / "build.cmd")]
    if out_dir is not None:
        cmd.append(f"/p:Out={out_dir}")
    r = subprocess.run(cmd, cwd=str(root), capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"Host build failed:\n{r.stdout}\n{r.stderr}")
    exe_dir = out_dir if out_dir is not None else (root / "bin")
    exe = exe_dir / "ModManager.exe"
    if not exe.is_file():
        raise FileNotFoundError(f"Built executable missing: {exe}")
    return exe_dir


def collect_program_files(root: Path = ROOT_DIR, bin_dir: Path | None = None) -> list[tuple[Path, str]]:
    bdir = bin_dir or (root / "bin")
    files: list[tuple[Path, str]] = [
        (bdir / "ModManager.exe", "ModManager.exe"),
        (bdir / "ModManager.exe.config", "ModManager.exe.config"),
        (root / "README.md", "README.md"),
    ]
    for folder in ("backend", "ui", "games"):
        base = root / folder
        for p in sorted(base.rglob("*")):
            if not p.is_file():
                continue
            rel = p.relative_to(root).as_posix()
            parts = rel.split("/")
            if any(part == "__pycache__" or part.endswith(".pyc") or part.endswith(".pyo") for part in parts):
                continue
            files.append((p, rel))
    # Verify no private keys or data/runtime snuck in
    for src, rel in files:
        if not src.is_file():
            raise FileNotFoundError(f"Missing release input file: {src}")
        top = rel.split("/", 1)[0].lower()
        if top in ("data", "runtime", ".omm-update") or rel.lower().endswith((".key", ".pem")):
            raise RuntimeError(f"Forbidden file in program inventory: {rel}")
    return files


def validate_runtime(runtime: Path) -> None:
    py = runtime / "python.exe"
    if not py.is_file():
        raise FileNotFoundError(f"Portable runtime python.exe missing: {py}")
    r = subprocess.run(
        [str(py), "-I", "-B", "-c", "import sys; from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey; assert sys.version_info >= (3, 11); print('OK')"],
        capture_output=True, text=True, timeout=30,
    )
    if r.returncode != 0 or "OK" not in r.stdout:
        raise RuntimeError(f"Portable runtime validation failed: {r.stdout} {r.stderr}")


def build_patch_zip(files: list[tuple[Path, str]], output: Path) -> dict:
    output.parent.mkdir(parents=True, exist_ok=True)
    tmp = output.with_suffix(".zip.tmp")
    with zipfile.ZipFile(tmp, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for src, rel in files:
            zf.write(src, arcname=rel)
    tmp.replace(output)
    return {
        "filename": output.name,
        "bytes": output.stat().st_size,
        "sha256": sha256_file(output),
    }


def build_full_zip(files: list[tuple[Path, str]], runtime: Path, output: Path) -> dict:
    output.parent.mkdir(parents=True, exist_ok=True)
    tmp = output.with_suffix(".zip.tmp")
    prefix = "Offline-Mod-Manager/"
    with zipfile.ZipFile(tmp, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for src, rel in files:
            zf.write(src, arcname=prefix + rel)
        for p in sorted(runtime.rglob("*")):
            if not p.is_file():
                continue
            rel_rt = p.relative_to(runtime).as_posix()
            if "__pycache__" in rel_rt.split("/") or rel_rt.endswith((".pyc", ".pyo")):
                continue
            zf.write(p, arcname=prefix + "runtime/" + rel_rt)
    tmp.replace(output)
    return {
        "filename": output.name,
        "bytes": output.stat().st_size,
        "sha256": sha256_file(output),
    }


def build_manifest(
    config: dict,
    patch: dict,
    full: dict,
    notes_zh: str,
    notes_en: str,
    released_at: str,
) -> dict:
    ver = config["version"]
    gh_base = config["github_releases_url"].rstrip("/")
    return {
        "schema": "omm.update-manifest.v1",
        "version": ver,
        "released_at": released_at,
        "notes_zh": notes_zh.strip(),
        "notes_en": notes_en.strip(),
        "release_url": f"{gh_base}/tag/v{ver}",
        "nexus_url": config["nexus_url"],
        "app_patch": {
            "filename": patch["filename"],
            "urls": [
                f"https://echoworks.fun/resources/tfd-mod-manager/{patch['filename']}",
                f"{gh_base}/download/v{ver}/{patch['filename']}",
            ],
            "bytes": patch["bytes"],
            "sha256": patch["sha256"],
        },
        "full_zip": {
            "filename": full["filename"],
            "urls": [
                f"{gh_base}/download/v{ver}/{full['filename']}",
            ],
            "bytes": full["bytes"],
            "sha256": full["sha256"],
        },
    }


def sign_manifest(manifest: dict, signing_key: Path, key_id: str = "omm-release-2026") -> dict:
    sys.path.insert(0, str(ROOT_DIR / "backend"))
    from core import updater
    from cryptography.hazmat.primitives import serialization

    priv = serialization.load_pem_private_key(signing_key.read_bytes(), password=None)
    sig_bytes = priv.sign(updater.canonical_manifest_bytes(manifest))
    out = dict(manifest)
    out["signature"] = {
        "algorithm": "Ed25519",
        "key_id": key_id,
        "value": base64.b64encode(sig_bytes).decode("ascii"),
    }
    return out


def verify_release(dist: Path, config: dict) -> dict:
    sys.path.insert(0, str(ROOT_DIR / "backend"))
    from core import updater

    ver = config["version"]
    manifest_path = dist / "update-manifest.json"
    patch_path = dist / f"Offline-Mod-Manager-v{ver}-app-patch.zip"
    full_path = dist / f"Offline-Mod-Manager-v{ver}-win-x64.zip"

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    updater.validate_manifest(manifest, config)

    for key, p in (("app_patch", patch_path), ("full_zip", full_path)):
        assert p.is_file(), f"Missing artifact: {p}"
        assert p.stat().st_size == manifest[key]["bytes"], f"Size mismatch: {p.name}"
        assert sha256_file(p) == manifest[key]["sha256"], f"SHA-256 mismatch: {p.name}"

    # Verify patch ZIP passes strict extraction validator in a temp directory
    import tempfile
    with tempfile.TemporaryDirectory(prefix="omm-verify-patch-") as tmp:
        files = updater.extract_patch(patch_path, Path(tmp) / "payload", ver)
        assert len(files) >= len(updater.REQUIRED_PATCH_FILES)

    # Verify no private key material or data/ in full zip
    with zipfile.ZipFile(full_path, "r") as zf:
        for name in zf.namelist():
            low = name.lower()
            assert not low.endswith((".key", ".pem")), f"Key material leaked into full zip: {name}"
            assert "/data/" not in low and not low.startswith("data/"), f"User data leaked into full zip: {name}"

    return {
        "status": "verified",
        "version": ver,
        "patch_bytes": patch_path.stat().st_size,
        "patch_sha256": manifest["app_patch"]["sha256"],
        "full_bytes": full_path.stat().st_size,
        "full_sha256": manifest["full_zip"]["sha256"],
        "manifest_sha256": updater.canonical_manifest_sha256(manifest),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Offline MOD Manager release builder")
    parser.add_argument("--emit-version", action="store_true")
    parser.add_argument("--verify-only", action="store_true")
    parser.add_argument("--runtime", type=Path, default=ROOT_DIR / "dist" / "Offline-Mod-Manager" / "runtime")
    parser.add_argument("--signing-key", type=Path, default=Path(r"C:\Users\admin\.omm-release-keys\omm-release-2026.key"))
    parser.add_argument("--key-id", default="omm-release-2026")
    parser.add_argument("--notes-zh", default="")
    parser.add_argument("--notes-en", default="")
    parser.add_argument("--notes-zh-file", type=Path, default=None)
    parser.add_argument("--notes-en-file", type=Path, default=None)
    parser.add_argument("--released-at", default="")
    parser.add_argument("--out-dir", type=Path, default=ROOT_DIR / "dist")
    args = parser.parse_args(argv)

    if args.emit_version:
        generate_version_resources(ROOT_DIR)
        return 0

    cfg = load_release_config(ROOT_DIR)
    if args.verify_only:
        res = verify_release(args.out_dir, cfg)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0

    notes_zh = args.notes_zh_file.read_text(encoding="utf-8") if args.notes_zh_file else args.notes_zh
    notes_en = args.notes_en_file.read_text(encoding="utf-8") if args.notes_en_file else args.notes_en
    if not notes_zh.strip() or not notes_en.strip():
        raise ValueError("Both --notes-zh and --notes-en (or file equivalents) are required")
    released_at = args.released_at.strip() or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    generate_version_resources(ROOT_DIR)
    bin_dir = build_host(ROOT_DIR)
    validate_runtime(args.runtime)
    prog_files = collect_program_files(ROOT_DIR, bin_dir)

    ver = cfg["version"]
    patch_out = args.out_dir / f"Offline-Mod-Manager-v{ver}-app-patch.zip"
    full_out = args.out_dir / f"Offline-Mod-Manager-v{ver}-win-x64.zip"
    manifest_out = args.out_dir / "update-manifest.json"

    patch_info = build_patch_zip(prog_files, patch_out)
    full_info = build_full_zip(prog_files, args.runtime, full_out)
    manifest = build_manifest(cfg, patch_info, full_info, notes_zh, notes_en, released_at)
    signed = sign_manifest(manifest, args.signing_key, key_id=args.key_id)

    tmp_mf = manifest_out.with_suffix(".json.tmp")
    tmp_mf.write_text(json.dumps(signed, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp_mf.replace(manifest_out)

    summary = verify_release(args.out_dir, cfg)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
