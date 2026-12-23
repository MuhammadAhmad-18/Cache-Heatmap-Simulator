"""Core cache simulation engine.

This module has no UI code, so it can be tested and reused on its own.

A cache is described by a :class:`CacheConfig`. A :class:`Cache` object
processes one access at a time with :meth:`Cache.access` and records:

* overall statistics (hits, misses, the 3 C's, write-backs, ...),
* per set x way counters used to draw the heatmap,
* per set counters used to draw the bar chart,
* a log of the first few thousand accesses (for the trace table).

Miss classification (the 3 C's) uses a "shadow" cache: a fully associative
LRU cache with the same number of lines that sees the same accesses.

* compulsory - the block address has never been accessed before
* capacity   - the shadow cache also misses
* conflict   - our cache misses but the shadow cache hits
"""

from __future__ import annotations

import random
from collections import OrderedDict
from dataclasses import dataclass, field
from typing import Iterable, Optional

import numpy as np

REPLACEMENT_POLICIES = ("LRU", "FIFO", "Random", "PLRU", "SRRIP")
MISS_TYPES = ("compulsory", "capacity", "conflict")

# SRRIP (Static Re-Reference Interval Prediction) with 2-bit counters.
_RRPV_MAX = 3
_RRPV_INSERT = 2


def is_pow2(n: int) -> bool:
    return isinstance(n, int) and n > 0 and (n & (n - 1)) == 0


def log2(n: int) -> int:
    return n.bit_length() - 1


# --------------------------------------------------------------------------- #
# Configuration
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class CacheConfig:
    """Cache parameters.

    ``associativity`` is the number of ways per set. Use ``1`` for a
    direct-mapped cache and ``0`` for a fully associative cache.
    """

    cache_size: int = 1024          # bytes
    block_size: int = 16            # bytes
    associativity: int = 1          # ways (0 = fully associative)
    replacement: str = "LRU"
    write_back: bool = True         # False -> write-through
    write_allocate: bool = True     # False -> no-write-allocate
    address_bits: int = 32
    hit_time: float = 1.0           # cycles
    miss_penalty: float = 100.0     # cycles
    seed: int = 0                   # for the Random policy

    def __post_init__(self) -> None:
        if not is_pow2(self.cache_size):
            raise ValueError("Cache size must be a power of two.")
        if not is_pow2(self.block_size):
            raise ValueError("Block size must be a power of two.")
        if self.block_size > self.cache_size:
            raise ValueError("Block size cannot be larger than the cache.")
        if self.associativity != 0:
            if not is_pow2(self.associativity):
                raise ValueError("Associativity must be a power of two (or 0 for fully associative).")
            if self.associativity > self.num_lines:
                raise ValueError(
                    f"Associativity {self.associativity} is larger than the number of "
                    f"lines ({self.num_lines}). Use fully associative instead."
                )
        if self.replacement not in REPLACEMENT_POLICIES:
            raise ValueError(f"Unknown replacement policy '{self.replacement}'.")
        if not 1 <= self.address_bits <= 64:
            raise ValueError("Address width must be between 1 and 64 bits.")
        if self.offset_bits + self.index_bits > self.address_bits:
            raise ValueError(
                f"A {self.address_bits}-bit address is too narrow: offset + index "
                f"need {self.offset_bits + self.index_bits} bits."
            )
        if self.hit_time < 0 or self.miss_penalty < 0:
            raise ValueError("Hit time and miss penalty cannot be negative.")

    # Derived geometry ----------------------------------------------------- #
    @property
    def num_lines(self) -> int:
        return self.cache_size // self.block_size

    @property
    def ways(self) -> int:
        return self.num_lines if self.associativity == 0 else self.associativity

    @property
    def num_sets(self) -> int:
        return self.num_lines // self.ways

    @property
    def offset_bits(self) -> int:
        return log2(self.block_size)

    @property
    def index_bits(self) -> int:
        return log2(self.num_sets)

    @property
    def tag_bits(self) -> int:
        return self.address_bits - self.offset_bits - self.index_bits

    @property
    def kind(self) -> str:
        if self.num_sets == 1:
            return "Fully associative"
        if self.ways == 1:
            return "Direct-mapped"
        return f"{self.ways}-way set-associative"

    @property
    def write_policy_name(self) -> str:
        hit = "write-back" if self.write_back else "write-through"
        miss = "write-allocate" if self.write_allocate else "no-write-allocate"
        return f"{hit} / {miss}"

    def describe(self) -> str:
        return (
            f"{format_bytes(self.cache_size)}, {self.block_size} B blocks, {self.kind}, "
            f"{self.num_sets} set(s) x {self.ways} way(s), {self.replacement}"
        )

    # Address split -------------------------------------------------------- #
    def split(self, addr: int) -> tuple[int, int, int]:
        """Return ``(tag, index, offset)`` for an address."""
        offset = addr & (self.block_size - 1)
        index = (addr >> self.offset_bits) & (self.num_sets - 1)
        tag = addr >> (self.offset_bits + self.index_bits)
        return tag, index, offset

    def block_address(self, tag: int, index: int) -> int:
        """Rebuild the first byte address of a block from its tag and index."""
        return ((tag << self.index_bits) | index) << self.offset_bits


def format_bytes(n: float) -> str:
    for unit in ("B", "KB", "MB"):
        if n < 1024:
            return f"{n:g} {unit}"
        n /= 1024
    return f"{n:g} GB"


# --------------------------------------------------------------------------- #
# Results and statistics
# --------------------------------------------------------------------------- #
@dataclass
class AccessResult:
    """Everything that happened during one access."""

    step: int
    addr: int
    is_write: bool
    tag: int
    index: int
    offset: int
    hit: bool
    way: Optional[int] = None            # way that was hit or filled (None: not allocated)
    miss_type: Optional[str] = None      # compulsory / capacity / conflict
    evicted_tag: Optional[int] = None
    evicted_addr: Optional[int] = None   # first byte of the evicted block
    evicted_dirty: bool = False          # True -> block written back to memory
    mem_write: bool = False              # write-through or no-write-allocate write to memory


@dataclass
class Stats:
    accesses: int = 0
    reads: int = 0
    writes: int = 0
    hits: int = 0
    misses: int = 0
    read_hits: int = 0
    write_hits: int = 0
    compulsory: int = 0
    capacity: int = 0
    conflict: int = 0
    evictions: int = 0
    writebacks: int = 0       # dirty blocks written back on eviction
    mem_writes: int = 0       # writes sent straight to memory
    block_fetches: int = 0    # blocks read from memory

    @property
    def hit_rate(self) -> float:
        return self.hits / self.accesses if self.accesses else 0.0

    @property
    def miss_rate(self) -> float:
        return self.misses / self.accesses if self.accesses else 0.0

    @property
    def read_misses(self) -> int:
        return self.reads - self.read_hits

    @property
    def write_misses(self) -> int:
        return self.writes - self.write_hits


# --------------------------------------------------------------------------- #
# The cache
# --------------------------------------------------------------------------- #
class Line:
    __slots__ = ("valid", "tag", "dirty", "inserted", "last_used", "rrpv")

    def __init__(self) -> None:
        self.valid = False
        self.tag = 0
        self.dirty = False
        self.inserted = 0
        self.last_used = 0
        self.rrpv = _RRPV_MAX


class Cache:
    """A set-associative cache with heatmap bookkeeping."""

    def __init__(self, config: CacheConfig, log_limit: int = 5000) -> None:
        self.cfg = config
        S, W = config.num_sets, config.ways
        self.sets: list[list[Line]] = [[Line() for _ in range(W)] for _ in range(S)]
        # Tree pseudo-LRU: W-1 bits per set, stored heap style (root at 0).
        self._plru: list[list[int]] = [[0] * max(W - 1, 0) for _ in range(S)]
        self._rng = random.Random(config.seed)
        self.clock = 0

        # 3 C's bookkeeping
        self._seen: set[int] = set()
        self._shadow: "OrderedDict[int, None]" = OrderedDict()

        self.stats = Stats()

        # Heatmap data (set x way). "fills" counts misses that loaded a block into the way.
        self.way_accesses = np.zeros((S, W), dtype=np.int64)
        self.way_hits = np.zeros((S, W), dtype=np.int64)
        self.way_fills = np.zeros((S, W), dtype=np.int64)
        self.way_evictions = np.zeros((S, W), dtype=np.int64)

        # Per set data
        self.set_accesses = np.zeros(S, dtype=np.int64)
        self.set_hits = np.zeros(S, dtype=np.int64)
        self.set_misses = np.zeros(S, dtype=np.int64)
        self.set_evictions = np.zeros(S, dtype=np.int64)
        self.set_miss_types = {m: np.zeros(S, dtype=np.int64) for m in MISS_TYPES}

        self.hit_flags = bytearray()       # 1 per access, for the hit-rate-over-time chart
        self.log: list[AccessResult] = []
        self.log_limit = log_limit

    # ------------------------------------------------------------------ #
    # Public API
    # ------------------------------------------------------------------ #
    def access(self, addr: int, is_write: bool = False) -> AccessResult:
        cfg = self.cfg
        if addr < 0 or addr >= (1 << cfg.address_bits):
            raise ValueError(f"Address {addr:#x} does not fit in {cfg.address_bits} bits.")

        self.clock += 1
        tag, index, offset = cfg.split(addr)
        block = addr >> cfg.offset_bits
        st = self.stats

        st.accesses += 1
        if is_write:
            st.writes += 1
        else:
            st.reads += 1
        self.set_accesses[index] += 1

        # Shadow cache and "seen" set are checked before they are updated.
        first_time = block not in self._seen
        self._seen.add(block)
        shadow_hit = block in self._shadow

        res = AccessResult(self.clock, addr, is_write, tag, index, offset, hit=False)
        lines = self.sets[index]
        way = self._find(lines, tag)

        if way is not None:
            # ---------------- hit ----------------
            res.hit = True
            res.way = way
            st.hits += 1
            if is_write:
                st.write_hits += 1
            else:
                st.read_hits += 1
            self.set_hits[index] += 1
            self.way_accesses[index, way] += 1
            self.way_hits[index, way] += 1
            self._touch(index, way, filled=False)
            if is_write:
                self._write_data(lines[way], res)
        else:
            # ---------------- miss ----------------
            if first_time:
                miss_type = "compulsory"
            elif not shadow_hit:
                miss_type = "capacity"
            else:
                miss_type = "conflict"
            res.miss_type = miss_type
            setattr(st, miss_type, getattr(st, miss_type) + 1)
            st.misses += 1
            self.set_misses[index] += 1
            self.set_miss_types[miss_type][index] += 1

            if is_write and not cfg.write_allocate:
                # No-write-allocate: the write goes to memory, the cache is unchanged.
                st.mem_writes += 1
                res.mem_write = True
            else:
                way = self._victim(index)
                line = lines[way]
                if line.valid:
                    st.evictions += 1
                    self.set_evictions[index] += 1
                    self.way_evictions[index, way] += 1
                    res.evicted_tag = line.tag
                    res.evicted_addr = cfg.block_address(line.tag, index)
                    if line.dirty:
                        st.writebacks += 1
                        res.evicted_dirty = True
                st.block_fetches += 1
                line.valid = True
                line.tag = tag
                line.dirty = False
                line.inserted = self.clock
                self._touch(index, way, filled=True)
                res.way = way
                self.way_accesses[index, way] += 1
                self.way_fills[index, way] += 1
                if is_write:
                    self._write_data(line, res)

        # Update the shadow (fully associative LRU) cache.
        if shadow_hit:
            self._shadow.move_to_end(block)
        elif not (is_write and not cfg.write_allocate):
            self._shadow[block] = None
            if len(self._shadow) > cfg.num_lines:
                self._shadow.popitem(last=False)

        self.hit_flags.append(1 if res.hit else 0)
        if len(self.log) < self.log_limit:
            self.log.append(res)
        return res

    def run(self, trace: Iterable[tuple[int, bool]]) -> "Cache":
        for addr, is_write in trace:
            self.access(addr, is_write)
        return self

    @property
    def amat(self) -> float:
        """Average memory access time = hit time + miss rate x miss penalty."""
        return self.cfg.hit_time + self.stats.miss_rate * self.cfg.miss_penalty

    def heatmap(self, metric: str) -> np.ndarray:
        """Set x way matrix for ``metric`` in {accesses, hits, misses, evictions}."""
        return {
            "accesses": self.way_accesses,
            "hits": self.way_hits,
            "misses": self.way_fills,
            "evictions": self.way_evictions,
        }[metric]

    def snapshot(self) -> list[list[Optional[dict]]]:
        """Current contents: ``[set][way] -> dict | None`` (None = invalid line)."""
        out = []
        for index, lines in enumerate(self.sets):
            row = []
            for line in lines:
                if not line.valid:
                    row.append(None)
                else:
                    row.append(
                        {
                            "tag": line.tag,
                            "block_addr": self.cfg.block_address(line.tag, index),
                            "dirty": line.dirty,
                            "last_used": line.last_used,
                            "inserted": line.inserted,
                        }
                    )
            out.append(row)
        return out

    # ------------------------------------------------------------------ #
    # Internals
    # ------------------------------------------------------------------ #
    @staticmethod
    def _find(lines: list[Line], tag: int) -> Optional[int]:
        for w, line in enumerate(lines):
            if line.valid and line.tag == tag:
                return w
        return None

    def _write_data(self, line: Line, res: AccessResult) -> None:
        if self.cfg.write_back:
            line.dirty = True
        else:
            self.stats.mem_writes += 1
            res.mem_write = True

    def _touch(self, index: int, way: int, filled: bool) -> None:
        line = self.sets[index][way]
        line.last_used = self.clock
        policy = self.cfg.replacement
        if policy == "PLRU":
            self._plru_update(index, way)
        elif policy == "SRRIP":
            line.rrpv = _RRPV_INSERT if filled else 0

    def _victim(self, index: int) -> int:
        lines = self.sets[index]
        for w, line in enumerate(lines):         # an empty line is always used first
            if not line.valid:
                return w
        policy = self.cfg.replacement
        if policy == "LRU":
            return min(range(len(lines)), key=lambda w: lines[w].last_used)
        if policy == "FIFO":
            return min(range(len(lines)), key=lambda w: lines[w].inserted)
        if policy == "Random":
            return self._rng.randrange(len(lines))
        if policy == "PLRU":
            return self._plru_victim(index)
        # SRRIP: evict the first line predicted "distant"; age everyone until one is.
        while True:
            for w, line in enumerate(lines):
                if line.rrpv >= _RRPV_MAX:
                    return w
            for line in lines:
                line.rrpv += 1

    # Tree pseudo-LRU. Bit = 0 -> the victim is in the left half, 1 -> right half.
    def _plru_update(self, index: int, way: int) -> None:
        bits = self._plru[index]
        W = self.cfg.ways
        node, lo, hi = 0, 0, W
        while hi - lo > 1:
            mid = (lo + hi) // 2
            if way < mid:          # accessed left half -> point victim to the right
                bits[node] = 1
                node, hi = 2 * node + 1, mid
            else:
                bits[node] = 0
                node, lo = 2 * node + 2, mid

    def _plru_victim(self, index: int) -> int:
        bits = self._plru[index]
        W = self.cfg.ways
        node, lo, hi = 0, 0, W
        while hi - lo > 1:
            mid = (lo + hi) // 2
            if bits[node] == 0:
                node, hi = 2 * node + 1, mid
            else:
                node, lo = 2 * node + 2, mid
        return lo


def simulate(config: CacheConfig, trace: Iterable[tuple[int, bool]], log_limit: int = 5000) -> Cache:
    """Run a whole trace through a new cache and return it."""
    return Cache(config, log_limit=log_limit).run(trace)
