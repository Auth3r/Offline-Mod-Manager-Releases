"""Per-game saved MOD loadout profiles with drag-reordered priority persistence."""
from copy import deepcopy
from pathlib import Path

from .models import ManagerError, atomic_write_json, ensure_no_symlink, read_json, slugify_id, utc_now_iso

PROFILE_SCHEMA = "omm.profile.v1"


class ProfileStore:
    def __init__(self, data_dir: Path):
        self.root = Path(data_dir).resolve() / "profiles"

    def _game_dir(self, game_id: str) -> Path:
        d = self.root / game_id
        d.mkdir(parents=True, exist_ok=True)
        return d

    def _profile_path(self, game_id: str, profile_id: str) -> Path:
        pid = slugify_id(profile_id, "default")
        return self._game_dir(game_id) / f"{pid}.json"

    def list_profiles(self, game_id: str) -> list[dict]:
        gdir = self._game_dir(game_id)
        rows = []
        for p in sorted(gdir.glob("*.json")):
            if p.is_symlink():
                continue
            try:
                doc = read_json(p)
            except (OSError, ValueError):
                continue
            if doc.get("schema") != PROFILE_SCHEMA:
                continue
            rows.append({
                "id": doc["id"],
                "name": doc["name"],
                "entry_count": len(doc.get("entries", [])),
                "enabled_count": sum(1 for e in doc.get("entries", []) if e.get("enabled")),
                "updated_utc": doc.get("updated_utc", ""),
            })
        return rows

    def load_or_create(self, game_id: str, profile_id: str, library_mods: list[dict]) -> dict:
        path = self._profile_path(game_id, profile_id)
        if not path.exists():
            doc = {
                "schema": PROFILE_SCHEMA,
                "id": slugify_id(profile_id, "default"),
                "name": "默认配置" if profile_id == "default" else profile_id,
                "updated_utc": utc_now_iso(),
                "entries": [
                    {"id": m["id"], "enabled": bool(m.get("enabled", True)), "order": (idx + 1) * 10}
                    for idx, m in enumerate(library_mods)
                ],
            }
            atomic_write_json(path, doc)
            return doc
        ensure_no_symlink(path, "profile")
        doc = read_json(path)
        return self.reconcile(game_id, doc, library_mods)

    def reconcile(self, game_id: str, profile: dict, library_mods: list[dict]) -> dict:
        """Keep existing drag-ordered entries and append newly imported mods cleanly."""
        by_id = {m["id"]: m for m in library_mods}
        entries = []
        seen = set()
        for row in sorted(profile.get("entries", []), key=lambda r: (r.get("order", 10**6), r.get("id", ""))):
            mid = row.get("id")
            if mid in by_id and mid not in seen:
                seen.add(mid)
                entries.append({"id": mid, "enabled": bool(row.get("enabled", True)), "order": (len(entries) + 1) * 10})
        for mod in library_mods:
            mid = mod["id"]
            if mid not in seen:
                seen.add(mid)
                entries.append({"id": mid, "enabled": bool(mod.get("enabled", True)), "order": (len(entries) + 1) * 10})
        updated = deepcopy(profile)
        updated["entries"] = entries
        if updated != profile:
            updated["updated_utc"] = utc_now_iso()
            atomic_write_json(self._profile_path(game_id, updated["id"]), updated)
        return updated

    def save(self, game_id: str, profile: dict) -> dict:
        profile["schema"] = PROFILE_SCHEMA
        profile["updated_utc"] = utc_now_iso()
        atomic_write_json(self._profile_path(game_id, profile["id"]), profile)
        return profile

    def create(self, game_id: str, name: str, library_mods: list[dict], *, clone_from: dict | None = None) -> dict:
        clean_name = name.strip()
        if not clean_name:
            raise ManagerError("配置方案名称不能为空")
        pid = slugify_id(clean_name)
        path = self._profile_path(game_id, pid)
        if path.exists():
            # Append numeric suffix when same slug collides
            i = 2
            while self._profile_path(game_id, f"{pid}-{i}").exists():
                i += 1
            pid = f"{pid}-{i}"
        entries = deepcopy(clone_from["entries"]) if clone_from else [
            {"id": m["id"], "enabled": False, "order": (idx + 1) * 10}
            for idx, m in enumerate(library_mods)
        ]
        doc = {
            "schema": PROFILE_SCHEMA,
            "id": pid,
            "name": clean_name,
            "updated_utc": utc_now_iso(),
            "entries": entries,
        }
        return self.save(game_id, doc)

    def delete(self, game_id: str, profile_id: str) -> None:
        if profile_id == "default":
            raise ManagerError("默认配置不可删除")
        path = self._profile_path(game_id, profile_id)
        if path.exists():
            ensure_no_symlink(path, "profile")
            path.unlink()

    def set_order(self, game_id: str, profile: dict, ordered_ids: list[str]) -> dict:
        """Persist exact drag-and-drop sequence (10, 20, 30...)."""
        existing = {e["id"]: dict(e) for e in profile.get("entries", [])}
        new_entries = []
        seen = set()
        for mid in ordered_ids:
            if mid in existing and mid not in seen:
                seen.add(mid)
                item = existing[mid]
                item["order"] = (len(new_entries) + 1) * 10
                new_entries.append(item)
        for mid, item in existing.items():
            if mid not in seen:
                item["order"] = (len(new_entries) + 1) * 10
                new_entries.append(item)
        profile["entries"] = new_entries
        return self.save(game_id, profile)

    def toggle_mod(self, game_id: str, profile: dict, mod_id: str, enabled: bool) -> dict:
        found = False
        for row in profile.get("entries", []):
            if row["id"] == mod_id:
                row["enabled"] = bool(enabled)
                found = True
                break
        if not found:
            raise ManagerError(f"配置中未找到 MOD: {mod_id}")
        return self.save(game_id, profile)
