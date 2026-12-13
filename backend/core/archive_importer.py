"""Archive and loose-file extractor with zip-slip protection."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import zipfile

from .models import ArchiveImportError, ensure_no_symlink

ARCHIVE_EXTS = {".zip", ".rar", ".7z"}
MAX_ZIP_ENTRIES = 4096
MAX_ZIP_BYTES = 2 * 1024 * 1024 * 1024  # 2 GiB safety cap


def _find_external_extractor() -> tuple[str, Path] | None:
    candidates = [
        ("7z", Path(r"C:\Program Files\7-Zip\7z.exe")),
        ("7z", Path(r"C:\Program Files (x86)\7-Zip\7z.exe")),
        ("unrar", Path(r"C:\Program Files\WinRAR\UnRAR.exe")),
        ("winrar", Path(r"C:\Program Files\WinRAR\WinRAR.exe")),
    ]
    for kind, p in candidates:
        if p.is_file():
            return kind, p
    for name, kind in (("7z", "7z"), ("unrar", "unrar")):
        found = shutil.which(name)
        if found:
            return kind, Path(found)
    return None


def extract_zip_safe(archive: Path, dest_dir: Path) -> None:
    dest_resolved = dest_dir.resolve()
    total_bytes = 0
    with zipfile.ZipFile(archive, "r") as zf:
        infos = zf.infolist()
        if len(infos) > MAX_ZIP_ENTRIES:
            raise ArchiveImportError("压缩包条目过多，已拒绝解压")
        for info in infos:
            if info.is_dir():
                continue
            # Reject symlinks inside zip (POSIX mode 0120000)
            if ((info.external_attr >> 16) & 0o170000) == 0o120000:
                raise ArchiveImportError(f"压缩包内包含符号链接，已拒绝: {info.filename}")
            rel = Path(info.filename)
            if rel.is_absolute() or ".." in rel.parts:
                raise ArchiveImportError(f"压缩包包含非法路径: {info.filename}")
            total_bytes += info.file_size
            if total_bytes > MAX_ZIP_BYTES:
                raise ArchiveImportError("压缩包解压体积超过安全上限")
            target = (dest_resolved / rel).resolve()
            if not target.is_relative_to(dest_resolved):
                raise ArchiveImportError(f"压缩包路径越界: {info.filename}")
            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(info, "r") as src, target.open("wb") as dst:
                shutil.copyfileobj(src, dst)


def extract_with_external_tool(archive: Path, dest_dir: Path) -> None:
    tool = _find_external_extractor()
    if tool is None:
        ext = archive.suffix.lower()
        raise ArchiveImportError(
            f"检测到 {ext} 压缩包，但本机未发现 7-Zip 或 WinRAR/UnRAR；"
            "请先安装 7-Zip / WinRAR，或先解压后直接拖入文件夹或 .zip 文件。"
        )
    kind, exe = tool
    dest_dir.mkdir(parents=True, exist_ok=True)
    if kind == "7z":
        cmd = [str(exe), "x", "-y", f"-o{dest_dir}", str(archive)]
    elif kind == "unrar":
        cmd = [str(exe), "x", "-o+", "-y", str(archive), str(dest_dir) + "\\"]
    else:
        cmd = [str(exe), "x", "-ibck", "-y", str(archive), str(dest_dir) + "\\"]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "").strip()[:300]
        raise ArchiveImportError(f"解压 {archive.name} 失败: {detail or f'exit {proc.returncode}'}")


def prepare_import_workspace(paths: list[Path], work_root: Path) -> Path:
    """Collect dropped files/folders/archives into a clean staging directory for adapter inspection."""
    if not paths:
        raise ArchiveImportError("未传入任何导入文件或文件夹")
    work_root.mkdir(parents=True, exist_ok=True)
    stage_dir = Path(tempfile.mkdtemp(prefix="import-", dir=str(work_root)))
    for item in paths:
        p = Path(item)
        if not p.exists():
            raise ArchiveImportError(f"找不到导入路径: {p}")
        ensure_no_symlink(p, "dropped item")
        if p.is_dir():
            sub = stage_dir / p.name
            shutil.copytree(p, sub, symlinks=False)
        elif p.suffix.lower() == ".zip":
            sub = stage_dir / p.stem
            sub.mkdir(parents=True, exist_ok=True)
            extract_zip_safe(p, sub)
        elif p.suffix.lower() in (".rar", ".7z"):
            sub = stage_dir / p.stem
            extract_with_external_tool(p, sub)
        else:
            shutil.copy2(p, stage_dir / p.name)
    return stage_dir
