"""Visual design for the Streamlit app: one clean light theme.

White cards on a soft grey page, slate text, a single indigo accent, Plus Jakarta Sans for text and
JetBrains Mono only for addresses and bit patterns. Hits and the three miss types keep one colour each
everywhere in the app.
"""

import plotly.io as _pio

# Colour roles ---------------------------------------------------------------- #
ACCENT = "#4F46E5"                                    # indigo: buttons, selection, highlights
COLORS = {"Hits": "#059669", "Compulsory": "#0284C7", "Capacity": "#D97706", "Conflict": "#DC2626"}
SERIES = ["#4F46E5", "#0D9488"]                       # cache A, cache B

# Heatmap: one colour, light to dark (darker = used more), plus a faint grey for unused lines.
HEAT_STEPS = ["#A5B4FC", "#6366F1", "#4338CA", "#1E1B4B"]   # light to dark indigo
HEAT_STEP_NAMES = ["low", "medium", "high", "very high"]
HEAT_EMPTY = "rgba(148,163,184,0.22)"


def heat_bins(zmax: int) -> tuple[list[int], list[tuple[int, int, int]]]:
    """Split 1..zmax into 4 equal bands. Returns the band edges and (band, lo, hi) for the non-empty bands."""
    zmax = max(int(zmax), 1)
    edges = [0, zmax // 4, zmax // 2, zmax * 3 // 4, zmax]
    return edges, [(k, edges[k] + 1, edges[k + 1]) for k in range(4) if edges[k + 1] >= edges[k] + 1]


def heat_colorscale(zmax: int) -> list:
    """Stepped Plotly colorscale matching heat_bins (whole counts never sit on a band edge)."""
    zmax = max(int(zmax), 1)
    edges, _ = heat_bins(zmax)
    stops = [[0.0, HEAT_EMPTY], [0.5 / zmax, HEAT_EMPTY]]
    for k in range(4):
        p1 = 1.0 if k == 3 else (edges[k + 1] + 0.5) / zmax
        stops += [[(edges[k] + 0.5) / zmax, HEAT_STEPS[k]], [p1, HEAT_STEPS[k]]]
    return stops


def _quartile_scale(empty: str) -> list:
    """The same bands on a 0..1 scale (for the small heatmap in the animated view)."""
    out = [[0.0, empty], [1e-6, empty]]
    for k, c in enumerate(HEAT_STEPS):
        out += [[max(k / 4, 1e-6), c], [(k + 1) / 4, c]]
    return out


HEAT_SCALE = _quartile_scale("#EEF2F6")

PLOTLY_CONFIG = {"displayModeBar": False}
_pio.templates.default = "plotly"   # let the Streamlit chart theme apply

# The same roles as CSS variables, for HTML built in app.py and live_sim.py.
CV = {"Hits": "var(--hit)", "Compulsory": "var(--comp)", "Capacity": "var(--cap)", "Conflict": "var(--conf)"}
CV_SERIES = ["var(--sa)", "var(--sb)"]

# Line icons (Lucide style, drawn with the current text color) --------------- #
_ICON_PATHS = {
    "grid": '<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/>'
            '<rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/>',
    "trend": '<path d="M3 17l6-6 4 4 8-8"/><path d="M15 7h6v6"/>',
    "bulb": '<path d="M9 18h6M10 22h4"/><path d="M12 2a7 7 0 0 0-4 12.7V17h8v-2.3A7 7 0 0 0 12 2z"/>',
    "list": '<path d="M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01"/>',
    "layers": '<path d="M12 2l10 5-10 5L2 7z"/><path d="M2 17l10 5 10-5M2 12l10 5 10-5"/>',
    "split": '<path d="M4 7h16M4 12h16M4 17h10"/>',
    "clock": '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
}


def icon(name: str, size: int = 16) -> str:
    return (f'<svg class="ic" width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
            f'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">{_ICON_PATHS[name]}</svg>')


def logo(size: int = 40) -> str:
    """App logo: a 3 x 3 grid of cache lines, shaded like a heatmap, with one hot line."""
    shades = [.35, .6, .35, .6, 1, .5, .35, .5, .25]
    cells = "".join(
        f'<rect x="{4 + (i % 3) * 7}" y="{4 + (i // 3) * 7}" width="6" height="6" rx="1.4" fill="currentColor" '
        f'fill-opacity="{a}"/>' for i, a in enumerate(shades))
    return (f'<div class="logo" style="width:{size}px;height:{size}px;border-radius:{size // 4}px">'
            f'<svg width="{int(size * 0.7)}" height="{int(size * 0.7)}" viewBox="1 1 26 26">{cells}</svg></div>')


CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;500;600&family=Plus+Jakarta+Sans:wght@400;500;600;700&display=swap');
:root{--bg:#F6F7F9;--card:#FFFFFF;--card2:#F8FAFC;--deep:#EEF2F6;--line:#E3E8EF;--line2:#CBD5E1;
--text:#0F172A;--t2:#1E293B;--t3:#334155;--muted:#64748B;--faint:#94A3B8;
--gold:#4F46E5;--gold2:#4338CA;--gold3:#6366F1;
--hit:#059669;--comp:#0284C7;--cap:#D97706;--conf:#DC2626;--sa:#4F46E5;--sb:#0D9488;
--mono:'JetBrains Mono',ui-monospace,monospace;--shadow:0 1px 2px rgba(15,23,42,.05),0 1px 3px rgba(15,23,42,.04);}
/* no Streamlit top bar or menu: keep only the "open sidebar" button */
header[data-testid="stHeader"]{background:transparent;height:0;min-height:0;overflow:visible;}
[data-testid="stMainMenu"],[data-testid="stDecoration"],[data-testid="stStatusWidget"],[data-testid="InputInstructions"]{display:none;}
[data-testid="stExpandSidebarButton"]{position:fixed;top:1rem;left:1rem;z-index:1000;}
.block-container{padding-top:1.6rem;max-width:1320px;}
.ic{flex-shrink:0;vertical-align:middle;}
::selection{background:#C7D2FE;color:var(--text);}

/* sidebar */
section[data-testid="stSidebar"]{border-right:1px solid var(--line);}
.sbh{font-size:.95rem;font-weight:700;color:var(--text);margin:.4rem 0 .3rem;}
.sbh.next{margin-top:1.2rem;padding-top:1rem;border-top:1px solid var(--line);}

/* header */
.hdr{display:flex;align-items:center;gap:.9rem;margin-bottom:1.2rem;}
.logo{color:var(--gold);background:#EEF2FF;border:1px solid #E0E7FF;display:flex;align-items:center;justify-content:center;flex-shrink:0;}
.ttl{font-size:1.7rem;font-weight:700;letter-spacing:-.02em;line-height:1.15;color:var(--text);}
.sub{color:var(--muted);font-size:.95rem;margin-top:.15rem;}
.lbl-sm{display:flex;align-items:center;gap:.45rem;font-size:.9rem;font-weight:600;color:var(--t3);margin:.1rem 0 .5rem;}
.lbl-sm .ic{color:var(--gold);}
.scn-note{font-size:.88rem;color:var(--t3);background:#EEF2FF;border:1px solid #E0E7FF;border-radius:10px;
padding:.55rem .8rem;margin:.1rem 0 .4rem;}

/* tabs and buttons */
.stTabs [data-baseweb="tab"] p{font-size:15px;font-weight:500;}
.stTabs [data-baseweb="tab"][aria-selected="true"] p{font-weight:600;}
.stButton>button,.stDownloadButton>button,.stFormSubmitButton>button{border-radius:10px;font-weight:500;}

/* bordered containers become white panels */
div[data-testid="stVerticalBlockBorderWrapper"],div[data-testid="stVerticalBlock"][class*="border"]{background:var(--card);
border-color:var(--line)!important;border-radius:14px!important;box-shadow:var(--shadow);}

/* section titles */
.sec{margin:.1rem 0 .7rem;}
.sec .row{display:flex;align-items:center;gap:.5rem;}
.sec .ic{color:var(--gold);}
.sec .t{font-size:1.15rem;font-weight:700;color:var(--text);}
.sec .s{color:var(--muted);font-size:.85rem;margin-top:.15rem;}
.sec.out{margin:1.8rem 0 .7rem;}

/* stat cards */
.kpis{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin:.2rem 0 1.2rem;}
.kpi{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:.9rem 1rem;box-shadow:var(--shadow);}
.kpi .lbl{font-size:.85rem;font-weight:600;color:var(--muted);}
.kpi .val{font-size:1.65rem;font-weight:700;letter-spacing:-.02em;line-height:1.2;margin-top:.35rem;white-space:nowrap;
color:var(--text);font-variant-numeric:tabular-nums;}
.kpi .val small{font-size:.8rem;font-weight:500;color:var(--muted);margin-left:.3rem;}
.kpi .sub2{font-size:.8rem;color:var(--muted);margin-top:.45rem;font-variant-numeric:tabular-nums;}
.track{display:flex;height:6px;border-radius:99px;overflow:hidden;margin-top:.6rem;background:var(--deep);}
.track span{display:block;height:100%;}
.leg{display:flex;flex-wrap:wrap;gap:.2rem .7rem;margin-top:.45rem;font-size:.78rem;color:var(--muted);}
.leg i{display:inline-block;width:7px;height:7px;border-radius:50%;margin-right:.3rem;vertical-align:middle;}
.leg b{color:var(--text);font-weight:600;}
.delta{display:inline-block;font-size:.78rem;font-weight:600;margin-left:.45rem;vertical-align:middle;}
.delta.good{color:var(--hit);} .delta.bad{color:var(--conf);} .delta.flat{color:var(--faint);}
@media(max-width:1000px){.kpis{grid-template-columns:1fr 1fr}}

/* findings */
.ins{display:flex;gap:.65rem;padding:.75rem .9rem;border-radius:12px;background:var(--card);border:1px solid var(--line);
border-left:3px solid var(--k);box-shadow:var(--shadow);}
.ins .t{font-weight:600;font-size:.9rem;color:var(--text);margin-bottom:.15rem;}
.ins .d{font-size:.84rem;color:var(--muted);line-height:1.5;}
.story{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:10px;margin-bottom:1.2rem;}

/* heatmap colour key */
.hkey{display:flex;flex-wrap:wrap;gap:.5rem 1.6rem;margin:.2rem 0 .3rem;}
.hk-g{display:flex;flex-wrap:wrap;align-items:center;gap:.35rem .9rem;}
.hk-t{font-size:.82rem;font-weight:600;color:var(--muted);}
.hk-i{display:inline-flex;align-items:center;gap:.35rem;font-size:.82rem;color:var(--t3);white-space:nowrap;}
.hk-i i{width:13px;height:13px;border-radius:4px;background:var(--k);flex:none;}
.hk-i b{font-weight:500;font-size:.78rem;color:var(--muted);}

/* address split (How it works) */
.split{display:flex;gap:5px;margin:.1rem 0 1rem;}
.seg{border-radius:10px;padding:.55rem .7rem;flex:var(--w) 1 0;min-width:80px;background:var(--card);border:1px solid var(--line);border-top:3px solid var(--k);}
/* the address box in the sidebar: monospace so the columns of addresses line up */
[data-testid="stSidebar"] textarea{font-family:var(--mono)!important;font-size:12.5px!important;line-height:1.55!important;}
.seg .bits{font-family:var(--mono);font-size:.84rem;word-break:break-all;letter-spacing:.04em;color:var(--text);}
.seg .cap{font-size:.75rem;margin-top:.35rem;color:var(--muted);}
.seg .cap b{color:var(--k);margin-left:.35rem;font-family:var(--mono);}

/* compare */
.win{padding:.8rem 1rem;border-radius:12px;margin:.2rem 0 1rem;font-size:.92rem;background:#ECFDF5;border:1px solid #A7F3D0;color:var(--t2);}
.win b{color:var(--text);}
.win.tie{background:var(--card2);border-color:var(--line);}
.rowlbl{font-size:.9rem;font-weight:700;color:var(--text);margin:1rem 0 .5rem;display:flex;align-items:center;gap:.5rem;}
.rowlbl i{width:10px;height:10px;border-radius:3px;background:var(--k);display:inline-block;}
.rowlbl small{font-weight:500;color:var(--muted);font-size:.82rem;}

/* help */
.cards3{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin:.3rem 0 .9rem;}
.ccard{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:.9rem 1rem;border-top:3px solid var(--k);box-shadow:var(--shadow);}
.ccard .h{font-size:1rem;font-weight:700;color:var(--text);margin-bottom:.3rem;}
.ccard .d{font-size:.86rem;color:var(--muted);line-height:1.55;}
@media(max-width:900px){.cards3{grid-template-columns:1fr}}
</style>
"""
