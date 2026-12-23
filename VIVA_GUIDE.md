# Cache Heatmap Simulator: Complete Understanding and Viva Guide

This guide explains the whole project from zero. Read it in order the first time. Part 1 teaches the
computer architecture you need. Part 2 explains what the app shows. Part 3 explains the code. Part 4
covers the HCI and graphics side. Part 5 prepares you for the viva itself.

Every number in this guide comes from running the actual simulator, so you can repeat any example in
the app and get the same result.

---

## Contents

- [The project in 30 seconds](#the-project-in-30-seconds)
- **Part 1: The theory**
  1. [Why caches exist](#1-why-caches-exist)
  2. [Locality: why caches work](#2-locality-why-caches-work)
  3. [Blocks, lines, hits and misses](#3-blocks-lines-hits-and-misses)
  4. [How a cache is organised: sets and ways](#4-how-a-cache-is-organised-sets-and-ways)
  5. [Splitting an address into tag, index and offset](#5-splitting-an-address-into-tag-index-and-offset)
  6. [What happens on one access](#6-what-happens-on-one-access)
  7. [Replacement policies](#7-replacement-policies)
  8. [Write policies](#8-write-policies)
  9. [The 3 C's: why misses happen](#9-the-3-cs-why-misses-happen)
  10. [Measuring performance: hit rate, miss rate and AMAT](#10-measuring-performance-hit-rate-miss-rate-and-amat)
- **Part 2: The app**
  11. [Tour of the screen](#11-tour-of-the-screen)
  12. [The sidebar settings](#12-the-sidebar-settings)
  13. [The access patterns (workloads)](#13-the-access-patterns-workloads)
  14. [The five example scenarios, explained](#14-the-five-example-scenarios-explained)
  15. [Heatmap tab](#15-heatmap-tab)
  16. [Live simulation and Step-by-step tabs](#16-live-simulation-and-step-by-step-tabs)
  17. [Compare tab](#17-compare-tab)
  18. [How it works tab, theme toggle and sidebar](#18-how-it-works-tab-theme-toggle-and-sidebar)
- **Part 3: The code**
  19. [Files and folders](#19-files-and-folders)
  20. [The simulation engine (`cache_sim/core.py`)](#20-the-simulation-engine-cache_simcorepy)
  21. [Trace generators and parser (`cache_sim/traces.py`)](#21-trace-generators-and-parser-cache_simtracespy)
  22. [How Streamlit runs the app (`app.py`)](#22-how-streamlit-runs-the-app-apppy)
  23. [Styling and themes (`ui_style.py`, `config.toml`)](#23-styling-and-themes-ui_stylepy-configtoml)
  24. [Testing (`tests/test_cache.py`)](#24-testing-teststest_cachepy)
- **Part 4: HCI and computer graphics**
  25. [HCI principles used](#25-hci-principles-used)
  26. [Visualisation and graphics decisions](#26-visualisation-and-graphics-decisions)
- **Part 5: Viva preparation**
  27. [Limits and honest scope](#27-limits-and-honest-scope)
  28. [A 5-minute demo script](#28-a-5-minute-demo-script)
  29. [Likely viva questions with answers](#29-likely-viva-questions-with-answers)
  30. [Practice problems](#30-practice-problems)
  31. [Formula cheat sheet](#31-formula-cheat-sheet)
  32. [Glossary](#32-glossary)

---

## The project in 30 seconds

> A CPU cache is a small, fast memory that keeps recently used data close to the processor. Our app
> **simulates** a cache: you choose its design (size, block size, associativity, replacement and write
> policy) and a memory access pattern, and the app replays every access through the simulated cache.
> It then **shows** the result. A **heatmap** shows *where* in the cache the accesses landed. A
> breakdown of misses into the **3 C's** (compulsory, capacity, conflict) shows *why* the misses
> happened. You can also step through accesses one at a time, or compare two cache designs on the
> same workload.

The key idea: most cache simulators only print numbers like "hit rate = 90%". Ours makes the cache
*visible*. You can see, for example, that every access is piling into one set while the rest of the
cache sits empty.

---

# Part 1: The theory

## 1. Why caches exist

A processor can do an operation in well under a nanosecond. Fetching data from main memory (DRAM)
takes roughly 50–100 ns, which is around a hundred processor cycles. If the processor had to wait for
DRAM on every load, it would spend almost all its time waiting.

The fix is a **memory hierarchy**:

| Level | Typical size | Typical speed |
|---|---|---|
| Registers | a few hundred bytes | instant |
| L1 cache | 32–64 KB | ~1–4 cycles |
| L2 cache | 256 KB – 2 MB | ~10–15 cycles |
| L3 cache | several MB | ~30–50 cycles |
| Main memory (DRAM) | GBs | ~100+ cycles |

Small memories can be fast; big memories are slow. A cache keeps a *copy* of the data you are likely
to need soon, in a small fast memory. If the data is there, the access is fast (a **hit**). If not,
it must be fetched from the slower level (a **miss**).

Our simulator models **one level** of cache sitting in front of memory. The defaults are "hit time =
1 cycle" and "miss penalty = 100 cycles", which matches the gap described above.

## 2. Locality: why caches work

Caches only help because real programs are predictable in two ways:

- **Temporal locality** (in time): if you used something recently, you will probably use it again
  soon. Example: a loop counter, or an array you loop over many times.
- **Spatial locality** (in space): if you used one address, you will probably use the *neighbouring*
  addresses soon. Example: walking through an array element by element.

The cache exploits temporal locality by **keeping** recently used data. It exploits spatial locality
by loading a whole **block** (several neighbouring bytes) on every miss, not just the one byte you
asked for.

In our app:
- *Loop over small working set* shows temporal locality (the same data, reused many times).
- *Sequential array walk* shows spatial locality (neighbours inside a block come for free).

## 3. Blocks, lines, hits and misses

- **Block**: the unit of data moved between memory and the cache. If the block size is 16 bytes,
  memory is treated as a sequence of 16-byte chunks: bytes 0–15 form block 0, bytes 16–31 form
  block 1, and so on.
- **Line** (or cache line): one slot in the cache that can hold one block. A line stores:
  - the data,
  - a **valid bit** (does this line hold anything yet?),
  - a **tag** (which block is stored here; explained in section 5),
  - a **dirty bit** (has the data been changed since it was loaded? only used by write-back).
- **Number of lines** = cache size ÷ block size. Example: 1 KB ÷ 16 B = 64 lines.
- **Hit**: the block you need is already in the cache.
- **Miss**: it is not. The block is fetched from memory and usually placed in a line. If that line
  already held another block, the old block is **evicted** (thrown out).

**Example of spatial locality with numbers.** With 16-byte blocks and 4-byte integers, one block
holds 4 integers. Walking an array, the first integer of each block misses and the next 3 hit. Hit
rate = 3/4 = **75%**. In the app, "Matrix traversal" by rows on a 64×64 int matrix gives exactly
75.0%.

## 4. How a cache is organised: sets and ways

The big design question is: **when a block comes in, which lines is it allowed to go into?**

The lines are grouped into **sets**. A block can only go into one specific set (chosen from its
address), but inside that set it can use any line. The number of lines per set is the
**associativity**, also called the number of **ways**.

```
number of sets = number of lines ÷ ways
```

There are three kinds of cache, all supported by the app:

| Type | Ways per set | Number of sets | Where can a block go? |
|---|---|---|---|
| **Direct-mapped** | 1 | = number of lines | exactly one line |
| **N-way set-associative** | N (2, 4, 8, 16) | lines ÷ N | any of N lines in one set |
| **Fully associative** | all lines | 1 | anywhere in the cache |

For a 1 KB cache with 16 B blocks (64 lines):

| Associativity | Sets × ways |
|---|---|
| Direct-mapped | 64 sets × 1 way |
| 2-way | 32 sets × 2 ways |
| 4-way | 16 sets × 4 ways |
| Fully associative | 1 set × 64 ways |

**Analogy: a car park.**
- *Direct-mapped*: every car has exactly one assigned space, based on its number plate. If two cars
  share a space, they keep kicking each other out, even when the rest of the car park is empty.
- *4-way*: every car is assigned a row of 4 spaces and can use any free space in that row.
- *Fully associative*: park anywhere. That's the most flexible, but finding your car means checking
  every space.

**The trade-off.**
- More ways means fewer conflicts and a higher hit rate.
- But the hardware must compare the tag against every way in the set at once. That needs more
  comparators, more power and a slightly slower hit time.
- This is why real L1 caches are usually 4- to 12-way, not fully associative.

In the app's heatmap, **rows are sets and columns are ways** (one row per set). So a direct-mapped
cache looks like a tall single column, a 4-way cache has 4 columns, and a fully associative cache
(one set) is a single wide row.

## 5. Splitting an address into tag, index and offset

The cache needs to answer three questions from an address. It gets the answers by cutting the
address's bits into three fields:

```
|<------------- tag ------------->|<--- index --->|<-- offset -->|
   which block is it (identity)      which set       which byte inside the block
```

```
offset_bits = log2(block_size)
index_bits  = log2(number_of_sets)
tag_bits    = address_bits − index_bits − offset_bits
```

In code (from `CacheConfig.split`):
```python
offset = addr & (block_size - 1)                      # low bits
index  = (addr >> offset_bits) & (num_sets - 1)       # middle bits
tag    = addr >> (offset_bits + index_bits)           # remaining high bits
```
`& (n - 1)` keeps the lowest log2(n) bits; this only works because n is a power of two. `>>` shifts
bits away to the right. That is why the app requires power-of-two sizes.

### Worked example 1 (memorise this one)

Cache: 1 KB, 16 B blocks, direct-mapped, 32-bit addresses.

- lines = 1024 / 16 = 64; ways = 1, so sets = 64
- offset_bits = log2(16) = **4**
- index_bits = log2(64) = **6**
- tag_bits = 32 − 6 − 4 = **22**

Address `0x12345678` in binary (32 bits):

```
0001 0010 0011 0100 0101 0110 0111 1000

tag    (22 bits) = 0001001000110100010101  = 0x48D15
index  ( 6 bits) = 100111                  = 39
offset ( 4 bits) = 1000                    = 8
```

So this address lives in **set 39**, is identified by **tag 0x48D15**, and is **byte 8** inside its
block. This exact example is checked in the tests (`test_address_split_by_hand`).

### Worked example 2

Same cache but **4-way**: 64 lines ÷ 4 = 16 sets, so index_bits = 4, offset_bits = 4, tag_bits = 24.
Changing the associativity changed the split: fewer sets means fewer index bits and more tag bits.

### Why the tag is needed

Many different blocks share the same index. With 64 sets, block numbers 0, 64, 128, … all map to set
0. The tag stores the remaining high bits, so the cache can tell *which* of those blocks is actually
sitting in the line.

### Why addresses "wrap" around the cache

In a direct-mapped cache, two addresses map to the same set when they differ by a multiple of
(number of sets × block size). For our 1 KB direct-mapped cache, that is 64 × 16 = **1024 bytes**.
That is why an access stride of exactly 1 KB is a disaster (see the Thrashing scenario).

## 6. What happens on one access

This is the algorithm in `Cache.access`:

1. **Split** the address into tag, index and offset.
2. **Select the set** `sets[index]`.
3. **Compare tags**: look for a line in that set that is valid *and* has a matching tag.
4. **Hit**: count it, update the replacement information (e.g. "recently used") and, on a write,
   apply the write policy. Done.
5. **Miss**:
   - Classify it as compulsory, capacity or conflict (section 9).
   - If it is a write and the policy is *no-write-allocate*: send the write to memory and leave the
     cache unchanged.
   - Otherwise choose a line. **An empty (invalid) line is always used first.** If the set is full,
     the **replacement policy** picks a victim. If the victim is dirty, it is written back to memory.
     Load the new block into the line.
6. Update all the counters (statistics, heatmap cells, per-set bars, the log).

The Live simulation and Step-by-step tabs animate exactly these stages:
`Address → Split → Select set → Compare tags → Hit/Miss → (Evict → Fill)`.

## 7. Replacement policies

When a set is full and a new block must come in, **which old block is thrown out?** A direct-mapped
cache has no choice (one line per set), so the policy only matters with 2 or more ways.

| Policy | Rule | What the code tracks |
|---|---|---|
| **LRU** (Least Recently Used) | Evict the line unused for the longest time | `last_used` time of each line |
| **FIFO** (First In, First Out) | Evict the line that was loaded earliest, even if it is used a lot | `inserted` time of each line |
| **Random** | Evict a random line | a random generator with a fixed **seed**, so runs repeat exactly |
| **PLRU** (tree pseudo-LRU) | A cheap hardware approximation of LRU | W−1 bits per set, arranged as a binary tree |
| **SRRIP** (Static Re-Reference Interval Prediction) | Predict which line will be re-used furthest in the future | a 2-bit counter (RRPV) per line |

### LRU vs FIFO, by hand

A 2-line fully associative cache. Trace: **A B A C A**.

| Access | LRU | FIFO |
|---|---|---|
| A | miss (load A) | miss (load A) |
| B | miss (load B) | miss (load B) |
| A | **hit** (A is now most recent) | **hit** (FIFO ignores this) |
| C | miss, evict **B** (least recent) | miss, evict **A** (oldest) |
| A | **hit** | **miss** |

LRU: M M H M H. FIFO: M M H M M. This is `test_lru_vs_fifo`.

### Tree PLRU in simple words

True LRU in hardware needs to keep a full ordering of all W lines, which is expensive. Tree PLRU uses
a small binary tree of bits instead:
- each bit points toward the half of the set that should be evicted next;
- on every access, the bits on the path to the accessed way are flipped to point *away* from it;
- to find a victim, follow the bits from the root to a leaf.

With 4 ways it needs only 3 bits. It's not exactly LRU, but close enough, and very cheap.

Example from the tests (4 ways): fill A, B, C, D into ways 0–3. The tree now points to way 0, so E
evicts **A**. That access moves the pointer to the other half, so the next new block evicts way 2
(**C**).

### SRRIP in simple words

Each line has a 2-bit counter from 0 to 3 called the RRPV. It roughly means "how far in the future
do we expect this line to be used?"
- A new block enters with RRPV = **2** (not trusted yet).
- A hit sets it to **0** (clearly useful).
- To evict, pick a line with RRPV = **3**. If there isn't one, add 1 to every line and look again.

Benefit: a block that is used once and never again (a "scan") gets evicted before blocks that are
reused. Plain LRU is badly hurt by scans.

### Why Random can beat LRU: the "LRU cliff"

Loop over 80 blocks with a 64-line LRU cache. By the time the loop comes back to block 0, block 0 is
the least recently used, so LRU has just evicted it. The same happens to every block: **0% hits**.
Random keeps a random subset of the blocks and gets **60.8%** hits on the same trace. FIFO also gets
0% here, and PLRU 2.6%. This is the *LRU cliff* example in the app.

## 8. Write policies

Reads are simple. Writes raise two questions.

### Question 1: on a write **hit**, when does memory get updated?

| Policy | What happens | Pros and cons |
|---|---|---|
| **Write-back** | Update only the cache line and set its **dirty bit**. Memory is updated later, when the dirty line is evicted (a **write-back**). | Far less memory traffic, but memory is temporarily out of date. |
| **Write-through** | Update the cache **and** memory every time. Lines are never dirty. | Memory is always up to date, but there is one memory write per store. |

### Question 2: on a write **miss**, do we bring the block into the cache?

| Policy | What happens |
|---|---|
| **Write-allocate** | Fetch the block into the cache (like a read miss), then write into it. |
| **No-write-allocate** | Send the write straight to memory. The cache is not changed. |

Common pairings are **write-back + write-allocate** (the default in the app) and **write-through +
no-write-allocate**, but the app lets you choose any combination.

### What the counters mean

- `writebacks`: dirty blocks written to memory when they were evicted (write-back only).
- `mem_writes`: writes sent straight to memory. This happens on every write under write-through, and
  on every write miss under no-write-allocate.
- `block_fetches`: blocks read from memory into the cache.

The **Evictions** card in the app shows "write-backs" under write-back and "memory writes" under
write-through.

### Worked example (from `test_write_through_no_write_allocate`)

A write-through, no-write-allocate cache. Trace: `W 0x00`, `R 0x00`, `W 0x00`.
1. `W 0x00`: **miss** (compulsory). No-write-allocate, so the write goes to memory (mem_writes = 1)
   and nothing is loaded.
2. `R 0x00`: **miss** again, because the write didn't load the block. The block has been seen before,
   so it is not compulsory. It is classified as capacity (explained in section 9). The block is now
   loaded.
3. `W 0x00`: **hit**. Write-through, so memory is updated too (mem_writes = 2).

## 9. The 3 C's: why misses happen

Knowing that a miss happened is not enough. To fix it, you need to know *why*. Every miss falls into
one of three categories:

| Type | Meaning | Would a bigger cache help? | Would more ways help? |
|---|---|---|---|
| **Compulsory** (cold) | The first ever access to this block. No cache could have it. | No | No (bigger *blocks* help) |
| **Capacity** | The data being used is bigger than the whole cache. Even a fully associative cache of the same size would miss. | Yes | No |
| **Conflict** | Too many blocks map to the **same set**, even though there is room elsewhere. A fully associative cache would have hit. | Sometimes | **Yes** |

### How the simulator classifies them: the shadow cache

This is one of the most important technical ideas in the project, and examiners like it.

Alongside the real cache, the simulator runs a second, imaginary **shadow cache** that sees the same
accesses:
- it is **fully associative** (no conflicts are possible),
- it uses **LRU**,
- it has the **same number of lines** as the real cache.

It also keeps a `seen` set of every block address ever accessed. When the real cache misses:

```
if block not in seen            -> compulsory
elif shadow cache also misses   -> capacity   (even the ideal same-size cache could not hold it)
else (shadow cache hits)        -> conflict   (it was only lost because of the set mapping)
```

The shadow cache is implemented with Python's `OrderedDict`. Moving a key to the end marks it as
most recently used, and removing from the front evicts the least recently used block.

### Example: ping-pong (`test_direct_mapped_ping_pong_is_all_conflict_misses`)

A 64 B direct-mapped cache with 16 B blocks has 4 sets. Addresses 0x00 and 0x40 are 64 bytes apart,
so both map to **set 0**.

Trace `0x00, 0x40, 0x00, 0x40`:
- The first two accesses are **compulsory** misses.
- The last two also miss, because each address keeps evicting the other.
- The shadow cache has 4 lines and holds both blocks easily, so it would hit. These two are therefore
  **conflict** misses.

Result: compulsory 2, capacity 0, conflict 2. With **2-way** associativity the same trace gives
M M H H, with zero conflict misses.

### Two subtle points examiners might ask about

1. **With policies other than LRU, a fully associative cache can show "conflict" misses.** The shadow
   cache is LRU. If FIFO or Random picks a worse victim than LRU would, the shadow cache hits where
   the real cache missed. The app labels these as policy-caused in its findings.
2. **Under no-write-allocate, the shadow cache also skips allocation on write misses.** Otherwise the
   two caches would follow different rules and the comparison would be unfair. That's why the second
   access in the write example above is "capacity": the shadow cache did not load the block either.

## 10. Measuring performance: hit rate, miss rate and AMAT

```
hit rate  = hits ÷ accesses
miss rate = misses ÷ accesses = 1 − hit rate

AMAT (Average Memory Access Time) = hit time + miss rate × miss penalty
```

**Why AMAT matters more than hit rate.** A hit rate of 90% sounds good, but with a 100-cycle penalty:
AMAT = 1 + 0.10 × 100 = **11 cycles**. At 95% it is 1 + 0.05 × 100 = **6 cycles**. Five more
percentage points of hit rate nearly halves the average access time.

**Example from the app.** Matrix multiply on a direct-mapped cache gives a 90.6% hit rate, so AMAT =
1 + 0.094 × 100 = **10.4 cycles**. The 4-way cache gets 94.7%, so AMAT = **6.3 cycles**.

The app shows AMAT on its own card, with the calculation written underneath (e.g.
`1 + 100.0% × 100`). You can change the hit time and miss penalty under *Timing and address* in the
sidebar.

**Evictions** = how many times a valid block was thrown out to make room. A miss into an empty line
is *not* an eviction.

---

# Part 2: The app

## 11. Tour of the screen

```
┌──────────────┬─────────────────────────────────────────────────────────────┐
│  SIDEBAR     │  [logo] Cache Heatmap Simulator                     [☀/☾]   │
│              │         Watch every access hit or miss.                     │
│ Cache A      │                                                             │
│ geometry     │  EXAMPLES: [Thrashing][✓ Matrix multiply][Fits in cache]... │
│ (size, block,│                                                             │
│ ways, policy,│  Tabs: Heatmap | Live | Step | Compare | How it works       │
│ write rules) │                                                             │
│              │  ┌─Hit rate─┐┌─Miss rate─┐┌──AMAT──┐┌─Evictions─┐          │
│ Timing and   │  └──────────┘└───────────┘└────────┘└───────────┘          │
│ address      │  WHAT HAPPENED: [finding] [finding] [finding]               │
│              │  ┌── Where did the accesses go? ──────────────────────┐     │
│ Workload     │  │  colour key | heatmap (row = set) | bar per set    │     │
│ (pattern)    │  │  (each set's bar is on the same row as the set)    │     │
│              │  └────────────────────────────────────────────────────┘     │
│              │  ┌── Hit rate over time ──────────────────────────────┐     │
└──────────────┴─────────────────────────────────────────────────────────────┘
```

**How it flows:** every time you change a setting, the app rebuilds the access trace, re-runs the
whole simulation and redraws everything. Results come straight back, with no "Run" button.

## 12. The sidebar settings

**Cache A geometry**

| Setting | Options | Meaning |
|---|---|---|
| Cache size | 64 B to 1 MB (powers of two) | total data the cache holds |
| Block size | 4 B to 256 B | bytes loaded per miss |
| Associativity | Direct-mapped, 2/4/8/16-way, Fully associative | ways per set |
| Replacement policy | LRU, FIFO, Random, PLRU, SRRIP | which line is evicted (hover the **?** for help) |
| On a write hit | Write-back / Write-through | section 8 |
| On a write miss | Write-allocate / No-write-allocate | section 8 |

**Timing and address** (collapsed by default, because beginners rarely need it)
- Address width (bits): 32 by default. Every address must fit in this many bits.
- Hit time and miss penalty (cycles): used only for AMAT.
- Random seed: makes the Random policy and random patterns repeatable.

**Workload**: the access pattern and its parameters (next section), plus:
- *Base address*: where the data starts in memory.
- *Fraction of writes*: randomly marks this share of accesses as stores, so you can see write
  policies in action.

Impossible settings are blocked with a clear message. Examples: 8-way with only 4 lines, or an
address width too narrow for the index and offset.

## 13. The access patterns (workloads)

A **trace** is simply a list of `(address, is_read_or_write)` pairs. The app can generate seven kinds:

| Pattern | What it does | What it teaches |
|---|---|---|
| **Sequential array walk** | element 0, 1, 2, … to the end, repeated *passes* times | spatial locality; with several passes, temporal locality if the array fits |
| **Strided access** | every *stride*-th element (step = stride × element size bytes) | big strides waste the block (no spatial locality); a stride equal to the cache size thrashes |
| **Random access** | uniformly random aligned addresses in a region | no locality at all; only a cache big enough to hold the whole region helps |
| **Matrix multiply** | naive C = A × B with loop order ijk, ikj or jki | loop order changes locality; matrices exactly 1 KB apart conflict; padding fixes that |
| **Matrix traversal** | visit an N×N row-major matrix by rows or by columns | rows = 75% hits, columns = 0% for 64×64 ints on 1 KB |
| **Loop over small working set** | loop over a small array many times | temporal locality; "fits" vs "doesn't fit" |
| **Custom trace file** | upload your own trace | real or hand-made traces (format below) |

### Matrix multiply loop orders

All three orders compute the same C = A × B. They only differ in the *order* in which memory is
touched. Matrices are stored **row-major** (one row after another), so walking along a row is
sequential and walking down a column jumps N elements every step.

- **ijk**: the inner loop walks a row of A (good) and a *column* of B (bad).
- **ikj**: the inner loop walks rows of B and C (good, cache friendly).
- **jki**: the inner loop walks *columns* of A and C (bad, cache unfriendly).

Measured with N = 16, 1 KB direct-mapped, 16 B blocks:

| Order | Hit rate | Conflict misses |
|---|---|---|
| ijk | 88.1% | 696 |
| **ikj** | **90.6%** | 861 |
| jki | 79.0% | 1,965 |
| ikj with 32 B padding between matrices | **96.7%** | **72** |

**Why padding helps.** Each 16×16 int matrix is exactly 1 KB, the same as the cache's wrap distance.
So A[i][j], B[i][j] and C[i][j] all land in the same set and evict each other. Adding 32 bytes of
padding shifts B and C to different sets, and the conflicts almost disappear.

### Custom trace format

One access per line. `#` starts a comment. Hex (`0x1f` or `1f`) and decimal both work.

```
0x1000        # read
R 0x1004      # read  (R / L / LOAD / READ)
W 0x2000      # write (W / S / STORE / WRITE)
0x2004 W      # the operation can also come after the address
1 2008        # Dinero style: 0 = read, 1 = write, 2 = instruction fetch
```

Bad lines are skipped with a warning. Traces are limited to 200,000 accesses. If no file is uploaded,
the built-in `samples/stride_conflict.trace` is used. It gives 0% on direct-mapped vs 75% on 4-way.

## 14. The five example scenarios, explained

The **Examples** buttons load a ready-made setup into both Cache A and Cache B, so each one tells a
story. Open the **Compare** tab after clicking to see A vs B side by side. All caches use 16 B blocks
and LRU unless stated.

**Knowing where you are:** the loaded example's button turns gold with a ✓. **Click it again to
deselect it**: the settings go back to the defaults the app opens with. If you change any setting after
loading an example, the highlight disappears (it is no longer exactly that example); clicking the button
loads it again.

| Example | Cache A | Cache B | Lesson |
|---|---|---|---|
| **Thrashing** | 1 KB direct-mapped: **0.0%** | 1 KB fully associative: **75.0%** | conflict misses |
| **Matrix multiply** | 1 KB direct-mapped: **90.6%** | 1 KB 4-way: **94.7%** | more ways remove conflicts |
| **Fits in cache** | 1 KB 4-way: **98.8%** | 256 B 4-way: **75.0%** | capacity misses |
| **LRU cliff** | 1 KB fully assoc., LRU: **0.0%** | same, Random: **60.8%** | replacement policy matters |
| **Random access** | 4 KB direct-mapped: **24.8%** | 16 KB direct-mapped: **94.9%** | only size helps random access |

### Thrashing, in detail
- Pattern: 64 accesses with a stride of 256 elements × 4 B = **1024 B**, repeated 4 times (256
  accesses in total).
- 1024 B is exactly the direct-mapped cache's wrap distance (64 sets × 16 B), so **every address maps
  to set 0**. The heatmap shows one bright (yellow) square at the top (set 0) and 63 grey, unused rows. That is the visual
  signature of thrashing.
- Cache A: pass 1 gives 64 compulsory misses. Passes 2–4 give 192 **conflict** misses. 255 evictions
  (the first miss filled an empty line).
- Cache B: fully associative, so all 64 blocks fit. 64 compulsory misses, then every access hits: 192
  / 256 = **75%**, with zero conflicts.

### Matrix multiply, in detail
- Direct-mapped: 192 compulsory, 120 capacity, **861 conflict**.
- 4-way: 192 compulsory, 471 capacity, **0 conflict**.
- The 4-way cache removed every conflict. Some of those accesses became capacity misses instead,
  because the data really is a bit bigger than the cache.

### Fits in cache, in detail
- A 512 B array of 4 B ints (128 elements) looped 20 times = 2,560 accesses, touching 32 blocks.
- 1 KB cache: only the 32 compulsory misses. 2528/2560 = **98.8%**.
- 256 B cache: the array doesn't fit, so each block is evicted before it is reused. Only spatial
  locality is left (1 miss + 3 hits per block): **75%**, with 608 capacity misses.

### LRU cliff: explained in section 7.

### Random access, in detail
- 20,000 random addresses in a 16 KB region (1,024 distinct blocks).
- 4 KB cache: mostly capacity misses (12,446), **24.8%**.
- 16 KB cache: the whole region fits. Only the 1,024 compulsory misses remain: **94.9%**.

### The default setup when the app opens
Strided access with 256 accesses, a stride of 16 elements (64 B steps) and 4 passes, on a 1 KB
direct-mapped cache. The result is **0% hits**:
- Each step (64 B) is bigger than a block (16 B), so there is no spatial locality.
- The 256 blocks touched (16 KB) are much bigger than the cache, so there is no temporal locality
  either.
- Only 16 of the 64 sets are ever used, because a 64 B step skips 3 sets each time.

## 15. Heatmap tab

### The 4 metric cards
- **Hit rate**: with a green bar and "x of N accesses".
- **Miss rate**: with a stacked bar showing the 3 C's split (blue = compulsory, gold = capacity, red
  = conflict) and their counts.
- **AMAT**: in cycles, with the calculation underneath.
- **Evictions**: plus write-backs (write-back) or memory writes (write-through).

### "Where did the accesses go?": the heatmap
- Each **square is one physical cache line**. Row = set number, column = way number (one row per set,
  as in the proposal).
- A fully associative cache has one set, so it shows as one row of ways and has no per-set bars.
- The colour shows how much activity that line had, in **5 clearly different bands**. A colour key
  above the chart gives the exact count range of each band (they are quarters of the busiest line):

  | Colour | Band | Example (busiest line = 100) |
  |---|---|---|
  | faint grey | **unused** | 0 |
  | indigo / purple | **low** | 1–25 |
  | magenta / pink | **medium** | 26–50 |
  | coral / orange | **high** | 51–75 |
  | yellow | **very high** | 76–100 |

  The same colours are used in light and dark mode. You choose what is counted with the toggle:
  - **Accesses** = hits in that line + blocks loaded into it
  - **Hits** = hits in that line
  - **Misses** = blocks loaded into that line because of a miss
  - **Evictions** = blocks thrown out of that line
- **Hover** any cell to see its exact value.
- Misses under no-write-allocate do not use any line, so they appear only in the bars.

### The per-set bars (right of the heatmap)
Each set's bar is on the same row as that set in the heatmap. It is a stacked bar showing **Hits** (green), **Compulsory** (blue), **Capacity**
(gold) and **Conflict** (red). So you can see *where* the misses are and *what kind* they are at the
same time.

### How to read patterns
| What you see | What it means |
|---|---|
| One yellow row, the rest grey | thrashing: many blocks fight for one set (conflict misses) |
| Every other row, or every 4th row, used | the stride skips sets; part of the cache is wasted |
| Even colour everywhere | accesses are spread well across the sets |
| Lots of red in the bars | conflict misses: try more ways, a different stride, or padding |
| Lots of gold in the bars | capacity misses: you need a bigger cache or loop blocking |

### "What happened" (findings)
Shown as cards right under the metric cards. Plain-language diagnosis produced by simple rules (function `insights` in `app.py`):
- **Hot set**: one set gets more than max(3/S, 10%) of all accesses. An even spread would be 1/S.
- **Unused sets**: "48 of 64 sets never used".
- **Conflict misses ≥ 30% of misses**: suggests more ways, a different stride or padding.
- **Capacity misses ≥ 30%**: suggests a bigger cache or loop blocking.
- **Compulsory ≥ 50%**: suggests larger blocks.
- **Hit rate ≥ 95%**: "Good locality".
- **A non-LRU, fully associative cache with conflict misses**: explains that these come from the
  policy.

### Hit rate over time
Two lines:
- **cumulative** hit rate (hits so far ÷ accesses so far), which shows the long-run trend;
- a faint **rolling** average over a window of about 1% of the trace (at least 8 accesses), which
  shows phases. For example, the first pass of a loop is all misses and later passes all hit.

### Access log
An expandable table of the first 5,000 accesses (step, address, R/W, tag, set, way, hit/miss, miss
type, eviction). **Download trace** saves the current workload as a trace file you can upload later.

## 16. Live simulation and Step-by-step tabs

### Live simulation tab (watch the cache work)

Press **Play** and the trace is sent through the cache one access at a time, as an animation:

1. **CPU** (left) issues the access, for example `LOAD 0x00000400`, and the address splits into its
   **tag / index / offset** bits.
2. The **index selects a set**: that row of the **Cache** (middle) lights up, and every line in it is
   compared with the tag.
3. **Hit**: the matching line glows and pulses green, Main memory says it is *not needed*, and the
   **block itself (e.g. `0x40 → CPU`) flies from the cache line to the CPU**, which lights up green.
   A store hit instead sends a `store → block` chip from the CPU into the line.
4. **Miss**: the set flashes red, with the miss type (compulsory / capacity / conflict). Then:
   - If the set is full, the replacement policy picks a victim. A **dirty** victim flies back to
     **Main memory** (right) as a red "write-back" chip; a clean one simply fades out.
   - The requested **block flies from memory into the cache line**, then the data goes on to the CPU.
   - Stores also show the write policy: write-back marks the line **D** (dirty); write-through sends a
     "write" chip to memory; no-write-allocate sends the store straight to memory and leaves the cache
     unchanged.
5. A narration list explains every step in plain words. The running totals, the "heatmap so far" (one
   row per set, one column per way, same colour bands as the Heatmap tab; the last used set is
   outlined) and the colored strip of recent accesses update live.

**Controls**: Play/Pause (space), Step (→), Back (←), Reset, a scrubber to jump anywhere, and speeds
½× to 4× (animated), plus **Fast** and **Turbo**, which skip the motion to show patterns emerging.

**Why you can trust it**: the animation replays the engine's own results (which way was hit or filled,
which block was evicted, whether it was dirty), so it always matches the simulator. Its final totals
were checked against the engine. It shows the first 5,000 accesses of a trace.

### Step-by-step tab

This tab is for *learning one access at a time, at your own pace*. It uses **the same animated view**
as the Live simulation tab (CPU, Cache, Main memory, narration, running totals, heatmap so far and the
recent-accesses strip), but there is no Play button: **you** choose each access.

- **Type an address** (hex like `0x1A2B`, or decimal), choose **Read** or **Write**, and press
  **Access** (or just press Enter). The access is simulated by the engine and then animated:
  split → select set → compare tags → hit, or miss → evict → fetch block.
- **Next from trace** takes the next access from the current workload (hovering the button shows
  which access number it is).
- **Reset** empties the cache and starts the workload from the beginning.
- The cache keeps its contents between accesses, so you can build up a set yourself and watch the
  next access hit or evict. Example (default 1 KB direct-mapped cache): `0x12345678` is a compulsory
  miss into set 39; `0x12345A78` has the same index but a different tag, so it evicts the first block.

If you change any setting, the step cache resets automatically, and a small message tells you so.

## 17. Compare tab

- **Cache B settings**: a second full set of cache options. The workload and timing are shared with
  Cache A, so the comparison is fair: **same trace, two designs**.
- **Winner banner**, for example: "Cache B performs better: 94.7% vs 90.6% hit rate, AMAT 6.3 vs
  10.4 cycles (1.65× faster). Conflict misses: 0 vs 861."
- **Two rows of metric cards**. Cache B's row shows coloured **change vs A** badges. Green means
  better, and "better" is direction-aware: for hit rate, higher is good; for misses and AMAT, lower
  is good.
- **Side-by-side heatmaps**, with a **Same color scale** toggle. When it is on, both heatmaps use the
  same maximum (and one shared colour key), so equal colours mean equal counts and the comparison is
  honest. When it is off, each
  heatmap uses its own range, which makes detail visible inside each.
- **Hit rate over time** for both caches on one chart (gold = A, blue = B).

## 18. How it works tab, theme toggle and sidebar

- **How it works** is a built-in explanation page. It contains:
  - the address split of `0x12345678` using *your current* Cache A settings, with the formulas;
  - the lookup algorithm;
  - the 3 C's cards;
  - how to read the heatmap;
  - AMAT and write policies.
- **Sun/moon button** (top right): switches between the dark theme (default) and a light theme. The
  switch is instant, and the charts are recoloured in place.
- **Sidebar auto-hide**: scrolling the main page collapses the sidebar to give the charts more room.
  The **»** button at the top left brings it back.

---

# Part 3: The code

## 19. Files and folders

| Path | What it contains |
|---|---|
| `cache_sim/core.py` | The **simulation engine**: `CacheConfig`, `Cache`, replacement and write policies, 3C classification, heatmap counters. **No UI code.** |
| `cache_sim/traces.py` | Access-pattern generators and the trace file parser |
| `cache_sim/__init__.py` | Makes `cache_sim` a package and exports its public names |
| `app.py` | The Streamlit user interface: sidebar, examples, the four tabs, charts |
| `ui_style.py` | Visual design: CSS, dark and light colour palettes, icons, logo, theme toggle script |
| `.streamlit/config.toml` | Streamlit theme settings (dark and light colours, fonts) |
| `tests/test_cache.py` | 22 automated tests checked against hand calculations |
| `samples/stride_conflict.trace` | An example trace file |
| `requirements.txt` | Libraries: streamlit, plotly, pandas, numpy, pytest |

**Libraries and why we used them**
- **Streamlit**: turns a Python script into a web app without writing HTML or JavaScript by hand.
- **Plotly**: interactive charts (hover, zoom); draws the heatmap and the line chart.
- **NumPy**: fast arrays for the heatmap counters and the rolling average.
- **pandas**: the access log table.
- **pytest**: runs the tests.

**Run it:** `streamlit run app.py` (inside the virtual environment). **Test it:** `python -m pytest -v`.

### Why the engine is separate from the UI
This is a classic design principle called *separation of concerns*:
- The engine can be **tested** without a browser.
- It can be **reused** from plain Python (see the README).
- The UI can change completely without touching the simulation logic. That's exactly what happened
  during the redesigns.

## 20. The simulation engine (`cache_sim/core.py`)

### `CacheConfig` (a frozen dataclass)
Holds all the parameters: `cache_size`, `block_size`, `associativity` (0 = fully associative),
`replacement`, `write_back`, `write_allocate`, `address_bits`, `hit_time`, `miss_penalty` and `seed`.

- **Frozen** means it cannot be changed after it's created. That makes it safe to use as a cache key
  in Streamlit.
- `__post_init__` **validates** the values: everything must be a power of two, there can't be more
  ways than lines, the address must be wide enough, and so on.
- It **derives** the geometry: `num_lines`, `ways`, `num_sets`, `offset_bits`, `index_bits`,
  `tag_bits` and `kind`.
- `split(addr)` returns `(tag, index, offset)`; `block_address(tag, index)` rebuilds the block's
  first address.

### `Line`
One cache line: `valid`, `tag`, `dirty`, `inserted` (for FIFO), `last_used` (for LRU) and `rrpv`
(for SRRIP). It uses `__slots__` to save memory, because there can be thousands of lines.

### `Cache`
- `sets`: a list of sets, each a list of `Line`s. This is the actual cache.
- `_plru`: the PLRU tree bits for each set. `_rng`: the seeded random generator.
- `clock`: counts accesses; used as the "time" for LRU and FIFO.
- `_seen` (a set) and `_shadow` (an OrderedDict): for the 3 C's.
- `stats`: a `Stats` object holding every counter.
- **Heatmap arrays** (sets × ways, NumPy): `way_accesses`, `way_hits`, `way_fills` and
  `way_evictions`.
- **Per-set arrays**: `set_accesses`, `set_hits`, `set_misses`, `set_evictions` and `set_miss_types`.
- `hit_flags`: one byte per access (1 = hit), used for the hit-rate-over-time chart.
- `log`: the first N `AccessResult`s, used for the table.

**Key methods**
- `access(addr, is_write)`: the algorithm in section 6. Returns an `AccessResult` describing
  everything that happened: hit, way, miss type, evicted block, dirty write-back, memory write.
- `_find(lines, tag)`: the tag comparison.
- `_victim(index)`: an empty line first, otherwise the replacement policy.
- `_touch(index, way, filled)`: updates `last_used`, the PLRU bits or the SRRIP counter.
- `_write_data(line, res)`: write-back marks the line dirty; write-through counts a memory write.
- `amat`, `heatmap(metric)` and `snapshot()` (the current contents, used by the step tab grid).

`simulate(config, trace)` is a convenience function: it creates a `Cache` and runs the whole trace.

**Complexity:** each access is O(ways), for the tag comparison and victim search. For fully
associative caches with many lines this is slower, which is one reason traces are capped at 200,000
accesses.

## 21. Trace generators and parser (`cache_sim/traces.py`)

- Each generator returns a list of `(address, is_write)` tuples: `sequential`, `strided`,
  `random_access`, `working_set_loop`, `matrix_traversal` and `matrix_multiply`.
- `_with_writes` marks a random fraction of accesses as writes, using a seed so the result is
  repeatable.
- Matrix layout: A starts at `base`, B right after A, and C right after B (plus the optional `gap`
  padding).
- Trace lengths: matrix multiply ijk = 2N³ + N²; ikj and jki = 3N³ + N². These are checked in the
  tests.
- `parse_number` accepts `0x1f`, bare hex like `7ffc`, `0b101` and decimal.
- `parse_trace(text)` returns `(trace, warnings)`. It skips bad lines with a warning instead of
  crashing (this is error tolerance, an HCI principle).
- `to_text(trace)` writes a trace back out. Used by the Download button.

## 22. How Streamlit runs the app (`app.py`)

Understanding Streamlit's model explains most of the code.

1. **The whole script re-runs from top to bottom on every interaction.** Change a slider, and Streamlit
   runs `app.py` again with the new value.
2. **`st.session_state`** is a dictionary that survives between reruns. Every widget has a `key`, and
   its value lives in session state. The `DEFAULTS` dictionary fills in the starting values.
   Clicking an **Example** button calls `apply_scenario`, which simply writes new values into session
   state. On the rerun, all the widgets show them.
3. **`@st.cache_data`** remembers the results of slow functions:
   - `build_trace(...)`: the trace is rebuilt only when the pattern settings change.
   - `run_sim(...)`: the simulation re-runs only when the cache config or the trace changes.

   Switching tabs or themes therefore does not re-simulate. (A parameter named with a leading
   underscore, like `_trace`, is not hashed. A small `trace_key` is hashed instead, because hashing
   200,000 tuples would be slow.)
4. **Callbacks** (`on_click=`) run *before* the rerun. The step buttons use them to advance the step
   cache, which is itself kept in session state.
5. **Tabs** are just containers; all four are built on every run.

**Main flow of `app.py`**
```
set up page and styles
read sidebar widgets -> CacheConfig A           (config_widgets)
read workload widgets -> trace_key              (pattern_widgets)
trace = build_trace(...)                        (cached)
cache_a = run_sim(config A, trace)              (cached)
header + example buttons
Heatmap tab:  cards, findings, heatmap_figure (heatmap + bars), hit_rate_figure, log
Step tab:     step cache in session_state, verdict, split, flow, grid
Compare tab:  config B -> cache_b = run_sim(...), banner, cards, two heatmaps, chart
Help tab
sidebar auto-hide script
```

**Chart functions**
- `heatmap_figure(cache, metric, ...)`: a Plotly `Heatmap` (sets × ways) plus stacked `Bar`s per set,
  side by side via `make_subplots`, with a shared set axis.
- `hit_rate_figure(runs)`: cumulative and rolling lines. The rolling line uses `np.convolve`. The data
  is down-sampled to at most about 1,500 points so the chart stays fast.

## 23. Styling and themes (`ui_style.py`, `config.toml`)

- `config.toml` defines **two Streamlit themes**:
  - `[theme.dark]`: "espresso" brown with amber-gold, the default.
  - `[theme.light]`: "alabaster" cream with darker gold.
  - Fonts: Plus Jakarta Sans (text), Playfair Display (headings) and JetBrains Mono (numbers).
- `ui_style.py`:
  - **CSS** with design tokens (CSS variables such as `--card`, `--text`, `--gold`, `--hit`). The
    light theme just redefines the same variables, so one stylesheet serves both themes.
  - **Palettes**: the same colour roles (Hits, Compulsory, Capacity, Conflict, Cache A, Cache B) in a
    dark and a light version. The light colours are darker so they stay readable on cream.
  - The heatmap colour scales, the line icons (SVG) and the logo (a 3×3 grid of "cache lines" with one
    hot line).
- **The theme toggle**: clicking the sun/moon button runs a small browser script that, in the same
  instant:
  1. switches the CSS variables;
  2. switches Streamlit's own theme;
  3. recolours the Plotly charts in place with `Plotly.restyle`.

  Python is also told about the change, so future redraws use the right palette.

## 24. Testing (`tests/test_cache.py`)

There are **22 tests**, and **every expected value was worked out by hand first**. What they check:

| Area | Tests |
|---|---|
| Geometry and address split | direct-mapped, 4-way and fully associative bit counts; the `0x12345678` split; invalid configs rejected |
| 3 C's | ping-pong = all conflict; 2-way removes the conflict; fully associative capacity misses; compulsory counts unique blocks |
| Replacement | LRU vs FIFO (A B A C A); LRU eviction details; tree PLRU victims; SRRIP victim; Random repeatable with a seed |
| Write policies | write-back + allocate (a dirty write-back); write-through + no-allocate (memory writes, the shadow rule); write-through never dirty |
| Bookkeeping | AMAT = 51 for a known case; counters consistent (hits + misses = accesses, 3C sum = misses, heatmap sums match); stride thrashing all in set 0 |
| Traces | the parser accepts every format and warns on bad lines; round-trip write/read; matrix multiply lengths |

Run them with `python -m pytest -v`. All 22 pass. The UI was additionally checked by running it
automatically (Streamlit's AppTest) and by screenshots in a real browser.

---

# Part 4: HCI and computer graphics

This is a CS-337 HCI & Computer Graphics project, so expect questions on *design*, not only on caches.

## 25. HCI principles used

| Principle | Where you can see it in the app |
|---|---|
| **Overview first, zoom and filter, details on demand** (Shneiderman's mantra) | The heatmap gives the overview. The metric toggle filters. Hovering a cell, the access log and the Step-by-step tab give details. |
| **Immediate feedback** (Norman) | No "Run" button; every change re-simulates and redraws at once. Step-by-step animates each access you type, with HIT/MISS and the reason. |
| **Visibility of system state** | The highlighted example button (which example is loaded), the address split, the animated cache contents, the running totals, and toasts like "Settings changed – the step cache was reset". |
| **Recognition rather than recall** | The Example buttons load meaningful setups, so users don't have to remember good parameter combinations. Policy help is shown on hover. |
| **Progressive disclosure** | Rarely used options (timing, address width, Cache B settings, the access log) are inside expanders. Beginners see only what they need. |
| **Error prevention and tolerance** | Sliders only offer valid powers of two. Invalid combinations show a clear message instead of crashing. Bad trace lines are skipped with a warning. |
| **Consistency** | The same colour always means the same thing: green = hit, blue = compulsory, gold = capacity, red = conflict. This holds in the cards, bars, heatmap, step view and help. |
| **Match with the real world / plain language** | The "What happened" findings turn numbers into sentences ("Conflict misses are 72% of misses. More ways, a different stride or padding would help"). |
| **Minimalist design** | We removed decorative text, duplicate boxes and Streamlit's default menu bar. The sidebar hides itself when scrolling to give space to the content. |
| **User control and freedom** | Reset in step mode, light/dark choice, the Same color scale toggle, and the ability to change any parameter at any time. |
| **Learnability** | Step-by-step mode plus the How it works tab let a novice build understanding gradually. |
| **Accessibility** | Readable contrast in both themes. Values are written as numbers, not shown by colour alone. The light theme uses darker hues for contrast. |

**Who is the user?** Computer architecture students and teachers. The design goal was to *explain*
cache behaviour, not just measure it.

**How would we evaluate it?** Possible methods include:
- a usability test with a few classmates (task: "find out why this configuration misses"), measuring
  completion time and errors;
- the System Usability Scale (SUS) questionnaire;
- a before/after quiz on the 3 C's.

## 26. Visualisation and graphics decisions

- **Why a heatmap?** The cache *is* a 2-D grid (sets × ways), so a grid of coloured cells maps the
  hardware structure directly onto the screen. Patterns like "one hot row" jump out pre-attentively,
  meaning the eye notices them before reading any number.
- **Colour mapping (a transfer function from value to colour).** The heatmap uses a **stepped
  (binned) colour scale**: the counts are split into 4 equal bands (low, medium, high, very high),
  each with a clearly different hue (indigo → magenta → coral → yellow, getting warmer and brighter),
  plus faint grey for 0. Distinct bands are easier to read and name than a smooth gradient, and the
  colour key gives each band's exact range. Zero has its own colour, so "never used" and "used a
  little" can be told apart. Hovering still gives the exact number.
- **Categorical colours for the 3 C's.** Four clearly different hues (green, blue, gold, red), chosen
  to be distinguishable and kept identical everywhere.
- **Theme-aware colours.** Dark mode uses bright colours on dark brown; light mode uses darker
  versions of the same hues on cream. The hue stays the same, so the meaning stays the same.
- **Linked views.** The heatmap (per line) and the stacked bars (per set) share the same set axis, so
  each row of the heatmap lines up with its bar on the right.
- **Same-scale comparison.** In Compare, a shared colour maximum avoids a classic visualisation
  mistake: two charts with different scales that look similar but mean different things.
- **Rendering.** Plotly draws the charts in the browser and supports hover tooltips. Long traces are
  down-sampled to about 1,500 points per line so drawing stays fast.
- **Typography.** A serif display font for titles (character), a clean sans-serif for text
  (readability) and a monospace font for numbers and addresses (digits align, which suits hex
  values).

---

# Part 5: Viva preparation

## 27. Limits and honest scope

Say these confidently. Knowing your limits shows understanding.

- **One cache level** only: there is no L2/L3 hierarchy and no multi-core coherence.
- **No timing model** for pipelines, out-of-order execution or prefetching. AMAT is the simple formula
  `hit time + miss rate × miss penalty`.
- **Address traces, not real programs**: we generate or load traces; we do not instrument running
  programs.
- Only addresses are tracked, **not data values**.
- The 3C classification follows the standard textbook (Hill's) definition, using an LRU shadow cache.
  With non-LRU policies, "conflict" partly reflects the policy (and the app says so).
- Traces are limited to 200,000 accesses so the app stays responsive.

**Possible future work:**
- a multi-level hierarchy (L1 + L2);
- prefetching (next-line);
- victim caches;
- an animated replay of the heatmap over time;
- importing real traces from tools like Valgrind or Pin;
- energy estimates.

## 28. A 5-minute demo script

1. **(30 s) Introduce:** "Our app simulates a CPU cache and shows where accesses land and why misses
   happen."
2. **(60 s) Thrashing:** click *Thrashing*, open **Live simulation** and press Play: every block lands in set 0 and
   evicts the previous one.
   - The hit rate is 0% and the heatmap has one bright cell in set 0.
   - Explain: a 1 KB stride equals the cache's wrap distance, so every address has the same index bits.
   - The bars are red, meaning conflict misses.
3. **(45 s) Fix it:** open *Compare*. Cache B is fully associative and gets 75%, with zero conflict
   misses. "Same data, same size; only the placement rule changed."
4. **(60 s) Step-by-step:**
   - Press *Next from trace* a few times and narrate the animation: address split, set selected,
     tag compare, HIT/MISS with its type, block flying in from memory.
   - Type an address yourself, such as `0x400`: same set as `0x0`, different tag, so it evicts it.
5. **(45 s) Matrix multiply:** direct-mapped 90.6% vs 4-way 94.7%. Conflicts drop from 861 to 0.
   Mention padding (96.7%).
6. **(30 s) LRU cliff:** LRU 0% vs Random 60.8%. "LRU is not always best."
7. **(30 s) Wrap up:** mention the 22 hand-checked tests, the light/dark theme and the HCI principles
   (feedback, consistency, progressive disclosure).

## 29. Likely viva questions with answers

### Cache basics

**Q: What is a cache and why do we need it?**
A small, fast memory that holds copies of recently used data close to the CPU. Main memory is about
100× slower than the processor, so without a cache the CPU would mostly wait.

**Q: What are temporal and spatial locality?**
Temporal: recently used data is likely to be used again soon. Spatial: data near recently used data is
likely to be used soon. Caches exploit the first by keeping data, and the second by loading whole
blocks.

**Q: What is the difference between a block and a line?**
A block is a chunk of memory of block-size bytes. A line is the slot in the cache that holds one block,
plus its tag, valid bit and dirty bit.

**Q: Explain direct-mapped, set-associative and fully associative.**
Direct-mapped: each block can go in exactly one line. N-way: each block maps to one set and can use any
of its N lines. Fully associative: any block can go anywhere (a single set).

**Q: How do you calculate the number of sets?**
Lines = cache size ÷ block size; sets = lines ÷ ways. Example: 1 KB / 16 B = 64 lines; 4-way gives 16
sets.

**Q: Split the address 0x12345678 for a 1 KB direct-mapped cache with 16 B blocks.**
Offset = 4 bits, index = 6 bits, tag = 22 bits. Offset = 8, index = 39, tag = 0x48D15.

**Q: Why does a cache need a tag?**
Many blocks share the same index. The tag stores the rest of the address so the cache knows which of
them is in the line.

**Q: What is the valid bit?**
It marks whether the line holds real data. At start-up all lines are invalid. An invalid line is always
filled before anything is evicted.

**Q: Why must sizes be powers of two?**
So the index and offset can be extracted with simple bit masks and shifts, which is exactly what
hardware does (and what our `split` does).

### Policies

**Q: Explain LRU, FIFO and Random.**
LRU evicts the line used longest ago. FIFO evicts the line loaded earliest, regardless of use. Random
picks any line. Our Random is seeded, so the results repeat.

**Q: Is LRU always the best?**
No. In a loop slightly bigger than the cache, LRU always evicts the block needed next. Our *LRU cliff*
example shows LRU at 0% and Random at 60.8%. The theoretical optimum (Belady's OPT) needs knowledge of
the future.

**Q: What is pseudo-LRU and why use it?**
True LRU needs a full ordering of the ways, which is expensive in hardware. Tree PLRU uses W−1 bits per
set in a binary tree that points toward the "older" half. It's cheap and close to LRU.

**Q: What is SRRIP?**
Each line has a 2-bit re-reference prediction. New blocks enter at 2, hits set it to 0, and the victim
is a line at 3 (if there isn't one, every line ages by 1). This protects reused lines from one-time
scans.

**Q: Write-back vs write-through?**
Write-back updates only the cache and marks the line dirty; memory is updated when the line is evicted.
Write-through updates memory on every write. Write-back has less traffic; write-through keeps memory
always up to date.

**Q: Write-allocate vs no-write-allocate?**
On a write miss, write-allocate loads the block and then writes into it. No-write-allocate writes
straight to memory and leaves the cache unchanged.

**Q: What is a dirty bit?**
It marks a line that was changed in the cache but not yet in memory (write-back). A dirty line must be
written back when evicted.

### The 3 C's and the shadow cache

**Q: What are the 3 C's?**
- Compulsory: the first-ever access to a block.
- Capacity: the working set is bigger than the cache.
- Conflict: too many blocks map to one set, even though there is room elsewhere.

**Q: How does your simulator classify misses?**
A "seen" set detects compulsory misses. A fully associative LRU shadow cache of the same size sees
every access. If it also misses, the miss is capacity; if it hits, the real cache's miss was a conflict.

**Q: Why fully associative and LRU for the shadow cache?**
Fully associative removes conflicts by definition, so whatever it misses is due to size alone. LRU is
the standard reference in the textbook definition.

**Q: How do you reduce each type of miss?**
- Compulsory: larger blocks (or prefetching).
- Capacity: a bigger cache, or restructuring the code (loop blocking/tiling).
- Conflict: more associativity, changing the stride, or padding data structures.

**Q: Can a fully associative cache have conflict misses in your app?**
Only with a non-LRU policy. The shadow cache is LRU, so if FIFO or Random evicts a block that LRU would
have kept, it is counted as conflict. The "What happened" findings explain this.

**Q: Why are there no conflict misses in the Random-access example even with a direct-mapped cache of
16 KB?**
Because 16 KB holds the whole 16 KB region. Once each block is loaded it stays, so only the 1,024
compulsory misses remain.

### Metrics

**Q: What is AMAT?**
Average Memory Access Time = hit time + miss rate × miss penalty. With 1 cycle, 10% and 100 cycles:
1 + 0.1 × 100 = 11 cycles.

**Q: Why might hit rate alone be misleading?**
Because the miss penalty is huge. Going from 90% to 95% hits nearly halves AMAT (11 to 6 cycles).

**Q: What is an eviction? Is every miss an eviction?**
Removing a valid block to make room. No: a miss into an empty line is not an eviction. In Thrashing,
256 misses cause 255 evictions.

### The app and the code

**Q: Why Python and Streamlit?**
Python is quick to develop and easy to test. Streamlit gives an interactive web UI from Python, so we
could focus on the simulator and the visual design instead of front-end plumbing. Plotly gives
interactive charts with hover.

**Q: How is the code organised?**
The engine (`cache_sim`) has no UI code; the UI (`app.py`) only reads settings, calls the engine and
draws. This separation of concerns makes the engine testable and reusable.

**Q: How do you know your simulator is correct?**
22 automated tests whose expected values were calculated by hand: address splits, LRU vs FIFO
sequences, PLRU/SRRIP victims, write-policy counters, AMAT, consistency checks (e.g. hits + misses =
accesses and the 3 C's sum to misses), and a thrashing trace.

**Q: What does the heatmap show exactly?**
Each cell is one physical cache line (row = set, column = way). The colour is that line's count of
accesses, hits, misses (fills) or evictions, chosen with the toggle.

**Q: Why do the heatmap "misses" not equal the total misses sometimes?**
Under no-write-allocate, write misses don't use any line, so they only appear in the per-set bars and
the totals.

**Q: How does the app stay fast?**
`st.cache_data` caches the trace and the simulation results, so redraws and tab switches don't
re-simulate. The log keeps only 5,000 entries. The line charts are down-sampled. Traces are capped at
200,000 accesses.

**Q: What happens when I click an Example button?**
Its callback writes a set of values into `st.session_state`. Streamlit reruns the script, the widgets
pick up the new values, and the simulation runs on the new setup.

**Q: Why is CacheConfig frozen?**
So it can't be modified by accident and can be safely hashed and used as a cache key.

**Q: Why use an OrderedDict for the shadow cache?**
It keeps insertion order. `move_to_end` marks a block as most recently used, and `popitem(last=False)`
removes the least recently used one. Both are O(1).

**Q: What is the time complexity of one access?**
O(ways) for the tag search and victim choice. The shadow cache update is O(1).

### HCI and graphics

**Q: Which HCI principles did you apply?**
- Immediate feedback (no Run button).
- Overview first, details on demand (heatmap, then hover, then step mode).
- Consistency (one colour per meaning).
- Progressive disclosure (expanders).
- Recognition over recall (example buttons).
- Error prevention (only valid sizes, clear messages).
- Minimalism.

**Q: Why these colours?**
For the heatmap, 4 stepped bands with clearly different hues (indigo, magenta, coral, yellow =
low → very high) plus grey for zero, with a key giving each band's range. Four distinct
categorical hues for hit and the 3 C's, identical across every view. In light mode the same hues are
darker for contrast.

**Q: Why did you add a light mode?**
User preference and accessibility. Some users find dark backgrounds tiring, and light mode works better
on projectors and printouts. The meaning of each colour is kept the same in both.

**Q: Why does the sidebar hide when scrolling?**
To give the charts more space while reading results (minimalism, focus on content). The » button
brings it back, so the user keeps control.

**Q: How would you evaluate the usability?**
Task-based usability tests with students (time and errors on tasks like "find why this config
misses"), a SUS questionnaire, and a pre/post quiz on cache concepts.

## 30. Practice problems

Try these on paper, then check them in the app (Step-by-step tab, or set the parameters and look at the
cards).

1. A 2 KB cache with 32 B blocks, 2-way, 32-bit addresses. How many lines, sets, and offset/index/tag
   bits?
   *Answer: 64 lines, 32 sets, offset 5, index 5, tag 22.*
2. For a 1 KB direct-mapped cache with 16 B blocks, which set does address `0x400` go to? And `0x410`?
   *Answer: 0x400 is set 0 (1024 B is a whole number of wraps); 0x410 is set 1.*
3. Trace `A B C A B C` (different blocks) on a 2-line fully associative LRU cache. Hits? Miss types?
   *Answer: 0 hits; 3 compulsory, then 3 capacity.*
4. Hit time 2 cycles, miss penalty 80 cycles, hit rate 95%. AMAT?
   *Answer: 2 + 0.05 × 80 = 6 cycles.*
5. Why does walking a 64×64 int matrix by columns give 0% on a 1 KB cache with 16 B blocks, but 75% by
   rows?
   *Answer: by rows, each block serves 4 consecutive ints (1 miss + 3 hits). By columns, each step
   jumps 256 B = 16 blocks, so the 64 accesses of one column land in only 4 sets (0, 16, 32, 48) and
   keep evicting each other. The next column needs the same blocks (the next int in each), but they
   are gone. A fully associative 1 KB cache could hold all 64 blocks, so these are **conflict** misses
   (3,072 of them, plus 1,024 compulsory).*
6. In the default Thrashing setup, what single change to Cache A gets the hit rate to 75%?
   *Answer: make it fully associative. The stride sends all 64 blocks to one set, and only a fully
   associative cache lets that one set hold all 64 of them.*

## 31. Formula cheat sheet

```
lines        = cache_size / block_size
sets         = lines / ways                (direct-mapped: ways = 1; fully associative: sets = 1)
offset_bits  = log2(block_size)
index_bits   = log2(sets)
tag_bits     = address_bits - index_bits - offset_bits

offset = addr & (block_size - 1)
index  = (addr >> offset_bits) & (sets - 1)
tag    = addr >> (offset_bits + index_bits)

wrap distance (direct-mapped) = sets x block_size   -> addresses this far apart share a set

hit rate  = hits / accesses
miss rate = misses / accesses = 1 - hit rate
AMAT      = hit_time + miss_rate x miss_penalty

misses    = compulsory + capacity + conflict
compulsory: block never seen | capacity: shadow FA-LRU also misses | conflict: shadow hits
```

## 32. Glossary

| Term | Meaning |
|---|---|
| **Access** | One read (load) or write (store) to a memory address |
| **Address width** | Number of bits in an address (32 by default) |
| **AMAT** | Average Memory Access Time = hit time + miss rate × miss penalty |
| **Associativity / ways** | Number of lines in each set |
| **Block** | A fixed-size chunk of memory moved as one unit |
| **Block address** | The address of a block's first byte |
| **Capacity miss** | A miss that even a fully associative cache of the same size would have |
| **Compulsory (cold) miss** | The first-ever access to a block |
| **Conflict miss** | A miss caused only by too many blocks mapping to one set |
| **Dirty bit** | Marks a line modified in the cache but not yet in memory |
| **Direct-mapped** | 1 way per set; each block has exactly one possible line |
| **Eviction** | Removing a valid block to make room for a new one |
| **FIFO** | Evict the block loaded earliest |
| **Fully associative** | One set; any block can go in any line |
| **Heatmap** | A grid of cells coloured by value; here, sets × ways |
| **Hit / miss** | Data found / not found in the cache |
| **Index** | Address bits that choose the set |
| **Line** | One cache slot holding a block, its tag, valid bit and dirty bit |
| **LRU** | Evict the block used longest ago |
| **Miss penalty** | Extra time to fetch from memory on a miss |
| **No-write-allocate** | On a write miss, write to memory without loading the block |
| **Offset** | Address bits that choose the byte inside a block |
| **PLRU** | Tree pseudo-LRU, a cheap hardware approximation of LRU |
| **Row-major** | A matrix stored one row after another in memory |
| **Seed** | Starting value for the random generator, so results repeat |
| **Set** | A group of lines; a block maps to exactly one set |
| **Shadow cache** | The imaginary fully associative LRU cache used to classify misses |
| **SRRIP** | A replacement policy using 2-bit re-reference predictions |
| **Stride** | The distance between consecutive accesses |
| **Tag** | High address bits stored in a line to identify its block |
| **Thrashing** | Blocks repeatedly evicting each other from the same set |
| **Trace** | A list of memory accesses (address and read/write) |
| **Valid bit** | Marks whether a line contains real data |
| **Working set** | The data a program actively uses during a period |
| **Write-allocate** | On a write miss, load the block into the cache first |
| **Write-back** | Update memory only when a dirty line is evicted |
| **Write-through** | Update memory on every write |

---

*Tip for the viva: when you're unsure, go back to the address split and the shadow cache. Almost
every question about this project connects to one of those two ideas.*
