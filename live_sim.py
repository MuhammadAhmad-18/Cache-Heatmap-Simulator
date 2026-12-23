"""Animated playback of a trace through the cache (the "Live simulation" tab).

Python only packs the per-access results the engine already computed (``Cache.log``) into JSON.
The browser does the rest: it replays the accesses with animations (address split, set
selection, tag compare, blocks flying between memory, cache and CPU, evictions and
write-backs), so playback is smooth and needs no server round trips.

The cache contents shown are rebuilt from the engine's results (which way was filled, which
block was evicted), so the animation always matches the simulator exactly.
"""

from __future__ import annotations

import base64
import hashlib
import json

from cache_sim import Cache, format_bytes

MAX_STEPS = 5000          # same as the access log kept by the engine
_MISS_CODE = {None: 0, "compulsory": 1, "capacity": 2, "conflict": 3}


def _hex(n: int | None) -> str:
    return "" if n is None else f"{n:#x}"


def live_sim_html(cache: Cache, total: int, heat_dark: list, heat_light: list, mode: str = "auto") -> str:
    """``mode="auto"``: a player with play/step/scrub controls over the first MAX_STEPS accesses.
    ``mode="manual"``: no controls; the user drives the cache from Streamlit (Step-by-step tab) and the
    newest access in ``cache.log`` is animated when the page updates."""
    cfg = cache.cfg
    log = cache.log if mode == "manual" else cache.log[:MAX_STEPS]
    steps = [[_hex(r.addr), int(r.is_write), _hex(r.tag), r.index, r.offset, int(r.hit),
              -1 if r.way is None else r.way, _MISS_CODE[r.miss_type],
              _hex(r.evicted_addr), int(r.evicted_dirty), int(r.mem_write)]
             for r in log]
    data = dict(sets=cfg.num_sets, ways=cfg.ways, block=cfg.block_size, bits=cfg.address_bits,
                ob=cfg.offset_bits, ib=cfg.index_bits, tb=cfg.tag_bits, policy=cfg.replacement,
                wb=cfg.write_back, wa=cfg.write_allocate, kind=cfg.kind, size=format_bytes(cfg.cache_size),
                ht=cfg.hit_time, mp=cfg.miss_penalty, total=total, steps=steps,
                heat={"dark": heat_dark, "light": heat_light}, mode=mode)
    payload = json.dumps(data, separators=(",", ":"))
    uid = hashlib.md5(payload.encode()).hexdigest()[:10]
    icons = json.dumps({k: _svg(k, f"i-{k}") for k in _ICONS})
    js = _JS.replace("__DATA__", payload).replace("__UID__", json.dumps(uid)).replace("__ICONS__", icons)
    # Streamlit sanitizes st.html with DOMPurify, which drops any <script> whose text looks like markup.
    # Shipping the code base64-encoded behind a tiny loader keeps it intact.
    b64 = base64.b64encode(js.encode("utf-8")).decode("ascii")
    loader = ('<script>new Function(new TextDecoder().decode(Uint8Array.from(atob("' + b64
              + '"), (c) => c.charCodeAt(0))))()</script>')
    return _TEMPLATE.replace("__CSS__", _CSS).replace("__ID__", uid).replace("__MODE__", mode).replace("__LOADER__", loader)


_ICONS = {
    "reset": '<path d="M3 12a9 9 0 1 0 3-6.7L3 8"/><path d="M3 3v5h5"/>',
    "back": '<path d="M19 20 9 12l10-8v16z"/><path d="M5 19V5"/>',
    "play": '<path d="M7 4v16l13-8z"/>',
    "pause": '<path d="M7 4h3v16H7zM14 4h3v16h-3z"/>',
    "step": '<path d="M5 4l10 8-10 8V4z"/><path d="M19 5v14"/>',
}


def _svg(name: str, cls: str = "") -> str:
    return (f'<svg class="{cls}" viewBox="0 0 24 24" width="17" height="17" fill="none" stroke="currentColor" '
            f'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">{_ICONS[name]}</svg>')


_CSS = """
.ls{--ls-r:16px;font-family:inherit;color:var(--text);}
.ls *{box-sizing:border-box;}
.ls-stage{position:relative;display:grid;grid-template-columns:minmax(240px,290px) 30px minmax(0,1fr) 30px minmax(180px,210px);
 align-items:stretch;gap:0;}
.ls-panel{background:var(--card);border:1px solid var(--line);border-radius:var(--ls-r);padding:14px 14px 12px;min-width:0;
 box-shadow:0 4px 20px -8px rgba(0,0,0,.35);}
.ls-ph{display:flex;align-items:baseline;justify-content:space-between;gap:.5rem;font-family:var(--mono);font-size:11px;
 font-weight:600;letter-spacing:.14em;text-transform:uppercase;color:var(--muted);margin-bottom:10px;}
.ls-ph small{font-size:10px;letter-spacing:.02em;text-transform:none;color:var(--faint);font-weight:500;text-align:right;}
.ls-ph b{color:var(--gold);font-weight:600;}
/* buses */
.ls-bus{position:relative;}
.ls-bus .ln{position:absolute;left:3px;right:3px;top:50%;height:2px;border-radius:2px;background:var(--line);overflow:hidden;}
.ls-bus .ln::after{content:"";position:absolute;inset:0;background:repeating-linear-gradient(90deg,var(--gold) 0 6px,transparent 6px 12px);
 opacity:0;transition:opacity .2s;animation:ls-dash .6s linear infinite;}
.ls-bus.on .ln::after{opacity:1;}
.ls-bus.rev .ln::after{animation-direction:reverse;}
@keyframes ls-dash{to{background-position:12px 0}}
/* CPU */
.ls-reg{border:1px solid var(--line2);border-radius:12px;background:var(--card2);padding:10px 12px;display:flex;align-items:center;overflow:hidden;
 gap:10px;transition:border-color .25s,box-shadow .25s;}
.ls-reg.glow{border-color:var(--gold);box-shadow:0 0 0 3px color-mix(in srgb,var(--gold) 18%,transparent);}
.ls-reg.got{border-color:var(--hit);box-shadow:0 0 0 3px color-mix(in srgb,var(--hit) 25%,transparent),0 0 22px -4px var(--hit);}
.ls-got{margin-left:auto;flex:0 1000 auto;min-width:0;overflow:hidden;text-overflow:ellipsis;font-family:var(--mono);font-size:10.5px;font-weight:600;color:var(--hit);white-space:nowrap;animation:ls-in .3s ease;}
.ls-op{font-family:var(--mono);font-size:11px;font-weight:700;letter-spacing:.08em;padding:3px 7px;border-radius:6px;
 background:var(--line);color:var(--muted);}
.ls-op.r{background:color-mix(in srgb,var(--comp) 20%,transparent);color:var(--comp);}
.ls-op.w{background:color-mix(in srgb,var(--cap) 22%,transparent);color:var(--cap);}
.ls-addr{font-family:var(--mono);font-size:16px;font-weight:600;color:var(--text);letter-spacing:.02em;flex:0 1 auto;min-width:0;overflow:hidden;text-overflow:ellipsis;}
.ls-split{display:flex;gap:3px;margin:12px 0 4px;}
.ls-seg{min-width:0;border-radius:8px;padding:6px 6px 5px;background:var(--card2);border:1px solid var(--line);
 opacity:.35;transform:translateY(4px);transition:opacity .35s,transform .35s,border-color .35s;}
.ls-split.show .ls-seg{opacity:1;transform:none;border-color:color-mix(in srgb,var(--k) 55%,transparent);}
.ls-split.show .ls-seg:nth-child(2){transition-delay:.12s}.ls-split.show .ls-seg:nth-child(3){transition-delay:.24s}
.ls-seg .bits{font-family:var(--mono);font-size:10px;color:var(--k);word-break:break-all;line-height:1.35;}
.ls-seg .cap{display:flex;justify-content:space-between;gap:4px;font-size:9.5px;letter-spacing:.06em;text-transform:uppercase;
 color:var(--muted);margin-top:3px;white-space:nowrap;}
.ls-seg .cap b{color:var(--text);font-family:var(--mono);letter-spacing:0;text-transform:none;overflow:hidden;text-overflow:ellipsis;}
.ls-verdict{height:34px;margin:10px 0;display:flex;align-items:center;gap:8px;}
.ls-badge{font-family:var(--mono);font-size:13px;font-weight:700;letter-spacing:.1em;padding:5px 10px;border-radius:8px;
 color:#120E0C;background:var(--k);animation:ls-pop .35s cubic-bezier(.3,1.6,.5,1);}
html[data-theme="light"] .ls-badge{color:#fff;}
.ls-badge small{font-weight:600;letter-spacing:.04em;opacity:.85;margin-left:4px;}
.ls-vtxt{font-size:12px;color:var(--muted);line-height:1.35;}
@keyframes ls-pop{from{transform:scale(.6);opacity:0}to{transform:none;opacity:1}}
.ls-narr{list-style:none;margin:0;padding:0;border-top:1px solid var(--line);padding-top:8px;min-height:118px;}
.ls-narr li{display:flex;gap:8px;align-items:flex-start;font-size:12.5px;line-height:1.4;color:var(--faint);padding:2px 0;}
.ls-narr li:first-child{color:var(--text);animation:ls-in .3s ease;}
.ls-narr li i{flex:none;width:7px;height:7px;border-radius:50%;margin-top:6px;background:var(--k,var(--gold));}
.ls-narr code{font-family:var(--mono);font-size:11.5px;color:var(--gold2);background:none;padding:0;}
@keyframes ls-in{from{opacity:0;transform:translateY(-4px)}to{opacity:1;transform:none}}
/* cache */
.ls-more{height:16px;font-family:var(--mono);font-size:10px;color:var(--faint);text-align:center;letter-spacing:.06em;}
.ls-sets{display:flex;flex-direction:column;gap:6px;}
.ls-set{display:grid;grid-template-columns:54px minmax(0,1fr);gap:8px;align-items:center;padding:5px 6px;border-radius:12px;
 border:1px solid transparent;transition:background .25s,border-color .25s;}
.ls-set.cur{background:color-mix(in srgb,var(--gold) 8%,transparent);border-color:color-mix(in srgb,var(--gold) 40%,transparent);}
.ls-sl{font-family:var(--mono);font-size:11px;color:var(--faint);white-space:nowrap;}
.ls-set.cur .ls-sl{color:var(--gold);font-weight:600;}
.ls-ways{display:grid;gap:5px;}
.ls-line{position:relative;height:36px;border-radius:9px;background:var(--card2);border:1px solid var(--line);display:flex;
 align-items:center;justify-content:center;font-family:var(--mono);font-size:11px;color:var(--t2);padding:0 6px;
 transition:border-color .2s,background .2s,box-shadow .2s,transform .2s;}
.ls-line .t{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;}
.ls-line.empty{background:transparent;border-style:dashed;color:var(--faint);font-size:10px;letter-spacing:.06em;}
.ls-line .d{position:absolute;top:-6px;right:-5px;font-size:9px;font-weight:700;padding:1px 4px;border-radius:5px;
 background:var(--conf);color:#fff;}
.ls-line.cmp{border-color:var(--gold);box-shadow:0 0 0 2px color-mix(in srgb,var(--gold) 25%,transparent);}
.ls-line.hit{border-color:var(--hit);background:color-mix(in srgb,var(--hit) 18%,var(--card2));
 box-shadow:0 0 18px -4px var(--hit);transform:scale(1.04);}
.ls-line.miss{border-color:var(--conf);box-shadow:0 0 0 2px color-mix(in srgb,var(--conf) 25%,transparent);}
.ls-line.target{border-color:var(--gold);border-style:solid;box-shadow:0 0 18px -4px var(--gold);}
.ls-line.filled{animation:ls-fill .7s ease;}
.ls-line.send{animation:ls-send .6s ease 2;}
@keyframes ls-send{50%{background:color-mix(in srgb,var(--hit) 45%,var(--card2));transform:scale(1.08)}}
.ls-line.gone{animation:ls-gone .5s ease forwards;}
@keyframes ls-fill{0%{background:color-mix(in srgb,var(--gold) 45%,var(--card2));transform:scale(1.08)}100%{}}
@keyframes ls-gone{to{opacity:.15;transform:scale(.85)}}
/* memory */
.ls-blocks{display:flex;flex-direction:column;gap:6px;}
.ls-blk{height:38px;border-radius:9px;border:1px solid var(--line);background:var(--card2);display:flex;align-items:center;
 justify-content:space-between;padding:0 10px;font-family:var(--mono);font-size:11.5px;color:var(--t3);
 transition:border-color .25s,box-shadow .25s,color .25s;}
.ls-blk i{font-style:normal;font-size:9.5px;color:var(--faint);}
.ls-blk.on{border-color:var(--gold);color:var(--text);box-shadow:0 0 18px -5px var(--gold);}
.ls-blk.wb{border-color:var(--conf);color:var(--text);box-shadow:0 0 18px -5px var(--conf);}
.ls-memnote{margin-top:8px;font-size:11px;color:var(--faint);text-align:center;min-height:16px;}
/* flying chips */
.ls-fx{position:absolute;inset:0;pointer-events:none;z-index:6;overflow:visible;}
.ls-chip{position:absolute;left:0;top:0;font-family:var(--mono);font-size:11px;font-weight:600;padding:6px 10px;border-radius:9px;
 white-space:nowrap;color:#1A1512;background:linear-gradient(135deg,#F2D3A4,#E5B87A);box-shadow:0 8px 24px -6px rgba(229,184,122,.65);}
.ls-chip.data{background:var(--hit);box-shadow:0 8px 24px -6px var(--hit);font-size:12px;padding:7px 12px;}
.ls-chip.st{background:var(--comp);box-shadow:0 8px 24px -6px var(--comp);}
.ls-chip.wb{background:var(--conf);color:#fff;box-shadow:0 8px 24px -6px var(--conf);}
html[data-theme="light"] .ls-chip.data,html[data-theme="light"] .ls-chip.st{color:#fff;}
html[data-theme="light"] .ls-chip:not(.data):not(.st):not(.wb){background:linear-gradient(135deg,#C99856,#9A6A2C);color:#fff;}
/* controls */
.ls-bar{display:flex;flex-wrap:wrap;align-items:center;gap:10px;margin:14px 0 12px;padding:10px 12px;border-radius:var(--ls-r);
 background:var(--card);border:1px solid var(--line);}
.ls-btn{display:inline-flex;align-items:center;justify-content:center;gap:6px;height:36px;min-width:36px;padding:0 10px;
 border-radius:10px;border:1px solid var(--line);background:var(--card2);color:var(--text);cursor:pointer;font:inherit;font-size:13px;
 transition:border-color .2s,background .2s;}
.ls-btn:hover{border-color:var(--gold);}
.ls-btn.play{background:var(--gold);border-color:var(--gold);color:#1A1512;font-weight:600;padding:0 16px;min-width:96px;}
html[data-theme="light"] .ls-btn.play{color:#fff;}
.ls-btn .i-pause{display:none}.ls.playing .ls-btn .i-pause{display:block}.ls.playing .ls-btn .i-play{display:none}
.ls-speed{display:inline-flex;border:1px solid var(--line);border-radius:10px;overflow:hidden;}
.ls-speed button{height:34px;padding:0 10px;border:0;border-right:1px solid var(--line);background:var(--card2);color:var(--muted);
 cursor:pointer;font-family:var(--mono);font-size:11.5px;}
.ls-speed button:last-child{border-right:0;}
.ls-speed button.on{background:color-mix(in srgb,var(--gold) 22%,var(--card2));color:var(--text);font-weight:600;}
.ls-scrub{flex:1 1 200px;display:flex;align-items:center;gap:10px;min-width:180px;}
.ls-scrub input{flex:1;accent-color:var(--gold);}
.ls-pos{font-family:var(--mono);font-size:11.5px;color:var(--muted);white-space:nowrap;}
.ls-keys{font-size:11px;color:var(--faint);white-space:nowrap;}
/* bottom */
.ls-bottom{display:grid;grid-template-columns:minmax(0,1.3fr) minmax(0,1fr) minmax(0,1fr);gap:12px;}
.ls-stats{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px;}
.ls-stat{background:var(--card2);border:1px solid var(--line);border-radius:12px;padding:8px 10px;}
.ls-stat .l{font-family:var(--mono);font-size:9.5px;letter-spacing:.12em;text-transform:uppercase;color:var(--muted);}
.ls-stat .v{font-family:var(--mono);font-size:18px;font-weight:600;margin-top:2px;color:var(--text);}
.ls-stat .v.g{color:var(--gold);}
.ls-3c{display:flex;gap:8px;margin-top:2px;font-family:var(--mono);font-size:10.5px;color:var(--muted);flex-wrap:wrap;}
.ls-3c i{display:inline-block;width:7px;height:7px;border-radius:50%;margin-right:4px;background:var(--k);}
.ls-3c b{color:var(--text);}
.ls-heatbox canvas{width:100%;height:132px;display:block;border-radius:8px;}
.ls-tape{display:grid;grid-template-columns:repeat(16,1fr);gap:4px;}
.ls-tape span{aspect-ratio:1;border-radius:4px;background:var(--line);}
.ls-tape span.n{outline:2px solid var(--text);outline-offset:1px;}
.ls-leg{display:flex;flex-wrap:wrap;gap:10px;margin-top:10px;font-size:11px;color:var(--muted);}
.ls-leg i{display:inline-block;width:9px;height:9px;border-radius:3px;margin-right:5px;background:var(--k);vertical-align:-1px;}
.ls-note{font-size:12px;color:var(--faint);margin:6px 2px 0;}
.ls.manual .ls-bar{display:none;}
.ls.manual .ls-stage{margin-bottom:12px;}
@media (max-width:1100px){.ls-stage{grid-template-columns:1fr;gap:12px}.ls-bus{display:none}.ls-bottom{grid-template-columns:1fr}}
"""

_TEMPLATE = (
    """<style>__CSS__</style>
<div class="ls __MODE__" id="ls-__ID__">
  <div class="ls-stage">
    <section class="ls-panel ls-cpu">
      <div class="ls-ph">CPU <small>issues one access at a time</small></div>
      <div class="ls-reg"><span class="ls-op">READY</span><span class="ls-addr">&mdash;</span></div>
      <div class="ls-split"></div>
      <div class="ls-verdict"></div>
      <ul class="ls-narr"></ul>
    </section>
    <div class="ls-bus b1"><div class="ln"></div></div>
    <section class="ls-panel ls-cache">
      <div class="ls-ph">Cache <small class="ls-cinfo"></small></div>
      <div class="ls-more up"></div>
      <div class="ls-sets"></div>
      <div class="ls-more down"></div>
    </section>
    <div class="ls-bus b2"><div class="ln"></div></div>
    <section class="ls-panel ls-mem">
      <div class="ls-ph">Main memory <small>blocks</small></div>
      <div class="ls-blocks"></div>
      <div class="ls-memnote"></div>
    </section>
    <div class="ls-fx"></div>
  </div>
  <div class="ls-bar">
    <button class="ls-btn" data-a="reset" title="Back to the start">"""
    + """</button>
    <button class="ls-btn" data-a="back" title="One access back (&larr;)"></button>
    <button class="ls-btn play" data-a="play" title="Play / pause (space)">"""
    + """<span class="ls-pl">Play</span></button>
    <button class="ls-btn" data-a="step" title="Next access (&rarr;)"></button>
    <div class="ls-speed"></div>
    <div class="ls-scrub"><input type="range" min="0" value="0" step="1"><span class="ls-pos"></span></div>
    <span class="ls-keys">space &middot; &larr; &rarr;</span>
  </div>
  <div class="ls-bottom">
    <div class="ls-panel"><div class="ls-ph">Running totals</div><div class="ls-stats"></div></div>
    <div class="ls-panel ls-heatbox"><div class="ls-ph">Heatmap so far <small class="ls-hcap"></small></div><canvas></canvas></div>
    <div class="ls-panel"><div class="ls-ph">Recent accesses <small>newest last</small></div><div class="ls-tape"></div>
      <div class="ls-leg"><span style="--k:var(--hit)"><i></i>Hit</span><span style="--k:var(--comp)"><i></i>Compulsory</span>
      <span style="--k:var(--cap)"><i></i>Capacity</span><span style="--k:var(--conf)"><i></i>Conflict</span></div></div>
  </div>
  <div class="ls-note"></div>
</div>
__LOADER__"""
)

_JS = r"""(() => {
const D = __DATA__, UID = __UID__;
const root = document.getElementById("ls-" + UID);
if (!root || root.dataset.ready) return;
root.dataset.ready = "1";
const MANUAL = D.mode === "manual";
const $ = (s) => root.querySelector(s);
const stage = $(".ls-stage"), fx = $(".ls-fx"), reg = $(".ls-reg");
const N = D.steps.length, S = D.sets, W = D.ways, B = BigInt(D.block);
const MT = ["hit", "compulsory", "capacity", "conflict"];
const MTC = ["var(--hit)", "var(--comp)", "var(--cap)", "var(--conf)"];
const COLS = Math.min(W, 8), RPS = Math.ceil(W / COLS);
const VIS = Math.max(1, Math.min(S, Math.floor(8 / RPS)));
const HEXW = Math.ceil(D.bits / 4);
const MAXA = (1n << BigInt(D.bits)) - B;
const reduced = window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches;
const SPEEDS = [["\u00bd\u00d7", 0.5], ["1\u00d7", 1], ["2\u00d7", 2], ["4\u00d7", 4], ["Fast", 50], ["Turbo", 500]];
let speed = 1, playing = false, pos = 0, token = 0, focus = 0, lines, heat, stt, tape, narr = [];

const pad = (h) => "0x" + h.replace(/^0x/, "").padStart(HEXW, "0");
const blockOf = (h) => { const a = BigInt(h); return "0x" + (a - (a % B)).toString(16); };
const esc = (s) => String(s).replace(/[&<>]/g, (c) => ({"&": "&amp;", "<": "&lt;", ">": "&gt;"}[c]));

function reset() {
  lines = Array.from({length: S}, () => Array(W).fill(null));
  heat = new Float64Array(S * W);
  stt = {acc: 0, hit: 0, miss: 0, c: [0, 0, 0, 0], ev: 0, wbk: 0, mw: 0};
  tape = []; focus = 0;
}
function apply(i) {
  const [addr, w, tag, idx, , hit, way, mt, evA, evD, mw] = D.steps[i];
  stt.acc++;
  if (hit) stt.hit++; else { stt.miss++; stt.c[mt]++; }
  if (evA) stt.ev++;
  if (evD) stt.wbk++;
  if (mw) stt.mw++;
  if (way >= 0) {
    heat[idx * W + way]++;
    if (!hit) lines[idx][way] = {tag, blk: blockOf(addr), dirty: false};
    if (w && D.wb) lines[idx][way].dirty = true;
  }
  tape.push(hit ? 0 : mt);
  if (tape.length > 48) tape.shift();
  focus = idx;
}

/* ---------------- rendering ---------------- */
function renderCache(cur = -1, hl = {}) {
  const s0 = S <= VIS ? 0 : Math.max(0, Math.min(focus - Math.floor(VIS / 2), S - VIS));
  let h = "";
  for (let s = s0; s < s0 + VIS; s++) {
    h += `<div class="ls-set${s === cur ? " cur" : ""}" data-set="${s}"><div class="ls-sl">set ${s}</div>`
       + `<div class="ls-ways" style="grid-template-columns:repeat(${COLS},minmax(0,1fr))">`;
    for (let w = 0; w < W; w++) {
      const L = lines[s][w], c = s === cur && hl[w] ? " " + hl[w] : "";
      h += L ? `<div class="ls-line${c}" data-w="${w}" title="set ${s}, way ${w}: block ${L.blk}"><span class="t">${L.tag}</span>${L.dirty ? '<b class="d">D</b>' : ""}</div>`
             : `<div class="ls-line empty${c}" data-w="${w}" title="set ${s}, way ${w}: empty">empty</div>`;
    }
    h += "</div></div>";
  }
  $(".ls-sets").innerHTML = h;
  $(".ls-more.up").textContent = s0 > 0 ? `\u25b2 ${s0} more set${s0 > 1 ? "s" : ""}` : "";
  const below = S - s0 - VIS;
  $(".ls-more.down").textContent = below > 0 ? `\u25bc ${below} more set${below > 1 ? "s" : ""}` : "";
}
const lineEl = (s, w) => root.querySelector(`.ls-set[data-set="${s}"] .ls-line[data-w="${w}"]`);
const rowLines = (s) => root.querySelectorAll(`.ls-set[data-set="${s}"] .ls-line`);

function renderMem(center, on = "", cls = "on", note = "") {
  const c = BigInt(center);
  let start = c - 3n * B;
  if (start < 0n) start = 0n;
  if (start + 6n * B > MAXA) start = MAXA - 6n * B > 0n ? MAXA - 6n * B : 0n;
  let h = "";
  for (let k = 0n; k < 7n; k++) {
    const a = start + k * B;
    if (a > MAXA) break;
    const hx = "0x" + a.toString(16);
    h += `<div class="ls-blk${hx === on ? " " + cls : ""}" data-a="${hx}"><span>${hx}</span><i>${D.block} B</i></div>`;
  }
  $(".ls-blocks").innerHTML = h;
  $(".ls-memnote").textContent = note;
}
const memEl = (hx) => root.querySelector(`.ls-blk[data-a="${hx}"]`);

function renderCPU(e, show = true, verdict = true) {
  reg.classList.remove("got"); root.querySelectorAll(".ls-got").forEach((x) => x.remove());
  if (!e) {
    $(".ls-op").className = "ls-op"; $(".ls-op").textContent = "READY"; $(".ls-addr").innerHTML = "&mdash;";
    $(".ls-split").innerHTML = ""; $(".ls-verdict").innerHTML = ""; return;
  }
  const [addr, w, tag, idx, off, hit, , mt] = e;
  const op = $(".ls-op"); op.className = "ls-op " + (w ? "w" : "r"); op.textContent = w ? "STORE" : "LOAD";
  $(".ls-addr").textContent = pad(addr);
  const bin = BigInt(addr).toString(2).padStart(D.bits, "0");
  const segs = [["tag", bin.slice(0, D.tb), tag, D.tb, "var(--comp)"],
                ["index", bin.slice(D.tb, D.tb + D.ib), String(idx), D.ib, "var(--cap)"],
                ["offset", bin.slice(D.tb + D.ib), String(off), D.ob, "var(--hit)"]];
  const sp = $(".ls-split");
  sp.className = "ls-split";
  sp.innerHTML = segs.map(([n, b, v, k, col]) =>
    `<div class="ls-seg" style="--k:${col};flex:${Math.max(k, 3)} 1 0;min-width:${n === "tag" ? 70 : 66}px"><div class="bits">${b || "&ndash;"}</div>`
    + `<div class="cap">${n}<b>${esc(v)}</b></div></div>`).join("");
  if (show) requestAnimationFrame(() => sp.classList.add("show"));
  $(".ls-verdict").innerHTML = verdict ? verdictHTML(e) : "";
}
function verdictHTML(e) {
  const [, w, , idx, , hit, way, mt, evA, evD] = e;
  if (hit) return `<span class="ls-badge" style="--k:var(--hit)">HIT</span><span class="ls-vtxt">way ${way} of set ${idx}</span>`;
  let t = way < 0 ? "write sent to memory" : evA ? `evicted ${evA}${evD ? " (written back)" : ""}` : `filled empty way ${way}`;
  return `<span class="ls-badge" style="--k:${MTC[mt]}">MISS<small>${MT[mt]}</small></span><span class="ls-vtxt">${t}</span>`;
}
function received(blk, from) {
  reg.classList.add("got");
  reg.insertAdjacentHTML("beforeend", `<span class="ls-got" title="data from the ${from}">\u2190 ${from}</span>`);
}
function say(html, col = "var(--gold)") {
  narr.unshift([html, col]); narr = narr.slice(0, 5);
  $(".ls-narr").innerHTML = narr.map(([t, c]) => `<li style="--k:${c}"><i></i><span>${t}</span></li>`).join("");
}
function clearNarr(msg) { narr = []; $(".ls-narr").innerHTML = ""; if (msg) say(msg, "var(--faint)"); }

function renderStats() {
  const hr = stt.acc ? stt.hit / stt.acc : 0, mr = stt.acc ? stt.miss / stt.acc : 0;
  const amat = D.ht + mr * D.mp;
  const wl = D.wb ? ["Write-backs", stt.wbk] : ["Memory writes", stt.mw];
  const cell = (l, v, cls = "") => `<div class="ls-stat"><div class="l">${l}</div><div class="v ${cls}">${v}</div></div>`;
  $(".ls-stats").innerHTML =
    cell("Accesses", stt.acc.toLocaleString()) + cell("Hit rate", (hr * 100).toFixed(1) + "%") +
    cell("AMAT", amat.toFixed(1) + '<small style="font-size:10px;color:var(--muted)"> cyc</small>', "g") +
    cell("Hits", stt.hit.toLocaleString()) +
    `<div class="ls-stat"><div class="l">Misses ${stt.miss.toLocaleString()}</div><div class="ls-3c">`
    + `<span style="--k:var(--comp)"><i></i><b>${stt.c[1]}</b></span><span style="--k:var(--cap)"><i></i><b>${stt.c[2]}</b></span>`
    + `<span style="--k:var(--conf)"><i></i><b>${stt.c[3]}</b></span></div></div>` +
    cell(wl[0], wl[1].toLocaleString());
  $(".ls-tape").innerHTML = Array.from({length: 48}, (_, k) => {
    const j = k - (48 - tape.length);
    return j < 0 ? "<span></span>" : `<span class="${j === tape.length - 1 ? "n" : ""}" style="background:${MTC[tape[j]]}"></span>`;
  }).join("");
  const inp = $(".ls-scrub input"); inp.max = N; inp.value = pos;
  $(".ls-pos").textContent = `access ${pos.toLocaleString()} / ${N.toLocaleString()}`;
}

function lerp(scale, t) {
  const hex = (c) => [1, 3, 5].map((k) => parseInt(c.slice(k, k + 2), 16));
  for (let k = 1; k < scale.length; k++) {
    if (t <= scale[k][0]) {
      const [t0, c0] = scale[k - 1], [t1, c1] = scale[k], f = t1 === t0 ? 0 : (t - t0) / (t1 - t0);
      const a = hex(c0), b = hex(c1);
      return `rgb(${a.map((v, q) => Math.round(v + (b[q] - v) * f)).join(",")})`;
    }
  }
  return scale[scale.length - 1][1];
}
function renderHeat() {
  const cv = $(".ls-heatbox canvas"), dpr = window.devicePixelRatio || 1;
  const cw = cv.clientWidth || 260, chh = cv.clientHeight || 132;
  if (cv.width !== Math.round(cw * dpr)) { cv.width = Math.round(cw * dpr); cv.height = Math.round(chh * dpr); }
  const g = cv.getContext("2d"); g.setTransform(dpr, 0, 0, dpr, 0, 0); g.clearRect(0, 0, cw, chh);
  const scale = D.heat[document.documentElement.dataset.theme === "light" ? "light" : "dark"];
  // Long side horizontal: a direct-mapped cache becomes a strip of sets, a fully associative one a strip of ways.
  const flip = S > W;                                   // x = sets, y = ways
  const nx = flip ? S : W, ny = flip ? W : S;
  const ox = Math.min(nx, 128), oy = Math.min(ny, 32), sx = nx / ox, sy = ny / oy;
  let mx = 0; for (let k = 0; k < heat.length; k++) if (heat[k] > mx) mx = heat[k];
  const cw2 = cw / ox, ch2 = chh / oy, gap = (cw2 > 5 && ch2 > 5) ? 1.5 : 0;
  const val = (x, y) => flip ? heat[x * W + y] : heat[y * W + x];
  for (let r = 0; r < oy; r++) {
    const y0 = Math.floor(r * sy), y1 = Math.max(y0 + 1, Math.floor((r + 1) * sy));
    for (let c = 0; c < ox; c++) {
      const x0 = Math.floor(c * sx), x1 = Math.max(x0 + 1, Math.floor((c + 1) * sx));
      let v = 0;
      for (let y = y0; y < y1; y++) for (let x = x0; x < x1; x++) v = Math.max(v, val(x, y));
      g.fillStyle = lerp(scale, mx ? v / mx : 0);
      g.fillRect(c * cw2 + gap / 2, r * ch2 + gap / 2, cw2 - gap, ch2 - gap);
    }
  }
  if (stt.acc) {                                        // mark the set used last
    g.strokeStyle = getComputedStyle(root).getPropertyValue("--gold").trim() || "#E5B87A"; g.lineWidth = 2;
    if (flip) { const c = Math.floor(focus / sx); g.strokeRect(c * cw2 + 1, 1, Math.max(cw2 - 2, 2), chh - 2); }
    else { const r = Math.floor(focus / sy); g.strokeRect(1, r * ch2 + 1, cw - 2, Math.max(ch2 - 2, 2)); }
  }
  $(".ls-hcap").textContent = flip ? `sets → (${S})` + (W > 1 ? `, ways ↓ (${W})` : "") : `ways → (${W})` + (S > 1 ? `, sets ↓ (${S})` : "");
}
function renderAll(cpuEntry) {
  renderCache(stt.acc ? focus : -1);
  const e = cpuEntry || (pos ? D.steps[pos - 1] : null);
  renderMem(e ? blockOf(e[0]) : "0x0");
  renderCPU(e, true, !!e);
  renderStats(); renderHeat();
}
function rebuild(k, quiet = false) {
  token++; fx.innerHTML = ""; bus(0);
  reset(); k = Math.max(0, Math.min(N, k));
  for (let i = 0; i < k; i++) apply(i);
  pos = k;
  if (!quiet) clearNarr(k ? `Jumped to access ${k.toLocaleString()}.` : "Press <b>Play</b> to send the trace through the cache.");
  renderAll();
}

/* ---------------- animation ---------------- */
const PACE = 0.65;   // 1x = about 2-3 s per access
const sleep = (ms, tk) => new Promise((ok, no) => setTimeout(() => (tk === token ? ok() : no("stale")), ms * PACE / speed));
function bus(which, rev = false) {
  root.querySelectorAll(".ls-bus").forEach((b, k) => { b.classList.toggle("on", !!(which & (1 << k))); b.classList.toggle("rev", rev); });
}
function fly(a, b, label, kind, tk, dur = 650) {
  if (!a || !b) return Promise.resolve();
  const R = stage.getBoundingClientRect(), ra = a.getBoundingClientRect(), rb = b.getBoundingClientRect();
  const chip = document.createElement("div");
  chip.className = "ls-chip " + kind; chip.textContent = label; fx.appendChild(chip);
  const cw = chip.offsetWidth, ch = chip.offsetHeight;
  const x0 = ra.left - R.left + ra.width / 2 - cw / 2, y0 = ra.top - R.top + ra.height / 2 - ch / 2;
  const x1 = rb.left - R.left + rb.width / 2 - cw / 2, y1 = rb.top - R.top + rb.height / 2 - ch / 2;
  const mx = (x0 + x1) / 2, my = Math.min(y0, y1) - 36;
  const t = (x, y, s) => `translate(${x}px,${y}px) scale(${s})`;
  const anim = chip.animate([
    {transform: t(x0, y0, .6), opacity: 0}, {transform: t(x0, y0, 1), opacity: 1, offset: .12},
    {transform: t(mx, my, 1.06), opacity: 1, offset: .55}, {transform: t(x1, y1, 1), opacity: 1, offset: .9},
    {transform: t(x1, y1, .7), opacity: 0}], {duration: dur * PACE / speed, easing: "cubic-bezier(.45,0,.25,1)", fill: "forwards"});
  return anim.finished.then(() => { chip.remove(); if (tk !== token) throw "stale"; },
                            () => { chip.remove(); throw "stale"; });
}

async function animate(i, tk) {
  const e = D.steps[i];
  const [addr, w, tag, idx, off, hit, way, mt, evA, evD, mw] = e;
  const blk = blockOf(addr), op = w ? "STORE" : "LOAD";
  let done = false;
  const commit = (hl = {}) => {
    if (done) return; done = true; apply(i); pos = i + 1;
    renderCache(idx, hl); renderStats(); renderHeat();
  };
  // 1. CPU issues the address
  focus = idx; renderCache(); renderMem(blk);
  renderCPU(e, false, false); reg.classList.add("glow");
  say(`CPU issues <b>${op}</b> <code>${pad(addr)}</code>`, w ? "var(--cap)" : "var(--comp)");
  await sleep(380, tk);
  // 2. split
  reg.classList.remove("glow"); $(".ls-split").classList.add("show");
  say(`Split the address: tag <code>${tag}</code> &middot; index <code>${idx}</code> &middot; offset <code>${off}</code>`);
  await sleep(560, tk);
  // 3. select the set
  renderCache(idx); bus(1);
  say(S > 1 ? `Index <code>${idx}</code> selects <b>set ${idx}</b>` : "Fully associative: the block may sit in <b>any</b> line");
  await sleep(420, tk);
  // 4. compare tags
  rowLines(idx).forEach((el) => el.classList.add("cmp"));
  say(`Compare tag <code>${tag}</code> with the ${W} line${W > 1 ? "s" : ""} of set ${idx}`);
  await sleep(520, tk);
  bus(0);
  if (hit) {
    renderCache(idx, {[way]: "hit"});
    $(".ls-verdict").innerHTML = verdictHTML(e);
    say(`<b>HIT</b> &mdash; tag found in way ${way}`, "var(--hit)");
    $(".ls-memnote").textContent = "not needed: the block is already in the cache";
    await sleep(320, tk);
    const L = lineEl(idx, way);
    L.classList.add("send");
    say(`Block <code>${blk}</code> is already in the cache, so main memory is <b>not</b> used`, "var(--hit)");
    await sleep(520, tk);
    if (w) {
      say(`The CPU writes its data into the cached block <code>${blk}</code>`, "var(--comp)");
      bus(1); await fly(reg, L, `store \u2192 ${blk}`, "st", tk, 1000); bus(0);
      commit({[way]: "hit"});
      if (D.wb) say("Write-back: only the cache is updated, the line is marked <b>dirty</b>", "var(--conf)");
      else { say("Write-through: memory is updated too", "var(--comp)"); renderMem(blk, blk);
             bus(2); await fly(lineEl(idx, way), memEl(blk), "write", "st", tk); bus(0); }
    } else {
      say(`Block <code>${blk}</code> goes from the cache to the CPU`, "var(--hit)");
      bus(1, true); await fly(L, reg, `${blk} \u2192 CPU`, "data", tk, 1100); bus(0);
      received(blk, "cache");
      say(`Data delivered to the CPU from the cache (${D.ht} cycle${D.ht === 1 ? "" : "s"}, no memory trip)`, "var(--hit)");
    }
  } else {
    rowLines(idx).forEach((el) => { el.classList.remove("cmp"); el.classList.add("miss"); });
    $(".ls-verdict").innerHTML = verdictHTML(e);
    const why = {1: "first time this block is used", 2: "the cache is too small to have kept it",
                 3: `too many blocks compete for set ${idx}`}[mt];
    say(`<b>MISS</b> (${MT[mt]}) &mdash; ${why}`, MTC[mt]);
    await sleep(420, tk);
    if (way < 0) {
      renderCache(idx);
      say("No-write-allocate: the write goes straight to memory, the cache is unchanged", "var(--comp)");
      renderMem(blk, blk); bus(3); await fly(reg, memEl(blk), "store", "st", tk); bus(0);
      commit();
    } else {
      renderCache(idx, {[way]: "target"});
      if (evA) {
        say(`Set ${idx} is full &rarr; <b>${D.policy}</b> evicts block <code>${evA}</code> from way ${way}`, "var(--conf)");
        await sleep(300, tk);
        if (evD) {
          renderMem(evA, evA, "wb", "write-back");
          say("The block is <b>dirty</b>, so it is written back to memory first", "var(--conf)");
          bus(2); const L = lineEl(idx, way); L.classList.add("gone");
          await fly(L, memEl(evA), `${evA}`, "wb", tk); bus(0);
        } else {
          lineEl(idx, way).classList.add("gone");
          say("The block is clean, so it is simply dropped", "var(--faint)");
          await sleep(450, tk);
        }
      } else {
        say(`Way ${way} is empty, so it is used`, "var(--gold)");
        await sleep(240, tk);
      }
      renderMem(blk, blk, "on", "fetching block");
      say(`Fetch block <code>${blk}</code> (${D.block} B) from memory`, "var(--gold)");
      await sleep(200, tk);
      bus(2, true); await fly(memEl(blk), lineEl(idx, way), blk, "fill", tk, 750); bus(0);
      commit({[way]: "filled"});
      $(".ls-memnote").textContent = "";
      if (w) {
        bus(1); await fly(reg, lineEl(idx, way), "store", "st", tk); bus(0);
        if (D.wb) say("The new line is written and marked <b>dirty</b>", "var(--conf)");
        else { renderMem(blk, blk); say("Write-through: memory is updated too", "var(--comp)");
               bus(2); await fly(lineEl(idx, way), memEl(blk), "write", "st", tk); bus(0); }
      } else {
        say(`Block <code>${blk}</code> goes from the cache to the CPU`, "var(--hit)");
        bus(1, true); await fly(lineEl(idx, way), reg, `${blk} \u2192 CPU`, "data", tk, 1000); bus(0);
        received(blk, "cache");
        say(`Data delivered to the CPU (miss cost: ${D.ht} + ${D.mp} cycles)`, "var(--hit)");
      }
    }
  }
  commit(hit ? {[way]: "hit"} : {});
  await sleep(360, tk);
}

function setPlaying(p) {
  playing = p; root.classList.toggle("playing", p);
  $(".ls-pl").textContent = p ? "Pause" : (pos >= N ? "Replay" : "Play");
}
const alive = () => document.body.contains(root);
async function loop() {
  const tk = ++token;
  try {
    while (playing && pos < N && tk === token) {
      if (!alive() || root.offsetParent === null) { setPlaying(false); break; }
      if (speed >= 50 || reduced) {
        const n = speed >= 500 ? 25 : 1;
        for (let k = 0; k < n && pos < N; k++) { apply(pos); pos++; }
        const e = D.steps[pos - 1];
        renderAll(e);
        if (n === 1) say(`${e[1] ? "STORE" : "LOAD"} <code>${pad(e[0])}</code> &rarr; <b>${e[5] ? "HIT" : "MISS"}</b>${e[5] ? "" : " (" + MT[e[7]] + ")"}`, MTC[e[5] ? 0 : e[7]]);
        await new Promise((ok) => setTimeout(ok, n === 1 ? 90 : 40));
      } else {
        await animate(pos, tk);
      }
    }
  } catch (err) { if (err !== "stale") console.error(err); }
  if (tk === token && pos >= N) { setPlaying(false); bus(0); if (N) say("Reached the end of the trace.", "var(--faint)"); }
}
function play() {
  if (pos >= N) rebuild(0);
  setPlaying(true); loop();
}
function pause() { setPlaying(false); }
function step() {
  if (pos >= N) return;
  setPlaying(false);
  rebuild(pos, true);                       // finish / cancel anything in flight
  if (speed >= 50 || reduced) { apply(pos); pos++; renderAll(); return; }
  animate(pos, token).catch(() => {});
}

/* ---------------- controls ---------------- */
const ICONS = __ICONS__;
for (const a of ["reset", "back", "step"]) root.querySelector(`[data-a="${a}"]`).innerHTML = ICONS[a];
root.querySelector('[data-a="play"]').insertAdjacentHTML("afterbegin", ICONS.play + ICONS.pause);
$(".ls-speed").innerHTML = SPEEDS.map(([l, v]) => `<button data-s="${v}" class="${v === 1 ? "on" : ""}">${l}</button>`).join("");
$(".ls-speed").addEventListener("click", (ev) => {
  const b = ev.target.closest("button"); if (!b) return;
  speed = +b.dataset.s;
  root.querySelectorAll(".ls-speed button").forEach((x) => x.classList.toggle("on", x === b));
});
root.querySelector(".ls-bar").addEventListener("click", (ev) => {
  const b = ev.target.closest("[data-a]"); if (!b) return;
  const a = b.dataset.a;
  if (a === "play") playing ? pause() : play();
  else if (a === "step") step();
  else if (a === "back") { setPlaying(false); rebuild(pos - 1); }
  else if (a === "reset") { setPlaying(false); rebuild(0); }
});
$(".ls-scrub input").addEventListener("input", (ev) => { setPlaying(false); rebuild(+ev.target.value); });
if (!MANUAL) document.addEventListener("keydown", (ev) => {
  if (!alive() || root.offsetParent === null) return;
  if (ev.target.closest && ev.target.closest("input,textarea,select,[contenteditable]")) return;
  if (ev.key === " ") { ev.preventDefault(); playing ? pause() : play(); }
  else if (ev.key === "ArrowRight") { ev.preventDefault(); step(); }
  else if (ev.key === "ArrowLeft") { ev.preventDefault(); setPlaying(false); rebuild(pos - 1); }
});
new MutationObserver(() => alive() && renderHeat()).observe(document.documentElement, {attributes: true, attributeFilter: ["data-theme"]});
new ResizeObserver(() => alive() && renderHeat()).observe($(".ls-heatbox canvas"));

$(".ls-cinfo").innerHTML = `<b>${D.size}</b> &middot; ${S} set${S > 1 ? "s" : ""} &times; ${W} way${W > 1 ? "s" : ""} &middot; ${D.policy} &middot; ${D.wb ? "write-back" : "write-through"}`;
if (MANUAL) {
  // The page was redrawn after an access: show the cache as it was just before it, then animate it.
  if (N > 0) {
    rebuild(N - 1, true);
    if (reduced) { apply(N - 1); pos = N; renderAll(); }
    else animate(N - 1, token).catch(() => {});
  } else {
    rebuild(0, true);
    clearNarr("Type an address and press <b>Access</b>, or press <b>Next from trace</b>.");
  }
} else {
  $(".ls-note").textContent = D.total > N ? `Showing the first ${N.toLocaleString()} of ${D.total.toLocaleString()} accesses.` : "";
  rebuild(0);
  setPlaying(false);
}
})();
"""

