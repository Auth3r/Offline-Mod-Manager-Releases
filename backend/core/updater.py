"""Secure, keyless, Ed25519-authenticated self-updater for Offline MOD Manager.

Strict invariants:
- NEVER reads, writes, enumerates, or cleans user `data/`.
- Uses dedicated sibling workspace `.omm-update/` under app_root.
- Pulls only from approved HTTPS mirrors (EdgeOne echoworks.fun + GitHub Releases).
- Validates every redirect against allowed_download_hosts before connecting.
- Verifies Ed25519 signature over canonical manifest JSON before trusting hashes.
- Rejects Zip-Slip, symlinks, Windows reserved names, `data/`, and `runtime/` in patches.
"""
from __future__ import annotations

import base64
import ctypes
from datetime import datetime, timezone
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import ssl
import stat
import time
from typing import Any
from urllib.parse import urljoin, urlsplit
import zipfile

MAX_MANIFEST_BYTES = 128 * 1024
MAX_PATCH_BYTES = 32 * 1024 * 1024
MAX_FULL_BYTES = 1024 * 1024 * 1024
MAX_EXTRACTED_BYTES = 128 * 1024 * 1024
MAX_MEMBER_BYTES = 32 * 1024 * 1024

MAX_ARCHIVE_ENTRIES = 2048
MAX_PATH_COMPONENTS = 16
MAX_RELATIVE_PATH = 240

MANIFEST_TIMEOUT_SECONDS = 8.0
PATCH_TIMEOUT_SECONDS = 120.0
MAX_REDIRECTS = 5
CHUNK_BYTES = 64 * 1024

UPDATE_WORKSPACE_NAME = ".omm-update"
MANIFEST_SCHEMA = "omm.update-manifest.v1"
STAGE_SCHEMA = "omm.update-stage.v1"
VERSION_SCHEMA = "omm.version.v1"

ROOT_FILES = frozenset({
    "ModManager.exe",
    "ModManager.exe.config",
    "README.md",
})

ROOT_DIRECTORIES = frozenset({
    "backend",
    "ui",
    "games",
})

REQUIRED_PATCH_FILES = frozenset({
    "ModManager.exe",
    "ModManager.exe.config",
    "README.md",
    "backend/manager_service.py",
    "backend/apply_update.py",
    "backend/core/version.json",
    "backend/core/updater.py",
    "backend/core/models.py",
    "ui/index.html",
    "ui/app.js",
    "ui/styles.css",
    "games/tfd-offline.json",
    "games/vd-offline.json",
})

SEMVER_RE = re.compile(r"^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$")
HEX64_RE = re.compile(r"^[0-9a-f]{64}$")
SAFE_COMPONENT_RE = re.compile(r"^[A-Za-z0-9._-]+$")
WIN_RESERVED_NAMES = frozenset({
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
})
FILE_ATTRIBUTE_REPARSE_POINT = 0x0400


class UpdateError(RuntimeError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def _is_reparse_point(path: Path) -> bool:
    if os.name == "nt":
        try:
            attrs = ctypes.windll.kernel32.GetFileAttributesW(str(path))
            if attrs != 0xFFFFFFFF and (attrs & FILE_ATTRIBUTE_REPARSE_POINT):
                return True
        except Exception:
            pass
    try:
        st = os.lstat(path)
        return stat.S_ISLNK(st.st_mode)
    except OSError:
        return False


def _ensure_safe_tree_path(root: Path, target: Path) -> None:
    root_res = root.resolve()
    cur = root_res
    if _is_reparse_point(cur):
        raise UpdateError("unsafe_path", f"Refusing reparse point root: {cur}")
    try:
        rel = target.relative_to(root_res)
    except ValueError:
        rel = target.resolve().relative_to(root_res)
    for part in rel.parts:
        cur = cur / part
        if cur.exists() or cur.is_symlink():
            if _is_reparse_point(cur):
                raise UpdateError("unsafe_path", f"Refusing reparse point/symlink: {cur}")


def _strict_json_loads(raw: bytes) -> dict:
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise UpdateError("invalid_manifest", f"Invalid UTF-8 in manifest: {exc}") from exc

    def _no_dup_pairs(pairs: list[tuple[str, Any]]) -> dict:
        out: dict[str, Any] = {}
        for k, v in pairs:
            if k in out:
                raise UpdateError("invalid_manifest", f"Duplicate JSON key: {k}")
            out[k] = v
        return out

    def _reject_const(token: str) -> Any:
        raise UpdateError("invalid_manifest", f"Non-finite JSON constant rejected: {token}")

    try:
        obj = json.loads(text, object_pairs_hook=_no_dup_pairs, parse_constant=_reject_const)
    except UpdateError:
        raise
    except Exception as exc:
        raise UpdateError("invalid_manifest", f"Malformed JSON manifest: {exc}") from exc
    if not isinstance(obj, dict):
        raise UpdateError("invalid_manifest", "Manifest root must be a JSON object")
    return obj


def _strict_positive_int(value: Any, name: str, max_val: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0 or value > max_val:
        raise UpdateError("invalid_manifest", f"Invalid integer field {name}: {value!r}")
    return value


def parse_version(value: str) -> tuple[int, int, int]:
    if not isinstance(value, str):
        raise UpdateError("invalid_version", f"Version must be string: {value!r}")
    m = SEMVER_RE.fullmatch(value)
    if not m:
        raise UpdateError("invalid_version", f"Invalid stable SemVer: {value!r}")
    parts = tuple(int(g) for g in m.groups())
    if any(p < 0 or p > 65534 for p in parts):
        raise UpdateError("invalid_version", f"SemVer component out of Windows range (0..65534): {value!r}")
    return parts  # type: ignore[return-value]


def compare_versions(left: str, right: str) -> int:
    a = parse_version(left)
    b = parse_version(right)
    return (a > b) - (a < b)


def load_version_info(version_path: Path | None = None) -> dict:
    path = version_path or (Path(__file__).resolve().parent / "version.json")
    raw = path.read_bytes()
    doc = _strict_json_loads(raw)
    if doc.get("schema") != VERSION_SCHEMA:
        raise UpdateError("invalid_version_config", f"Unexpected version schema: {doc.get('schema')!r}")
    parse_version(str(doc.get("version") or ""))
    return doc


def canonical_manifest_bytes(manifest: dict) -> bytes:
    unsigned = {k: v for k, v in manifest.items() if k != "signature"}
    return json.dumps(
        unsigned,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")


def canonical_manifest_sha256(manifest: dict) -> str:
    return hashlib.sha256(canonical_manifest_bytes(manifest)).hexdigest()


def validate_download_url(
    url: str,
    allowed_hosts: frozenset[str],
    *,
    allow_http_loopback: bool = False,
) -> str:
    if not isinstance(url, str) or not url:
        raise UpdateError("invalid_url", "URL must be a non-empty string")
    if any(ch.isspace() or ord(ch) < 32 or ord(ch) == 127 or ch == "\\" for ch in url):
        raise UpdateError("invalid_url", "URL contains control characters, whitespace, or backslash")
    parsed = urlsplit(url)
    scheme = parsed.scheme.lower()
    if parsed.username is not None or parsed.password is not None or "@" in parsed.netloc:
        raise UpdateError("invalid_url", "URL credentials are not allowed")
    if parsed.fragment:
        raise UpdateError("invalid_url", "URL fragments are not allowed")
    host = (parsed.hostname or "").lower()
    if not host or not host.isascii():
        raise UpdateError("invalid_url", "URL hostname must be non-empty ASCII")
    try:
        port = parsed.port
    except ValueError as exc:
        raise UpdateError("invalid_url", f"Malformed URL port: {exc}") from exc

    if allow_http_loopback and scheme == "http" and host in ("127.0.0.1", "localhost"):
        if host not in allowed_hosts:
            raise UpdateError("disallowed_host", f"Host not in allowlist: {host}")
        return url

    if scheme != "https":
        raise UpdateError("invalid_url", f"Only HTTPS URLs are allowed, got: {scheme}")
    if port not in (None, 443):
        raise UpdateError("invalid_url", f"Disallowed HTTPS port: {port}")
    if host not in allowed_hosts:
        raise UpdateError("disallowed_host", f"Host not in allowlist: {host}")
    return url


def fetch_https(
    url: str,
    *,
    allowed_hosts: frozenset[str],
    max_bytes: int,
    timeout_seconds: float,
    user_agent: str = "Offline-Mod-Manager/1.1.0",
    destination: Path | None = None,
    allow_http_loopback: bool = False,
) -> tuple[bytes | None, int, str]:
    deadline = time.monotonic() + max(0.5, float(timeout_seconds))
    current_url = validate_download_url(url, allowed_hosts, allow_http_loopback=allow_http_loopback)

    for redirect_count in range(MAX_REDIRECTS + 1):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise UpdateError("network_timeout", "Network request timed out")
        parsed = urlsplit(current_url)
        host = (parsed.hostname or "").lower()
        port = parsed.port
        target_path = parsed.path or "/"
        if parsed.query:
            target_path = f"{target_path}?{parsed.query}"

        conn: http.client.HTTPConnection | None = None
        try:
            if parsed.scheme.lower() == "http" and allow_http_loopback:
                conn = http.client.HTTPConnection(host, port or 80, timeout=remaining)
            else:
                ctx = ssl.create_default_context()
                conn = http.client.HTTPSConnection(host, port or 443, timeout=remaining, context=ctx)
            headers = {
                "User-Agent": user_agent,
                "Accept-Encoding": "identity",
                "Cache-Control": "no-cache",
            }
            conn.request("GET", target_path, headers=headers)
            resp = conn.getresponse()

            if resp.status in (301, 302, 303, 307, 308):
                loc = resp.getheader("Location")
                resp.read(0)
                if not loc:
                    raise UpdateError("invalid_redirect", "Redirect missing Location header")
                if redirect_count >= MAX_REDIRECTS:
                    raise UpdateError("too_many_redirects", "Exceeded maximum redirect limit")
                next_url = urljoin(current_url, loc)
                current_url = validate_download_url(
                    next_url, allowed_hosts, allow_http_loopback=allow_http_loopback
                )
                continue

            if resp.status != 200:
                raise UpdateError("http_status", f"Unexpected HTTP status: {resp.status}")

            enc = (resp.getheader("Content-Encoding") or "").strip().lower()
            if enc and enc != "identity":
                raise UpdateError("invalid_encoding", f"Non-identity Content-Encoding rejected: {enc}")

            cl_raw = resp.getheader("Content-Length")
            if cl_raw is not None:
                try:
                    cl_val = int(cl_raw.strip())
                except ValueError as exc:
                    raise UpdateError("invalid_response", "Malformed Content-Length") from exc
                if cl_val < 0 or cl_val > max_bytes:
                    raise UpdateError("size_limit_exceeded", f"Response exceeds size cap ({cl_val} > {max_bytes})")

            hasher = hashlib.sha256()
            total = 0
            if destination is not None:
                destination.parent.mkdir(parents=True, exist_ok=True)
                with destination.open("wb") as out_f:
                    while True:
                        if time.monotonic() > deadline:
                            raise UpdateError("network_timeout", "Download timed out")
                        chunk = resp.read(CHUNK_BYTES)
                        if not chunk:
                            break
                        total += len(chunk)
                        if total > max_bytes:
                            raise UpdateError("size_limit_exceeded", f"Stream exceeded size cap ({max_bytes})")
                        hasher.update(chunk)
                        out_f.write(chunk)
                    out_f.flush()
                return None, total, hasher.hexdigest()

            chunks: list[bytes] = []
            while True:
                if time.monotonic() > deadline:
                    raise UpdateError("network_timeout", "Download timed out")
                chunk = resp.read(CHUNK_BYTES)
                if not chunk:
                    break
                total += len(chunk)
                if total > max_bytes:
                    raise UpdateError("size_limit_exceeded", f"Stream exceeded size cap ({max_bytes})")
                hasher.update(chunk)
                chunks.append(chunk)
            return b"".join(chunks), total, hasher.hexdigest()
        except UpdateError:
            raise
        except (OSError, http.client.HTTPException, ssl.SSLError) as exc:
            raise UpdateError("network_unavailable", f"Network error: {exc}") from exc
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass

    raise UpdateError("too_many_redirects", "Exceeded maximum redirect limit")


def _verify_ed25519_signature(manifest: dict, config: dict) -> None:
    sig = manifest.get("signature")
    if not isinstance(sig, dict):
        raise UpdateError("invalid_signature", "Manifest missing signature object")
    if sig.get("algorithm") != "Ed25519":
        raise UpdateError("invalid_signature", f"Unsupported signature algorithm: {sig.get('algorithm')!r}")
    key_id = sig.get("key_id")
    keys = config.get("signing_keys") or {}
    if not isinstance(key_id, str) or key_id not in keys:
        raise UpdateError("invalid_signature", f"Unknown signing key_id: {key_id!r}")
    val_b64 = sig.get("value")
    if not isinstance(val_b64, str) or not val_b64:
        raise UpdateError("invalid_signature", "Missing signature value")
    try:
        pub_raw = base64.b64decode(keys[key_id], validate=True)
        sig_raw = base64.b64decode(val_b64, validate=True)
    except Exception as exc:
        raise UpdateError("invalid_signature", f"Malformed base64 key/signature: {exc}") from exc
    if len(pub_raw) != 32 or len(sig_raw) != 64:
        raise UpdateError("invalid_signature", "Invalid Ed25519 key or signature byte length")

    try:
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    except Exception as exc:
        raise UpdateError("crypto_unavailable", f"Ed25519 verification library unavailable: {exc}") from exc

    try:
        pub = Ed25519PublicKey.from_public_bytes(pub_raw)
        pub.verify(sig_raw, canonical_manifest_bytes(manifest))
    except Exception as exc:
        raise UpdateError("invalid_signature", f"Manifest Ed25519 signature verification failed: {exc}") from exc


def validate_manifest(manifest: dict, config: dict, *, allow_http_loopback: bool = False) -> dict:
    if not isinstance(manifest, dict):
        raise UpdateError("invalid_manifest", "Manifest must be a dict")
    if manifest.get("schema") != MANIFEST_SCHEMA:
        raise UpdateError("invalid_manifest", f"Unsupported manifest schema: {manifest.get('schema')!r}")

    ver = manifest.get("version")
    parse_version(str(ver or ""))

    released_at = manifest.get("released_at")
    if not isinstance(released_at, str) or not released_at.endswith("Z"):
        raise UpdateError("invalid_manifest", "released_at must be a UTC ISO-8601 string ending in Z")
    try:
        datetime.fromisoformat(released_at[:-1] + "+00:00")
    except ValueError as exc:
        raise UpdateError("invalid_manifest", f"Invalid released_at timestamp: {exc}") from exc

    for nf in ("notes_zh", "notes_en"):
        nv = manifest.get(nf)
        if not isinstance(nv, str) or len(nv) > 16384:
            raise UpdateError("invalid_manifest", f"Invalid {nf}")

    expected_release_url = f"{config['github_releases_url'].rstrip('/')}/tag/v{ver}"
    if manifest.get("release_url") != expected_release_url:
        raise UpdateError("invalid_manifest", f"Unexpected release_url: {manifest.get('release_url')!r}")
    if manifest.get("nexus_url") != config["nexus_url"]:
        raise UpdateError("invalid_manifest", f"Unexpected nexus_url: {manifest.get('nexus_url')!r}")

    allowed_hosts = frozenset(h.lower() for h in config.get("allowed_download_hosts", []))

    def _validate_artifact(key: str, expected_filename: str, max_sz: int) -> dict:
        art = manifest.get(key)
        if not isinstance(art, dict):
            raise UpdateError("invalid_manifest", f"Missing artifact object: {key}")
        if art.get("filename") != expected_filename:
            raise UpdateError("invalid_manifest", f"Unexpected {key}.filename: {art.get('filename')!r}")
        urls = art.get("urls")
        if not isinstance(urls, list) or not (1 <= len(urls) <= 5):
            raise UpdateError("invalid_manifest", f"{key}.urls must contain 1..5 URLs")
        for u in urls:
            validate_download_url(u, allowed_hosts, allow_http_loopback=allow_http_loopback)
        _strict_positive_int(art.get("bytes"), f"{key}.bytes", max_sz)
        digest = art.get("sha256")
        if not isinstance(digest, str) or not HEX64_RE.fullmatch(digest):
            raise UpdateError("invalid_manifest", f"Invalid {key}.sha256")
        return art

    _validate_artifact("app_patch", f"Offline-Mod-Manager-v{ver}-app-patch.zip", MAX_PATCH_BYTES)
    _validate_artifact("full_zip", f"Offline-Mod-Manager-v{ver}-win-x64.zip", MAX_FULL_BYTES)

    _verify_ed25519_signature(manifest, config)
    return manifest


def _source_label(url: str) -> str:
    host = (urlsplit(url).hostname or "").lower()
    if host == "echoworks.fun":
        return "edgeone"
    if "github" in host:
        return "github"
    return host or "mirror"


def _fetch_verified_manifest(
    config: dict,
    transport=None,
    *,
    allow_http_loopback: bool = False,
) -> tuple[dict, str, str]:
    allowed_hosts = frozenset(h.lower() for h in config.get("allowed_download_hosts", []))
    urls = list(config.get("manifest_urls") or [])
    if not urls:
        raise UpdateError("invalid_version_config", "No manifest_urls configured")

    ua = f"Offline-Mod-Manager/{config['version']}"
    per_mirror_timeout = max(2.0, MANIFEST_TIMEOUT_SECONDS / max(1, len(urls)))
    last_err: UpdateError | None = None

    for url in urls:
        try:
            if transport is not None:
                raw, _, _ = transport(
                    url,
                    allowed_hosts=allowed_hosts,
                    max_bytes=MAX_MANIFEST_BYTES,
                    timeout_seconds=per_mirror_timeout,
                    destination=None,
                )
            else:
                raw, _, _ = fetch_https(
                    url,
                    allowed_hosts=allowed_hosts,
                    max_bytes=MAX_MANIFEST_BYTES,
                    timeout_seconds=per_mirror_timeout,
                    user_agent=ua,
                    destination=None,
                    allow_http_loopback=allow_http_loopback,
                )
            if raw is None:
                raise UpdateError("invalid_manifest", "Empty manifest body")
            manifest = _strict_json_loads(raw)
            validate_manifest(manifest, config, allow_http_loopback=allow_http_loopback)
            return manifest, canonical_manifest_sha256(manifest), _source_label(url)
        except UpdateError as exc:
            last_err = exc
            continue
        except Exception as exc:
            last_err = UpdateError("network_unavailable", str(exc))
            continue

    assert last_err is not None
    raise last_err


def check_update(
    *,
    config: dict | None = None,
    transport=None,
    allow_http_loopback: bool = False,
) -> dict:
    cfg = config if config is not None else load_version_info()
    current_ver = str(cfg["version"])
    try:
        manifest, manifest_sha, source = _fetch_verified_manifest(
            cfg, transport=transport, allow_http_loopback=allow_http_loopback
        )
    except UpdateError as exc:
        return {
            "ok": True,
            "update": {
                "status": "error",
                "current_version": current_ver,
                "error_code": exc.code,
                "error_detail": exc.message,
                "retryable": exc.code in ("network_unavailable", "network_timeout", "http_status"),
            },
        }

    latest_ver = str(manifest["version"])
    cmp_val = compare_versions(latest_ver, current_ver)
    if cmp_val > 0:
        return {
            "ok": True,
            "update": {
                "status": "update_available",
                "current_version": current_ver,
                "latest_version": latest_ver,
                "released_at": manifest["released_at"],
                "notes_zh": manifest["notes_zh"],
                "notes_en": manifest["notes_en"],
                "patch_bytes": manifest["app_patch"]["bytes"],
                "full_bytes": manifest["full_zip"]["bytes"],
                "manifest_sha256": manifest_sha,
                "source": source,
                "release_url": manifest["release_url"],
                "nexus_url": manifest["nexus_url"],
            },
        }

    return {
        "ok": True,
        "update": {
            "status": "up_to_date",
            "current_version": current_ver,
            "latest_version": latest_ver,
            "source": source,
        },
    }


def _validate_zip_member_path(info: zipfile.ZipInfo) -> tuple[str, bool]:
    raw_name = info.filename
    orig_name = getattr(info, "orig_filename", raw_name)
    if raw_name != orig_name or "\x00" in orig_name or "\\" in orig_name:
        raise UpdateError("invalid_patch", f"Unsafe archive path characters: {orig_name!r}")
    if info.flag_bits & 0x1:
        raise UpdateError("invalid_patch", f"Encrypted archive entry rejected: {orig_name!r}")
    if info.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
        raise UpdateError("invalid_patch", f"Unsupported compression method in patch: {info.compress_type}")

    # Reject Unix symlinks / special files stored in external_attr
    unix_mode = (info.external_attr >> 16) & 0xFFFF
    if unix_mode != 0:
        ftype = stat.S_IFMT(unix_mode)
        if ftype in (stat.S_IFLNK, stat.S_IFIFO, stat.S_IFCHR, stat.S_IFBLK, stat.S_IFSOCK):
            raise UpdateError("invalid_patch", f"Symlink/special archive entry rejected: {orig_name!r}")

    is_dir = raw_name.endswith("/")
    clean = raw_name[:-1] if is_dir else raw_name
    if not clean or clean.startswith("/") or "//" in clean or len(clean) > MAX_RELATIVE_PATH:
        raise UpdateError("invalid_patch", f"Malformed archive path: {raw_name!r}")

    parts = clean.split("/")
    if len(parts) > MAX_PATH_COMPONENTS:
        raise UpdateError("invalid_patch", f"Archive path too deep: {raw_name!r}")

    for part in parts:
        if not part or part in (".", ".."):
            raise UpdateError("invalid_patch", f"Path traversal component rejected: {raw_name!r}")
        if ":" in part or part.endswith(".") or part.endswith(" "):
            raise UpdateError("invalid_patch", f"Unsafe Windows filename component: {raw_name!r}")
        if not SAFE_COMPONENT_RE.fullmatch(part):
            raise UpdateError("invalid_patch", f"Non-ASCII or disallowed filename character: {raw_name!r}")
        base_upper = part.split(".", 1)[0].upper()
        if base_upper in WIN_RESERVED_NAMES:
            raise UpdateError("invalid_patch", f"Windows reserved filename rejected: {raw_name!r}")
        if part.lower() == "__pycache__" or part.lower().endswith(".pyc"):
            raise UpdateError("invalid_patch", f"Bytecode cache entry rejected: {raw_name!r}")

    top = parts[0]
    top_lower = top.lower()
    if top_lower in ("data", "runtime", UPDATE_WORKSPACE_NAME.lower()):
        raise UpdateError("invalid_patch", f"Forbidden top-level path in patch: {raw_name!r}")

    if len(parts) == 1:
        if is_dir:
            if top not in ROOT_DIRECTORIES:
                raise UpdateError("invalid_patch", f"Unexpected top-level directory in patch: {raw_name!r}")
        else:
            if top not in ROOT_FILES:
                raise UpdateError("invalid_patch", f"Unexpected top-level file in patch: {raw_name!r}")
    else:
        if top not in ROOT_DIRECTORIES:
            raise UpdateError("invalid_patch", f"Unexpected directory tree in patch: {raw_name!r}")

    return clean, is_dir


def extract_patch(archive: Path, destination: Path, expected_version: str) -> list[dict]:
    if not archive.is_file() or _is_reparse_point(archive):
        raise UpdateError("invalid_patch", "Patch archive missing or unsafe")
    if destination.exists():
        raise UpdateError("stage_conflict", "Extraction destination must be fresh")
    destination.mkdir(parents=True, exist_ok=False)

    file_entries: list[tuple[zipfile.ZipInfo, str]] = []
    seen_lower: set[str] = set()
    dir_lower: set[str] = set()
    file_lower: set[str] = set()

    try:
        with zipfile.ZipFile(archive, "r") as zf:
            infos = zf.infolist()
            if not infos or len(infos) > MAX_ARCHIVE_ENTRIES:
                raise UpdateError("invalid_patch", f"Invalid archive entry count: {len(infos)}")

            total_declared = 0
            for info in infos:
                rel, is_dir = _validate_zip_member_path(info)
                low = rel.lower()
                if low in seen_lower:
                    raise UpdateError("invalid_patch", f"Duplicate case-insensitive path: {rel}")
                seen_lower.add(low)
                if is_dir:
                    dir_lower.add(low)
                else:
                    if info.file_size > MAX_MEMBER_BYTES:
                        raise UpdateError("invalid_patch", f"Member too large: {rel}")
                    total_declared += info.file_size
                    if total_declared > MAX_EXTRACTED_BYTES:
                        raise UpdateError("invalid_patch", "Expanded archive size exceeds limit")
                    file_lower.add(low)
                    file_entries.append((info, rel))

            # Reject file/directory prefix collisions
            for f_low in file_lower:
                parts = f_low.split("/")
                for i in range(1, len(parts)):
                    prefix = "/".join(parts[:i])
                    if prefix in file_lower:
                        raise UpdateError("invalid_patch", f"File/directory prefix collision: {f_low}")

            extracted_rel_set = {rel for _, rel in file_entries}
            missing_req = sorted(REQUIRED_PATCH_FILES - extracted_rel_set)
            if missing_req:
                raise UpdateError("invalid_patch", f"Patch missing required files: {', '.join(missing_req[:5])}")

            records: list[dict] = []
            total_written = 0
            for info, rel in file_entries:
                out_path = destination.joinpath(*rel.split("/"))
                out_path.parent.mkdir(parents=True, exist_ok=True)
                _ensure_safe_tree_path(destination, out_path)
                hasher = hashlib.sha256()
                written = 0
                with zf.open(info, "r") as src, out_path.open("wb") as dst:
                    while True:
                        buf = src.read(CHUNK_BYTES)
                        if not buf:
                            break
                        written += len(buf)
                        total_written += len(buf)
                        if written > MAX_MEMBER_BYTES or total_written > MAX_EXTRACTED_BYTES:
                            raise UpdateError("invalid_patch", f"Extracted size exceeded limit at {rel}")
                        hasher.update(buf)
                        dst.write(buf)
                    dst.flush()
                records.append({
                    "path": rel,
                    "bytes": written,
                    "sha256": hasher.hexdigest(),
                })
    except UpdateError:
        shutil.rmtree(destination, ignore_errors=True)
        raise
    except zipfile.BadZipFile as exc:
        shutil.rmtree(destination, ignore_errors=True)
        raise UpdateError("invalid_patch", f"Corrupt patch ZIP: {exc}") from exc

    # Verify staged version.json matches expected_version
    staged_ver_path = destination / "backend" / "core" / "version.json"
    staged_cfg = load_version_info(staged_ver_path)
    if staged_cfg.get("version") != expected_version:
        shutil.rmtree(destination, ignore_errors=True)
        raise UpdateError(
            "invalid_patch",
            f"Staged version {staged_cfg.get('version')!r} != expected {expected_version!r}",
        )

    records.sort(key=lambda r: r["path"])
    return records


def _atomic_write_json(path: Path, obj: dict) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = (json.dumps(obj, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    tmp = path.with_name(f".{path.name}.{secrets.token_hex(6)}.tmp")
    with tmp.open("wb") as f:
        f.write(raw)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)
    return hashlib.sha256(raw).hexdigest()


def prepare_update(
    app_root: Path,
    *,
    expected_version: str,
    expected_manifest_sha256: str,
    config: dict | None = None,
    transport=None,
    allow_http_loopback: bool = False,
) -> dict:
    app_root = Path(app_root).resolve()
    if not app_root.is_dir() or _is_reparse_point(app_root):
        raise UpdateError("unsafe_path", "Invalid application root")

    parse_version(expected_version)
    if not isinstance(expected_manifest_sha256, str) or not HEX64_RE.fullmatch(expected_manifest_sha256):
        raise UpdateError("invalid_request", "Invalid expected_manifest_sha256")

    cfg = config if config is not None else load_version_info()
    current_ver = str(cfg["version"])

    # Refetch & authenticate manifest
    manifest, manifest_sha, _ = _fetch_verified_manifest(
        cfg, transport=transport, allow_http_loopback=allow_http_loopback
    )
    if manifest["version"] != expected_version or manifest_sha != expected_manifest_sha256:
        raise UpdateError("release_changed", "Remote release changed since last check; please check again")
    if compare_versions(expected_version, current_ver) <= 0:
        raise UpdateError("downgrade_rejected", "Target version is not newer than installed version")

    patch_info = manifest["app_patch"]
    expected_bytes = int(patch_info["bytes"])
    expected_zip_sha = str(patch_info["sha256"])
    allowed_hosts = frozenset(h.lower() for h in cfg.get("allowed_download_hosts", []))
    ua = f"Offline-Mod-Manager/{current_ver}"

    ws = app_root / UPDATE_WORKSPACE_NAME
    ws.mkdir(parents=True, exist_ok=True)
    _ensure_safe_tree_path(app_root, ws)

    # Check free disk space (>= max(64 MiB, 4 * expected_bytes))
    usage = shutil.disk_usage(ws)
    needed = max(64 * 1024 * 1024, expected_bytes * 4)
    if usage.free < needed:
        raise UpdateError("insufficient_space", f"Need at least {needed} bytes free, have {usage.free}")

    tx_id = secrets.token_hex(16)
    tx_dir = ws / "stage" / expected_version / tx_id
    tx_dir.mkdir(parents=True, exist_ok=False)
    part_path = tx_dir / "patch.zip.part"
    zip_path = tx_dir / "patch.zip"

    downloaded = False
    last_err: UpdateError | None = None
    for url in patch_info["urls"]:
        if part_path.exists():
            part_path.unlink()
        try:
            if transport is not None:
                _, actual_bytes, actual_sha = transport(
                    url,
                    allowed_hosts=allowed_hosts,
                    max_bytes=MAX_PATCH_BYTES,
                    timeout_seconds=PATCH_TIMEOUT_SECONDS,
                    destination=part_path,
                )
            else:
                _, actual_bytes, actual_sha = fetch_https(
                    url,
                    allowed_hosts=allowed_hosts,
                    max_bytes=MAX_PATCH_BYTES,
                    timeout_seconds=PATCH_TIMEOUT_SECONDS,
                    user_agent=ua,
                    destination=part_path,
                    allow_http_loopback=allow_http_loopback,
                )
            if actual_bytes != expected_bytes:
                raise UpdateError("hash_mismatch", f"Patch size mismatch: got {actual_bytes}, expected {expected_bytes}")
            if actual_sha != expected_zip_sha:
                raise UpdateError("hash_mismatch", "Patch SHA-256 verification failed")
            os.replace(part_path, zip_path)
            downloaded = True
            break
        except UpdateError as exc:
            last_err = exc
            if part_path.exists():
                part_path.unlink(missing_ok=True)
            continue

    if not downloaded:
        shutil.rmtree(tx_dir, ignore_errors=True)
        assert last_err is not None
        raise last_err

    payload_dir = tx_dir / "payload"
    try:
        files = extract_patch(zip_path, payload_dir, expected_version)
    except Exception:
        shutil.rmtree(tx_dir, ignore_errors=True)
        raise
    finally:
        zip_path.unlink(missing_ok=True)

    stage_doc = {
        "schema": STAGE_SCHEMA,
        "transaction_id": tx_id,
        "from_version": current_ver,
        "to_version": expected_version,
        "manifest_sha256": manifest_sha,
        "patch_sha256": expected_zip_sha,
        "created_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "files": files,
    }
    stage_manifest_path = tx_dir / "stage-manifest.json"
    stage_sha = _atomic_write_json(stage_manifest_path, stage_doc)

    return {
        "ok": True,
        "stage": {
            "transaction_id": tx_id,
            "from_version": current_ver,
            "to_version": expected_version,
            "stage_manifest_sha256": stage_sha,
            "file_count": len(files),
            "total_bytes": sum(int(f["bytes"]) for f in files),
        },
    }


def consume_update_result(app_root: Path) -> dict | None:
    app_root = Path(app_root).resolve()
    res_path = app_root / UPDATE_WORKSPACE_NAME / "result.json"
    if not res_path.is_file() or _is_reparse_point(res_path):
        return None
    try:
        doc = _strict_json_loads(res_path.read_bytes())
    except Exception:
        doc = None
    try:
        res_path.unlink()
    except OSError:
        pass
    if not isinstance(doc, dict) or doc.get("schema") != "omm.update-result.v1":
        return None
    return doc
