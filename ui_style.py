"""Visual design for the Streamlit app - the "espresso" theme from
cache_heatmap_simulator.html: warm espresso backgrounds, alabaster text,
an amber-gold accent, Playfair Display headings and JetBrains Mono numbers.
"""

import plotly.io as _pio

# Palette (taken from the reference design) ---------------------------------- #
ESPRESSO = {"950": "#120E0C", "900": "#1A1512", "850": "#1E1815", "800": "#221C18", "750": "#27201B",
            "700": "#2C241E", "600": "#362D27", "500": "#4A3E36"}
ALABASTER = {"100": "#F5F1EA", "200": "#E8E1D5", "300": "#CFC7BA", "400": "#A69E92", "500": "#7D7469"}
GOLD = {"300": "#F2D3A4", "400": "#EBC58E", "500": "#E5B87A", "600": "#C99856", "700": "#9E7338"}

ACCENT = GOLD["500"]
HIT = "#6EE7B7"
COMPULSORY = "#7DD3FC"
CAPACITY = "#E5B87A"
CONFLICT = "#F87171"
COLORS = {"Hits": HIT, "Compulsory": COMPULSORY, "Capacity": CAPACITY, "Conflict": CONFLICT}
SERIES = [GOLD["500"], COMPULSORY]          # cache A, cache B

# Heatmap: four clearly different colour bands (low -> very high) plus a faint grey for unused lines.
# The same colours work on both themes, so the theme toggle never has to recolour the heatmap.
HEAT_STEPS = ["#5B5BD6", "#B8408F", "#EE6C4D", "#F5BE3C"]   # indigo, magenta, coral, yellow
HEAT_STEP_NAMES = ["low", "medium", "high", "very high"]
HEAT_EMPTY = "rgba(140,130,120,0.18)"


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


HEAT_SCALE = _quartile_scale(ESPRESSO["750"])

PLOTLY_CONFIG = {"displayModeBar": False}
_pio.templates.default = "plotly"   # let the Streamlit chart theme apply

# Light ("Alabaster") variant: same hues, darkened so they read on a cream background.
LIGHT_COLORS = {"Hits": "#059669", "Compulsory": "#0284C7", "Capacity": "#B7832F", "Conflict": "#DC2626"}
LIGHT_SERIES = ["#9A6A2C", "#0284C7"]
LIGHT_HEAT_SCALE = _quartile_scale("#EFE8DD")


# Same roles as COLORS / SERIES, as CSS variables: HTML using these follows the theme instantly.
CV = {"Hits": "var(--hit)", "Compulsory": "var(--comp)", "Capacity": "var(--cap)", "Conflict": "var(--conf)"}
CV_SERIES = ["var(--sa)", "var(--sb)"]


def palette(light: bool) -> tuple[dict, list, list]:
    """(COLORS, SERIES, HEAT_SCALE) for the active theme."""
    return (LIGHT_COLORS, LIGHT_SERIES, LIGHT_HEAT_SCALE) if light else (COLORS, SERIES, HEAT_SCALE)


def theme_sync_js(want: str) -> str:
    """Browser side of the light / dark toggle.

    Installed once per tab. Clicking the toggle switches everything at the same instant in the
    browser: our design tokens (html[data-theme]) and Streamlit's own theme (picked through its
    hidden main menu) and the Plotly charts (recolored in place with Plotly.restyle).
    """
    import json
    pal = json.dumps({"dark": {"colors": COLORS, "series": SERIES, "heat": HEAT_SCALE},
                      "light": {"colors": LIGHT_COLORS, "series": LIGHT_SERIES, "heat": LIGHT_HEAT_SCALE}})
    return """<script>
(() => {
  const root = document.documentElement;
  if (!window.__theme) {
    const KEY = `stActiveTheme-${location.pathname}-v2`;
    const native = () => { try { return JSON.parse(localStorage.getItem(KEY)); } catch (e) { return null; } };
    const pickNative = (want) => {
      if (native() === want) return;
      const menu = document.querySelector('[data-testid="stMainMenu"] button') || document.querySelector('[data-testid="stMainMenu"]');
      if (!menu) return;
      menu.click();
      let tries = 0;
      const t = setInterval(() => {
        const item = document.querySelector(`[data-testid="stMainMenuItem-theme-${want}"]`);
        if (!item && ++tries < 80) return;
        clearInterval(t);
        if (item) item.click();
        let n = 0;
        const close = setInterval(() => {          // close the (invisible) menu again
          const list = document.querySelector('[data-testid="stMainMenuList"]');
          if (list && n % 4 === 0) {
            const esc = {key: "Escape", code: "Escape", keyCode: 27, bubbles: true};
            (document.activeElement || document.body).dispatchEvent(new KeyboardEvent("keydown", esc));
            list.dispatchEvent(new KeyboardEvent("keydown", esc));
          }
          if (list && n === 12) menu.click();
          if ((!list && n > 2) || ++n > 40) { clearInterval(close); document.activeElement?.blur?.(); }
        }, 25);
      }, 15);
    };
    const PAL = __PAL__;
    const recolor = (want) => {
      if (!window.Plotly) return;
      const to = PAL[want.toLowerCase()], from = PAL[want === "Light" ? "dark" : "light"];
      const swap = (src, dst) => Object.fromEntries(Object.keys(src).map(k => [String(src[k]).toLowerCase(), dst[k]]));
      const bars = swap(from.colors, to.colors), lines = swap(from.series, to.series);
      document.querySelectorAll(".js-plotly-plot").forEach(gd => {
        (gd.data || []).forEach((t, i) => {
          const upd = {};
          const mc = t.marker && typeof t.marker.color === "string" && bars[t.marker.color.toLowerCase()];
          if (mc) upd["marker.color"] = mc;
          const lc = t.line && typeof t.line.color === "string" && lines[t.line.color.toLowerCase()];
          if (lc) upd["line.color"] = lc;
          if (Object.keys(upd).length) window.Plotly.restyle(gd, upd, [i]);
        });
      });
    };
    let animTimer;
    window.__theme = {
      set(want, animate) {
        if (animate) {
          root.classList.add("theme-anim");
          clearTimeout(animTimer);
          animTimer = setTimeout(() => root.classList.remove("theme-anim"), 500);
        }
        root.dataset.theme = want.toLowerCase();
        recolor(want);
        setTimeout(() => pickNative(want), 0);
        // Streamlit redraws charts when its own theme changes; recolor again once that has happened.
        if (animate) [150, 400].forEach(ms => setTimeout(() => recolor(want), ms));
      },
    };
    document.addEventListener("click", (e) => {
      if (!e.target.closest?.(".st-key-theme_btn button")) return;
      window.__theme.set(root.dataset.theme === "light" ? "Dark" : "Light", true);
    }, true);
  }
  const want = "__WANT__";
  window.__theme.set(want, false);     // no-op when already in sync
})();
</script>""".replace("__WANT__", want).replace("__PAL__", pal)

# Line icons (Lucide style, drawn with the current text color) --------------- #
_ICON_PATHS = {
    "cpu": '<rect x="4" y="4" width="16" height="16" rx="2"/><rect x="9" y="9" width="6" height="6"/>'
           '<path d="M9 1v3M15 1v3M9 20v3M15 20v3M20 9h3M20 14h3M1 9h3M1 14h3"/>',
    "clock": '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    "activity": '<path d="M22 12h-4l-3 9L9 3l-3 9H2"/>',
    "grid": '<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/>'
            '<rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/>',
    "bars": '<path d="M3 3v18h18"/><path d="M8 17v-5M13 17V8M18 17v-9"/>',
    "trend": '<path d="M3 17l6-6 4 4 8-8"/><path d="M15 7h6v6"/>',
    "bulb": '<path d="M9 18h6M10 22h4"/><path d="M12 2a7 7 0 0 0-4 12.7V17h8v-2.3A7 7 0 0 0 12 2z"/>',
    "list": '<path d="M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01"/>',
    "layers": '<path d="M12 2l10 5-10 5L2 7z"/><path d="M2 17l10 5 10-5M2 12l10 5 10-5"/>',
    "split": '<path d="M4 7h16M4 12h16M4 17h10"/>',
}


def icon(name: str, size: int = 16) -> str:
    return (f'<svg class="ic" width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
            f'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">{_ICON_PATHS[name]}</svg>')


def logo(size: int = 40) -> str:
    """App logo: a 3 x 3 grid of cache lines, shaded like a heatmap, with one hot line."""
    shades = [.22, .5, .22, .5, 1, .38, .22, .38, .12]
    cells = "".join(
        f'<rect x="{4 + (i % 3) * 7}" y="{4 + (i // 3) * 7}" width="6" height="6" rx="1.4" fill="currentColor" '
        f'fill-opacity="{a}"/>' for i, a in enumerate(shades))
    return (f'<div class="logo" style="width:{size}px;height:{size}px;border-radius:{size // 4}px">'
            f'<svg width="{int(size * 0.7)}" height="{int(size * 0.7)}" viewBox="1 1 26 26">{cells}</svg></div>')


CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;500;600;700&family=Playfair+Display:wght@500;600;700&family=Plus+Jakarta+Sans:wght@400;500;600;700&display=swap');
:root{--bg:#1A1512;--card:#221C18;--card2:#1E1815;--deep:#120E0C;--line:#362D27;--line2:#4A3E36;
--text:#F5F1EA;--t2:#E8E1D5;--t3:#CFC7BA;--muted:#A69E92;--faint:#7D7469;
--gold:#E5B87A;--gold2:#F2D3A4;--gold3:#C99856;--hit:#6EE7B7;--comp:#7DD3FC;--cap:#E5B87A;--conf:#F87171;--sa:#E5B87A;--sb:#7DD3FC;
--mono:'JetBrains Mono',ui-monospace,monospace;--serif:'Playfair Display',Georgia,serif;}
.stApp{background-color:var(--bg);background-image:radial-gradient(rgba(229,184,122,.055) 1px,transparent 1px);background-size:22px 22px;}
/* no top bar: keep only the "open sidebar" button; the main menu stays in the page (the theme toggle uses it) but is invisible */
header[data-testid="stHeader"]{background:transparent;height:0;min-height:0;overflow:visible;}
[data-testid="stMainMenu"]{visibility:hidden;}
[data-testid="stExpandSidebarButton"]{position:fixed;top:1rem;left:1rem;z-index:1000;}
[data-testid="stDecoration"],[data-testid="stStatusWidget"]{display:none;}
.block-container{padding-top:1.4rem;max-width:1360px;}
.ic{flex-shrink:0;vertical-align:middle;}
code{color:var(--gold2)!important;background:var(--card2)!important;}
::selection{background:#E5B87A;color:#120E0C;}
::-webkit-scrollbar{width:6px;height:6px;} ::-webkit-scrollbar-track{background:var(--bg);}
::-webkit-scrollbar-thumb{background:var(--line);border-radius:99px;} ::-webkit-scrollbar-thumb:hover{background:var(--gold);}

/* sidebar */
section[data-testid="stSidebar"]{border-right:1px solid var(--line);}
.brandrow{display:flex;align-items:center;gap:.85rem;padding:0 0 1.1rem;margin-bottom:.4rem;border-bottom:1px solid var(--line);}
.logo{color:var(--gold);border-radius:12px;background:linear-gradient(135deg,rgba(229,184,122,.15),transparent),var(--deep);border:1px solid var(--line);
display:flex;align-items:center;justify-content:center;flex-shrink:0;box-shadow:0 0 24px -4px rgba(229,184,122,.16);}
.brand{font-size:14px;font-weight:600;letter-spacing:-.01em;color:var(--text);line-height:1.3;}
.sbh{display:flex;align-items:center;gap:.5rem;font-family:var(--mono);font-size:11px;font-weight:600;letter-spacing:.14em;
text-transform:uppercase;color:var(--muted);margin:1.3rem 0 .5rem;}
.sbh .ic{color:var(--gold);}
.asplit{margin:.9rem 0 .2rem;padding:.75rem .85rem;border-radius:12px;background:var(--bg);border:1px solid var(--line);font-family:var(--mono);}
.asplit .h{display:flex;flex-wrap:wrap;gap:.25rem .5rem;justify-content:space-between;font-size:10px;letter-spacing:.08em;text-transform:uppercase;color:var(--muted);}
.asplit .h b{white-space:nowrap;color:var(--gold);font-weight:600;letter-spacing:0;text-transform:none;}
.asplit .bar{display:flex;height:6px;border-radius:99px;overflow:hidden;margin:.6rem 0 .5rem;gap:2px;}
.asplit .bar span{display:block;height:100%;border-radius:99px;}
.asplit .k{display:flex;justify-content:space-between;font-size:10px;}
.sbfoot{margin-top:1.6rem;padding-top:.9rem;border-top:1px solid var(--line);font-family:var(--mono);font-size:10px;
letter-spacing:.06em;color:var(--faint);line-height:1.6;}

/* header */
.hdr{display:flex;align-items:center;gap:1.1rem;flex-wrap:wrap;
padding-bottom:1.4rem;margin-bottom:1.4rem;border-bottom:1px solid var(--line);}
.eyebrow{display:flex;align-items:center;gap:.5rem;font-family:var(--mono);font-size:10.5px;font-weight:700;letter-spacing:.18em;
text-transform:uppercase;color:var(--gold);}
.eyebrow:before{content:"";width:6px;height:6px;border-radius:50%;background:var(--gold);}
.ttl{font-family:var(--serif);font-size:2.35rem;font-weight:600;letter-spacing:-.01em;line-height:1.1;color:var(--text);margin:0 0 .3rem;}
.sub{color:var(--muted);font-size:.95rem;}
.hdr>.logo{flex:0 0 auto;}
.hdr>div:last-child{flex:1 1 auto;min-width:0;}
.meta{flex:0 0 auto;font-family:var(--mono);font-size:11.5px;line-height:1.75;text-align:right;color:var(--muted);background:var(--card);
border:1px solid var(--line);border-radius:14px;padding:.75rem 1rem;}
.meta b{color:var(--text);font-weight:600;}
.meta .wl{color:var(--gold);}
.lblrow{display:flex;justify-content:space-between;align-items:center;gap:1rem;flex-wrap:wrap;margin:.1rem 0 .55rem;}
.lbl-sm{display:flex;align-items:center;gap:.5rem;font-family:var(--mono);font-size:11px;font-weight:600;letter-spacing:.14em;
text-transform:uppercase;color:var(--muted);}
.lbl-sm .ic{color:var(--gold);}
.lblrow .note{font-size:.8rem;color:var(--muted);}

/* tabs and buttons */
.stTabs [data-baseweb="tab"] p{font-size:15px;font-weight:500;}
.stTabs [data-baseweb="tab"][aria-selected="true"] p{font-weight:600;}
.stButton>button,.stDownloadButton>button{border-radius:12px;font-weight:500;transition:all .15s;}
.stButton>button:hover{border-color:var(--gold);color:var(--text);box-shadow:0 0 24px -4px rgba(229,184,122,.16);}
button[data-testid="stBaseButton-primary"]{color:#120E0C!important;font-weight:600;}

/* bordered containers become espresso panels */
div[data-testid="stVerticalBlockBorderWrapper"],div[data-testid="stVerticalBlock"][class*="border"]{background:var(--card);border-color:var(--line)!important;border-radius:18px!important;}

/* section titles */
.sec{margin:.2rem 0 .8rem;}
.sec .row{display:flex;align-items:center;gap:.6rem;}
.sec .ic{color:var(--gold);}
.sec .t{font-family:var(--serif);font-size:1.3rem;font-weight:600;color:var(--text);letter-spacing:-.005em;}
.sec .s{color:var(--muted);font-size:.82rem;margin-top:.2rem;}
.sec.out{margin:2rem 0 .8rem;}

/* stat cards */
.kpis{display:grid;grid-template-columns:repeat(4,1fr);gap:14px;margin:.2rem 0 1.4rem;}
.kpi{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:1rem 1.05rem;box-shadow:0 4px 20px -2px rgba(0,0,0,.45);}
.kpi .lbl{font-family:var(--mono);font-size:10.5px;font-weight:600;letter-spacing:.16em;text-transform:uppercase;color:var(--muted);}
.kpi .val{font-family:var(--mono);font-size:1.6rem;font-weight:600;letter-spacing:-.02em;line-height:1.2;margin-top:.7rem;white-space:nowrap;color:var(--text);}
.kpi .val.gold{color:var(--gold);}
.kpi .val small{font-size:.78rem;font-weight:500;color:var(--muted);margin-left:.3rem;}
.kpi .sub2{font-family:var(--mono);font-size:11px;color:var(--muted);margin-top:.55rem;}
.track{display:flex;height:5px;border-radius:99px;overflow:hidden;margin-top:.75rem;background:var(--line);}
.track span{display:block;height:100%;}
.leg{display:flex;flex-wrap:wrap;gap:.2rem .7rem;margin-top:.5rem;font-family:var(--mono);font-size:10.5px;color:var(--t3);}
.leg i{display:inline-block;width:6px;height:6px;border-radius:50%;margin-right:.3rem;vertical-align:middle;}
.leg b{color:var(--text);font-weight:600;}
.delta{display:inline-block;font-family:var(--mono);font-size:11px;font-weight:600;margin-left:.45rem;vertical-align:middle;}
.delta.good{color:var(--hit);} .delta.bad{color:var(--conf);} .delta.flat{color:var(--faint);}
.kpis.compact{grid-template-columns:1fr 1fr;}
@media(max-width:1000px){.kpis{grid-template-columns:1fr 1fr}}

/* findings */
.fhdr{flex-wrap:wrap;display:flex;justify-content:space-between;align-items:center;gap:.6rem;padding-bottom:.85rem;margin-bottom:.9rem;border-bottom:1px solid var(--line);}
.fhdr .lbl-sm{color:var(--t2);}
.badge{font-family:var(--mono);font-size:9.5px;font-weight:600;letter-spacing:.1em;text-transform:uppercase;color:var(--gold);
border:1px solid rgba(229,184,122,.35);border-radius:99px;padding:.2rem .55rem;white-space:nowrap;}
.ins{display:flex;gap:.65rem;padding:.8rem .9rem;margin-bottom:.7rem;border-radius:12px;background:var(--card2);border:1px solid var(--line);}
.ins .dot{width:7px;height:7px;border-radius:50%;background:var(--k);margin-top:.45rem;flex-shrink:0;}
.ins .t{font-weight:600;font-size:.86rem;color:var(--text);margin-bottom:.2rem;}
.ins .d{font-size:.8rem;color:var(--muted);line-height:1.55;}
.story-h{margin:1.4rem 0 .6rem;color:var(--t2);}
.story{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:12px;margin-bottom:1.2rem;}
.story .ins{margin-bottom:0;}
.hkey{display:flex;flex-wrap:wrap;gap:.6rem 1.6rem;margin:.2rem 0 .4rem;padding:.6rem .8rem;border-radius:12px;
background:var(--card2);border:1px solid var(--line);}
.hk-g{display:flex;flex-wrap:wrap;align-items:center;gap:.35rem .9rem;}
.hk-t{font-family:var(--mono);font-size:10.5px;font-weight:600;letter-spacing:.1em;text-transform:uppercase;color:var(--muted);}
.hk-i{display:inline-flex;align-items:center;gap:.4rem;font-size:.8rem;color:var(--t2);white-space:nowrap;}
.hk-i i{width:14px;height:14px;border-radius:4px;background:var(--k);border:1px solid var(--line);flex:none;}
.hk-i b{font-family:var(--mono);font-weight:500;font-size:.75rem;color:var(--muted);}

[data-testid="InputInstructions"]{display:none;}
/* address split (How it works) */
.split{display:flex;gap:5px;margin:.1rem 0 1rem;}
.seg{border-radius:10px;padding:.55rem .7rem;flex:var(--w) 1 0;min-width:80px;background:var(--card);border:1px solid var(--line);border-top:3px solid var(--k);}
.seg .bits{font-family:var(--mono);font-size:.84rem;word-break:break-all;letter-spacing:.04em;color:var(--text);}
.seg .cap{font-family:var(--mono);font-size:10px;text-transform:uppercase;letter-spacing:.08em;margin-top:.35rem;color:var(--muted);}
.seg .cap b{color:var(--k);text-transform:none;letter-spacing:0;margin-left:.35rem;}
/* compare */
.vs{display:grid;grid-template-columns:1fr 1fr;gap:14px;margin:.3rem 0 1rem;}
.cfgcard{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:.85rem 1rem;border-left:3px solid var(--k);}
.cfgcard .h{font-family:var(--serif);font-size:1.05rem;font-weight:600;color:var(--text);margin-bottom:.3rem;}
.cfgcard .d{font-family:var(--mono);font-size:11.5px;color:var(--muted);line-height:1.7;}
.win{padding:.85rem 1rem;border-radius:14px;margin:.2rem 0 1.1rem;font-size:.9rem;background:var(--card);border:1px solid var(--line);
border-left:3px solid var(--hit);color:var(--t2);}
.win b{color:var(--text);}
.win.tie{border-left-color:var(--line2);}
.rowlbl{font-family:var(--mono);font-size:11px;font-weight:600;letter-spacing:.12em;text-transform:uppercase;color:var(--t2);
margin:1.1rem 0 .5rem;display:flex;align-items:center;gap:.5rem;}
.rowlbl i{width:8px;height:8px;border-radius:2px;background:var(--k);display:inline-block;}
.rowlbl small{font-weight:400;letter-spacing:.04em;text-transform:none;color:var(--muted);}

/* help */
.cards3{display:grid;grid-template-columns:repeat(3,1fr);gap:14px;margin:.3rem 0 .9rem;}
.ccard{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:.95rem 1.05rem;border-top:3px solid var(--k);}
.ccard .h{font-family:var(--serif);font-size:1.05rem;font-weight:600;color:var(--text);margin-bottom:.35rem;}
.ccard .d{font-size:.84rem;color:var(--muted);line-height:1.6;}
@media(max-width:900px){.cards3,.vs{grid-template-columns:1fr}}


/* theme toggle. The main menu is only driven by script: never show its popup or its theme items */
[data-floating-ui-portal]:has([data-testid="stMainMenuList"]),
[data-baseweb="popover"]:has([data-testid="stMainMenuList"]){opacity:0!important;pointer-events:none!important;}
html.theme-anim, html.theme-anim *, html.theme-anim *::before, html.theme-anim *::after{
transition:background-color .3s ease,color .3s ease,border-color .3s ease,fill .3s ease,box-shadow .3s ease!important;}

[data-testid^="stMainMenuItem-theme"]{display:none!important;}
.st-key-theme_btn{display:flex;justify-content:flex-end;}
.st-key-theme_btn button{width:42px;height:42px;padding:0;border-radius:12px;}
</style>
"""

# Light design tokens, active whenever <html data-theme="light"> (set instantly by the toggle script).
LIGHT_CSS = """
<style>
html[data-theme="light"]{--bg:#FAF7F2;--card:#FFFFFF;--card2:#F6F1E9;--deep:#F1EBE1;--line:#E3D9CB;--line2:#D2C4B1;
--text:#2A211B;--t2:#3D332B;--t3:#574B41;--muted:#7A6E63;--faint:#A0958A;
--gold:#9A6A2C;--gold2:#7A5220;--gold3:#B7832F;--hit:#059669;--comp:#0284C7;--cap:#B7832F;--conf:#DC2626;--sa:#9A6A2C;--sb:#0284C7;}
html[data-theme="light"] .stApp{background-image:radial-gradient(rgba(154,106,44,.09) 1px,transparent 1px);}
html[data-theme="light"] .kpi{box-shadow:0 2px 12px -4px rgba(60,40,20,.12);}
/* light logo: white tile, darker cells with a higher opacity floor so every cell reads on cream */
html[data-theme="light"] .logo{color:#7A4E1A;background:linear-gradient(135deg,#FFFFFF,#F7F1E7);border-color:#D8C8B0;box-shadow:0 1px 2px rgba(60,40,20,.08),0 6px 18px -8px rgba(122,78,26,.35);}
html[data-theme="light"] .logo rect:nth-child(1){fill-opacity:0.42}html[data-theme="light"] .logo rect:nth-child(2){fill-opacity:0.72}html[data-theme="light"] .logo rect:nth-child(3){fill-opacity:0.42}html[data-theme="light"] .logo rect:nth-child(4){fill-opacity:0.72}html[data-theme="light"] .logo rect:nth-child(5){fill-opacity:1}html[data-theme="light"] .logo rect:nth-child(6){fill-opacity:0.58}html[data-theme="light"] .logo rect:nth-child(7){fill-opacity:0.42}html[data-theme="light"] .logo rect:nth-child(8){fill-opacity:0.58}html[data-theme="light"] .logo rect:nth-child(9){fill-opacity:0.3}
html[data-theme="light"] .stButton>button:hover{box-shadow:0 0 18px -6px rgba(154,106,44,.3);}
html[data-theme="light"] button[data-testid="stBaseButton-primary"]{color:#FFFFFF!important;}
html[data-theme="light"] ::selection{background:#E2B877;color:#2A211B;}
</style>
"""
