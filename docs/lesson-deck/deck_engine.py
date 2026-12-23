"""IDE형 HTML 장표의 레이아웃, 발표 조작, HTML 헬퍼."""

import base64
import json
import re
import warnings
from html import escape
from pathlib import Path


COLORS = {
    "python": "#3776AB", "nodedotjs": "#5FA04E", "claude": "#D97757",
    "openai": "#10A37F", "git": "#F05032", "anthropic": "#D97757",
}
WEB_FONTS = (
    '<link href="https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;700'
    '&family=IBM+Plex+Sans+KR:wght@400;600;700&display=swap" rel="stylesheet">'
)


class Deck:
    def __init__(self, *, title, label, chapters, storage_key, logo_dir=None, web_fonts=True):
        self.title = title
        self.label = label
        self.chapters = {
            key: f"{index:02d} {name}"
            for index, (key, name) in enumerate(chapters.items(), 1)
        }
        self.storage_key = storage_key
        self.logo_dir = Path(logo_dir) if logo_dir is not None else None
        self.web_fonts = web_fonts
        self.slides = []

    def add(self, file, group, note, title, body, *, cover=False):
        if group not in self.chapters:
            raise ValueError(f"chapters에 없는 챕터입니다. {group}")
        self.slides.append((file, group, note, title, body, cover))

    def slide(self, group, file, title, body, *, note="", cover=False):
        name = file if Path(file).suffix else file + ".md"
        self.add(name, group, note, title, body, cover=cover)

    def lg(self, name, h="1.3em"):
        path = self.logo_dir / (name + ".svg") if self.logo_dir is not None else None
        if path is None or not path.is_file():
            warnings.warn(f"로고를 찾을 수 없습니다. {path or name}", stacklevel=2)
            return f'<span class="mono">{escape(name)}</span>'
        svg = path.read_text(encoding="utf-8")
        color = COLORS.get(name)
        if name == "googlegemini":
            color = "url(#gg)"
            gradient = (
                '<defs><linearGradient id="gg" x1="0" y1="1" x2="1" y2="0">'
                '<stop offset="0" stop-color="#4796E3"/><stop offset=".5" stop-color="#9177C7"/>'
                '<stop offset="1" stop-color="#CA6673"/></linearGradient></defs>'
            )
            start = re.search(r"<svg[^>]*>", svg)
            if start:
                svg = svg[:start.end()] + gradient + svg[start.end():]
        if color:
            svg = svg.replace("<svg ", f'<svg fill="{color}" ', 1)
        uri = "data:image/svg+xml;base64," + base64.b64encode(svg.encode("utf-8")).decode("ascii")
        colored = " col" if color else ""
        return f'<img class="lg{colored}" style="height:{escape(h)}" src="{uri}" alt="{escape(name)}">'

    def tile(self, title, detail="", logo="", mark="", highlight=False):
        icon = ""
        if logo:
            icon = self.lg(logo, "2.3em")
        elif mark:
            icon = f'<div class="ico2">{escape(mark)}</div>'
        detail_html = f'<div class="mut s">{detail}</div>' if detail else ""
        return card(f'{icon}<div class="nm">{title}</div>{detail_html}', "hl" if highlight else "")

    def _sidebar(self, current):
        rows = []
        last = None
        for index, (file, group, *_rest) in enumerate(self.slides):
            label = escape(self.chapters[group] + "/")
            if group != last:
                rows.append(f'<button type="button" class="grp" data-g="{label}" aria-expanded="true">▾ {label}</button>')
                last = group
            active = " cur" if index == current else ""
            current_page = ' aria-current="page"' if index == current else ""
            rows.append(
                f'<button type="button" class="f{active}" data-i="{index}" data-g="{label}"'
                f'{current_page}>{file_label(file)}</button>'
            )
        return "".join(rows)

    def write(self, out, *, extra_css=""):
        if not self.slides:
            raise ValueError("장표를 한 장 이상 추가합니다.")
        sections = []
        counts = dict.fromkeys(self.chapters, 0)
        for index, (file, group, note, title, body, cover) in enumerate(self.slides):
            counts[group] += 1
            label = escape(self.chapters[group])
            caption = "" if cover else f'<div class="kick">{label} · {counts[group]}</div>'
            heading = "" if cover else f'<div class="ttl">{escape(title)}</div>'
            language = {".py": "Python", ".js": "JavaScript"}.get(Path(file).suffix, "Markdown")
            sections.append(
                f'<section class="slide" data-note="{escape(note)}"><div class="win">'
                f'<div class="side"><div class="sh">EXPLORER</div><div class="sh2">{escape(self.label)}</div>'
                f'{self._sidebar(index)}</div><div class="main"><div class="tabs">'
                f'<div class="tab">{file_label(file)}</div><div class="tab t2">Preview</div></div>'
                f'<div class="split"><div class="pv rv">{caption}{heading}{body}</div></div></div>'
                f'<div class="status"><span>main</span><span>{language}</span>'
                f'<span>UTF-8</span><span>{index + 1} / {len(self.slides)}</span></div></div></section>'
            )
        storage_key = json.dumps("ide-lesson-deck:" + self.storage_key).replace("<", "\\u003c")
        html = (
            '<!DOCTYPE html><html lang="ko"><head><meta charset="UTF-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>{escape(self.title)}</title>{WEB_FONTS if self.web_fonts else ""}'
            f'<style>{CSS}{extra_css}</style></head><body><main id="deck">{"".join(sections)}</main>'
            '<div id="notes"></div><div id="toast" role="status"></div><div id="laser"></div>'
            f'{JS.replace("__DECK_KEY__", storage_key)}</body></html>'
        )
        out = Path(out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(html, encoding="utf-8")
        print(f"{len(self.slides)} slides -> {out}")
        return out


def file_label(file):
    return escape(re.sub(r"^\d+-", "", file))


def card(inner, cls=""):
    return f'<div class="cd {cls}">{inner}</div>'


def grid(*items):
    return f'<div class="grid g{len(items)}">' + "".join(items) + "</div>"


def flow(*items, label=""):
    arrow = '<span class="ar" aria-hidden="true">→</span>'
    accessibility = f' role="img" aria-label="{escape(label)}"' if label else ""
    return f'<div class="route"{accessibility}>' + arrow.join(items) + "</div>"


def line(text):
    return f'<div class="sub2">{text}</div>'


STRING = r'''(?P<st>"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|`(?:\\.|[^`\\])*`)'''
CALL = r"(?P<fn>\b[A-Za-z_]\w*(?=\s*\())"
CODE_TOKENS = {
    "js": re.compile(r"(?P<cm>//[^\n]*)|" + STRING
                     + r"|(?P<kw>\b(?:async|await|const|function|if|new|return|throw)\b)|" + CALL),
    "python": re.compile(r"(?P<cm>\#[^\n]*)|" + STRING
                         + r"|(?P<kw>\b(?:def|from|import|return)\b|\|)|" + CALL),
    "http": re.compile(STRING + r"|(?P<kw>\b(?:GET|200 OK)\b)"),
}


def code(text, language):
    pattern = CODE_TOKENS.get(language)
    parts = []
    offset = 0
    for token in pattern.finditer(text) if pattern else ():
        parts.append(escape(text[offset:token.start()]))
        parts.append(f'<span class="{token.lastgroup}">{escape(token.group())}</span>')
        offset = token.end()
    parts.append(escape(text[offset:]))
    return '<pre class="codeblk mono course-code"><code>' + "".join(parts) + "</code></pre>"


def prompt_text(text):
    return f'<pre class="codeblk mono course-code">{escape(text)}</pre>'


def checklist(*items):
    rows = "".join(
        f'<button type="button" class="chkrow" aria-pressed="false">'
        f'<span class="cb" aria-hidden="true"></span><span>{item}</span></button>'
        for item in items
    )
    return f'<div class="chklist">{rows}</div>'


def link(text, url):
    return f'<a class="lnk" href="{escape(url)}" target="_blank" rel="noopener">{escape(text)}</a>'


def resources(*items):
    return '<div class="row2 course-links">' + "".join(link(label, url) for label, url in items) + "</div>"


def source(*items):
    return '<div class="src mono">출처 · ' + " · ".join(items) + "</div>"


def svg_text(x, y, txt, fs=17, fill="var(--fg)", anchor="middle", fam="var(--fb)", w="600"):
    return (
        f'<text x="{x}" y="{y}" text-anchor="{escape(anchor)}" font-size="{fs}" '
        f'font-family="{escape(fam)}" font-weight="{escape(w)}" fill="{escape(fill)}">{escape(txt)}</text>'
    )


def pk(path, w="4"):
    return f'<path class="pk" pathLength="100" d="{escape(path)}" fill="none" stroke="var(--fg)" stroke-width="{escape(w)}"/>'


# tools/make-deck.py의 IDE형 화면과 조작을 가져왔습니다.
CSS = """
:root{--fm:'JetBrains Mono','IBM Plex Sans KR',monospace;--fb:'IBM Plex Sans KR',sans-serif;--bg:#0f1318;--bg2:#161b22;--fg:#d7dde6;--muted:#7d8896;--acc:#58a6ff;--grn:#7ee787;--red:#ff7b72;--line:#262d36;--c1:#4a90e2;--c2:#34b05a}
*{box-sizing:border-box;margin:0;padding:0}
html,body{height:100%;overflow:hidden;background:var(--bg)}
body{font-family:var(--fb);color:var(--fg)}
#deck{height:100dvh;overflow-y:auto;scroll-snap-type:y mandatory;scroll-behavior:smooth;scrollbar-width:none}
#deck::-webkit-scrollbar{display:none}
.slide{height:100vh;height:100dvh;overflow:hidden;scroll-snap-align:start;background:var(--bg)}
.win{height:100%;display:grid;grid-template-columns:clamp(140px,15vw,230px) 1fr;grid-template-rows:1fr 26px}
.side{background:var(--bg2);border-right:1px solid var(--line);padding:.8rem .6rem;font-family:var(--fm);font-size:clamp(.62rem,.95vw,.82rem);color:var(--muted);overflow:hidden}
.sh{letter-spacing:.12em;font-size:.85em;margin-bottom:.6rem}.sh2{color:var(--fg);margin-bottom:.4rem}
.grp{margin:.4rem 0 .15rem;color:var(--fg)}
.f{padding:.18em .5em .18em 1.2em;border-radius:4px;white-space:nowrap}.f.cur{background:rgba(88,166,255,.18);color:var(--fg)}
.main{display:flex;flex-direction:column;min-width:0}
.tabs{background:var(--bg2);border-bottom:1px solid var(--line);height:36px;display:flex}
.tab{font-family:var(--fm);font-size:.82rem;padding:.5rem 1rem;background:var(--bg);border-top:2px solid var(--acc);color:var(--fg)}
.tab.t2{background:var(--bg);border-top:2px solid var(--acc);color:var(--fg)}
.split{flex:1;display:grid;grid-template-columns:minmax(0,1fr);min-height:0}
.code{padding:clamp(.8rem,4vh,2.5rem) clamp(.6rem,1.6vw,1.8rem);display:flex;flex-direction:column;justify-content:center;gap:.1em;font-family:var(--fm);border-right:1px solid var(--line);overflow:hidden}
.ln{display:flex;gap:.9em;font-size:clamp(.78rem,1.45vw,1.25rem);line-height:1.65}
.no{color:#4b5563;width:1.6em;text-align:right;flex:none;font-size:.8em}
.tx{min-width:0;overflow-wrap:anywhere}
.h1{font-weight:700;color:var(--fg);font-size:1.25em}.cm{color:var(--muted)}.kw{color:var(--acc)}.st{color:var(--grn)}
.pv{padding:clamp(1rem,5vh,3rem) clamp(1.2rem,5vw,6rem);display:flex;flex-direction:column;justify-content:center;gap:clamp(.8rem,3vh,1.8rem);background:var(--bg);overflow:hidden}
.ttl{font-weight:700;font-size:clamp(1.8rem,4.6vw,4rem);line-height:1.15}
.codeblk{background:var(--bg2);border:1px solid var(--line);border-radius:10px;padding:.9em 1.1em;font-size:clamp(.8rem,1.7vw,1.4rem);line-height:1.6;overflow-wrap:anywhere}
.big{font-weight:700;font-size:clamp(2.6rem,7.5vw,6.4rem);line-height:1.15}
.big2{font-weight:700;font-size:clamp(2.2rem,6vw,5rem);line-height:1.2}
.sub{font-size:clamp(1.2rem,2.6vw,2.2rem)}.sub2{font-size:clamp(1.2rem,2.8vw,2.4rem)}.s{font-size:clamp(.95rem,1.9vw,1.5rem)}.s2{font-size:clamp(.85rem,1.6vw,1.3rem)}
.acc{color:var(--acc)}.mut{color:var(--muted)}.grn{color:var(--grn)}.mono{font-family:var(--fm)}
.lg{display:inline-block;vertical-align:middle;filter:brightness(0) invert(1);opacity:.92}
.nm{font-weight:700;font-size:clamp(1.4rem,3.2vw,2.8rem)}
.cards3{display:grid;grid-template-columns:repeat(3,1fr);gap:.8rem}.cards2{display:grid;grid-template-columns:repeat(2,1fr);gap:.9rem}
.cd{border:1px solid var(--line);border-radius:10px;padding:clamp(.7rem,2.2vh,1.4rem);text-align:center;display:flex;flex-direction:column;gap:.35em;align-items:center;justify-content:center;background:var(--bg2)}
.cd.hl{border-color:var(--acc)}
.chip2{font-family:var(--fm);font-size:.85rem;border:1px solid var(--grn);color:var(--grn);border-radius:99px;padding:.1em .7em}.chip2.red{border-color:var(--red);color:var(--red)}
.rows2{display:flex;flex-direction:column;gap:.9rem}.rw{display:flex;align-items:center;gap:1.1rem;border:1px solid var(--line);border-radius:10px;padding:.8rem 1.1rem;background:var(--bg2)}
.flow{display:flex;align-items:center;gap:clamp(.4rem,1.2vw,1rem);flex-wrap:wrap}.flow.sm .chip{font-size:clamp(.8rem,1.4vw,1.1rem)}
.chip{font-family:var(--fm);font-size:clamp(1.1rem,2.4vw,2rem);border:1px solid var(--acc);color:var(--acc);border-radius:8px;padding:.25em .8em}.chip.dash{border-style:dashed}
.ar{font-family:var(--fm);color:var(--muted);font-size:clamp(1.2rem,2.6vw,2.2rem)}
.row2{display:flex;gap:.7rem;flex-wrap:wrap}
.box{border:1.5px solid var(--line);border-radius:8px;padding:.5em .9em;font-size:clamp(1.1rem,2.6vw,2.2rem);display:inline-flex;align-items:center;gap:.4em}.box.me{border-color:var(--acc);color:var(--acc);font-weight:700}
.gitrow{display:flex;gap:1.4rem;align-items:center}
.gl{display:flex;justify-content:space-between;font-weight:700;font-size:clamp(1.8rem,4.4vw,3.6rem)}
.track{height:clamp(30px,7vh,56px);border:2px solid var(--fg);border-radius:6px;overflow:hidden}.fill{height:100%;width:0;background:var(--acc);transition:width 1.2s cubic-bezier(.16,1,.3,1) .4s}
.slide.on .fill{width:var(--fill-width,0%)}
.btn{align-self:flex-start;font-weight:700;font-size:clamp(1.3rem,3vw,2.4rem);color:#08121f;background:var(--acc);padding:.5em 1.2em;border-radius:10px;text-decoration:none}
.btn:hover{background:var(--grn)}
svg.viz{width:100%;max-height:min(58vh,520px);height:auto}
.status{grid-column:1/3;background:var(--acc);color:#08121f;display:flex;gap:1.4rem;padding:0 1rem;align-items:center;font-family:var(--fm);font-size:.75rem}
.rv>*{opacity:0;transform:translateY(10px);transition:.45s ease}.slide.on .rv>*{opacity:1;transform:none}
.slide.on .rv>*:nth-child(2){transition-delay:.12s}.slide.on .rv>*:nth-child(3){transition-delay:.24s}.slide.on .rv>*:nth-child(4){transition-delay:.36s}
#count{position:fixed;right:1rem;bottom:.3rem;color:#08121f;font-family:var(--fm);font-size:.75rem;z-index:9;display:none}
#notes{position:fixed;left:0;right:0;bottom:26px;z-index:60;display:none;background:rgba(15,19,24,.97);border-top:1px solid var(--grn);padding:.7rem 1.2rem;font-size:clamp(.85rem,1.5vw,1.1rem);color:var(--grn)}
#notes.on{display:block}
#toast{position:fixed;top:1rem;left:50%;transform:translateX(-50%);background:var(--grn);color:#000;font-family:var(--fm);padding:.3em 1em;border-radius:8px;z-index:70;display:none;font-size:.85rem}
body.editing [contenteditable]{outline:1px dashed var(--grn);outline-offset:3px}

.pv{background:radial-gradient(ellipse 60% 50% at 92% 0%,rgba(88,166,255,.11),transparent 70%),radial-gradient(ellipse 50% 40% at 0% 100%,rgba(126,231,135,.07),transparent 70%),var(--bg)}
.kick{font-family:var(--fm);font-size:clamp(.75rem,1.2vw,.95rem);letter-spacing:.16em;color:var(--acc);text-transform:uppercase}
.ttl{letter-spacing:-.02em}
.cd{border-radius:16px;background:linear-gradient(160deg,rgba(255,255,255,.055),rgba(255,255,255,.015));box-shadow:0 12px 32px rgba(0,0,0,.35)}
.cd.hl{box-shadow:0 0 0 1px var(--acc),0 12px 36px rgba(88,166,255,.18)}
.rw{border-radius:16px;background:linear-gradient(160deg,rgba(255,255,255,.055),rgba(255,255,255,.015));box-shadow:0 12px 32px rgba(0,0,0,.35)}
.rw .lg,.cd .lg{padding:.3em;background:rgba(255,255,255,.07);border-radius:14px;box-sizing:content-box}
.chip{background:rgba(88,166,255,.08);box-shadow:0 0 18px rgba(88,166,255,.12)}
.chip.big3{font-size:clamp(2rem,6vw,5rem);padding:.1em .6em}
.box{background:rgba(255,255,255,.03)}
.btn{box-shadow:0 0 36px rgba(88,166,255,.45)}
.track{border-radius:99px;border-color:var(--line)}.fill{background:linear-gradient(90deg,var(--acc),var(--grn))}
.f.cur{box-shadow:inset 2px 0 0 var(--acc)}
.donutrow{display:flex;align-items:center;gap:clamp(1rem,4vw,3rem)}.donut{width:clamp(180px,32vh,300px);height:auto;flex:none}.donutside{display:flex;flex-direction:column;gap:.5rem}
.donut .arc{transition:stroke-dasharray 1.4s cubic-bezier(.16,1,.3,1) .4s}
.iconflow{display:flex;align-items:center;gap:clamp(.4rem,1.4vw,1.2rem);flex-wrap:wrap}
.ic{display:flex;flex-direction:column;align-items:center;gap:.5rem;padding:clamp(.6rem,2vh,1.1rem) clamp(.8rem,1.6vw,1.4rem);border:1px solid var(--line);border-radius:16px;background:linear-gradient(160deg,rgba(255,255,255,.055),rgba(255,255,255,.015))}
.ico{width:clamp(44px,8vh,72px);height:auto}.icl{font-weight:600;font-size:clamp(.95rem,1.9vw,1.5rem)}
.arw{display:flex;flex-direction:column;align-items:center}.arl{font-family:var(--fm);font-size:clamp(.7rem,1.2vw,.95rem);color:var(--muted)}

.pk{opacity:0;stroke-linecap:round;stroke-dasharray:7 93;filter:drop-shadow(0 0 5px var(--c1))}
.slide.on .pk{opacity:1;animation:pkmove 1.9s linear infinite}
@keyframes pkmove{from{stroke-dashoffset:7}to{stroke-dashoffset:-93}}
.draw{stroke-dasharray:100;stroke-dashoffset:100}
.slide.on .draw{animation:drawon 1.3s ease .3s forwards}
@keyframes drawon{to{stroke-dashoffset:0}}
.slide.on .zp{animation:zpulse 1.9s ease-in-out infinite}
@keyframes zpulse{0%,100%{filter:none}50%{filter:drop-shadow(0 0 10px rgba(74,144,226,.7))}}
.badge{transform-box:fill-box;transform-origin:center;transform:scale(0)}
.slide.on .badge{animation:pop .6s cubic-bezier(.2,1.4,.4,1) .7s forwards}
@keyframes pop{to{transform:scale(1)}}
.grw{transform-box:fill-box;transform-origin:bottom;transform:scaleY(0);transition:transform 1s cubic-bezier(.16,1,.3,1) .4s}
.slide.on .grw{transform:scaleY(1)}
.ar{display:inline-block}
.slide.on .ar{animation:nudge 1.5s ease-in-out infinite}
@keyframes nudge{0%,100%{transform:translateX(0)}50%{transform:translateX(6px)}}
@media(prefers-reduced-motion:reduce){.pk{opacity:0!important;animation:none!important}.draw{stroke-dashoffset:0;animation:none!important}.zp,.ar{animation:none!important}.badge{transform:none;animation:none!important}.grw{transform:none}}
.lnk{color:var(--acc);text-decoration:underline;text-underline-offset:4px}.lnk:hover{color:var(--grn)}
.logos{display:flex;gap:clamp(1rem,3vw,2.5rem);align-items:center;flex-wrap:wrap}.lgi{display:flex;align-items:center;gap:.5em;font-weight:700;font-size:clamp(1.1rem,2.4vw,2rem)}
.lg.col{filter:none;opacity:1}
.f[data-i]{cursor:pointer}.f[data-i]:hover{background:rgba(255,255,255,.07);color:var(--fg)}
.win.fin-f{animation:finf .45s cubic-bezier(.16,1,.3,1)}.win.fin-b{animation:finb .45s cubic-bezier(.16,1,.3,1)}@keyframes finf{from{opacity:0;transform:translateY(32px)}to{opacity:1;transform:none}}@keyframes finb{from{opacity:0;transform:translateY(-32px)}to{opacity:1;transform:none}}

/* hover: 마우스로 짚으며 설명할 때 반응 */
.cd,.rw,.ic,.box,.chip,.lgi,.donut,.btn{transition:transform .18s ease,box-shadow .18s ease,border-color .18s ease,opacity .18s ease,background .18s ease}
.cd:hover,.rw:hover,.ic:hover{transform:translateY(-5px) scale(1.03);border-color:var(--acc);box-shadow:0 0 0 1px var(--acc),0 16px 40px rgba(74,144,226,.28)}
.box:hover,.chip:hover{transform:translateY(-3px) scale(1.06);border-color:var(--grn);color:var(--grn);box-shadow:0 0 22px rgba(52,176,90,.35)}
.lgi:hover{transform:scale(1.08)}
.lg{transition:transform .18s ease}.lg:hover{transform:scale(1.15)}
.cards3:hover .cd:not(:hover),.cards2:hover .cd:not(:hover),.rows2:hover .rw:not(:hover),.iconflow:hover .ic:not(:hover){opacity:.4}
.flow:hover .chip:not(:hover),.flow:hover .box:not(:hover),.row2:hover .chip:not(:hover){opacity:.5}
svg.viz rect,svg.viz circle{transition:filter .18s ease,stroke-width .18s ease}
svg.viz rect:hover,svg.viz circle:hover{filter:drop-shadow(0 0 10px var(--c1));stroke-width:3.5}
svg.viz text{transition:fill .18s ease}svg.viz text:hover{fill:var(--acc)}
.grw:hover{filter:brightness(1.3)}
.donut:hover{transform:scale(1.04)}
.codeblk{transition:box-shadow .18s ease,border-color .18s ease}.codeblk:hover{border-color:var(--acc);box-shadow:0 0 0 1px var(--acc)}
.ttl,.big,.big2{transition:color .18s ease}
#laser{position:fixed;left:0;top:0;width:46px;height:46px;margin:-23px 0 0 -23px;border-radius:50%;pointer-events:none;z-index:80;display:none;background:radial-gradient(circle,rgba(255,80,80,.9) 0 18%,rgba(255,80,80,.35) 19% 45%,transparent 70%);box-shadow:0 0 24px rgba(255,80,80,.6)}
body.laser #laser,body.lasertmp #laser{display:block}body.laser,body.laser *,body.lasertmp,body.lasertmp *{cursor:none!important}body.lasertmp,body.lasertmp *{user-select:none!important}

.route{display:flex;align-items:stretch;gap:clamp(.4rem,1.2vw,1rem);flex-wrap:wrap}.route .cd{flex:1 1 0;min-width:0}.route{flex-wrap:nowrap}
.ico2{font-family:var(--fm);font-weight:700;font-size:clamp(1.1rem,2.6vw,2.2rem);color:var(--acc);letter-spacing:.04em}
.stepn{font-family:var(--fm);font-weight:700;font-size:clamp(1.2rem,2.8vw,2.4rem);color:var(--acc)}
.cd .mono.s2{margin-top:.2em}
.mock{border:1px solid var(--line);border-radius:14px;background:var(--bg2);overflow:hidden;box-shadow:0 14px 40px rgba(0,0,0,.4);max-width:880px}
.mbar{display:flex;align-items:center;gap:7px;padding:.55rem .9rem;border-bottom:1px solid var(--line);background:rgba(255,255,255,.03)}
.mbar i{width:11px;height:11px;border-radius:50%;background:#3a4048;display:inline-block}.murl{margin-left:.8rem;flex:1;background:rgba(0,0,0,.3);border-radius:8px;padding:.25em .8em;color:var(--muted);font-size:clamp(.75rem,1.3vw,1rem)}
.mbody{padding:clamp(.9rem,3vh,1.8rem) clamp(1rem,3vw,2.2rem);display:flex;flex-direction:column;gap:clamp(.6rem,2vh,1.1rem)}
.flab{color:var(--muted);font-size:clamp(.85rem,1.6vw,1.2rem)}
.fld{border:1px solid var(--line);border-radius:8px;padding:.5em .9em;font-size:clamp(1rem,2.2vw,1.7rem);background:rgba(0,0,0,.25)}
.gbtn{align-self:flex-start;background:var(--c2);color:#fff;font-weight:700;border-radius:8px;padding:.5em 1.2em;font-size:clamp(1rem,2.2vw,1.7rem)}
.gbtn.sm{font-size:clamp(.85rem,1.6vw,1.2rem);padding:.3em .9em}.gbtn.off{background:#3a4048;color:var(--muted)}.gbtn.big{font-size:clamp(1.4rem,3.2vw,2.6rem);padding:.5em 1.6em;background:var(--c1)}
.rrow{display:flex;justify-content:space-between;align-items:center;border:1px solid var(--line);border-radius:10px;padding:.6em .9em;font-size:clamp(.95rem,2vw,1.5rem)}.rrow.dim{opacity:.5}
.prog{height:clamp(14px,3vh,24px);border:1px solid var(--line);border-radius:99px;overflow:hidden}.prog100{height:100%;width:0;background:linear-gradient(90deg,var(--c1),var(--c2));transition:width 2.4s ease .5s}.slide.on .prog100{width:100%}
.chklist{display:flex;flex-direction:column;gap:clamp(.6rem,2vh,1.1rem)}
.chkrow{display:flex;align-items:center;gap:.9em;font-size:clamp(1.1rem,2.6vw,2.1rem);cursor:pointer;padding:.25em .4em;border-radius:10px;transition:background .15s}.chkrow:hover{background:rgba(255,255,255,.05)}
.cb{width:1.05em;height:1.05em;border:2px solid var(--muted);border-radius:6px;flex:none;display:inline-flex;align-items:center;justify-content:center;transition:all .15s}
.chkrow.done .cb{background:var(--c2);border-color:var(--c2)}.chkrow.done .cb::after{content:"✓";color:#fff;font-size:.8em;font-weight:700}.chkrow.done span:last-child{color:var(--muted);text-decoration:line-through}
.gal{display:grid;grid-template-columns:repeat(4,1fr);gap:.8rem}
.tile{border:1px solid var(--line);border-radius:12px;background:var(--bg2);overflow:hidden;transition:transform .18s ease,border-color .18s ease}.tile:hover{transform:translateY(-4px);border-color:var(--acc)}
.tbar{height:clamp(46px,11vh,100px);background:linear-gradient(135deg,rgba(74,144,226,.25),rgba(52,176,90,.2))}.tile .mono{padding:.5em .7em}
.side{overflow-y:auto;scrollbar-width:thin;scrollbar-color:#3a4048 transparent}
.grid{display:grid;gap:clamp(.6rem,1.6vw,1rem);width:100%}.g2{grid-template-columns:repeat(2,1fr)}.g3{grid-template-columns:repeat(3,1fr)}

.shot{max-width:100%;max-height:min(56vh,500px);width:auto;height:auto;object-fit:contain;align-self:flex-start;border-radius:12px;border:1px solid var(--line);box-shadow:0 14px 40px rgba(0,0,0,.45)}
.grp{cursor:pointer;user-select:none;transition:color .15s}.grp:hover{color:var(--acc)}.grp.closed{color:var(--muted)}

.src{font-size:clamp(.7rem,1.15vw,.9rem);color:var(--muted);margin-top:.2rem;line-height:1.5}
.stats{display:grid;grid-template-columns:repeat(4,1fr);gap:clamp(.6rem,1.6vw,1rem);width:100%}
.stat{border:1px solid var(--line);border-radius:16px;padding:clamp(.8rem,2.6vh,1.6rem) clamp(.8rem,1.4vw,1.4rem);background:linear-gradient(160deg,rgba(255,255,255,.055),rgba(255,255,255,.015));text-align:left;box-shadow:0 12px 32px rgba(0,0,0,.35);transition:transform .18s ease,border-color .18s ease}
.stat:hover{transform:translateY(-5px);border-color:var(--acc)}
.sbig{font-weight:700;font-size:clamp(1.8rem,4.6vw,3.8rem);color:var(--acc);line-height:1.1}.slab{font-size:clamp(.9rem,1.7vw,1.4rem);margin-top:.3em}
.grw2{transform-box:fill-box;transform-origin:left center;transform:scaleX(0);transition:transform 1s cubic-bezier(.16,1,.3,1) .3s}.slide.on .grw2{transform:scaleX(1)}
.drop{border:2px dashed var(--muted);border-radius:12px;padding:clamp(1rem,4vh,2.4rem);text-align:center;color:var(--muted);font-size:clamp(1rem,2.2vw,1.7rem)}
@media(max-width:900px){.side{display:none}.win{grid-template-columns:1fr}}
@media(max-height:560px){.side{display:none}.win{grid-template-columns:1fr}}
@media(prefers-reduced-motion:reduce){*{transition:none!important}.rv>*{opacity:1;transform:none}}
#deck{overflow-x:hidden}
.side{overflow-x:hidden}.side .grp{white-space:nowrap;letter-spacing:-.04em}
.grp,.f,.chkrow{font:inherit;color:inherit;border:0;background:transparent;text-align:left}
.side button{display:block;width:100%;color:inherit}
.side .grp{color:var(--fg)}.side .grp.closed{color:var(--muted)}
.side button:focus-visible,.chkrow:focus-visible{outline:2px solid var(--acc);outline-offset:-2px}
.chkrow{font-size:clamp(1.1rem,2.6vw,2.1rem)}
.grid{grid-template-columns:minmax(0,1fr)}
.g2{grid-template-columns:repeat(2,minmax(0,1fr))}
.g3{grid-template-columns:repeat(3,minmax(0,1fr))}
.g4{grid-template-columns:repeat(4,minmax(0,1fr))}
.cd .s,.sub2{word-break:keep-all}
.course-code{white-space:pre-wrap;overflow-wrap:anywhere;font-variant-ligatures:none}
.course-code>code{font:inherit}.course-code .fn{color:#d2a8ff}
.course-links a{font-size:clamp(.9rem,1.5vw,1.15rem)}
@media(prefers-reduced-motion:reduce){#deck{scroll-behavior:auto}*,*::before,*::after{animation:none!important}}
"""

JS = r"""<script>(function(){var d=document.getElementById('deck'),s=[].slice.call(d.querySelectorAll('.slide')),c=0,ed=false,KEY=__DECK_KEY__;
var reduced=matchMedia('(prefers-reduced-motion: reduce)');
var notes=document.getElementById('notes'),toast=document.getElementById('toast');
try{var sv=JSON.parse(localStorage.getItem(KEY)||'null');if(sv&&sv.length===s.length)s.forEach(function(x,i){x.innerHTML=sv[i]})}catch(e){}
function on(){s.forEach(function(x,i){x.classList.toggle('on',i===c);x.inert=i!==c});var note=s[c].getAttribute('data-note');notes.textContent=note?'🎤 '+note:'';if(!note)notes.classList.remove('on');open_cur();save_pos();side_scroll()}
var busy=false;
function go(i){var t=Math.max(0,Math.min(s.length-1,i));if(t===c||busy)return;var far=Math.abs(t-c)>1;
if(!far||reduced.matches){c=t;s[c].scrollIntoView();on();return}
busy=true;var dir=t>c?1:-1,ow=s[c].querySelector('.win');
if(ow){ow.style.transition='opacity .16s ease,transform .16s ease';ow.style.opacity='0';ow.style.transform='translateY('+(-24*dir)+'px)'}
setTimeout(function(){c=t;d.style.scrollBehavior='auto';s[c].scrollIntoView();d.style.scrollBehavior='';
if(ow){ow.style.transition='';ow.style.opacity='';ow.style.transform=''}
var w=s[c].querySelector('.win');if(w){w.classList.remove('fin-f','fin-b');void w.offsetWidth;w.classList.add(dir>0?'fin-f':'fin-b')}
on();busy=false},170)}
d.addEventListener('click',function(e){var g=e.target.closest&&e.target.closest('.grp[data-g]');if(g){var n=g.getAttribute('data-g');if(COL[n]){delete COL[n]}else{COL[n]=1}save_col();apply_col();return}var f=e.target.closest&&e.target.closest('.f[data-i]');if(f){go(parseInt(f.getAttribute('data-i'),10));return}var r=e.target.closest&&e.target.closest('.chkrow');if(r){r.setAttribute('aria-pressed',String(r.classList.toggle('done')))}});
var las=document.getElementById('laser');document.addEventListener('mousemove',function(e){if(document.body.classList.contains('laser')||document.body.classList.contains('lasertmp')){las.style.transform='translate('+e.clientX+'px,'+e.clientY+'px)'}});
var cv=document.createElement('canvas');cv.id='ink';cv.style.cssText='position:fixed;left:0;top:0;width:100%;height:100%;pointer-events:none;z-index:79';document.body.appendChild(cv);
var cx=cv.getContext('2d'),strokes=[],cur=null,running=false,LIFE=2600;
function fit(){cv.width=innerWidth;cv.height=innerHeight}fit();addEventListener('resize',fit);
function paint(){var now=performance.now();cx.clearRect(0,0,cv.width,cv.height);cx.lineCap='round';cx.lineJoin='round';cx.lineWidth=6;cx.shadowColor='rgba(255,70,70,.9)';cx.shadowBlur=14;
strokes=strokes.filter(function(st){st.pts=st.pts.filter(function(p){return now-p.t<LIFE});return st.pts.length||st===cur});
strokes.forEach(function(st){for(var i=1;i<st.pts.length;i++){var a=st.pts[i-1],q=st.pts[i],al=Math.max(0,1-(now-q.t)/LIFE);cx.strokeStyle='rgba(255,70,70,'+al.toFixed(3)+')';cx.beginPath();cx.moveTo(a.x,a.y);cx.lineTo(q.x,q.y);cx.stroke()}})}
function loop(){if(running)return;running=true;(function f(){paint();if(strokes.length){requestAnimationFrame(f)}else{running=false;cx.clearRect(0,0,cv.width,cv.height)}})()}
function startStroke(x,y){cur={pts:[{x:x,y:y,t:performance.now()}]};strokes.push(cur);loop()}
document.addEventListener('mousedown',function(e){if(e.button!==0||!document.body.classList.contains('laser'))return;e.preventDefault();startStroke(e.clientX,e.clientY)},true);
document.addEventListener('mousemove',function(e){if(cur){cur.pts.push({x:e.clientX,y:e.clientY,t:performance.now()})}});
document.addEventListener('mouseup',function(){cur=null},true);
document.addEventListener('click',function(e){if(document.body.classList.contains('laser')){e.stopPropagation();e.preventDefault()}},true);
function laser_toggle(){var on=document.body.classList.toggle('laser');say(on?'레이저 ON · 드래그로 그리기 · C 지우기':'레이저 OFF')}
var COL={};try{COL=JSON.parse(localStorage.getItem(KEY+':chapters')||'{}')}catch(e){COL={}}
function save_col(){try{localStorage.setItem(KEY+':chapters',JSON.stringify(COL))}catch(e){}}
function apply_col(){s.forEach(function(x){x.querySelectorAll('.grp[data-g]').forEach(function(g){var n=g.getAttribute('data-g'),c=!!COL[n];g.textContent=(c?'▸ ':'▾ ')+n;g.classList.toggle('closed',c);g.setAttribute('aria-expanded',String(!c))});x.querySelectorAll('.f[data-g]').forEach(function(f){f.style.display=COL[f.getAttribute('data-g')]?'none':''})})}
function open_cur(){var cu=s[c].querySelector('.f.cur');if(cu){var n=cu.getAttribute('data-g');if(COL[n]){delete COL[n];save_col();apply_col()}}}
var PK=KEY+':position';
function side_scroll(){var sd=s[c].querySelector('.side'),cu=s[c].querySelector('.f.cur');if(sd&&cu){var off=cu.getBoundingClientRect().top-sd.getBoundingClientRect().top+sd.scrollTop;sd.scrollTop=off-sd.clientHeight/2}}
function save_pos(){try{localStorage.setItem(PK,String(c))}catch(e){}try{history.replaceState(null,'','#'+(c+1))}catch(e){}}
function restore(){var hash=location.hash;var n=/^#\d+$/.test(hash)?Number(hash.slice(1))-1:NaN;if(isNaN(n)){try{n=parseInt(localStorage.getItem(PK),10)}catch(e){n=NaN}}
if(!isNaN(n)&&n>0&&n<s.length){c=n;d.style.scrollBehavior='auto';s[c].scrollIntoView();d.style.scrollBehavior=''}}
var io=new IntersectionObserver(function(es){es.forEach(function(e){if(e.isIntersecting){c=s.indexOf(e.target);on()}})},{root:d,threshold:.6});s.forEach(function(x){io.observe(x)});
function say(t){toast.textContent=t;toast.style.display='block';setTimeout(function(){toast.style.display='none'},1600)}
function save(){try{localStorage.setItem(KEY,JSON.stringify(s.map(function(x){return x.innerHTML})));say('저장됨')}catch(e){say('저장 불가')}}
function tog(){ed=!ed;document.body.classList.toggle('editing',ed);s.forEach(function(x){x.querySelectorAll('.tx,.nm,.big,.big2,.sub,.sub2,.s,.chip,.box').forEach(function(el){if(ed)el.setAttribute('contenteditable','true');else el.removeAttribute('contenteditable')})});if(!ed)save();else say('편집 ON — E/Esc로 종료·저장')}
document.addEventListener('keydown',function(e){var k=e.key;if(ed&&k==='Escape'){e.preventDefault();tog();return}if(ed&&e.target.isContentEditable)return;
if(k===' '&&e.target.closest('button,a'))return;
if([' ','ArrowRight','ArrowDown','PageDown'].indexOf(k)>-1){e.preventDefault();go(c+1)}else if(['ArrowLeft','ArrowUp','PageUp'].indexOf(k)>-1){e.preventDefault();go(c-1)}
else if(k==='Home')go(0);else if(k==='End')go(s.length-1);else if(k.toLowerCase()==='n'&&notes.textContent)notes.classList.toggle('on');else if(k.toLowerCase()==='l')laser_toggle();else if(k.toLowerCase()==='c')strokes.length=0;else if(k.toLowerCase()==='e')tog()});restore();apply_col();on();(function(){var ar=document.querySelectorAll('.arc');function f(){ar.forEach(function(a){var p=a.closest('.slide');a.setAttribute('stroke-dasharray',p&&p.classList.contains('on')?a.getAttribute('data-dash')+' 600':'0 600')})}setInterval(f,300)})()})();</script>"""
