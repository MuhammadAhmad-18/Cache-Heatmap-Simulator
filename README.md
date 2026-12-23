# Cache Heatmap Simulator

CS-337 Human-Computer Interaction & Computer Graphics, BSCS 14-D, NUST SEECS
Muhammad Ahmad (501395), Sami Ullah (518157)

A CPU cache simulator that shows **where** memory accesses go and **why** misses happen. Along with
hit and miss counts, it draws a set × way heatmap of the cache and a per-set breakdown of hits and the
3 C's (compulsory, capacity and conflict misses).

## Running it

```bash
python -m venv .venv
.venv\Scripts\activate            # Windows   (Linux/macOS: source .venv/bin/activate)
pip install -r requirements.txt
streamlit run app.py
```

The app opens at <http://localhost:8501>.

Run the tests:

```bash
python -m pytest -v
```

## Project layout

| Path | Contents |
|---|---|
| `cache_sim/core.py` | Simulation engine: `CacheConfig`, `Cache`, replacement and write policies, 3 C's classification, heatmap counters |
| `cache_sim/traces.py` | Access pattern generators and the trace file parser |
| `app.py` | Streamlit user interface (tabs, one-click scenarios, charts) |
| `live_sim.py` | The animated CPU / cache / memory view used by the *Live simulation* (auto play) and *Step-by-step* (manual) tabs |
| `ui_style.py` | Visual design: CSS, dark and light color palettes, theme toggle script |
| `.streamlit/config.toml` | Streamlit dark (default) and light themes |
| `VIVA_GUIDE.md` | Complete beginner-friendly guide: theory, app tour, code walkthrough, HCI, viva Q&A |
| `tests/test_cache.py` | 22 tests checked against hand-calculated examples |
| `samples/stride_conflict.trace` | Example trace file that causes thrashing in a direct-mapped cache |

The engine has no UI code, so you can also use it from Python on its own:

```python
from cache_sim import CacheConfig, simulate, traces

cfg = CacheConfig(cache_size=1024, block_size=16, associativity=1)   # 0 = fully associative
cache = simulate(cfg, traces.strided(64, stride=256, passes=4))
print(cache.stats.hit_rate, cache.stats.conflict, cache.amat)
print(cache.heatmap("accesses"))          # numpy array, sets x ways
```

## How the proposal's objectives are covered

| Objective | Where |
|---|---|
| Direct-mapped, N-way and fully associative caches | `CacheConfig.associativity` (1, N or 0); *Associativity* in the sidebar |
| LRU, FIFO and Random replacement (plus the optional Pseudo-LRU and SRRIP) | `Cache._victim`; *Replacement policy* |
| Write-back / write-through, write-allocate / no-write-allocate | `Cache.access`, `Cache._write_data`; the two write radios |
| Ready-made patterns and custom trace upload | `traces.py`; *Workload* in the sidebar |
| Hit rate, miss rate, AMAT, the 3 C's | `Stats`, `Cache.amat`; metric row and breakdown bar |
| Set × way heatmap and per-set bar chart | *Heatmap* tab: one row per set, one square per way, colored in 5 labelled bands (unused, low, medium, high, very high) by accesses, hits, misses or evictions, with each set's hit/miss bar on the same row |
| Animated simulation | *Live simulation* tab: plays the trace through the cache (address split, set lookup, tag compare, blocks moving between memory, cache and CPU, evictions and write-backs) with play/pause/step/speed controls |
| Step-by-step mode | *Step-by-step* tab: type an address (or take the next one from the trace) and watch that one access animate through the same CPU / cache / memory view |
| Compare mode | *Compare* tab: same trace, two configurations, shared color scale |
| Correctness checked against hand calculations | `tests/test_cache.py` |

## How the 3 C's are classified

A shadow cache (fully associative, LRU, same number of lines) sees the same accesses as the real cache.

* **Compulsory**: the block address has never been accessed before.
* **Capacity**: the shadow cache also misses.
* **Conflict**: the real cache misses but the shadow cache hits.

With a policy other than LRU, a fully associative cache can show "conflict" misses. These come from the
policy choosing a worse victim than LRU would. Under no-write-allocate, the shadow cache also skips
allocating on write misses, so both caches follow the same rules.

## Heatmap meaning

Each cell is one physical cache line (row = set, column = way):

* **Accesses**: hits plus blocks loaded into that line
* **Hits**: hits in that line
* **Misses**: blocks loaded into that line because of a miss
* **Evictions**: blocks thrown out of that line

Misses under no-write-allocate do not use a line, so they appear only in the per-set bars.

## Trace file format

One access per line. `#` starts a comment. Hex (`0x1f`, `1f`) and decimal numbers both work.

```
0x1000        # read
R 0x1004      # read  (R / L / LOAD / READ)
W 0x2000      # write (W / S / STORE / WRITE)
0x2004 W      # the operation can also come after the address
1 2008        # Dinero style: 0 = read, 1 = write, 2 = instruction fetch
```

Commas also work as separators. A trace is limited to 200,000 accesses.

## Experiments to try (results with a 1 KB cache and 16 B blocks)

| Setup | Result |
|---|---|
| Stride 256 × 4 B, direct-mapped | 0% hit rate; every access goes to set 0 (192 conflict misses) |
| Same trace, fully associative | 75% hit rate, 0 conflict misses |
| Matrix multiply N = 16, `ikj` vs. `jki` | 90.6% vs. 79.0% hit rate |
| Matrix multiply N = 16, `ikj`, 32 B padding | conflict misses fall from 861 to 72 (96.7% hit rate) |
| `samples/stride_conflict.trace`, direct-mapped vs. 4-way | 0% vs. 75% hit rate |

## Scope and limits

The simulator works on address traces and counts hits, misses and evictions. It does not model real CPU
timing, pipelines, multi-level caches or prefetching. AMAT is the simple estimate
`hit time + miss rate × miss penalty`, using the values you enter.
