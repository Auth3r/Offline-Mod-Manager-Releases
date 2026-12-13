"""Game definitions and persistent per-game manager configuration."""
import json
from pathlib import Path

from .models import DEFAULT_CATEGORIES, ManagerError, atomic_write_json, ensure_no_symlink, read_json

CONFIG_SCHEMA = "omm.config.v1"


def load_game_definitions(games_dir: Path) -> dict[str, dict]:
    gdir = Path(games_dir)
    if not gdir.is_dir():
        raise ManagerError(f"游戏配置目录缺失: {gdir}")
    games: dict[str, dict] = {}
    for p in sorted(gdir.glob("*.json")):
        if p.is_symlink():
            continue
        doc = read_json(p)
        if doc.get("schema") != "omm.game.v1":
            continue
        gid = doc.get("game_id")
        if not isinstance(gid, str) or not gid.strip():
            raise ManagerError(f"无效 game_id: {p}")
        games[gid] = doc
    if not games:
        raise ManagerError("未发现任何可用游戏适配器配置")
    return games


class ManagerConfigStore:
    def __init__(self, data_dir: Path, games_dir: Path):
        self.data_dir = Path(data_dir).resolve()
        self.games_dir = Path(games_dir).resolve()
        self.games = load_game_definitions(self.games_dir)
        self.config_path = self.data_dir / "manager-config.json"

    def default_game_state(self, game_id: str) -> dict:
        gdef = self.games[game_id]
        return {
            "game_exe": "",
            "target_mod_dir": "",
            "launch_entry_dir": "",
            "mod_library_dir": str(self.data_dir / "library" / game_id),
            "active_profile": "default",
            "hook_mode": "apply" if gdef.get("supports_runtime_hook") else "off",
            "order_prefix_mode": bool(gdef.get("supports_order_prefix", False)),
            "custom_categories": list(gdef.get("default_categories") or DEFAULT_CATEGORIES),
        }

    def load(self) -> dict:
        if not self.config_path.exists():
            first_game = "tfd-offline" if "tfd-offline" in self.games else next(iter(self.games))
            cfg = {
                "schema": CONFIG_SCHEMA,
                "active_game_id": first_game,
                "theme": "dark",
                "zoom": 1.0,
                "language": "zh-CN",
                "per_game": {gid: self.default_game_state(gid) for gid in self.games},
            }
            self.save(cfg)
            return cfg
        ensure_no_symlink(self.config_path, "manager-config.json")
        cfg = read_json(self.config_path)
        if cfg.get("language") not in ("zh-CN", "en"):
            cfg["language"] = "zh-CN"
        per_game = cfg.setdefault("per_game", {})
        for gid in self.games:
            defaults = self.default_game_state(gid)
            existing = per_game.get(gid)
            if not isinstance(existing, dict):
                per_game[gid] = defaults
            else:
                for k, v in defaults.items():
                    existing.setdefault(k, v)
        if cfg.get("active_game_id") not in self.games:
            cfg["active_game_id"] = "tfd-offline" if "tfd-offline" in self.games else next(iter(self.games))
        return cfg

    def save(self, cfg: dict) -> dict:
        cfg["schema"] = CONFIG_SCHEMA
        atomic_write_json(self.config_path, cfg)
        return cfg

    def game_state(self, cfg: dict, game_id: str | None = None) -> dict:
        gid = game_id or cfg["active_game_id"]
        if gid not in self.games:
            raise ManagerError(f"未知游戏配置: {gid}")
        return cfg["per_game"][gid]
