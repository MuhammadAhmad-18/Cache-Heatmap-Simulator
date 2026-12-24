"""Cache Heatmap Simulator - Streamlit user interface.

Run with:  streamlit run app.py
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from dataclasses import astuple
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

import importlib

import live_sim
import ui_style
from cache_sim import REPLACEMENT_POLICIES, Cache, CacheConfig, format_bytes, traces

# Streamlit re-runs app.py on every change but keeps imported modules in memory, so reload the
# UI modules to pick up their edits without restarting the server.
importlib.reload(ui_style)
importlib.reload(live_sim)
from live_sim import live_sim_html  # noqa: E402
from ui_style import (COLORS, CSS, CV, CV_SERIES, HEAT_EMPTY, HEAT_SCALE, HEAT_STEPS,  # noqa: E402
                      PLOTLY_CONFIG, SERIES, heat_bins, heat_colorscale, icon, logo)

st.set_page_config(page_title="Cache Heatmap Simulator", page_icon="▦", layout="wide",
                   initial_sidebar_state="expanded")

# --------------------------------------------------------------------------- #
# Constants
# --------------------------------------------------------------------------- #
MAX_ACCESSES = 200_000
SIZES = [2**i for i in range(6, 21)]                  # 64 B .. 1 MB
BLOCKS = [4, 8, 16, 32, 64, 128, 256]
ASSOC = {"Direct-mapped": 1, "2-way": 2, "4-way": 4, "8-way": 8, "16-way": 16, "Fully associative": 0}
POLICY_HELP = {
    "LRU": "Least Recently Used - evict the line unused for the longest time.",
    "FIFO": "First In First Out - evict the line that was loaded first.",
    "Random": "Evict a random line (seeded, so runs are repeatable).",
    "PLRU": "Tree pseudo-LRU - cheap hardware approximation of LRU.",
    "SRRIP": "Static RRIP - 2-bit re-reference prediction, resists scans.",
}
METRICS = {"Accesses": "accesses", "Hits": "hits", "Misses": "misses", "Evictions": "evictions"}


def _rows(items: list[str], per_row: int) -> str:
    """Lay out an address list a few per line, the way it appears in the text box."""
    return "\n".join(", ".join(items[i:i + per_row]) for i in range(0, len(items), per_row))


DEFAULT_ADDRESSES = "0x00, 0x04, 0x10, 0x400\n0x00, 0x14, 0x08, 0x410\n0x10, 0x800, 0x04, 0x18"

# Default value of every widget (widgets read their value from session state).
DEFAULTS = {
    "addr_bits": 32, "hit_time": 1.0, "miss_pen": 100.0, "seed": 42,
    "a_size": 1024, "a_block": 16, "a_assoc": "Direct-mapped", "a_policy": "LRU",
    "a_wb": "Write-back", "a_wa": "Write-allocate",
    "b_size": 1024, "b_block": 16, "b_assoc": "4-way", "b_policy": "LRU",
    "b_wb": "Write-back", "b_wa": "Write-allocate",
    "addresses": DEFAULT_ADDRESSES,
    "metric_a": "Accesses", "metric_cmp": "Accesses", "same_scale": True,
    "step_addr": "0x0", "step_op": "Read",
}

# Each example sets the addresses and both caches (Cache B is the one to compare with, in Compare).
_DM = {"a_size": 1024, "a_block": 16, "a_assoc": "Direct-mapped", "a_policy": "LRU",
       "a_wb": "Write-back", "a_wa": "Write-allocate", "b_wb": "Write-back", "b_wa": "Write-allocate"}
SCENARIOS = {
    "Thrashing": dict(
        icon=":material/warning:",
        desc="64 addresses exactly 1 KB apart (the cache size), read 4 times. In the 1 KB direct-mapped "
             "Cache A every one of them lands in set 0, so they keep evicting each other while the other 63 sets "
             "sit empty (0% hits). Cache B is fully associative, so all 64 blocks fit (75% hits).",
        state={**_DM, "addresses": _rows([f"{i * 0x400:#x}" for i in range(64)] * 4, 3),
               "b_size": 1024, "b_block": 16, "b_assoc": "Fully associative", "b_policy": "LRU"}),
    "Spatial locality": dict(
        icon=":material/view_week:",
        desc="64 words read one after another (4 bytes apart). With 16 B blocks each miss brings in 4 words "
             "(75% hits). Cache B has 64 B blocks, so each miss brings in 16 words (93.8% hits).",
        state={**_DM, "addresses": _rows([f"{i * 4:#04x}" for i in range(64)], 4),
               "b_size": 1024, "b_block": 64, "b_assoc": "Direct-mapped", "b_policy": "LRU"}),
    "Capacity misses": dict(
        icon=":material/inventory_2:",
        desc="8 blocks read in a loop 4 times. They fit in the 1 KB Cache A, so only the first round misses "
             "(75% hits). Cache B is only 64 B (4 lines), too small for 8 blocks, so every access misses.",
        state={**_DM, "addresses": _rows([f"{i * 16:#04x}" for i in range(8)] * 4, 4),
               "b_size": 64, "b_block": 16, "b_assoc": "Fully associative", "b_policy": "LRU"}),
}

# --------------------------------------------------------------------------- #
# Saved settings: every change is written to a small file at once and loaded again on the next visit,
# so refreshing the page or restarting the app keeps the user's settings.
# --------------------------------------------------------------------------- #
# CACHE_SIM_SETTINGS can point somewhere else (the automated checks use it so they never touch your file).
SETTINGS_FILE = Path(os.environ.get("CACHE_SIM_SETTINGS")
                     or Path(__file__).parent / ".streamlit" / "saved_settings.json")
WRITE_HIT = ["Write-back", "Write-through"]
WRITE_MISS = ["Write-allocate", "No-write-allocate"]
CHOICES = {"a_size": SIZES, "b_size": SIZES, "a_block": BLOCKS, "b_block": BLOCKS,
           "a_assoc": list(ASSOC), "b_assoc": list(ASSOC),
           "a_policy": REPLACEMENT_POLICIES, "b_policy": REPLACEMENT_POLICIES,
           "a_wb": WRITE_HIT, "b_wb": WRITE_HIT, "a_wa": WRITE_MISS, "b_wa": WRITE_MISS,
           "metric_a": list(METRICS), "metric_cmp": list(METRICS), "step_op": ["Read", "Write"]}
RANGES = {"addr_bits": (8, 64), "hit_time": (0.0, 1000.0), "miss_pen": (0.0, 10000.0), "seed": (0, 2**31 - 1)}


def load_settings() -> dict:
    """The saved settings that are still valid (anything unknown or out of range is ignored)."""
    try:
        data = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    out = {}
    for k, v in (data.items() if isinstance(data, dict) else ()):
        d = DEFAULTS.get(k)
        if d is None:
            continue
        if isinstance(d, float) and type(v) is int:
            v = float(v)
        if type(v) is not type(d) or (k in CHOICES and v not in CHOICES[k]) \
                or (k in RANGES and not RANGES[k][0] <= v <= RANGES[k][1]):
            continue
        out[k] = v
    return out


def save_settings(values: dict) -> None:
    """Write the settings to the file, but only when something changed since the last save."""
    text = json.dumps(values, indent=1)
    if st.session_state.get("_saved_text") == text:
        return
    try:
        tmp = SETTINGS_FILE.with_suffix(".tmp")
        tmp.write_text(text, encoding="utf-8")
        tmp.replace(SETTINGS_FILE)               # replace in one step, so the file is never half written
        st.session_state["_saved_text"] = text
    except OSError:
        pass                                     # a read-only folder only means settings are not kept


ss = st.session_state
if "_kept" not in ss:                            # first run in this browser tab: start from the saved settings
    ss["_kept"] = {**DEFAULTS, **load_settings()}
# Streamlit forgets the value of a widget that was not drawn in the last run (for example Cache B's
# settings while the address box is empty), so missing values come back from the last known ones.
for _k in DEFAULTS:
    if _k not in ss:
        ss[_k] = ss["_kept"].get(_k, DEFAULTS[_k])
ss.setdefault("upload_n", 0)                     # bumped to clear the file uploader
ss["_kept"] = {k: ss[k] for k in DEFAULTS}
save_settings(ss["_kept"])


def html(s: str) -> None:
    """Render raw HTML (newlines removed so Markdown never turns it into a code block)."""
    st.markdown(re.sub(r"\n\s*", " ", s), unsafe_allow_html=True)


def plot(fig: go.Figure, key: str | None = None) -> None:
    # theme="streamlit" makes charts use the app's fonts and colours.
    st.plotly_chart(fig, width="stretch", theme="streamlit", config=PLOTLY_CONFIG, key=key)


html(CSS)


# --------------------------------------------------------------------------- #
# Input widgets
# --------------------------------------------------------------------------- #
def config_widgets(prefix: str, slots: list, shared: dict) -> CacheConfig | None:
    size = slots[0].select_slider("Cache size", SIZES, format_func=format_bytes, key=f"{prefix}_size")
    block = slots[1].select_slider("Block size", BLOCKS, format_func=lambda b: f"{b} B", key=f"{prefix}_block")
    assoc_name = slots[2].selectbox("Associativity", list(ASSOC), key=f"{prefix}_assoc")
    policy = slots[3].selectbox("Replacement policy", REPLACEMENT_POLICIES, key=f"{prefix}_policy",
                                help="\n\n".join(f"**{k}** - {v}" for k, v in POLICY_HELP.items()))
    wb = slots[4].radio("On a write hit", WRITE_HIT, key=f"{prefix}_wb", horizontal=True)
    wa = slots[5].radio("On a write miss", WRITE_MISS, key=f"{prefix}_wa", horizontal=True)
    try:
        return CacheConfig(cache_size=size, block_size=block, associativity=ASSOC[assoc_name],
                           replacement=policy, write_back=wb == "Write-back",
                           write_allocate=wa == "Write-allocate", **shared)
    except ValueError as e:
        slots[0].error(str(e))
        return None


def address_widgets(box, adv) -> tuple[tuple, str]:
    """The address list typed in the sidebar, or a file loaded under "More options" (which replaces it).
    Return (trace_key, text). The key changes whenever the addresses change."""
    up = adv.file_uploader("Load addresses from a file", type=["txt", "trace", "csv", "din", "log"],
                           key=f"addr_file_{ss.upload_n}",
                           help="A text file with one access per line, such as `0x1A2B`, `W 0x1A2B` or "
                                "Dinero style `0 1a2b` / `1 1a2b`. `#` starts a comment. It replaces the typed list.")
    box.text_area("Memory addresses", key="addresses", height=160, disabled=up is not None,
                  placeholder="0x00, 0x04, W 0x10, 0x400",
                  help="Hex (`0x1A`) or decimal (`26`), separated by commas or new lines. "
                       "Put `W` in front of an address to write to it; every other access is a read.")
    if up is not None:
        data = up.getvalue()
        return ("file", hashlib.sha1(data).hexdigest()), data.decode("utf-8", errors="replace")
    text = ss.addresses
    return ("text", hashlib.sha1(text.encode()).hexdigest()), text


def active_scenario() -> str | None:
    """The example whose settings all match the current ones (None if the user changed anything)."""
    for name, sc in SCENARIOS.items():
        if all(ss.get(k) == v for k, v in sc["state"].items()):
            return name
    return None


def apply_scenario(name: str) -> None:
    """Load an example; clicking the example that is already loaded deselects it (back to the defaults)."""
    if active_scenario() == name:
        for k in SCENARIOS[name]["state"]:
            if k in DEFAULTS:
                st.session_state[k] = DEFAULTS[k]
        st.session_state.pop("last_scenario", None)
        st.toast(f"Cleared example: {name}. Back to the default settings.")
        return
    st.session_state["last_scenario"] = name
    st.session_state["upload_n"] += 1                # remove an uploaded file so the example's addresses are used
    for k, v in SCENARIOS[name]["state"].items():
        st.session_state[k] = v
    st.toast(f"Loaded example: {name}")


def reset_defaults() -> None:
    """Put every setting back to the value the app opens with."""
    for k, v in DEFAULTS.items():
        st.session_state[k] = v
    st.session_state.pop("last_scenario", None)
    st.session_state["upload_n"] += 1                # also remove an uploaded file
    st.toast("All settings are back to their defaults.")


def copy_a_to_b() -> None:
    """Give Cache B the same settings as Cache A, as a starting point for a comparison."""
    for k in ("size", "block", "assoc", "policy", "wb", "wa"):
        st.session_state[f"b_{k}"] = st.session_state[f"a_{k}"]
    st.toast("Cache B now has the same settings as Cache A.")


# --------------------------------------------------------------------------- #
# Cached computations
# --------------------------------------------------------------------------- #
@st.cache_data(max_entries=16, show_spinner=False)
def build_trace(key: tuple, _text: str) -> tuple[list, list[str]]:
    """Turn the addresses into a list of (address, is_write). ``key`` identifies the text for the cache."""
    if key[0] == "file":
        return traces.parse_trace(_text, max_lines=MAX_ACCESSES)
    return traces.parse_addresses(_text, max_items=MAX_ACCESSES)


@st.cache_data(max_entries=24, show_spinner=False)
def run_sim(cfg_tuple: tuple, trace_key: tuple, _trace: list) -> Cache:
    return Cache(CacheConfig(*cfg_tuple), log_limit=5000).run(_trace)


# --------------------------------------------------------------------------- #
# Charts
# --------------------------------------------------------------------------- #
def heatmap_zmax(cache: Cache, metric: str) -> int:
    return max(int(cache.heatmap(METRICS[metric]).max()), 1)


def heatmap_figure(cache: Cache, metric: str, zmax: int | None = None, show_bars: bool = True) -> go.Figure:
    """Set x way heatmap: one row per set, one square per way, coloured in four bands (see heat_key_html).
    With show_bars, each set's hits and misses are drawn as a stacked bar on the same row, to the right."""
    z = cache.heatmap(METRICS[metric])                     # shape (sets, ways)
    S, W = z.shape
    zmax = zmax or heatmap_zmax(cache, metric)
    sets = np.arange(S)
    show_bars = show_bars and S > 1                        # fully associative: one set, nothing to break down
    height = int(min(max(110 + S * 15, 260), 900)) if S > 1 else 190
    heat = go.Heatmap(
        z=z, x=np.arange(W), y=sets, zmin=0, zmax=zmax, colorscale=heat_colorscale(zmax), showscale=False,
        xgap=2 if W <= 64 else 0, ygap=2 if S <= 64 else 0,
        hovertemplate="Set %{y}, way %{x}<br>" + metric + ": %{z:,}<extra></extra>")
    if not show_bars:
        fig = go.Figure(heat)
        fig.update_xaxes(title="Way", dtick=1 if W <= 32 else None, showgrid=False, zeroline=False)
        fig.update_yaxes(title="Set", autorange="reversed", dtick=1 if S <= 32 else None, showgrid=False, zeroline=False)
        fig.update_layout(height=height, margin=dict(l=8, r=8, t=12, b=8))
        return fig
    frac = min(0.6, 0.25 + 0.05 * W)                       # narrow heatmap for caches with few ways
    fig = make_subplots(rows=1, cols=2, shared_yaxes=True, column_widths=[frac, 1 - frac],
                        horizontal_spacing=0.035,
                        subplot_titles=("Cache lines", "Hits and misses per set"))
    fig.add_trace(heat, 1, 1)
    mt = cache.set_miss_types
    kinds = np.stack([mt["compulsory"], mt["capacity"], mt["conflict"]], axis=1)   # shown when hovering a miss bar
    fig.add_trace(go.Bar(y=sets, x=cache.set_hits, orientation="h", name="Hits", marker_color=COLORS["Hits"],
                         marker_line_width=0, showlegend=False,
                         hovertemplate="Set %{y}<br>Hits: %{x:,}<extra></extra>"), 1, 2)
    fig.add_trace(go.Bar(y=sets, x=kinds.sum(axis=1), orientation="h", name="Misses", marker_color=COLORS["Conflict"],
                         marker_line_width=0, showlegend=False, customdata=kinds,
                         hovertemplate="Set %{y}<br>Misses: %{x:,}<br>compulsory %{customdata[0]:,} · capacity "
                                       "%{customdata[1]:,} · conflict %{customdata[2]:,}<extra></extra>"), 1, 2)
    fig.update_layout(barmode="stack", bargap=0.2 if S <= 64 else 0)
    fig.update_xaxes(title="Way", dtick=1 if W <= 32 else None, showgrid=False, zeroline=False, row=1, col=1)
    fig.update_xaxes(title="Accesses", row=1, col=2)
    fig.update_yaxes(title="Set", autorange="reversed", dtick=1 if S <= 32 else None, showgrid=False, zeroline=False,
                     row=1, col=1)
    fig.update_annotations(font=dict(size=13), xanchor="left", x=0)
    fig.layout.annotations[1].update(x=frac + 0.035)
    fig.update_layout(height=height, margin=dict(l=8, r=8, t=36, b=8))
    return fig


def heat_key_html(metric: str, zmax: int, bars: bool = True) -> str:
    """Colour key shown above the heatmap: one colour, darker = more; bars are hits (green) and misses (red)."""
    _, bands = heat_bins(zmax)
    item = lambda k, text: f'<span class="hk-i" style="--k:{k}"><i></i>{text}</span>'
    sq = item(HEAT_EMPTY, "0 (unused)") + "".join(
        item(HEAT_STEPS[k], f"{lo:,}" if lo == hi else f"{lo:,}–{hi:,}") for k, lo, hi in bands)
    out = (f'<div class="hkey"><div class="hk-g"><span class="hk-t">Squares: darker = more {metric.lower()}</span>'
           f'{sq}</div>')
    if bars:
        out += ('<div class="hk-g"><span class="hk-t">Bars:</span>'
                + item(CV["Hits"], "Hits") + item(CV["Conflict"], "Misses") + "</div>")
    return out + "</div>"


def hit_rate_figure(runs: list[tuple[str, Cache]], recent: bool = True) -> go.Figure:
    """Overall (cumulative) hit rate; with ``recent``, also a faint line for the last ~1% of accesses."""
    fig = go.Figure()
    for i, (label, cache) in enumerate(runs):
        flags = np.frombuffer(bytes(cache.hit_flags), dtype=np.uint8).astype(float)
        n = len(flags)
        if n == 0:
            continue
        color = SERIES[i % 2]
        x = np.arange(1, n + 1)
        cum = np.cumsum(flags) / x
        step = max(n // 1500, 1)
        name = f"Cache {label}" if len(runs) > 1 else "Overall"
        if recent and n >= 64:
            win = max(n // 100, 8)
            rolling = np.convolve(flags, np.ones(win) / win, mode="valid")
            fig.add_trace(go.Scatter(x=x[win - 1::step], y=rolling[::step], mode="lines",
                                     name=f"Recent (last {win})", line=dict(color=color, width=1),
                                     opacity=0.35, hovertemplate="%{y:.1%}<extra></extra>"))
        fig.add_trace(go.Scatter(x=x[::step], y=cum[::step], mode="lines+markers" if n <= 64 else "lines",
                                 name=name, line=dict(color=color, width=2.4), marker=dict(size=6),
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
    leg = "".join(f'<span><i style="background:{CV[k.capitalize()]}"></i>{k.capitalize()} <b>{getattr(s, k):,}</b></span>'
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
        return [(neutral, "No addresses", "There is nothing to analyse.")]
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
                        f"{pct(unused / S)} of the cache stayed empty for these addresses."))
    if s.misses:
        conf, cap, comp = s.conflict / s.misses, s.capacity / s.misses, s.compulsory / s.misses
        if conf >= 0.3:
            out.append((CV["Conflict"], f"Conflict misses are {pct(conf)} of misses",
                        "A fully associative cache of the same size would have hit. More ways (higher "
                        "associativity) would help."))
        if cap >= 0.3:
            out.append((CV["Capacity"], f"Capacity misses are {pct(cap)} of misses",
                        "The data used does not fit in the cache. A bigger cache would help."))
        if comp >= 0.5:
            out.append((CV["Compulsory"], f"Compulsory misses are {pct(comp)} of misses",
                        "Most data is touched only once. Larger blocks bring in more neighbours per miss."))
    if s.hit_rate >= 0.95:
        out.append((CV["Hits"], f"Good locality: {pct(s.hit_rate)} hits",
                    "These addresses reuse their data well and fit in this cache."))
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


def header() -> None:
    html(f"""<div class="hdr">{logo(46)}<div><div class="ttl">Cache Heatmap Simulator</div>
<div class="sub">Set up a cache, type some memory addresses, and see where each access goes and why it misses.</div></div></div>""")


# --------------------------------------------------------------------------- #
# Sidebar: the main settings first, everything else under "More options"
# --------------------------------------------------------------------------- #
with st.sidebar:
    html('<div class="sbh">Cache A</div>')
    cache_box = st.container()
    html('<div class="sbh next">Addresses</div>')
    addr_box = st.container()
adv = st.sidebar.expander("More options", icon=":material/tune:")
st.sidebar.button("Reset to defaults", icon=":material/restart_alt:", on_click=reset_defaults, width="stretch",
                  help="Put every setting back to the value the app opens with.")
# Apply typed text quickly: the address box and the number boxes normally update only when you press
# Ctrl+Enter or click elsewhere. This sends that key press for you 0.6 s after you stop typing.
# (Placed in the sidebar so it is installed even when the page stops early, e.g. with no addresses.)
st.sidebar.html("""<script>
(() => {
  if (window.__autoApply1) return;
  window.__autoApply1 = true;
  const timers = new WeakMap();
  document.addEventListener("input", (e) => {
    const el = e.target;
    if (!el?.closest?.('[data-testid="stSidebar"]')) return;
    const area = el.tagName === "TEXTAREA", num = el.tagName === "INPUT" && el.type === "number";
    if (!area && !num) return;
    clearTimeout(timers.get(el));
    timers.set(el, setTimeout(() => el.dispatchEvent(new KeyboardEvent("keydown",
      {key: "Enter", code: "Enter", ctrlKey: area, bubbles: true, cancelable: true})), area ? 600 : 500));
  }, true);
})();
</script>""", unsafe_allow_javascript=True)

shared = dict(address_bits=int(ss.addr_bits), hit_time=float(ss.hit_time),
              miss_penalty=float(ss.miss_pen), seed=int(ss.seed))
cfg_a = config_widgets("a", [cache_box] * 4 + [adv] * 2, shared)
trace_key, trace_text = address_widgets(addr_box, adv)
with adv:
    st.number_input("Hit time (cycles)", 0.0, 1000.0, step=0.5, key="hit_time")
    st.number_input("Miss penalty (cycles)", 0.0, 10000.0, step=5.0, key="miss_pen")
    st.number_input("Address width (bits)", 8, 64, key="addr_bits")
    st.number_input("Random seed", 0, 2**31 - 1, key="seed",
                    help="Used by the Random replacement policy, so its runs can be repeated.")

# --------------------------------------------------------------------------- #
# Simulation
# --------------------------------------------------------------------------- #
if cfg_a is None:
    st.stop()
trace, trace_warnings = build_trace(trace_key, trace_text)
n_writes = sum(w for _, w in trace)


def count(n: int, word: str, many: str | None = None) -> str:
    return f"{n:,} {word if n == 1 else (many or word + 's')}"


addr_box.caption(f"{count(len(trace), 'access', 'accesses')}: {count(len(trace) - n_writes, 'read')}, "
                 f"{count(n_writes, 'write')}"
                 + (" · from the uploaded file (remove it under More options to type addresses)"
                    if trace_key[0] == "file" else ""))
for w in trace_warnings[:5]:
    addr_box.warning(w, icon=":material/warning:")
if not trace:
    header()
    st.info("Type at least one memory address in the sidebar, for example `0x00, 0x04, 0x400`.",
            icon=":material/edit:")
    st.stop()
try:
    with st.spinner("Simulating..."):
        cache_a = run_sim(astuple(cfg_a), trace_key, trace)
except ValueError as e:
    st.error(f"{e} Increase the address width under More options in the sidebar.")
    st.stop()

header()

html(f'<div class="lbl-sm">{icon("layers", 15)}Try an example</div>')
active = active_scenario() if trace_key[0] == "text" else None   # a loaded file replaces the example
cols = st.columns(len(SCENARIOS))
for col, (name, sc) in zip(cols, SCENARIOS.items()):
    col.button(name, help=sc["desc"] + (" Click again to deselect it." if name == active else ""),
               icon=":material/check:" if name == active else sc["icon"],
               type="primary" if name == active else "secondary", on_click=apply_scenario, args=(name,),
               width="stretch", key=f"scn_{name}")
if active:
    html(f'<div class="scn-note"><b>{active}:</b> {SCENARIOS[active]["desc"]} '
         f'Open <b>Compare</b> to see Cache A and Cache B side by side.</div>')

tab_heat, tab_live, tab_step, tab_cmp, tab_help = st.tabs(
    [":material/grid_view: Heatmap", ":material/play_circle: Live simulation", ":material/touch_app: Step-by-step",
     ":material/compare_arrows: Compare",
     ":material/menu_book: How it works"])

# ============================ Heatmap & results ============================= #
with tab_heat:
    html(kpi_html(cache_a))

    html(f'<div class="lbl-sm">{icon("bulb", 15)}What happened</div>'
         f'<div class="story">{insights_html(cache_a)}</div>')

    with st.container(border=True):
        multi = cache_a.cfg.num_sets > 1
        sub = ("Each row is a set and each square is one cache line. Hover a square for its exact count."
               if multi else "Fully associative: there is only one set, so one row holds every line.")
        section("Where did the accesses go?", sub, "grid")
        metric = st.segmented_control("Color by", list(METRICS), key="metric_a") or "Accesses"
        html(heat_key_html(metric, heatmap_zmax(cache_a, metric), bars=multi))
        plot(heatmap_figure(cache_a, metric), key="heat_a")

    with st.container(border=True):
        section("Hit rate over time", ic="trend")
        plot(hit_rate_figure([("A", cache_a)]), key="rate_a")

    log_title = (f"Access log ({len(cache_a.log):,} accesses)" if len(cache_a.log) == len(trace)
                 else f"Access log (first {len(cache_a.log):,} accesses)")
    with st.expander(log_title, icon=":material/list:"):
        st.dataframe(style_log(log_frame(cache_a)), width="stretch", hide_index=True, height=380)


# ============================ Live simulation =============================== #
with tab_live:
    st.html(live_sim_html(cache_a, len(trace), HEAT_SCALE),
            unsafe_allow_javascript=True)


# ============================ Step-by-step ================================== #
def step_reset(cfg: CacheConfig) -> None:
    ss.step_cache = Cache(cfg, log_limit=10**7)
    ss.step_pos = 0
    ss.step_last = None
    ss.step_error = None


def step_manual() -> None:
    try:
        addr = traces.parse_number(ss.step_addr.strip() or "0")
    except ValueError:
        ss.step_error = f"'{ss.step_addr}' is not an address. Use hex like 0x1A2B or a decimal number."
        return
    try:
        ss.step_last = ss.step_cache.access(addr, ss.step_op == "Write")
        ss.step_error = None
    except ValueError as e:
        ss.step_error = f"Could not use '{ss.step_addr}': {e}"


def step_trace(n: int, trace: list) -> None:
    ss.step_error = None
    for _ in range(n):
        if ss.step_pos >= len(trace):
            ss.step_error = "That was the last address in the list. Press Reset to start again."
            break
        addr, w = trace[ss.step_pos]
        ss.step_pos += 1
        try:
            ss.step_last = ss.step_cache.access(addr, w)
        except ValueError as e:
            ss.step_error = str(e)
            break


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


with tab_step:
    step_key = (astuple(cfg_a), trace_key)
    if ss.get("step_key") != step_key:
        used = "step_cache" in ss and len(ss.step_cache.log) > 0    # only tell the user if they had stepped
        ss.step_key = step_key
        step_reset(cfg_a)
        if used:
            st.toast("Settings changed - the step-by-step cache was reset.")

    c1, c2 = st.columns([3, 2], vertical_alignment="bottom")
    with c1, st.form("step_form", border=False, enter_to_submit=True):
        f1, f2, f3 = st.columns([2.2, 1.6, 1.2], vertical_alignment="bottom")
        f1.text_input("Address (hex or decimal)", key="step_addr", placeholder="e.g. 0x1A2B")
        f2.segmented_control("Operation", ["Read", "Write"], key="step_op")
        f3.form_submit_button("Access", type="primary", icon=":material/keyboard_return:",
                              on_click=step_manual, width="stretch")
    b1, b2 = c2.columns(2)
    nxt = trace[ss.step_pos] if ss.step_pos < len(trace) else None
    b1.button("Next address", icon=":material/skip_next:", on_click=step_trace, args=(1, trace),
              width="stretch", disabled=nxt is None,
              help=(f"Access {'W ' if nxt[1] else ''}{nxt[0]:#x} (number {ss.step_pos + 1:,} of {len(trace):,} "
                    "in the sidebar list)." if nxt else "All addresses in the list have been used."))
    b2.button("Reset", icon=":material/restart_alt:", on_click=step_reset, args=(cfg_a,), width="stretch",
              help="Empty the cache and start the address list from the beginning.")
    if ss.step_error:
        st.warning(ss.step_error)

    sc: Cache = ss.step_cache
    st.html(live_sim_html(sc, len(sc.log), HEAT_SCALE, mode="manual"),
            unsafe_allow_javascript=True)


# ============================ Compare ======================================= #
with tab_cmp:
    with st.container(border=True):
        h1, h2 = st.columns([4, 1], vertical_alignment="center")
        with h1:
            section("Cache B", "Uses the same addresses as Cache A, so only the cache design differs.")
        h2.button("Copy Cache A", icon=":material/content_copy:", on_click=copy_a_to_b, width="stretch",
                  help="Give Cache B the same settings as Cache A, then change one thing.")
        r1 = st.columns(4)
        wp = st.expander("Write policy", icon=":material/edit:")
        r2 = wp.columns(2)
        cfg_b = config_widgets("b", [r1[0], r1[1], r1[2], r1[3], r2[0], r2[1]], shared)
    cache_b = None
    if cfg_b is not None:
        try:
            cache_b = run_sim(astuple(cfg_b), trace_key, trace)
        except ValueError as e:
            st.error(str(e))
    if cache_b is not None:
        sa, sb_ = cache_a.stats, cache_b.stats
        mem_a, mem_b = sa.writebacks + sa.mem_writes, sb_.writebacks + sb_.mem_writes
        mem_txt = (f" Writes sent to memory: <b>A {mem_a:,}</b>, <b>B {mem_b:,}</b>."
                   if mem_a != mem_b else "")
        if abs(sa.hit_rate - sb_.hit_rate) < 1e-9:
            html(f'<div class="win tie">Both caches have the same hit rate ({pct(sa.hit_rate)}).{mem_txt}</div>')
        else:
            win, lose, wn = (cache_a, cache_b, "A") if sa.hit_rate > sb_.hit_rate else (cache_b, cache_a, "B")
            speed = lose.amat / win.amat if win.amat else float("inf")
            html(f'<div class="win"><b>Cache {wn} performs better:</b> {pct(win.stats.hit_rate)} vs '
                 f'{pct(lose.stats.hit_rate)} hit rate, AMAT {win.amat:.1f} vs {lose.amat:.1f} cycles '
                 f'({speed:.2f}× faster). Conflict misses: {win.stats.conflict:,} vs {lose.stats.conflict:,}.</div>')

        html(f'<div class="rowlbl" style="--k:{CV_SERIES[0]}"><i></i>Cache A</div>')
        html(kpi_html(cache_a))
        html(f'<div class="rowlbl" style="--k:{CV_SERIES[1]}"><i></i>Cache B <small>(change compared with A)</small></div>')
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
        if same_scale:
            html(heat_key_html(cmp_metric, zmax, bars=False))
        for col, (lbl, c, cache_x, k) in zip(st.columns(2, gap="large"),
                                             (("A", 0, cache_a, "cmp_a"), ("B", 1, cache_b, "cmp_b"))):
            with col:
                cx = cache_x.cfg
                html(f'<div class="rowlbl" style="--k:{CV_SERIES[c]}"><i></i>{lbl} <small>{cx.num_sets} set'
                     f'{"s" if cx.num_sets != 1 else ""} × {cx.ways} way{"s" if cx.ways != 1 else ""}</small></div>')
                if not same_scale:
                    html(heat_key_html(cmp_metric, heatmap_zmax(cache_x, cmp_metric), bars=False))
                plot(heatmap_figure(cache_x, cmp_metric, zmax, show_bars=False), key=k)

        section("Hit rate over time", ic="trend", out=True)
        plot(hit_rate_figure([("A", cache_a), ("B", cache_b)], recent=False), key="cmp_rate")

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
* Darker squares were used more. One dark row among grey rows means many blocks compete for one set.
* The bars on the right show each set's hits (green) and misses (red). Hover a red bar to see the miss types.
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
    section("Typing addresses", ic="list", out=True)
    st.code("""0x1000              # a read (hex)
4096                # a read (decimal, same address)
W 0x2000            # a write: put W in front
R 0x2004            # R for a read is optional
0x00, 0x04, 0x400   # several addresses on one line, separated by commas""", language="text")
    st.caption(f"`#` starts a comment. Up to {MAX_ACCESSES:,} addresses. A longer list can be loaded from a text "
               "file under More options (one access per line).")

# Collapse the sidebar when the user scrolls the main page (installed once per browser tab).
# Only real user scrolling counts (wheel, touch, scroll keys): opening the sidebar re-flows the page and
# shifts its scroll position, which must not close the sidebar again.
st.html("""<script>
(() => {
  if (window.__sbAutoHide2) return;
  window.__sbAutoHide2 = true;
  const SB = '[data-testid="stSidebar"]';
  let openedAt = 0;
  const isOpen = () => document.querySelector(SB)?.getAttribute("data-collapsed") === "false";
  new MutationObserver(() => { if (isOpen() && !openedAt) openedAt = Date.now(); if (!isOpen()) openedAt = 0; })
    .observe(document.body, {subtree: true, attributes: true, attributeFilter: ["data-collapsed"]});
  const hide = (e) => {
    if (!isOpen() || e.target?.closest?.(SB)) return;
    if (openedAt && Date.now() - openedAt < 700) return;
    document.querySelector('[data-testid="stSidebarCollapseButton"] button')?.click();
  };
  document.addEventListener("wheel", (e) => { if (Math.abs(e.deltaY) > 2) hide(e); }, {capture: true, passive: true});
  document.addEventListener("touchmove", hide, {capture: true, passive: true});
  document.addEventListener("keydown", (e) => {
    if (!["PageDown", "PageUp", "ArrowDown", "ArrowUp", " ", "Home", "End"].includes(e.key)) return;
    if (e.target?.closest?.("input,textarea,select,[contenteditable],[role=slider],[role=listbox]," + SB)) return;
    hide(e);
  }, true);
})();
</script>""", unsafe_allow_javascript=True)
