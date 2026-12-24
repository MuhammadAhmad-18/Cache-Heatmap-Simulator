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

Settings are saved automatically to `.streamlit/saved_settings.json` whenever you change one, so a page
refresh or a restart keeps them. *Reset to defaults* in the sidebar brings back the original values
(deleting the file does the same).

Run the tests:

```bash
python -m pytest -v
```

## Project layout

| Path | Contents |
|---|---|
| `cache_sim/core.py` | Simulation engine: `CacheConfig`, `Cache`, replacement and write policies, 3 C's classification, heatmap counters |
| `cache_sim/traces.py` | Reads the typed address list and address files |
| `app.py` | Streamlit user interface (address box, tabs, one-click examples, charts) |
| `live_sim.py` | The animated CPU / cache / memory view used by the *Live simulation* (auto play) and *Step-by-step* (manual) tabs |
| `ui_style.py` | Visual design: CSS and the color palette of the light theme |
| `.streamlit/config.toml` | Streamlit light theme colors and fonts |
| `VIVA_GUIDE.md` | Complete beginner-friendly guide: theory, app tour, code walkthrough, HCI, viva Q&A |
| `tests/test_cache.py` | 23 tests checked against hand-calculated examples |
| `samples/example_addresses.txt` | Example address file (conflict misses in a direct-mapped cache) |

The engine has no UI code, so you can also use it from Python on its own:

```python
from cache_sim import CacheConfig, simulate, traces

cfg = CacheConfig(cache_size=1024, block_size=16, associativity=1)   # 0 = fully associative
trace, warnings = traces.parse_addresses("0x000, 0x400, 0x800, 0xC00, 0x000, 0x400")
cache = simulate(cfg, trace)
print(cache.stats.hit_rate, cache.stats.conflict, cache.amat)
print(cache.heatmap("accesses"))          # numpy array, sets x ways
```

## How the proposal's objectives are covered

| Objective | Where |
|---|---|
| Direct-mapped, N-way and fully associative caches | `CacheConfig.associativity` (1, N or 0); *Associativity* in the sidebar |
| LRU, FIFO and Random replacement (plus the optional Pseudo-LRU and SRRIP) | `Cache._victim`; *Replacement policy* |
| Write-back / write-through, write-allocate / no-write-allocate | `Cache.access`, `Cache._write_data`; the two write radios |
| Memory addresses typed by the user (or loaded from a file) | `traces.py`; *Addresses* in the sidebar |
| Hit rate, miss rate, AMAT, the 3 C's | `Stats`, `Cache.amat`; metric row and breakdown bar |
| Set × way heatmap and per-set bar chart | *Heatmap* tab: one row per set, one square per way, shaded from light to dark (darker = more; grey = unused) by accesses, hits, misses or evictions, with each set's hit/miss bar on the same row |
| Animated simulation | *Live simulation* tab: plays the address list through the cache (address split, set lookup, tag compare, blocks moving between memory, cache and CPU, evictions and write-backs) with play/pause/step/speed controls |
| Step-by-step mode | *Step-by-step* tab: type an address (or take the next one from the list) and watch that one access animate through the same CPU / cache / memory view |
| Compare mode | *Compare* tab: same addresses, two configurations, shared color scale |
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

## Typing addresses

Type the addresses in the *Addresses* box in the sidebar, separated by commas or new lines.
Hex (`0x1f`) and decimal numbers both work. `#` starts a comment.

```
0x1000              # a read
W 0x2000            # a write: put W in front (R for a read is optional)
0x00, 0x04, 0x400   # several addresses on one line
```

A longer list can be loaded from a text file under *More options* (one access per line; Dinero style
`0 1a2b` / `1 1a2b` also works). The limit is 200,000 accesses.

## Examples in the app (Cache A vs. Cache B in the Compare tab)

| Example | Addresses | Result |
|---|---|---|
| Thrashing | 64 addresses 1 KB apart (0x0, 0x400, 0x800, ...), read 4 times | 1 KB direct-mapped 0% (only set 0 used, 192 conflict misses) vs. fully associative 75% |
| Spatial locality | 64 words in a row (4 bytes apart) | 16 B blocks 75% vs. 64 B blocks 93.75% |
| Capacity misses | 8 blocks in a loop, 4 times | 1 KB cache 75% vs. 64 B cache 0% (all capacity misses) |

## Scope and limits

The simulator works on lists of memory addresses and counts hits, misses and evictions. It does not model real CPU
timing, pipelines, multi-level caches or prefetching. AMAT is the simple estimate
`hit time + miss rate × miss penalty`, using the values you enter.
