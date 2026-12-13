"""Game adapter registry."""
from pathlib import Path

from core.models import ManagerError
from .base import GameAdapter
from .tfd_offline import TFDAdapter
from .vd_offline import VDAdapter

ADAPTER_CLASSES = {
    "tfd_offline": TFDAdapter,
    "vd_offline": VDAdapter,
}


def build_adapter(definition: dict, adapters_dir: Path | None = None) -> GameAdapter:
    key = definition.get("adapter")
    cls = ADAPTER_CLASSES.get(key)
    if cls is None:
        raise ManagerError(f"未注册的游戏适配器: {key}")
    return cls(definition, adapters_dir or Path(__file__).resolve().parent)
