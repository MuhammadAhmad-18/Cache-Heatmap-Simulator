"""Cache Heatmap Simulator - Streamlit user interface.

Run with:  streamlit run app.py
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import astuple
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

import importlib

import ui_style
from cache_sim import REPLACEMENT_POLICIES, Cache, CacheConfig, format_bytes, traces

importlib.reload(ui_style)   # pick up style edits without restarting the server
from ui_style import CSS, CV, CV_SERIES, LIGHT_CSS, PLOTLY_CONFIG, icon, logo, palette, theme_sync_js  # noqa: E402

st.set_page_config(page_title="Cache Heatmap Simulator", page_icon="▦", layout="wide",
                   initial_sidebar_state="expanded")

# --------------------------------------------------------------------------- #
# Constants
# --------------------------------------------------------------------------- #
MAX_ACCESSES = 200_000
SIZES = [2**i for i in range(6, 21)]                  # 64 B .. 1 MB
WS_SIZES = sorted({s for b in SIZES for s in (b, b * 5 // 4, b * 3 // 2)})
BLOCKS = [4, 8, 16, 32, 64, 128, 256]
ELEMS = [1, 2, 4, 8, 16]
ASSOC = {"Direct-mapped": 1, "2-way": 2, "4-way": 4, "8-way": 8, "16-way": 16, "Fully associative": 0}
POLICY_HELP = {
    "LRU": "Least Recently Used - evict the line unused for the longest time.",
    "FIFO": "First In First Out - evict the line that was loaded first.",
    "Random": "Evict a random line (seeded, so runs are repeatable).",
    "PLRU": "Tree pseudo-LRU - cheap hardware approximation of LRU.",
    "SRRIP": "Static RRIP - 2-bit re-reference prediction, resists scans.",
}
METRICS = {"Accesses": "accesses", "Hits": "hits", "Misses": "misses", "Evictions": "evictions"}
PATTERNS = ["Sequential array walk", "Strided access", "Random access", "Matrix multiply",
            "Matrix traversal (row vs. column)", "Loop over small working set", "Custom trace file"]
SAMPLE_TRACE = Path(__file__).parent / "samples" / "stride_conflict.trace"

# Default value of every widget (widgets read their value from session state).
DEFAULTS = {
    "addr_bits": 32, "hit_time": 1.0, "miss_pen": 100.0, "seed": 42,
    "a_size": 1024, "a_block": 16, "a_assoc": "Direct-mapped", "a_policy": "LRU",
    "a_wb": "Write-back", "a_wa": "Write-allocate",
    "b_size": 1024, "b_block": 16, "b_assoc": "4-way", "b_policy": "LRU",
    "b_wb": "Write-back", "b_wa": "Write-allocate",
    "pattern": "Strided access",
    "seq_n": 2048, "seq_elem": 4, "seq_passes": 2,
    "str_n": 256, "str_stride": 16, "str_elem": 4, "str_passes": 4,
    "rnd_n": 20000, "rnd_region": 16384, "rnd_align": 4,
    "mm_n": 16, "mm_elem": 4, "mm_order": "ikj", "mm_gap": 0,
    "mt_n": 64, "mt_elem": 4, "mt_order": "row",
    "ws_size": 512, "ws_elem": 4, "ws_iters": 20,
    "base": "0x0", "wr": 0.0,
    "metric_a": "Accesses", "metric_cmp": "Accesses", "same_scale": True,
    "step_addr": "0x0", "step_op": "Read",
}

_BASE = {"a_wb": "Write-back", "a_wa": "Write-allocate", "b_wb": "Write-back", "b_wa": "Write-allocate",
         "base": "0x0", "wr": 0.0, "a_block": 16, "b_block": 16}
SCENARIOS = {
    "Thrashing": dict(
        icon=":material/warning:",
        desc="Stride equal to the cache size: every access lands in set 0 while the rest of the cache sits empty.",
        state={**_BASE, "pattern": "Strided access", "str_n": 64, "str_stride": 256, "str_elem": 4,
               "str_passes": 4, "a_size": 1024, "a_assoc": "Direct-mapped", "a_policy": "LRU",
               "b_size": 1024, "b_assoc": "Fully associative", "b_policy": "LRU"}),
    "Matrix multiply": dict(
        icon=":material/apps:",
        desc="C = A x B with 16 x 16 matrices exactly 1 KB apart - they compete for the same sets.",
        state={**_BASE, "pattern": "Matrix multiply", "mm_n": 16, "mm_elem": 4, "mm_order": "ikj",
               "mm_gap": 0, "a_size": 1024, "a_assoc": "Direct-mapped", "a_policy": "LRU",
               "b_size": 1024, "b_assoc": "4-way", "b_policy": "LRU"}),
    "Fits in cache": dict(
        icon=":material/check_circle:",
        desc="A 512 B array looped 20 times: after the first pass everything hits.",
        state={**_BASE, "pattern": "Loop over small working set", "ws_size": 512, "ws_elem": 4,
               "ws_iters": 20, "a_size": 1024, "a_assoc": "4-way", "a_policy": "LRU",
               "b_size": 256, "b_assoc": "4-way", "b_policy": "LRU"}),
    "LRU cliff": dict(
        icon=":material/trending_down:",
        desc="Loop over 80 blocks with a 64-line LRU cache: LRU always evicts the block needed next. "
             "Random replacement does far better.",
        state={**_BASE, "pattern": "Loop over small working set", "ws_size": 1280, "ws_elem": 16,
               "ws_iters": 20, "a_size": 1024, "a_assoc": "Fully associative", "a_policy": "LRU",
               "b_size": 1024, "b_assoc": "Fully associative", "b_policy": "Random"}),
    "Random access": dict(
        icon=":material/shuffle:",
        desc="Random accesses over 16 KB: more ways barely help - only a bigger cache does (B = 16 KB).",
        state={**_BASE, "pattern": "Random access", "rnd_n": 20000, "rnd_region": 16384, "rnd_align": 4,
               "a_size": 4096, "a_assoc": "Direct-mapped", "a_policy": "LRU",
               "b_size": 16384, "b_assoc": "Direct-mapped", "b_policy": "LRU"}),
}

for _k, _v in DEFAULTS.items():
    st.session_state.setdefault(_k, _v)
ss = st.session_state


def html(s: str) -> None:
    """Render raw HTML (newlines removed so Markdown never turns it into a code block)."""
    st.markdown(re.sub(r"\n\s*", " ", s), unsafe_allow_html=True)


def plot(fig: go.Figure, key: str | None = None) -> None:
    # theme="streamlit" makes charts follow the app's light / dark theme.
    st.plotly_chart(fig, width="stretch", theme="streamlit", config=PLOTLY_CONFIG, key=key)


ss.setdefault("theme", "dark")          # dark is the default; the header button toggles it
LIGHT = ss.theme == "light"
COLORS, SERIES, HEAT_SCALE = palette(LIGHT)
html(CSS + LIGHT_CSS)
st.html(theme_sync_js("Light" if LIGHT else "Dark"), unsafe_allow_javascript=True)


def toggle_theme() -> None:
    ss.theme = "dark" if ss.theme == "light" else "light"


# --------------------------------------------------------------------------- #
# Input widgets
# --------------------------------------------------------------------------- #
def config_widgets(prefix: str, slots: list, shared: dict) -> CacheConfig | None:
    size = slots[0].select_slider("Cache size", SIZES, format_func=format_bytes, key=f"{prefix}_size")
    block = slots[1].select_slider("Block size", BLOCKS, format_func=lambda b: f"{b} B", key=f"{prefix}_block")
    assoc_name = slots[2].selectbox("Associativity", list(ASSOC), key=f"{prefix}_assoc")
    policy = slots[3].selectbox("Replacement policy", REPLACEMENT_POLICIES, key=f"{prefix}_policy",
                                help="\n\n".join(f"**{k}** - {v}" for k, v in POLICY_HELP.items()))
    wb = slots[4].radio("On a write hit", ["Write-back", "Write-through"], key=f"{prefix}_wb", horizontal=True)
    wa = slots[5].radio("On a write miss", ["Write-allocate", "No-write-allocate"], key=f"{prefix}_wa",
                        horizontal=True)
    try:
        return CacheConfig(cache_size=size, block_size=block, associativity=ASSOC[assoc_name],
                           replacement=policy, write_back=wb == "Write-back",
                           write_allocate=wa == "Write-allocate", **shared)
    except ValueError as e:
        slots[0].error(str(e))
        return None


def pattern_widgets() -> tuple[tuple, bytes | None, int]:
    """Return (trace_key, uploaded_bytes, expected_length)."""
    sb = st.sidebar
    name = sb.selectbox("Access pattern", PATTERNS, key="pattern")
    p: dict = {}
    file_bytes = None
    if name == "Sequential array walk":
        p["n"] = sb.number_input("Array elements", 1, MAX_ACCESSES, key="seq_n")
        p["elem"] = sb.selectbox("Element size (bytes)", ELEMS, key="seq_elem")
        p["passes"] = sb.number_input("Passes over the array", 1, 100, key="seq_passes")
        length = p["n"] * p["passes"]
    elif name == "Strided access":
        p["n"] = sb.number_input("Accesses per pass", 1, MAX_ACCESSES, key="str_n")
        p["stride"] = sb.select_slider("Stride (elements)", [1, 2, 4, 8, 16, 32, 64, 128, 256, 512, 1024],
                                       key="str_stride")
        p["elem"] = sb.selectbox("Element size (bytes)", ELEMS, key="str_elem")
        p["passes"] = sb.number_input("Passes", 1, 100, key="str_passes")
        length = p["n"] * p["passes"]
        sb.caption(f"Step between accesses: {p['stride'] * p['elem']} bytes")
    elif name == "Random access":
        p["n"] = sb.number_input("Accesses", 1, MAX_ACCESSES, key="rnd_n")
        p["region"] = sb.select_slider("Address range", SIZES[4:] + [2**21, 2**22, 2**24],
                                       format_func=format_bytes, key="rnd_region")
        p["align"] = sb.selectbox("Alignment (bytes)", ELEMS, key="rnd_align")
        length = p["n"]
    elif name == "Matrix multiply":
        p["n"] = sb.slider("Matrix size N (N x N)", 2, 40, key="mm_n")
        p["elem"] = sb.selectbox("Element size (bytes)", ELEMS, key="mm_elem")
        p["order"] = sb.radio("Loop order", ["ijk", "ikj", "jki"], horizontal=True, key="mm_order",
                              help="ijk walks B by columns, ikj walks B and C by rows (cache friendly), "
                                   "jki walks A and C by columns (cache unfriendly).")
        p["gap"] = sb.number_input("Padding between matrices (bytes)", 0, 65536, step=16, key="mm_gap",
                                   help="Padding shifts B and C to different sets, which can remove conflicts.")
        n = p["n"]
        length = 2 * n**3 + n**2 if p["order"] == "ijk" else 3 * n**3 + n**2
        sb.caption("C = A x B. A, B and C are stored row-major, one after another.")
    elif name == "Matrix traversal (row vs. column)":
        p["n"] = sb.slider("Matrix size N (N x N)", 2, 400, key="mt_n")
        p["elem"] = sb.selectbox("Element size (bytes)", ELEMS, key="mt_elem")
        p["order"] = sb.radio("Traversal order", ["row", "column"], horizontal=True, key="mt_order",
                              help="The matrix is stored row-major, so walking by columns jumps N elements each step.")
        length = p["n"] ** 2
    elif name == "Loop over small working set":
        p["ws"] = sb.select_slider("Working set size", WS_SIZES, format_func=format_bytes, key="ws_size")
        p["elem"] = sb.selectbox("Element size (bytes)", ELEMS, key="ws_elem")
        p["iters"] = sb.number_input("Iterations", 1, 1000, key="ws_iters")
        length = (p["ws"] // p["elem"]) * p["iters"]
    else:
        up = sb.file_uploader("Trace file", type=["txt", "trace", "csv", "din", "log"],
                              help="One access per line: `0x1A2B`, `R 0x1A2B`, `W 0x1A2B`, "
                                   "or Dinero style `0 1a2b` / `1 1a2b`. `#` starts a comment.")
        if up is not None:
            file_bytes = up.getvalue()
        else:
            sb.caption("No file uploaded - using the built-in sample trace.")
            file_bytes = SAMPLE_TRACE.read_bytes() if SAMPLE_TRACE.exists() else b"0x0\n0x400\n0x0\n0x400\n"
        p["hash"] = hashlib.sha1(file_bytes).hexdigest()
        length = 0

    if name != "Custom trace file":
        base_txt = sb.text_input("Base address", key="base", help="Where the data starts in memory (hex or decimal).")
        try:
            p["base"] = traces.parse_number(base_txt.strip() or "0")
        except ValueError:
            sb.error("Base address must be a number such as 0x1000.")
            p["base"] = 0
    if name not in ("Custom trace file", "Matrix multiply"):
        p["wr"] = sb.slider("Fraction of writes", 0.0, 1.0, step=0.05, key="wr",
                            help="Randomly mark this share of accesses as stores.")
    return (name, tuple(sorted(p.items()))), file_bytes, length


def apply_scenario(name: str) -> None:
    st.session_state["last_scenario"] = name
    for k, v in SCENARIOS[name]["state"].items():
        st.session_state[k] = v
    st.toast(f"Loaded example: {name}")


# --------------------------------------------------------------------------- #
# Cached computations
# --------------------------------------------------------------------------- #
@st.cache_data(max_entries=16, show_spinner=False)
def build_trace(key: tuple, _file_bytes: bytes | None, seed: int) -> tuple[list, list[str]]:
    name, items = key
    p = dict(items)
    wr = p.get("wr", 0.0)
    if name == "Sequential array walk":
        t = traces.sequential(p["n"], p["elem"], p["base"], p["passes"], wr, seed)
    elif name == "Strided access":
        t = traces.strided(p["n"], p["stride"], p["elem"], p["base"], p["passes"], wr, seed)
    elif name == "Random access":
        t = traces.random_access(p["n"], p["region"], p["align"], p["base"], wr, seed)
    elif name == "Matrix multiply":
        t = traces.matrix_multiply(p["n"], p["elem"], p["order"], p["base"], p["gap"])
    elif name == "Matrix traversal (row vs. column)":
        t = traces.matrix_traversal(p["n"], p["elem"], p["order"], p["base"], wr, seed)
    elif name == "Loop over small working set":
        t = traces.working_set_loop(p["ws"], p["elem"], p["iters"], p["base"], wr, seed)
    else:
        return traces.parse_trace(_file_bytes.decode("utf-8", errors="replace"), max_lines=MAX_ACCESSES)
    return t, []


@st.cache_data(max_entries=24, show_spinner=False)
def run_sim(cfg_tuple: tuple, trace_key: tuple, _trace: list) -> Cache:
    return Cache(CacheConfig(*cfg_tuple), log_limit=5000).run(_trace)


# --------------------------------------------------------------------------- #
# Charts
# --------------------------------------------------------------------------- #
def heatmap_figure(cache: Cache, metric: str, zmax: float | None = None, show_bars: bool = True,
                   height: int | None = None) -> go.Figure:
    z = cache.heatmap(METRICS[metric])
    S, W = z.shape
    sets = np.arange(S)
    if height is None:
        height = int(min(max(150 + S * 16, 320), 900))
    frac = min(0.6, 0.25 + 0.05 * W)            # narrow heatmap for caches with few ways

    heat = go.Heatmap(
        z=z, x=np.arange(W), y=sets, zmin=0, zmax=zmax if zmax else max(int(z.max()), 1),
        colorscale=HEAT_SCALE, xgap=2 if W <= 64 else 0, ygap=2 if S <= 64 else 0,
        hovertemplate="Set %{y}, way %{x}<br>" + metric + ": %{z:,}<extra></extra>",
        colorbar=dict(orientation="h", thickness=8,
                      len=frac * 0.9 if show_bars else 0.8, x=frac / 2 if show_bars else 0.5, y=-0.11,
                      yanchor="top", outlinewidth=0, tickfont=dict(size=10)),
    )
    if not show_bars:
        fig = go.Figure(heat)
        fig.update_xaxes(title="Way", dtick=1 if W <= 32 else None, showgrid=False)
        fig.update_yaxes(title="Set", autorange="reversed", dtick=1 if S <= 32 else None, showgrid=False)
    else:
        fig = make_subplots(rows=1, cols=2, shared_yaxes=True, column_widths=[frac, 1 - frac],
                            horizontal_spacing=0.035,
                            subplot_titles=(f"{metric} per set × way", "Per-set hits and misses"))
        fig.add_trace(heat, 1, 1)
        parts = [("Hits", cache.set_hits)] + [
            (m.capitalize(), cache.set_miss_types[m]) for m in ("compulsory", "capacity", "conflict")]
        for label, values in parts:
            fig.add_trace(go.Bar(y=sets, x=values, orientation="h", name=label, marker_color=COLORS[label],
                                 marker_line_width=0,
                                 hovertemplate="Set %{y}<br>" + label + ": %{x:,}<extra></extra>"), 1, 2)
        fig.update_layout(barmode="stack", bargap=0.2 if S <= 64 else 0,
                          legend=dict(orientation="h", x=1, xanchor="right", y=1.07, yanchor="bottom",
                                      traceorder="normal"))
        fig.update_xaxes(title="Way", dtick=1 if W <= 32 else None, showgrid=False, row=1, col=1)
        fig.update_xaxes(title="Accesses", row=1, col=2)
        fig.update_yaxes(title="Set", autorange="reversed", dtick=1 if S <= 32 else None, showgrid=False,
                         row=1, col=1)
        fig.update_annotations(font=dict(size=13), xanchor="left", x=0)
        fig.layout.annotations[1].update(x=frac + 0.035)
    fig.update_layout(height=height, margin=dict(l=8, r=8, t=52, b=80))
    return fig


def hit_rate_figure(runs: list[tuple[str, Cache]]) -> go.Figure:
    fig = go.Figure()
    for i, (label, cache) in enumerate(runs):
        flags = np.frombuffer(bytes(cache.hit_flags), dtype=np.uint8).astype(float)
        n = len(flags)
        if n == 0:
            continue
        color = SERIES[i % 2]
        x = np.arange(1, n + 1)
        cum = np.cumsum(flags) / x
        win = max(n // 100, 8)
        rolling = np.convolve(flags, np.ones(win) / win, mode="valid")
        step = max(n // 1500, 1)
        prefix = f"{label}: " if len(runs) > 1 else ""
        fig.add_trace(go.Scatter(x=x[win - 1::step], y=rolling[::step], mode="lines",
                                 name=f"{prefix}rolling ({win} accesses)", line=dict(color=color, width=1),
                                 opacity=0.35, hovertemplate="%{y:.1%}<extra></extra>"))
        fig.add_trace(go.Scatter(x=x[::step], y=cum[::step], mode="lines", name=f"{prefix}cumulative",
                                 line=dict(color=color, width=2.2),
                                 hovertemplate="Access %{x:,}<br>Hit rate %{y:.1%}<extra></extra>"))
    fig.update_layout(height=280, margin=dict(l=8, r=8, t=28, b=8), yaxis_tickformat=".0%",
                      yaxis_range=[0, 1.04], xaxis_title="Access number", yaxis_title="Hit rate",
                      hovermode="x unified", legend=dict(orientation="h", y=1.14))
    fig.update_xaxes(showgrid=False)
    return fig


# --------------------------------------------------------------------------- #
# HTML building blocks
# --------------------------------------------------------------------------- #
def pct(x: float) -> str:
    return f"{x * 100:.1f}%"


def section(title: str, sub: str = "", ic: str | None = None, out: bool = False) -> None:
    """Serif section title (out=True adds top spacing when used outside a panel)."""
    sub_html = f'<div class="s">{sub}</div>' if sub else ""
    html(f'<div class="sec{" out" if out else ""}"><div class="row">{icon(ic, 18) if ic else ""}'
         f'<span class="t">{title}</span></div>{sub_html}</div>')


def delta_pill(value: float, ref: float | None, fmt, higher_is_good: bool) -> str:
    if ref is None:
        return ""
    d = value - ref
    cls = "flat" if abs(d) < 1e-9 else ("good" if (d > 0) == higher_is_good else "bad")
    return f'<span class="delta {cls}">{fmt(d)}</span>'


def kpi_html(cache: Cache, ref: Cache | None = None, compact: bool = False) -> str:
    s, cfg = cache.stats, cache.cfg
    rs = ref.stats if ref else None
    m = max(s.misses, 1)
    bar3 = "".join(f'<span style="width:{getattr(s, k) / m * 100:.2f}%;background:{CV[k.capitalize()]}"></span>'
                   for k in ("compulsory", "capacity", "conflict"))
    leg = "".join(f'<span><i style="background:{CV[k.capitalize()]}"></i>{k[:4]} <b>{getattr(s, k):,}</b></span>'
                  for k in ("compulsory", "capacity", "conflict"))
    write_lbl, write_val = ("write-backs", s.writebacks) if cfg.write_back else ("memory writes", s.mem_writes)
    hit_d = delta_pill(s.hit_rate, rs.hit_rate if rs else None, lambda d: f"{d * 100:+.1f} pp", True)
    miss_d = delta_pill(s.miss_rate, rs.miss_rate if rs else None, lambda d: f"{d * 100:+.1f} pp", False)
    amat_d = delta_pill(cache.amat, ref.amat if ref else None, lambda d: f"{d:+.1f}", False)
    return f"""
<div class="kpis{' compact' if compact else ''}">
 <div class="kpi"><div class="lbl">Hit rate</div><div class="val">{pct(s.hit_rate)}{hit_d}</div>
  <div class="track"><span style="width:{s.hit_rate * 100:.2f}%;background:{CV['Hits']}"></span></div>
  <div class="sub2">{s.hits:,} of {s.accesses:,} accesses</div></div>
 <div class="kpi"><div class="lbl">Miss rate</div><div class="val">{pct(s.miss_rate)}{miss_d}</div>
  <div class="track">{bar3}</div><div class="leg">{leg}</div></div>
 <div class="kpi"><div class="lbl">AMAT</div><div class="val gold">{cache.amat:.1f}<small>cycles</small>{amat_d}</div>
  <div class="sub2">{cfg.hit_time:g} + {pct(s.miss_rate)} × {cfg.miss_penalty:g}</div></div>
 <div class="kpi"><div class="lbl">Evictions</div><div class="val">{s.evictions:,}</div>
  <div class="sub2">{write_val:,} {write_lbl}</div></div>
</div>"""


def insights(cache: Cache) -> list[tuple[str, str, str]]:
    """Plain-language diagnosis: (color, title, description)."""
    cfg, s = cache.cfg, cache.stats
    neutral = "rgba(128,128,128,.6)"
    out = []
    if s.accesses == 0:
        return [(neutral, "Empty trace", "There is nothing to analyse.")]
    S = cfg.num_sets
    if S > 1:
        hot = int(np.argmax(cache.set_accesses))
        share = cache.set_accesses[hot] / s.accesses
        unused = int((cache.set_accesses == 0).sum())
        if share > max(3 / S, 0.10):
            out.append((CV["Capacity"], f"Hot set: set {hot}",
                        f"Received {pct(share)} of all accesses; an even spread would give {pct(1 / S)}. "
                        "The addresses keep producing the same index bits."))
        if unused:
            out.append((neutral, f"{unused} of {S} sets never used",
                        f"{pct(unused / S)} of the cache stayed empty for this trace."))
    if s.misses:
        conf, cap, comp = s.conflict / s.misses, s.capacity / s.misses, s.compulsory / s.misses
        if conf >= 0.3:
            out.append((CV["Conflict"], f"Conflict misses are {pct(conf)} of misses",
                        "A fully associative cache of the same size would have hit. More ways, a different "
                        "stride or padding would help."))
        if cap >= 0.3:
            out.append((CV["Capacity"], f"Capacity misses are {pct(cap)} of misses",
                        "The working set does not fit. A bigger cache or loop blocking would help."))
        if comp >= 0.5:
            out.append((CV["Compulsory"], f"Compulsory misses are {pct(comp)} of misses",
                        "Most data is touched only once. Larger blocks bring in more neighbours per miss."))
    if s.hit_rate >= 0.95:
        out.append((CV["Hits"], f"Good locality: {pct(s.hit_rate)} hits",
                    "This trace reuses its data well and fits this cache."))
    if cfg.replacement != "LRU" and s.conflict and S == 1:
        out.append((neutral, "Policy-related conflict misses",
                    f"The cache is fully associative, so these come from {cfg.replacement} choosing worse "
                    "victims than the LRU shadow cache."))
    if not out:
        out.append((neutral, "No single problem stands out", "Hover over the heatmap to explore set usage."))
    return out


def insights_html(cache: Cache) -> str:
    return "".join(f'<div class="ins" style="--k:{k}"><div class="dot"></div>'
                   f'<div><div class="t">{t}</div><div class="d">{d}</div></div></div>'
                   for k, t, d in insights(cache))


def log_frame(cache: Cache, last: int | None = None) -> pd.DataFrame:
    rows = cache.log if last is None else cache.log[-last:]
    return pd.DataFrame([{
        "#": r.step, "Op": "W" if r.is_write else "R", "Address": f"{r.addr:#x}", "Tag": f"{r.tag:#x}",
        "Set": r.index, "Offset": r.offset, "Result": "Hit" if r.hit else "Miss",
        "Miss type": r.miss_type or "", "Way": "-" if r.way is None else str(r.way),
        "Evicted block": "" if r.evicted_addr is None else f"{r.evicted_addr:#x}",
        "Write-back": "yes" if r.evicted_dirty else "",
    } for r in rows])


def style_log(df: pd.DataFrame):
    if df.empty:
        return df
    return df.style.map(
        lambda v: {"Hit": f"color:{COLORS['Hits']};font-weight:600",
                   "Miss": f"color:{COLORS['Conflict']};font-weight:600"}.get(v, ""), subset=["Result"])


def header(cfg: CacheConfig, workload: str, n: int) -> None:
    left, right = st.columns([20, 1], vertical_alignment="center")
    with left:
        html(f"""<div class="hdr">{logo(80)}<div><div class="ttl">Cache Heatmap Simulator</div>
<div class="sub">Watch every access hit or miss.</div></div></div>""")
    with right:
        st.button("", key="theme_btn", on_click=toggle_theme,
                  icon=":material/light_mode:" if not LIGHT else ":material/dark_mode:",
                  help="Switch to light mode" if not LIGHT else "Switch to dark mode")


# --------------------------------------------------------------------------- #
# Sidebar
# --------------------------------------------------------------------------- #
with st.sidebar:
    html(f'<div class="brandrow">{logo(44)}<div><div class="brand">Cache Heatmap Simulator</div></div></div>')
    html(f'<div class="sbh">{icon("cpu", 14)}Cache A geometry</div>')
shared_box = st.sidebar.container()
with st.sidebar:
    html(f'<div class="sbh">{icon("clock", 14)}Timing and address</div>')
    with st.expander("Hit time, miss penalty, address width", icon=":material/tune:"):
        st.number_input("Address width (bits)", 8, 64, key="addr_bits")
        st.number_input("Hit time (cycles)", 0.0, 1000.0, step=0.5, key="hit_time")
        st.number_input("Miss penalty (cycles)", 0.0, 10000.0, step=5.0, key="miss_pen")
        st.number_input("Random seed", 0, 2**31 - 1, key="seed",
                        help="Used by the Random policy and the random access patterns.")
shared = dict(address_bits=int(ss.addr_bits), hit_time=float(ss.hit_time),
              miss_penalty=float(ss.miss_pen), seed=int(ss.seed))
cfg_a = config_widgets("a", [shared_box] * 6, shared)
with st.sidebar:
    html(f'<div class="sbh">{icon("activity", 14)}Workload</div>')
trace_key, file_bytes, expected_len = pattern_widgets()

# --------------------------------------------------------------------------- #
# Simulation
# --------------------------------------------------------------------------- #
if cfg_a is None:
    st.stop()
if expected_len > MAX_ACCESSES:
    st.error(f"This pattern would produce {expected_len:,} accesses. The limit is {MAX_ACCESSES:,}; "
             f"please make it smaller.")
    st.stop()

trace, trace_warnings = build_trace(trace_key, file_bytes, int(ss.seed))
if not trace:
    st.error("The trace is empty. Check the pattern settings or the uploaded file.")
    st.stop()
try:
    with st.spinner("Simulating..."):
        cache_a = run_sim(astuple(cfg_a), trace_key, trace)
except ValueError as e:
    st.error(f"{e} Increase the address width under Timing and address.")
    st.stop()

header(cfg_a, trace_key[0], len(trace))
for w in trace_warnings[:5]:
    st.warning(w)

html(f'<div class="lblrow"><div class="lbl-sm">{icon("layers", 14)}Examples</div></div>')
cols = st.columns(len(SCENARIOS))
for col, (name, sc) in zip(cols, SCENARIOS.items()):
    col.button(name, help=sc["desc"], icon=sc["icon"], on_click=apply_scenario, args=(name,), width="stretch",
               key=f"scn_{name}")

tab_heat, tab_step, tab_cmp, tab_help = st.tabs(
    [":material/grid_view: Heatmap", ":material/play_circle: Step-by-step", ":material/compare_arrows: Compare",
     ":material/menu_book: How it works"])

# ============================ Heatmap & results ============================= #
with tab_heat:
    html(kpi_html(cache_a))

    left, right = st.columns([7, 3], gap="medium")
    with left, st.container(border=True):
        section("Where did the accesses go?", "Rows are sets, columns are ways.", "grid")
        metric = st.segmented_control("Color by", list(METRICS), key="metric_a", label_visibility="collapsed")
        plot(heatmap_figure(cache_a, metric or "Accesses"), key="heat_a")
    with right, st.container(border=True):
        html(f'<div class="fhdr"><div class="lbl-sm">{icon("bulb", 14)}Findings</div></div>')
        html(insights_html(cache_a))

    with st.container(border=True):
        section("Hit rate over time", ic="trend")
        plot(hit_rate_figure([("A", cache_a)]), key="rate_a")

    with st.expander(f"Access log (first {min(len(cache_a.log), 5000):,} accesses)", icon=":material/list:"):
        st.dataframe(style_log(log_frame(cache_a)), width="stretch", hide_index=True, height=380)
        st.download_button("Download trace", traces.to_text(trace), file_name="trace.txt", icon=":material/download:",
                           help="Save the generated trace to reuse it as a custom trace file.")


# ============================ Step-by-step ================================== #
def step_reset(cfg: CacheConfig) -> None:
    ss.step_cache = Cache(cfg, log_limit=10**7)
    ss.step_pos = 0
    ss.step_last = None
    ss.step_error = None


def step_manual() -> None:
    try:
        addr = traces.parse_number(ss.step_addr.strip() or "0")
        ss.step_last = ss.step_cache.access(addr, ss.step_op == "Write")
        ss.step_error = None
    except ValueError as e:
        ss.step_error = f"Could not use '{ss.step_addr}': {e}"


def step_trace(n: int, trace: list) -> None:
    ss.step_error = None
    for _ in range(n):
        if ss.step_pos >= len(trace):
            ss.step_error = "Reached the end of the trace. Press Reset to start again."
            break
        addr, w = trace[ss.step_pos]
        ss.step_pos += 1
        try:
            ss.step_last = ss.step_cache.access(addr, w)
        except ValueError as e:
            ss.step_error = str(e)
            break


def verdict_html(r, cfg: CacheConfig) -> str:
    if r is None:
        return ('<div class="verdict" style="--k:rgba(128,128,128,.45)"><div class="big">READY</div>'
                '<div class="what">Enter an address and press Access, or step through the current workload.'
                '</div></div>')
    parts = []
    if r.hit:
        parts.append(f"Set {r.index} already holds tag <code>{r.tag:#x}</code> in way {r.way}.")
        if r.is_write:
            parts.append("The line is marked dirty (write-back)." if cfg.write_back
                         else "The data is also written to memory (write-through).")
    else:
        why = {"compulsory": "Compulsory miss: this block has never been used before.",
               "capacity": "Capacity miss: a fully associative cache of this size would also miss.",
               "conflict": f"Conflict miss: a fully associative cache would have hit; too many blocks map "
                           f"to set {r.index}."}[r.miss_type]
        parts.append(why)
        if r.way is None:
            parts.append("No-write-allocate: the write goes to memory and the cache is unchanged.")
        elif r.evicted_addr is not None:
            wb = " It was dirty, so it is written back first." if r.evicted_dirty else ""
            parts.append(f"The set is full, so {cfg.replacement} evicts block <code>{r.evicted_addr:#x}</code> "
                         f"from way {r.way}.{wb}")
        else:
            parts.append(f"The block is loaded into empty way {r.way}.")
    color = CV["Hits"] if r.hit else CV["Conflict"]
    op = "write" if r.is_write else "read"
    return (f'<div class="verdict" style="--k:{color}"><div><div class="big">{"HIT" if r.hit else "MISS"}</div>'
            f'<div class="op">{op}</div></div><div class="what">{" ".join(parts)}</div></div>')


def split_html(cfg: CacheConfig, addr: int) -> str:
    b = format(addr, f"0{cfg.address_bits}b")
    t, i = cfg.tag_bits, cfg.index_bits
    tag, index, offset = cfg.split(addr)
    segs = [(CV["Compulsory"], b[:t], "tag", f"{tag:#x}", t),
            (CV["Capacity"], b[t:t + i], "index", f"{index}", i),
            (CV["Hits"], b[t + i:], "offset", f"{offset}", cfg.offset_bits)]
    return '<div class="split">' + "".join(
        f'<div class="seg" style="--w:{max(n, 2)};--k:{k}"><div class="bits">{bits or "-"}</div>'
        f'<div class="cap">{lbl} · {n} bit{"s" if n != 1 else ""}<b>{val}</b></div></div>'
        for k, bits, lbl, val, n in segs) + "</div>"


def flow_html(r, cfg: CacheConfig) -> str:
    if r is None:
        steps = [("Address", "idle"), ("Split", "idle"), ("Select set", "idle"),
                 (f"Compare {cfg.ways} tag(s)", "idle"), ("Result", "idle")]
    else:
        res = ("ok", "Hit") if r.hit else ("no", f"Miss ({r.miss_type})")
        tail = []
        if not r.hit:
            if r.way is None:
                tail = [("Write to memory", "")]
            elif r.evicted_addr is not None:
                tail = [(f"Evict way {r.way}", ""), ("Fill block", "")]
            else:
                tail = [(f"Fill way {r.way}", "")]
        steps = [(f"{r.addr:#x}", ""), ("Split", ""), (f"Set {r.index}", ""),
                 (f"Compare {cfg.ways} tag(s)", ""), (res[1], res[0])] + tail
    return '<div class="flow">' + '<span class="ar">→</span>'.join(
        f'<span class="st {c}">{t}</span>' for t, c in steps) + "</div>"


def cache_grid_html(cache: Cache, last) -> tuple[str, str]:
    cfg = cache.cfg
    snap = cache.snapshot()
    S = cfg.num_sets
    focus = last.index if last else 0
    if S <= 16:
        rows, note = range(S), ""
    else:
        lo = max(0, min(focus - 7, S - 16))
        rows, note = range(lo, lo + 16), f"Showing sets {lo}-{lo + 15} of {S}, around the last accessed set."
    out = []
    for i in rows:
        cur = last is not None and i == last.index
        cells = []
        for w, line in enumerate(snap[i]):
            cls = "cg"
            if cur and last.way == w:
                cls += " hit" if last.hit else " miss"
            if line is None:
                cells.append(f'<div class="{cls} empty"><div class="w"><span>way {w}</span></div>empty</div>')
            else:
                dirty = '<span class="dirty">dirty</span>' if line["dirty"] else ""
                cells.append(f'<div class="{cls}"><div class="w"><span>way {w}</span>{dirty}</div>'
                             f'tag {line["tag"]:#x}<br><span class="faint">blk {line["block_addr"]:#x}</span></div>')
        out.append(f'<div class="cg-set{" cur" if cur else ""}"><div class="cg-lbl">set {i}</div>'
                   f'<div class="cg-ways">{"".join(cells)}</div></div>')
    return '<div class="cgwrap">' + "".join(out) + "</div>", note


with tab_step:
    step_key = (astuple(cfg_a), trace_key)
    if ss.get("step_key") != step_key:
        changed = "step_key" in ss
        ss.step_key = step_key
        step_reset(cfg_a)
        if changed:
            st.toast("Settings changed - the step-by-step cache was reset.")
    sc: Cache = ss.step_cache
    last = ss.step_last

    c1, c2, c3 = st.columns([3, 2, 1.3], vertical_alignment="bottom")
    c1.text_input("Address (hex or decimal)", key="step_addr", placeholder="e.g. 0x1A2B")
    c2.segmented_control("Operation", ["Read", "Write"], key="step_op")
    c3.button("Access", type="primary", icon=":material/keyboard_return:", on_click=step_manual, width="stretch")
    b1, b2, b3, b4 = st.columns(4)
    b1.button("Next from trace", icon=":material/skip_next:", on_click=step_trace, args=(1, trace), width="stretch")
    b2.button("Next 10", icon=":material/fast_forward:", on_click=step_trace, args=(10, trace), width="stretch")
    b3.button("Next 100", icon=":material/double_arrow:", on_click=step_trace, args=(100, trace), width="stretch")
    b4.button("Reset", icon=":material/restart_alt:", on_click=step_reset, args=(cfg_a,), width="stretch")
    st.progress(min(ss.step_pos / max(len(trace), 1), 1.0),
                text=f"Trace position {ss.step_pos:,} of {len(trace):,}")
    if ss.step_error:
        st.warning(ss.step_error)

    left, right = st.columns([1, 1], gap="large")
    with left:
        html(verdict_html(last, cfg_a))
        html(f'<div class="lbl-sm">{icon("split", 14)}Address split</div>')
        html(split_html(cfg_a, last.addr if last else 0))
        html(f'<div class="lbl-sm">{icon("trend", 14)}Lookup</div>')
        html(flow_html(last, cfg_a))
        if sc.stats.accesses:
            html(f'<div class="lbl-sm">{icon("bars", 14)}Running totals</div>')
            html(kpi_html(sc, compact=True))
    with right:
        html(f'<div class="lbl-sm">{icon("grid", 14)}Cache contents</div>')
        grid, note = cache_grid_html(sc, last)
        if note:
            st.caption(note)
        html(grid)

    if sc.log:
        with st.expander("History (last 50 accesses)", icon=":material/history:"):
            st.dataframe(style_log(log_frame(sc, last=50).iloc[::-1]), width="stretch", hide_index=True)

# ============================ Compare ======================================= #
with tab_cmp:
    with st.expander("Cache B settings", expanded=True, icon=":material/tune:"):
        r1 = st.columns(4)
        r2 = st.columns(2)
        cfg_b = config_widgets("b", [r1[0], r1[1], r1[2], r1[3], r2[0], r2[1]], shared)
    cache_b = None
    if cfg_b is not None:
        try:
            cache_b = run_sim(astuple(cfg_b), trace_key, trace)
        except ValueError as e:
            st.error(str(e))
    if cache_b is not None:
        sa, sb_ = cache_a.stats, cache_b.stats
        if abs(sa.hit_rate - sb_.hit_rate) < 1e-9:
            html('<div class="win tie">Both caches have the same hit rate on this trace.</div>')
        else:
            win, lose, wn = (cache_a, cache_b, "A") if sa.hit_rate > sb_.hit_rate else (cache_b, cache_a, "B")
            speed = lose.amat / win.amat if win.amat else float("inf")
            html(f'<div class="win"><b>Cache {wn} performs better:</b> {pct(win.stats.hit_rate)} vs '
                 f'{pct(lose.stats.hit_rate)} hit rate, AMAT {win.amat:.1f} vs {lose.amat:.1f} cycles '
                 f'({speed:.2f}× faster). Conflict misses: {win.stats.conflict:,} vs {lose.stats.conflict:,}.</div>')

        html(f'<div class="rowlbl" style="--k:{CV_SERIES[0]}"><i></i>Cache A</div>')
        html(kpi_html(cache_a))
        html(f'<div class="rowlbl" style="--k:{CV_SERIES[1]}"><i></i>Cache B <small>change vs A</small></div>')
        html(kpi_html(cache_b, ref=cache_a))

        section("Heatmaps", ic="grid", out=True)
        cc1, cc2 = st.columns([3, 1], vertical_alignment="center")
        with cc1:
            cmp_metric = st.segmented_control("Color by", list(METRICS), key="metric_cmp",
                                              label_visibility="collapsed") or "Accesses"
        with cc2:
            same_scale = st.toggle("Same color scale", key="same_scale")
        za, zb = cache_a.heatmap(METRICS[cmp_metric]), cache_b.heatmap(METRICS[cmp_metric])
        zmax = max(int(za.max()), int(zb.max()), 1) if same_scale else None
        h = int(min(max(150 + max(cfg_a.num_sets, cfg_b.num_sets) * 14, 320), 900))
        ca, cb = st.columns(2, gap="large")
        with ca:
            html(f'<div class="rowlbl" style="--k:{CV_SERIES[0]}"><i></i>A <small>{cfg_a.num_sets} sets × '
                 f'{cfg_a.ways} way{"s" if cfg_a.ways != 1 else ""}</small></div>')
            plot(heatmap_figure(cache_a, cmp_metric, zmax, show_bars=False, height=h), key="cmp_a")
        with cb:
            html(f'<div class="rowlbl" style="--k:{CV_SERIES[1]}"><i></i>B <small>{cfg_b.num_sets} sets × '
                 f'{cfg_b.ways} way{"s" if cfg_b.ways != 1 else ""}</small></div>')
            plot(heatmap_figure(cache_b, cmp_metric, zmax, show_bars=False, height=h), key="cmp_b")

        section("Hit rate over time", ic="trend", out=True)
        plot(hit_rate_figure([("A", cache_a), ("B", cache_b)]), key="cmp_rate")

# ============================ How it works ================================== #
with tab_help:
    section("Splitting an address", "Example: 0x12345678 with the current Cache A settings.", "split")
    html(split_html(cfg_a, 0x12345678 & ((1 << cfg_a.address_bits) - 1)))
    st.code(f"""offset_bits = log2(block_size) = {cfg_a.offset_bits}
index_bits  = log2(num_sets)   = {cfg_a.index_bits}
offset = addr & (block_size - 1)
index  = (addr >> offset_bits) & (num_sets - 1)
tag    = addr >> (offset_bits + index_bits)""", language="python")
    st.markdown("""
1. Look in `sets[index]` for a valid line whose tag matches → **hit**.
2. Otherwise **miss**: use an empty line if there is one, otherwise evict the line chosen by the replacement
   policy (a dirty line is written back first under write-back).
3. Update the counters, the replacement state and the heatmap.
""")
    section("The 3 C's", "Classified with a fully associative LRU shadow cache of the same size.", "layers", out=True)
    html(f"""<div class="cards3">
<div class="ccard" style="--k:{CV['Compulsory']}"><div class="h">Compulsory</div><div class="d">The first time a
block is used. No cache could avoid it.<br><br>Detected when the block address is not in the "seen" set.</div></div>
<div class="ccard" style="--k:{CV['Capacity']}"><div class="h">Capacity</div><div class="d">The working set is
bigger than the cache, so even a fully associative cache would miss.<br><br>Detected when the shadow cache also misses.</div></div>
<div class="ccard" style="--k:{CV['Conflict']}"><div class="h">Conflict</div><div class="d">Too many blocks map to
the same set, although there is room elsewhere.<br><br>Detected when our cache misses but the shadow cache hits.</div></div>
</div>""")
    st.caption("With FIFO, Random, PLRU or SRRIP, some conflict misses come from the policy choosing a worse "
               "victim than LRU.")

    section("Reading the heatmap", ic="grid", out=True)
    st.markdown("""
* **Rows are sets, columns are ways**; each cell is one physical cache line.
* *Accesses* = hits + fills in that line · *Misses* = blocks loaded into it · *Evictions* = blocks thrown out of it.
* One dark row among pale rows means *thrashing*: many blocks compete for one set.
* The bars on the right split each set's accesses into hits and the three miss types.
""")
    section("AMAT and write policies", ic="clock", out=True)
    st.markdown(f"""
`AMAT = hit time + miss rate × miss penalty` = {cfg_a.hit_time:g} + {pct(cache_a.stats.miss_rate)} ×
{cfg_a.miss_penalty:g} = **{cache_a.amat:.2f} cycles**. This is a simple estimate; pipelines and real memory
timing are not modelled.

| | Write hit | Write miss |
|---|---|---|
| **Write-back + write-allocate** | mark line dirty | load the block, then mark dirty |
| **Write-through + no-write-allocate** | also write memory | write memory only, cache unchanged |

Any combination of the two choices can be selected.
""")
    section("Trace file format", ic="list", out=True)
    st.code("""0x1000          # read
R 0x1004        # read  (R / L / LOAD / READ)
W 0x2000        # write (W / S / STORE / WRITE)
0x2004 W        # operation may come after the address
1 2008          # Dinero style: 0 = read, 1 = write, 2 = instruction fetch""", language="text")
    st.caption(f"One access per line, # starts a comment, hex or decimal numbers. Up to {MAX_ACCESSES:,} accesses.")

# Collapse the sidebar when the main page is scrolled (installed once per browser tab).
st.html("""<script>
(() => {
  if (window.__sbAutoHide) return;
  window.__sbAutoHide = true;
  const last = new WeakMap();
  document.addEventListener("scroll", (e) => {
    const el = e.target === document ? document.scrollingElement : e.target;
    if (!el || el.closest?.('[data-testid="stSidebar"]')) return;
    const top = el.scrollTop, prev = last.has(el) ? last.get(el) : 0;
    last.set(el, top);
    if (Math.abs(top - prev) < 1 || top < 40) return;
    const sb = document.querySelector('[data-testid="stSidebar"]');
    if (sb && sb.getAttribute("data-collapsed") === "false") {
      document.querySelector('[data-testid="stSidebarCollapseButton"] button')?.click();
    }
  }, true);
})();
</script>""", unsafe_allow_javascript=True)
