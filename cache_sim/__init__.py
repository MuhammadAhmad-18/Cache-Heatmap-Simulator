"""Cache Heatmap Simulator - simulation engine."""

from .core import (
    MISS_TYPES,
    REPLACEMENT_POLICIES,
    AccessResult,
    Cache,
    CacheConfig,
    Stats,
    format_bytes,
    simulate,
)
from . import traces

__all__ = [
    "MISS_TYPES",
    "REPLACEMENT_POLICIES",
    "AccessResult",
    "Cache",
    "CacheConfig",
    "Stats",
    "format_bytes",
    "simulate",
    "traces",
]
