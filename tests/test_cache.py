"""Correctness tests: every expected value below was worked out by hand.

Run with:  python -m pytest -v
"""

import random

import pytest

from cache_sim import Cache, CacheConfig, simulate
from cache_sim import traces

# Block addresses used in several tests (16-byte blocks)
A, B, C, D, E = 0x00, 0x10, 0x20, 0x30, 0x40


def outcomes(cache, trace):
    """Run a trace and return a compact string: H = hit, M = miss."""
    return "".join("H" if cache.access(a, w).hit else "M" for a, w in trace)


def reads(*addrs):
    return [(a, False) for a in addrs]


# --------------------------------------------------------------------------- #
# Geometry and address split
# --------------------------------------------------------------------------- #
def test_geometry_direct_mapped():
    # 1 KB / 16 B = 64 lines, 1 way -> 64 sets
    cfg = CacheConfig(cache_size=1024, block_size=16, associativity=1)
    assert (cfg.num_lines, cfg.ways, cfg.num_sets) == (64, 1, 64)
    assert (cfg.offset_bits, cfg.index_bits, cfg.tag_bits) == (4, 6, 22)


def test_geometry_set_associative_and_fully_associative():
    cfg = CacheConfig(cache_size=4096, block_size=32, associativity=4)
    # 4096/32 = 128 lines, 4 ways -> 32 sets -> 5 index bits
    assert (cfg.num_lines, cfg.num_sets, cfg.index_bits, cfg.offset_bits) == (128, 32, 5, 5)
    fa = CacheConfig(cache_size=4096, block_size=32, associativity=0)
    assert (fa.num_sets, fa.ways, fa.index_bits) == (1, 128, 0)
    assert fa.kind == "Fully associative"


def test_address_split_by_hand():
    # 0x12345678 = ...0101 0110 0111 1000
    # offset = low 4 bits = 0x8
    # index  = next 6 bits = (0x12345678 >> 4) & 0x3F = 0x1234567 & 0x3F = 0x27 = 39
    # tag    = 0x12345678 >> 10 = 0x48D15
    cfg = CacheConfig(cache_size=1024, block_size=16, associativity=1)
    assert cfg.split(0x12345678) == (0x48D15, 39, 8)
    assert cfg.block_address(0x48D15, 39) == 0x12345670


def test_invalid_configs_are_rejected():
    with pytest.raises(ValueError):
        CacheConfig(cache_size=1000)                  # not a power of two
    with pytest.raises(ValueError):
        CacheConfig(cache_size=64, block_size=16, associativity=8)   # 8 ways > 4 lines
    with pytest.raises(ValueError):
        CacheConfig(cache_size=1 << 20, block_size=16, address_bits=8)
    with pytest.raises(ValueError):
        Cache(CacheConfig(address_bits=8)).access(0x100)


# --------------------------------------------------------------------------- #
# Hits, misses and the 3 C's
# --------------------------------------------------------------------------- #
def test_direct_mapped_ping_pong_is_all_conflict_misses():
    # 64 B, 16 B blocks, direct-mapped -> 4 sets. 0x00 and 0x40 both map to set 0.
    # 0x00 M(compulsory), 0x40 M(compulsory), 0x00 M(conflict), 0x40 M(conflict)
    # The fully associative shadow (4 lines) would hit on the last two -> conflict.
    cache = Cache(CacheConfig(cache_size=64, block_size=16, associativity=1))
    assert outcomes(cache, reads(0x00, 0x40, 0x00, 0x40)) == "MMMM"
    s = cache.stats
    assert (s.compulsory, s.capacity, s.conflict) == (2, 0, 2)
    assert s.evictions == 3          # first miss fills an empty line, the other 3 evict
    assert cache.set_accesses.tolist() == [4, 0, 0, 0]


def test_two_way_removes_the_conflict():
    # Same trace, 2-way: 2 sets; 0x00 and 0x40 both in set 0 but fit in 2 ways.
    cache = Cache(CacheConfig(cache_size=64, block_size=16, associativity=2))
    assert outcomes(cache, reads(0x00, 0x40, 0x00, 0x40)) == "MMHH"
    assert cache.stats.conflict == 0
    assert cache.stats.hit_rate == 0.5


def test_capacity_misses_in_fully_associative_cache():
    # 2 lines, fully associative LRU. A B C A B C: every access misses.
    # First three are compulsory, the last three are capacity (shadow also misses).
    cache = Cache(CacheConfig(cache_size=32, block_size=16, associativity=0))
    assert outcomes(cache, reads(A, B, C, A, B, C)) == "MMMMMM"
    s = cache.stats
    assert (s.compulsory, s.capacity, s.conflict) == (3, 3, 0)


def test_compulsory_counts_unique_blocks():
    # 0x00 and 0x04 are in the same 16 B block, so only 3 unique blocks.
    trace = reads(0x00, 0x04, 0x10, 0x20, 0x0C, 0x14)
    cache = simulate(CacheConfig(cache_size=1024, block_size=16), trace)
    assert cache.stats.compulsory == 3
    assert cache.stats.hits == 3


# --------------------------------------------------------------------------- #
# Replacement policies (1 set, 2 ways)
# --------------------------------------------------------------------------- #
def test_lru_vs_fifo():
    # Trace A B A C A on a 2-line fully associative cache.
    # LRU : A-M B-M A-H C-M(evicts B, least recent) A-H  -> MMHMH
    # FIFO: A-M B-M A-H C-M(evicts A, oldest)       A-M  -> MMHMM
    trace = reads(A, B, A, C, A)
    lru = Cache(CacheConfig(cache_size=32, block_size=16, associativity=0, replacement="LRU"))
    fifo = Cache(CacheConfig(cache_size=32, block_size=16, associativity=0, replacement="FIFO"))
    assert outcomes(lru, trace) == "MMHMH"
    assert outcomes(fifo, trace) == "MMHMM"
    # FIFO's last miss would hit in the LRU shadow, so it counts as a conflict miss.
    assert fifo.stats.conflict == 1


def test_lru_eviction_details():
    cache = Cache(CacheConfig(cache_size=32, block_size=16, associativity=0))
    for a in (A, B, A):
        cache.access(a)
    r = cache.access(C)
    assert not r.hit and r.evicted_addr == B and r.way == 1


def test_tree_plru_victim():
    # 4 ways, 1 set. Fill A B C D (ways 0..3). The tree bits then point to way 0,
    # so E evicts A. Touching A again moves the pointer to the other half (way 2).
    cache = Cache(CacheConfig(cache_size=64, block_size=16, associativity=0, replacement="PLRU"))
    for a in (A, B, C, D):
        cache.access(a)
    r = cache.access(E)
    assert r.evicted_addr == A and r.way == 0
    r = cache.access(0x50)
    assert r.way == 2 and r.evicted_addr == C


def test_srrip_victim():
    # 2 ways. Fill A, B (rrpv 2,2). Hit A -> rrpv 0. C: nobody at 3, age -> (1,3) -> evict B.
    cache = Cache(CacheConfig(cache_size=32, block_size=16, associativity=0, replacement="SRRIP"))
    for a in (A, B, A):
        cache.access(a)
    assert cache.access(C).evicted_addr == B


def test_random_is_reproducible_with_seed():
    rng = random.Random(3)
    trace = [(rng.randrange(0, 4096, 4), False) for _ in range(2000)]
    cfg = CacheConfig(cache_size=512, block_size=16, associativity=4, replacement="Random", seed=7)
    assert simulate(cfg, trace).stats.hits == simulate(cfg, trace).stats.hits


# --------------------------------------------------------------------------- #
# Write policies
# --------------------------------------------------------------------------- #
def test_write_back_write_allocate():
    # Direct-mapped, 4 sets. W 0x00 (miss, allocate, dirty), R 0x40 (miss, evicts dirty
    # 0x00 -> 1 write-back). No direct memory writes.
    cache = Cache(CacheConfig(cache_size=64, block_size=16, associativity=1,
                              write_back=True, write_allocate=True))
    cache.access(0x00, True)
    r = cache.access(0x40, False)
    assert r.evicted_dirty and r.evicted_addr == 0x00
    assert (cache.stats.writebacks, cache.stats.mem_writes) == (1, 0)


def test_write_through_no_write_allocate():
    # W 0x00: miss, goes straight to memory, not allocated.
    # R 0x00: miss again. Not compulsory (block already seen); the shadow cache did not
    #         allocate it either, so the shadow also misses -> capacity.
    # W 0x00: hit, write-through -> memory write.
    cache = Cache(CacheConfig(cache_size=64, block_size=16, associativity=1,
                              write_back=False, write_allocate=False))
    assert outcomes(cache, [(0x00, True), (0x00, False), (0x00, True)]) == "MMH"
    s = cache.stats
    assert s.mem_writes == 2 and s.writebacks == 0
    assert s.block_fetches == 1
    assert (s.compulsory, s.capacity, s.conflict) == (1, 1, 0)


def test_write_through_never_dirty():
    cache = Cache(CacheConfig(cache_size=64, block_size=16, associativity=1, write_back=False))
    cache.access(0x00, True)
    cache.access(0x40, False)       # evicts 0x00
    assert cache.stats.writebacks == 0
    assert cache.stats.mem_writes == 1


# --------------------------------------------------------------------------- #
# AMAT and bookkeeping
# --------------------------------------------------------------------------- #
def test_amat():
    # miss rate 0.5 (from test_two_way...), AMAT = 1 + 0.5 x 100 = 51
    cache = Cache(CacheConfig(cache_size=64, block_size=16, associativity=2,
                              hit_time=1, miss_penalty=100))
    outcomes(cache, reads(0x00, 0x40, 0x00, 0x40))
    assert cache.amat == pytest.approx(51.0)


def test_counters_are_consistent():
    rng = random.Random(5)
    trace = [(rng.randrange(0, 8192, 4), rng.random() < 0.3) for _ in range(3000)]
    c = simulate(CacheConfig(cache_size=512, block_size=32, associativity=2), trace)
    s = c.stats
    assert s.hits + s.misses == s.accesses == len(trace)
    assert s.compulsory + s.capacity + s.conflict == s.misses
    assert c.way_hits.sum() == s.hits
    assert c.way_fills.sum() == s.misses            # write-allocate: every miss fills
    assert c.way_evictions.sum() == s.evictions
    assert c.set_accesses.sum() == s.accesses
    assert len(c.hit_flags) == s.accesses


def test_addresses_1kb_apart_thrash_one_set():
    # 1 KB direct-mapped, 16 B blocks -> 64 sets, so the cache "wraps" every 1 KB.
    # 0x000, 0x400, 0x800, 0xC00 all go to set 0 and keep evicting each other.
    trace, _ = traces.parse_addresses("\n".join(["0x000, 0x400, 0x800, 0xC00"] * 4))
    c = simulate(CacheConfig(cache_size=1024, block_size=16), trace)
    assert c.set_accesses[0] == 16 and c.set_accesses[1:].sum() == 0
    assert c.stats.hits == 0
    assert (c.stats.compulsory, c.stats.conflict) == (4, 12)   # a fully associative cache would hit
    four_way = simulate(CacheConfig(cache_size=1024, block_size=16, associativity=4), trace)
    assert four_way.stats.hits == 12


# --------------------------------------------------------------------------- #
# Traces
# --------------------------------------------------------------------------- #
def test_parse_trace_formats():
    text = """
    # comment
    0x10
    R 0x20
    W 0x30
    0x40 w
    1 50          # Dinero style: write to decimal address 50
    0 ff
    r, 0x60
    bogus line here
    """
    trace, warnings = traces.parse_trace(text)
    assert trace == [(0x10, False), (0x20, False), (0x30, True), (0x40, True),
                     (50, True), (0xFF, False), (0x60, False)]
    assert len(warnings) == 1


def test_parse_addresses():
    text = """0x00, 0x04; 16
    W 0x40, R 0x44, 0x48 w   # comment
    hello, 0x1F"""
    trace, warnings = traces.parse_addresses(text)
    assert trace == [(0x00, False), (0x04, False), (16, False), (0x40, True), (0x44, False),
                     (0x48, True), (0x1F, False)]
    assert warnings == ["'hello' is not an address - skipped."]


def test_parse_addresses_limit():
    trace, warnings = traces.parse_addresses(", ".join(["0x10"] * 50), max_items=20)
    assert len(trace) == 20 and len(warnings) == 1


def test_trace_round_trip():
    t = [(0x10, False), (0x24, True), (0x1000, False), (7, True)]
    assert traces.parse_trace(traces.to_text(t))[0] == t
    assert traces.parse_addresses(traces.to_text(t))[0] == t
