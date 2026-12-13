"""Abstract GameAdapter contract for multi-game MOD management."""
from abc import ABC, abstractmethod
from pathlib import Path


class GameAdapter(ABC):
    def __init__(self, definition: dict, adapters_dir: Path):
        self.definition = definition
        self.game_id = definition["game_id"]
        self.adapters_dir = Path(adapters_dir)

    @abstractmethod
    def inspect_game_executable(self, exe_path: str) -> dict:
        """Inspect configured game executable and return verified client status."""

    @abstractmethod
    def inspect_import_candidates(self, source_dir: Path) -> list[dict]:
        """Scan extracted/dropped files and return normalized candidate MOD dicts."""

    @abstractmethod
    def load_library_mod(self, mod_dir: Path) -> dict:
        """Load and validate an installed MOD directory from the manager library."""

    @abstractmethod
    def detect_conflicts(self, ordered_enabled_mods: list[dict], client_status: dict) -> dict:
        """Return conflict diagnostics across enabled mods in priority order."""

    @abstractmethod
    def apply_mods(
        self,
        ordered_enabled_mods: list[dict],
        target_dir: Path,
        *,
        hook_mode: str,
        order_prefix_mode: bool,
        client_status: dict,
    ) -> dict:
        """Stage enabled mods cleanly into target_dir."""

    @abstractmethod
    def restore_clean(self, target_dir: Path) -> dict:
        """Remove all manager-staged files without touching vanilla/unmanaged files."""
