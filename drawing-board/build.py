"""Turns the drawings in pages/ into the site: python3 drawing-board/build.py [output folder]
Rewrites every page, so change this file or the drawings, not the pages."""
import colorsys
import html
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).parent
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE.parent
HOME, JOBS, SKETCH, LIKED, WHY, FUN, SCHOOL = PAGES = [
    json.loads((HERE / f"pages/{name}.json").read_text()) for name in ("home", "work", "projects", "likes", "ugly", "hehe", "education")]
for page in PAGES:
    page["used"] = set()  # groups and photos that have a place in the layout; extras() adds the rest
built = {}  # written together at the end, so an error never leaves half a site


def n(value):
    return f"{value:.1f}".removesuffix(".0")


def thin(points):
    kept = [points[0]]
    for x, y in points[1:]:
        if abs(x - kept[-1][0]) + abs(y - kept[-1][1]) >= .8:
            kept.append((x, y))
    return kept


def line(points):
    points = thin(points)
    d = f"M{n(points[0][0])} {n(points[0][1])}"
    for (x, y), (u, v) in zip(points[1:], points[2:]):
        d += f"Q{n(x)} {n(y)} {n((x + u) / 2)} {n((y + v) / 2)}"
    return d + f"L{n(points[-1][0])} {n(points[-1][1])}"


def shape(mark):
    ends = mark["starts"][1:] + [len(mark["points"])]
    return "".join("M" + "L".join(f"{n(x)} {n(y)}" for x, y in thin(mark["points"][a:b])) + "Z" for a, b in zip(mark["starts"], ends))


def esc(text):
    return html.escape(text, quote=False).replace('"', "&quot;")


def safe(href):
    if not re.fullmatch(r"(https?://|mailto:)\S+|[\w-]+\.(html|pdf)", href):
        sys.exit(f"This link does not look right: {href}")
    return esc(href)


def font_size(m):
    return (m["size"] * 1600 * 3 + 16) * m.get("scale", 1)  # same as fontSize in the drawing board


def text(m):
    x, y = m["points"][0]
    color = "currentColor" if m["color"] == "#000000" else m["color"]
    return f'<text x="{n(x)}" y="{n(y)}" textLength="{n(m["w"])}" lengthAdjust="spacingAndGlyphs" fill="{color}" stroke="none" style="font:bold {n(font_size(m))}px system-ui,sans-serif">{esc(m["text"])}</text>'


def svg(box, marks, label=None):
    paths = {}
    for m in marks:
        if "text" in m:
            continue
        key = (n(m["size"] * 1600 * m.get("scale", 1)), "starts" in m, m["color"])
        paths[key] = paths.get(key, "") + (shape(m) if key[1] else line(m["points"]))
    body = "".join(f'<path stroke-width="{w}"{" class=fill" if filled else ""}{"" if color == "#000000" else f' style="color:{color}"' if filled else f' stroke="{color}"'} d="{d}"/>' for (w, filled, color), d in paths.items())
    body += "".join(text(m) for m in marks if "text" in m)
    name = f'role="img" aria-label="{esc(label)}"' if label and marks else 'aria-hidden="true"'
    return f'<svg viewBox="{" ".join(map(str, box))}" {name}>{body}</svg>'


def group(page, *names):
    """The strokes in these groups."""
    page["used"].update(names)
    return [m for m in page["marks"] if m.get("group") in names]


def label(page, name):
    return page["groups"][name]["label"]


def photo(page, name):
    page["used"].add(name)
    return next((p for p in page["photos"] if p["id"] == name), None)


def corners(marks, photos=()):
    for m in marks:
        yield from m["points"]
        if "text" in m:
            (x, y), size = m["points"][0], font_size(m)
            yield x + m.get("w", 0), y - size  # the editor measures w when it saves
            yield x, y + size * .25
    for p in photos:
        yield p["x"], p["y"]
        yield p["x"] + p["w"], p["y"] + p["h"]


def around(marks, photos=()):
    """The box that fits these strokes and photos."""
    xs, ys = zip(*corners(marks, photos))
    x, y = int(min(xs)) - 8, int(min(ys)) - 8
    return x, y, int(max(xs)) + 9 - x, int(max(ys)) + 9 - y


def fit(box, marks, photos=()):
    """The usual box, or a new one if something was moved out of it."""
    x, y, w, h = box
    photos = [p for p in photos if p]
    if all(x - 4 <= u <= x + w + 4 and y - 4 <= v <= y + h + 4 for u, v in corners(marks, photos)):
        return box
    return around(marks, photos)


def height(page):
    """The page's usual height, or more if something was put lower."""
    lowest = max((y for _, y in corners(page["marks"], page["photos"])), default=0)
    return page["h"] if lowest <= page["h"] else int(lowest) + 40


def at(box, phone_width):
    return f'style="--x:{box[0]};--y:{box[1]};--w:{box[2]};--phone:{phone_width}"'


def link(href, name, box, phone_width):
    marks = group(HOME, name)
    box = fit(box, marks)
    return f'<a class="at" {at(box, phone_width)} href="{href}" aria-label="{esc(label(HOME, name))}">{svg(box, marks)}</a>' if marks else ""


def words(page, name, phone_width):
    """Handwriting, in a box measured from its strokes."""
    marks = group(page, name)
    if not marks:
        return ""
    box = around(marks)
    return f'<span class="at" {at(box, phone_width)}>{svg(box, marks, label(page, name))}</span>'


def extras(page):
    """Things added in the editor. They sit where they were drawn, and at the bottom on phones. Call this last."""
    def phone(box):
        return max(25, min(100, round(box[2] / 8.5)))

    parts = []
    new = {name: g for name, g in page["groups"].items() if g.get("new")}
    for name, g in new.items():
        marks = [m for m in page["marks"] if m.get("group") == name]
        if not marks:
            continue
        box = around(marks)
        if g.get("href"):
            parts.append(f'<a class="at" {at(box, phone(box))} href="{safe(g["href"])}" aria-label="{esc(g["label"])}">{svg(box, marks)}</a>')
        else:
            parts.append(f'<div class="at" {at(box, phone(box))[:-1]};pointer-events:none">{svg(box, marks, g["label"])}</div>')
    for p in page["photos"]:
        if p["id"] in page["used"]:
            continue
        box = n(p["x"]), n(p["y"]), n(p["w"])
        img = f'<img src="{esc(p["file"])}" alt="{esc(p["alt"])}" style="display:block;width:100%;height:auto">'
        place = at(box, phone((0, 0, p["w"])))
        parts.append(f'<a class="at" {place} href="{safe(p["href"])}">{img}</a>' if p.get("href") else f'<div class="at" {place}>{img}</div>')
    loose = [m for m in page["marks"] if m.get("group") not in page["used"] and m.get("group") not in new]
    if loose:
        box = around(loose)
        parts.append(f'<div class="at" {at(box, phone(box))[:-1]};pointer-events:none">{svg(box, loose)}</div>')
    return "".join(f"\n  {part}" for part in parts)


def night(color):
    """The same color, light enough to read on the dark page."""
    h, l, s = colorsys.rgb_to_hls(*(int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)))
    return "#" + "".join(f"{round(c * 255):02x}" for c in colorsys.hls_to_rgb(h, max(l, .72), s))


COLORS = sorted({m["color"] for page in PAGES for m in page["marks"]} - {"#000000"})
NIGHT = "".join(f'''
  .dark [stroke="{c}"] {{ stroke: {night(c)}; }}
  .dark text[fill="{c}"] {{ fill: {night(c)}; }}
  .dark [style*="color:{c}"] {{ color: {night(c)} !important; }}''' for c in COLORS)
# Runs before anything is drawn, so a dark page never flashes white. It runs again when you come back to a page or switch in another tab.
THEME = """<script>
const theme = () => { try { document.documentElement.classList.toggle('dark', localStorage.theme === 'dark') } catch {} }
theme()
addEventListener('pageshow', theme)
addEventListener('storage', theme)
</script>
"""

STYLE = """
  :root { --blue: #4967ab; --link: #2d56d2; }
  .dark { --blue: #8fabf0; --link: #8fabf0; color-scheme: dark; }
  body { margin: 0; background: #fff; color: #000; }
  .dark body { background: #161616; color: #f2f2f2; }
  /* A dark edge, so light ink still shows where it crosses a pale picture. */
  .dark main svg { filter: drop-shadow(0 0 2px #161616) drop-shadow(0 0 2px #161616); }
  /* Flips this logo's white box to black, which screen then hides. */
  .dark img[src="logos/zurich.png"] { filter: invert(1) hue-rotate(180deg); mix-blend-mode: screen; }
  h1, p, figure { margin: 0; }
  svg { display: block; overflow: visible; width: 100%; fill: none; stroke: currentColor; stroke-linecap: round; stroke-linejoin: round; }
  .fill { fill: currentColor; fill-rule: evenodd; }
  a { color: inherit; }
  a:hover, a:focus-visible { color: var(--blue); }
  a:hover path, a:focus-visible path { stroke: currentColor; }
  :focus-visible { outline: 3px solid var(--blue); outline-offset: 4px; }""" + NIGHT

PAGE_H = height(HOME)
HELLO, BTW = fit((0, 0, 650, 800), group(HOME, "hello")), fit((140, 860, 930, 155), group(HOME, "btw"))
FACE = photo(HOME, "me")
ME = fit((800, 0, 690, 700), group(HOME, "me"), [FACE])


def percent(value):
    return f"{value * 100:.2f}".rstrip("0").rstrip(".").removeprefix("0") or "0"


ME_CSS = f"left: {percent((FACE['x'] - ME[0]) / ME[2])}%; top: {percent((FACE['y'] - ME[1]) / ME[3])}%; width: {percent(FACE['w'] / ME[2])}%" if FACE else ""

TOGGLE = json.loads((HERE / "pages/toggle.json").read_text())


def switch(mode):
    return svg(around(TOGGLE[mode]), TOGGLE[mode]).replace("<svg", f'<svg class="when-{mode}"', 1)


index = f"""<!DOCTYPE html>
<html lang="en">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width">
<title>Anthony</title>
<meta name="description" content="Hi, I make stuff cause it's fun. I'm Anthony btw.">
<style>{STYLE}
  /* Positions are the drawing's own, on a 1600 x {PAGE_H} page. */
  main {{ position: relative; width: min(100vw, 100dvh * 1600 / {PAGE_H}); margin: auto; aspect-ratio: 1600 / {PAGE_H}; }}
  .at {{ position: absolute; left: calc(var(--x) / 1600 * 100%); top: calc(var(--y) / {PAGE_H} * 100%); width: calc(var(--w) / 1600 * 100%); }}
  figure svg {{ position: relative; pointer-events: none; }}
  .me {{ position: absolute; {ME_CSS}; padding: 0; border: 0; background: none; cursor: pointer; transform-origin: bottom; -webkit-tap-highlight-color: transparent; touch-action: manipulation; }}
  .me img {{ display: block; width: 100%; height: auto; }}
  /* The padding makes it big enough to tap. */
  .toggle {{ position: absolute; z-index: 1; top: 4px; right: 4px; width: clamp(72px, 7vw, 130px); padding: 12px; box-sizing: content-box; border: 0; background: none; color: inherit; cursor: pointer; -webkit-tap-highlight-color: transparent; }}
  .toggle:focus-visible {{ outline-offset: -4px; }}
  .dark .when-light, :root:not(.dark) .when-dark {{ display: none; }}
  /* No empty margin beside the drawing here, so it moves down to clear the toggle. */
  @media (max-aspect-ratio: 14/10) and (min-width: 701px) {{ main {{ margin-top: 44px; }} }}
  @media (max-width: 700px) and (orientation: portrait) {{
    .toggle {{ width: 96px; }}
    /* The stack is about 2.3 times as tall as it is wide, plus gaps and padding. */
    main {{ aspect-ratio: auto; width: min(100vw - 40px, (100dvh - 100px) / 2.32); padding: 12px 0; display: grid; gap: 12px; }}
    .at {{ position: relative; left: 0; top: 0; width: calc(var(--phone) * 1%); }}
    nav {{ display: flex; flex-wrap: wrap; justify-content: space-between; gap: 12px 0; }}
    .social {{ gap: 0; align-items: start; }}
  }}
</style>
<body>
<button class="toggle" role="switch" aria-label="Dark mode">{switch("light")}{switch("dark")}</button>
<main>
  <h1 class="at" {at(HELLO, 60)}>{svg(HELLO, group(HOME, "hello"), label(HOME, "hello"))}</h1>
  <figure class="at" {at(ME, 75)}>
    {'<button class="me" aria-label="Squish Anthony"><img src="me.jpg" width="679" height="905" alt="" draggable="false"></button>' if FACE else ""}
    {svg(ME, group(HOME, "me"), label(HOME, "me"))}
  </figure>
  <nav class="social" aria-label="Elsewhere">
    {link("https://x.com/brandgr1m", "x", (883, 726, 70, 72), 12)}
    {link("https://github.com/brandgr1m", "github", (973, 726, 94, 75), 16)}
    {link("https://www.linkedin.com/in/anthony-behery/", "linkedin", (1082, 726, 356, 88), 62)}
  </nav>
  <p class="at" {at(BTW, 100)}>{svg(BTW, group(HOME, "btw"), label(HOME, "btw"))}</p>
  <nav aria-label="Pages">
    {link("work.html", "work", (35, 1024, 205, 77), 30)}
    {link("education.html", "education", (366, 1024, 270, 92), 40)}
    {link("projects.html", "projects", (803, 1034, 304, 87), 43)}
    {link("likes.html", "likes", (1138, 1042, 408, 102), 53)}
    {link("hehe.html", "hehe", (176, 1145, 110, 72), 20)}
    {link("ugly.html", "ugly", (441, 1158, 643, 120), 76)}
  </nav>{extras(HOME)}
</main>
<script>
const toggle = document.querySelector('.toggle'), isDark = () => document.documentElement.classList.contains('dark')
toggle.ariaChecked = isDark()
toggle.onclick = () => {{
  toggle.ariaChecked = document.documentElement.classList.toggle('dark')
  try {{ localStorage.theme = isDark() ? 'dark' : 'light' }} catch {{}}  // blocked storage: it still works on this page
}}
const me = document.querySelector('.me') ?? {{}}
let clicks = 0, last = 0, boom
me.onclick = e => {{
  if (boom || matchMedia('(prefers-reduced-motion: reduce)').matches) return
  me.getAnimations().forEach(a => a.cancel())
  if (e.timeStamp - last > 500) clicks = 0  // too slow, start over
  last = e.timeStamp
  if (++clicks < 10) {{
    const more = clicks * .04 - .04
    me.animate({{ scale: ['1 1', `${{1.15 + more}} ${{.75 - more}}`, `${{.93 - more}} ${{1.1 + more}}`, '1.04 .96', '1 1'] }}, {{ duration: 550, easing: 'ease-out' }})
    return
  }}
  clicks = 0
  const {{ left, top, width, height }} = me.getBoundingClientRect(), cols = 8, rows = 10, w = width / cols, h = height / rows
  boom = document.createElement('div')
  boom.style.cssText = 'position:fixed;inset:0;overflow:hidden;pointer-events:none'
  document.body.append(boom)
  me.style.opacity = 0
  const flights = []
  for (let i = 0; i < cols * rows; i++) {{
    const col = i % cols, row = Math.floor(i / cols), piece = document.createElement('div')
    piece.style.cssText = `position:absolute;left:${{left + col * w}}px;top:${{top + row * h}}px;width:${{w + 1}}px;height:${{h + 1}}px;background:url(me.jpg) ${{-col * w}}px ${{-row * h}}px / ${{width}}px ${{height}}px`
    boom.append(piece)
    const x = (col - (cols - 1) / 2) * w * (2 + Math.random() * 2), y = (row - rows * .7) * h * (1 + Math.random()), spin = Math.random() * 720 - 360
    flights.push(piece.animate([
      {{ transform: 'none', easing: 'cubic-bezier(.1, .8, .4, 1)' }},
      {{ transform: `translate(${{x}}px, ${{y}}px) rotate(${{spin}}deg)`, offset: .35, easing: 'ease-in' }},
      {{ transform: `translate(${{x * 1.4}}px, ${{y + innerHeight * 1.5}}px) rotate(${{spin * 2}}deg)` }}
    ], {{ duration: 1600 + Math.random() * 400, fill: 'forwards' }}).finished)
  }}
  Promise.all(flights).then(() => {{
    boom.remove()
    boom = null
    me.style.opacity = ''
    me.animate({{ scale: ['0', '1.15', '1'] }}, {{ duration: 400, easing: 'ease-out' }})
  }})
}}
</script>
</body>
</html>
"""
built["index.html"] = index

# The work page. Each group is one part of the drawing; on phones the groups stack in this order.
WORK_H = height(JOBS)


def within(box, group):
    x, y, w, h = box
    gx, gy, gw, gh = group
    return f'style="left:{n((x - gx) / gw * 100)}%;top:{n((y - gy) / gh * 100)}%;width:{n(w / gw * 100)}%"'


def job(name, box, phone_width, href=None, sticker="", more=(), more_html=lambda box: ""):
    """A title, its arrow, then a logo with a note around it."""
    title, tip, note, logo = group(JOBS, name), group(JOBS, f"{name}-arrow"), group(JOBS, f"{name}-note"), photo(JOBS, name)
    if not (title or tip or note or logo or more):
        return ""
    parts = ""
    if title:
        spot = around(title)
        parts += f'<h2 class="at" {at(spot, round(spot[2] / 8.5))}>{svg(spot, title, label(JOBS, name))}</h2>'
    if tip:
        spot = around(tip)
        parts += f'<span class="at arrow" {at(spot, round(spot[2] / 8.5))}>{svg(spot, tip)}</span>'
    if note or logo or more:
        box = fit(box, [*note, *more], [logo])
        picture, scribble = "", svg(box, note, label(JOBS, f"{name}-note") if note else None)
        if logo:
            img, place = f'<img src="{esc(logo["file"])}" alt="{esc(logo["alt"])}">', within((logo["x"], logo["y"], logo["w"], logo["h"]), box)
            picture = f'<a class="in pic" {place} href="{href}">{img}{sticker}</a>' if href else f'<span class="in" {place}>{img}</span>'
        both = scribble + picture if sticker else picture + scribble
        parts += f'\n    <div class="at" {at(box, phone_width)}>{both}{more_html(box)}</div>'
    return f'<div class="job">{parts}</div>'


OCC_NEWS = "https://www.theocc.com/newsroom/press-releases/09-29-occ-strengthens-security-operations-with-an-agentic-ai-investigation-solution-built-on-aws"
CLICK, SOCK_INK, BETWEEN, RESUME = group(JOBS, "click"), group(JOBS, "sock"), group(JOBS, "between"), group(JOBS, "resume")
SOCK = fit((1250, 352, 245, 118), SOCK_INK + CLICK)
RESUME_BOX = fit((490, 1940, 495, 170), RESUME)


def sock(box):
    return f"""
      <a class="in" {within(SOCK, box)} href="{OCC_NEWS}" aria-label="{esc(label(JOBS, "sock"))}">{svg(SOCK, SOCK_INK + CLICK)}</a>""" if SOCK_INK else ""


built["work.html"] = (f"""<!DOCTYPE html>
<html lang="en">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width">
<title>Work - Anthony</title>
<meta name="description" content="Where Anthony has worked, and a resume.">
<style>{STYLE}
  h2 {{ margin: 0; }}
  /* Positions are the drawing's own, on a 1600 x {WORK_H} page. */
  main {{ position: relative; max-width: 1000px; margin: auto; aspect-ratio: 1600 / {WORK_H}; }}
  .at {{ position: absolute; left: calc(var(--x) / 1600 * 100%); top: calc(var(--y) / {WORK_H} * 100%); width: calc(var(--w) / 1600 * 100%); }}
  .at > svg {{ position: relative; pointer-events: none; }}
  .in {{ position: absolute; }}
  .in img {{ display: block; width: 100%; }}
  .pic {{ color: var(--link); background: #4967ab; }}
  .pic svg {{ position: absolute; right: 0; bottom: calc(100% + 8px); width: 36%; }}
  /* Blending turns the dark picture blue and leaves its white text white. */
  .pic:hover img, .pic:focus-visible img {{ mix-blend-mode: screen; }}
  .back {{ position: absolute; left: 16px; top: 12px; font: 20px/1.5 system-ui, sans-serif; }}
  h1 {{ position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); }}
  @media (max-width: 700px) {{
    main {{ aspect-ratio: auto; padding: 20px; display: grid; gap: 52px; }}
    .job {{ display: grid; gap: 14px; }}
    /* The logo is below its title here, so the arrow turns to point down at it. */
    .arrow {{ aspect-ratio: 1; margin-left: 10%; display: grid; align-items: center; }}
    .arrow svg {{ rotate: 90deg; }}
    .between {{ display: none; }}
    .at {{ position: relative; left: 0; top: 0; width: calc(var(--phone) * 1%); }}
    .back {{ position: static; }}
  }}
</style>
<body>
<main>
  <a class="back" href="index.html">back</a>
  <h1>Work</h1>
  {job("camping", (990, 110, 500, 225), 75)}
  {job("occ", (990, 345, 510, 345), 75, OCC_NEWS, more=SOCK_INK and SOCK_INK + CLICK, more_html=sock)}
  {job("zurich", (950, 755, 610, 240), 90)}
  {job("zurich-2", (950, 990, 610, 300), 90)}
  {f'<span class="at between" {at(around(BETWEEN), 0)}>{svg(around(BETWEEN), BETWEEN)}</span>' if BETWEEN else ""}
  {job("i4", (1000, 1385, 480, 180), 75)}
  {job("fcc", (1095, 1635, 440, 255), 75, "https://www.freecodecamp.org/news/author/brandgrim/", svg(fit((1365, 355, 130, 34), CLICK), CLICK))}
  {f'<a class="at" {at(RESUME_BOX, 75)} href="resume.pdf" aria-label="{esc(label(JOBS, "resume"))}">{svg(RESUME_BOX, RESUME)}</a>' if RESUME else ""}{extras(JOBS)}
</main>
</body>
</html>
""")

# The projects page.
PROJECTS_H = height(SKETCH)


def name(key):
    title, tip = group(SKETCH, key), group(SKETCH, f"{key}-arrow")
    a, b = title and around(title), tip and around(tip)
    return ((f'<h2 class="at" {at(a, round(a[2] / 10.8))}>{svg(a, title, label(SKETCH, key))}</h2>' if title else "")
            + (f'<span class="at arrow" {at(b, min(20, round(b[2] / 10.8)))}>{svg(b, tip)}</span>' if tip else ""))


def drawing(key, box, href, phone_width):
    marks = group(SKETCH, key)
    box = fit(box, marks)
    return f'<a class="at" {at(box, phone_width)} href="{href}" aria-label="{esc(label(SKETCH, key))}">{svg(box, marks)}</a>' if marks else ""


def picture(key, href, kind):
    p = photo(SKETCH, key)
    return f'<a class="at {kind}" {at((n(p["x"]), n(p["y"]), n(p["w"])), 34)} href="{href}"><img src="{esc(p["file"])}" alt="{esc(p["alt"])}"></a>' if p else ""


HEADING = fit((20, 20, 380, 185), group(SKETCH, "heading"))
built["projects.html"] = (f"""<!DOCTYPE html>
<html lang="en">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width">
<title>Projects - Anthony</title>
<meta name="description" content="Things Anthony has made.">
<style>{STYLE}
  h2 {{ margin: 0; }}
  /* Positions are the drawing's own, on a 1600 x {PROJECTS_H} page. */
  main {{ position: relative; max-width: 1000px; margin: auto; aspect-ratio: 1600 / {PROJECTS_H}; }}
  .at {{ position: absolute; left: calc(var(--x) / 1600 * 100%); top: calc(var(--y) / {PROJECTS_H} * 100%); width: calc(var(--w) / 1600 * 100%); }}
  img {{ display: block; width: 100%; }}
  .icon {{ border-radius: 23%; }}
  .icon:hover, .icon:focus-visible, .photo {{ background: #4967ab; }}
  .icon:hover img, .icon:focus-visible img {{ mix-blend-mode: multiply; }}
  .photo:hover img, .photo:focus-visible img {{ mix-blend-mode: screen; }}
  .back {{ display: block; max-width: 1000px; margin: auto; padding: 12px 16px; box-sizing: border-box; font: 20px/1.5 system-ui, sans-serif; }}
  @media (max-width: 700px) {{
    main {{ aspect-ratio: auto; padding: 0 20px 20px; display: grid; gap: 52px; }}
    .project {{ display: grid; gap: 14px; }}
    /* The picture is below its name here, so the arrow turns to point down at it. */
    .arrow {{ aspect-ratio: 1; margin-left: 10%; display: grid; align-items: center; }}
    .arrow svg {{ rotate: 90deg; }}
    .at {{ position: relative; left: 0; top: 0; width: calc(var(--phone) * 1%); }}
  }}
</style>
<body>
<nav class="back"><a href="index.html">back</a></nav>
<main>
  <h1 class="at" {at(HEADING, 35)}>{svg(HEADING, group(SKETCH, "heading"), label(SKETCH, "heading"))}</h1>
  <div class="project">{name("bread")}
    {picture("bread", "https://apps.apple.com/us/app/my-daily-bread-coptic-bible/id6844318439", "icon")}
    {drawing("bread-site", (1185, 426, 165, 44), "https://my-daily-bread-app.web.app", 34)}</div>
  <div class="project">{name("escape")}
    {drawing("escape-art", (1150, 505, 175, 130), "https://escape-room-two-delta.vercel.app", 32)}</div>
  <div class="project">{name("fest")}
    {picture("fest", "https://www.egypt-fest.com/", "photo")}</div>
  <div class="project">{name("church")}
    {picture("church", "https://stmarychicago.web.app", "photo")}</div>
  <div class="project">{name("wrestling")}
    {drawing("wrestling-art", (1130, 1164, 200, 146), "https://brandgr1m.github.io/wrestling-coach/", 38)}</div>
  <div class="project">{name("steam")}
    {drawing("steam-art", (1195, 1452, 360, 146), "https://github.com/brandgr1m/grok-bot-steamos", 58)}</div>
  <div class="project">{name("diagram")}
    {drawing("diagram-art", (1277, 1655, 168, 153), "https://github.com/brandgr1m/grokbot-diagram", 30)}</div>{extras(SKETCH)}
</main>
</body>
</html>
""")

# The "Stuff I like" page.
LIKES_H = height(LIKED)
PRINTS = ["dance-bot", "coup-coin", "grandma-ornament", "coup-drawer", "honda-accord", "bed-slat-holder"]
# Every picture above the "3D Prints" heading is a game, including ones added later.
prints_top = min((y for _, y in corners(group(LIKED, "prints"))), default=1900)
GAMES = [p["id"] for p in LIKED["photos"] if p["id"] not in PRINTS and p["y"] < prints_top and not p.get("href")]


def pic(name, phone_width):
    p = photo(LIKED, name)
    return f'<img class="at" id="{name}" {at((n(p["x"]), n(p["y"]), n(p["w"])), phone_width)[:-1]};--shape:{p["w"] / p["h"]:.3f}" src="{esc(p["file"])}" alt="{esc(p["alt"])}">' if p else ""


built["likes.html"] = (f"""<!DOCTYPE html>
<html lang="en">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width">
<title>Stuff I like - Anthony</title>
<meta name="description" content="Games Anthony likes, and things Anthony has 3D printed.">
<style>{STYLE}
  /* Positions are the drawing's own, on a 1600 x {LIKES_H} page. */
  main {{ position: relative; max-width: 1000px; margin: auto; aspect-ratio: 1600 / {LIKES_H}; }}
  h2 {{ margin: 0; }}
  .at {{ display: block; position: absolute; left: calc(var(--x) / 1600 * 100%); top: calc(var(--y) / {LIKES_H} * 100%); width: calc(var(--w) / 1600 * 100%); aspect-ratio: var(--shape); }}
  .back {{ display: block; max-width: 1000px; margin: auto; padding: 12px 16px; box-sizing: border-box; font: 20px/1.5 system-ui, sans-serif; }}
  footer {{ max-width: 1000px; margin: auto; padding: 16px 20px 24px; box-sizing: border-box; font: 14px/1.5 system-ui, sans-serif; }}
  @media (max-width: 700px) {{
    main {{ aspect-ratio: auto; padding: 0 20px 20px; display: grid; grid-template-columns: minmax(0, 1fr); gap: 24px; }}
    .at {{ position: relative; left: 0; top: 0; width: calc(var(--phone) * 1%); }}
    .games {{ display: flex; flex-wrap: wrap; gap: 6px; }}
    /* Covers in a row share its width by shape, so they come out equally tall. */
    .games .at {{ width: auto; min-width: 0; flex: var(--shape) 1 calc(var(--shape) * 100px); }}
    /* Last and on its own row, so "Im sorry" is right under it. */
    .games #league {{ order: 1; flex: 0 0 40%; margin-right: 50%; }}
    .print {{ display: grid; grid-template-columns: minmax(0, 1fr); gap: 12px; margin-top: 16px; }}
  }}
</style>
<body>
<nav class="back"><a href="index.html">back</a></nav>
<main>
  <h1>{words(LIKED, "heading", 75)}</h1>
  <h2>{words(LIKED, "games", 50)}</h2>
  <div class="games">
    {"".join(pic(name, 100) for name in GAMES)}
  </div>
  {words(LIKED, "sorry", 24)}
  {words(LIKED, "more", 60)}
  <h2>{words(LIKED, "prints", 60)}</h2>
  <div class="print">{pic("dance-bot", 55)}{words(LIKED, "dancer", 45)}</div>
  <div class="print">{pic("coup-coin", 45)}{words(LIKED, "coin", 85)}</div>
  <div class="print">{pic("grandma-ornament", 50)}{words(LIKED, "ornament", 100)}</div>
  <div class="print">{pic("coup-drawer", 85)}{words(LIKED, "drawer", 85)}</div>
  <div class="print">{pic("honda-accord", 90)}{words(LIKED, "car", 90)}</div>
  <div class="print">{pic("bed-slat-holder", 55)}{words(LIKED, "bed", 95)}</div>{extras(LIKED)}
</main>
<footer>Car model by vovapusss. Bed slat holder based on one by Guthers. Both are <a href="https://creativecommons.org/licenses/by-nc-sa/4.0/">CC BY-NC-SA</a>, and I changed both.</footer>
</body>
</html>
""")

# The "Why this site is ugly" page: a handwritten title, typed lines, and a handwritten link.
UGLY_H = height(WHY)
VIDEO = "https://www.youtube.com/watch?v=xvFZjo5PgG0"


def typed(m):
    m["group"] = "typed"
    x, y = m["points"][0]
    size = font_size(m)
    color = "" if m["color"] == "#000000" else f';color:{m["color"]}'
    return f'<p class="at" style="--x:{n(x)};--y:{n(y - size * .87)};--size:{n(size)}{color}">{html.escape(m["text"], quote=False)}</p>'


WHY["used"].add("typed")
built["ugly.html"] = (f"""<!DOCTYPE html>
<html lang="en">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width">
<title>Why this site is ugly - Anthony</title>
<meta name="description" content="It was first satire, and I thought it would be funny.">
<style>{STYLE}
  /* Positions are the drawing's own, on a 1600 x {UGLY_H} page. Wider than the other pages so the small lines stay readable. */
  main {{ position: relative; max-width: 1400px; margin: auto; aspect-ratio: 1600 / {UGLY_H}; container-type: inline-size; }}
  .at {{ display: block; position: absolute; left: calc(var(--x) / 1600 * 100%); top: calc(var(--y) / {UGLY_H} * 100%); width: calc(var(--w) / 1600 * 100%); }}
  p.at {{ width: auto; white-space: nowrap; font: bold calc(var(--size) / 1600 * 100cqw)/1 system-ui, sans-serif; }}
  .back {{ display: block; max-width: 1400px; margin: auto; padding: 12px 16px; box-sizing: border-box; font: 20px/1.5 system-ui, sans-serif; }}
  @media (max-width: 1100px) {{
    main {{ aspect-ratio: auto; padding: 0 20px 32px; display: grid; gap: 20px; }}
    .at {{ position: relative; left: 0; top: 0; width: calc(var(--phone) * 1%); max-width: 640px; }}
    p.at {{ white-space: normal; font-size: calc(10px + var(--size) * .35px); line-height: 1.35; }}
    main > a {{ width: 40%; max-width: 240px; margin: 12px auto 0; }}
    main > a .at {{ width: 100%; }}
  }}
</style>
<body>
<nav class="back"><a href="index.html">back</a></nav>
<main>
  <h1>{words(WHY, "heading", 100)}</h1>
  {"".join(typed(m) for m in WHY["marks"] if "text" in m and "group" not in m)}
  <a href="{VIDEO}">{words(WHY, "link", 100)}</a>{extras(WHY)}
</main>
</body>
</html>
""")

# The hehe page: photos with captions, and a face.
HEHE_H = height(FUN)


def snap(name, phone_width=70):
    p, caption = photo(FUN, name), words(FUN, name, phone_width)
    if not (p or caption):
        return ""
    img = f'<img class="at" {at((n(p["x"]), n(p["y"]), n(p["w"])), 85)} src="{esc(p["file"])}" width="{round(p["w"])}" height="{round(p["h"])}" alt="{esc(p["alt"])}">' if p else ""
    return f'<div class="snap">{img}{caption}</div>'


built["hehe.html"] = (f"""<!DOCTYPE html>
<html lang="en">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width">
<title>hehe - Anthony</title>
<meta name="description" content="hehe">
<style>{STYLE}
  /* Positions are the drawing's own, on a 1600 x {HEHE_H} page. */
  main {{ position: relative; max-width: 1000px; margin: auto; aspect-ratio: 1600 / {HEHE_H}; }}
  h1 {{ position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); }}
  .at {{ display: block; position: absolute; left: calc(var(--x) / 1600 * 100%); top: calc(var(--y) / {HEHE_H} * 100%); width: calc(var(--w) / 1600 * 100%); height: auto; }}
  .back {{ display: block; max-width: 1000px; margin: auto; padding: 12px 16px; box-sizing: border-box; font: 20px/1.5 system-ui, sans-serif; }}
  @media (max-width: 700px) {{
    main {{ aspect-ratio: auto; padding: 0 20px 32px; display: grid; grid-template-columns: minmax(0, 1fr); gap: 40px; }}
    .at {{ position: relative; left: 0; top: 0; width: calc(var(--phone) * 1%); }}
    .snap {{ display: grid; grid-template-columns: minmax(0, 1fr); gap: 12px; }}
  }}
</style>
<body>
<nav class="back"><a href="index.html">back</a></nav>
<main>
  <h1>hehe</h1>
  {snap("belly", 55)}
  {snap("snow", 60)}
  {snap("raincoat", 85)}
  {snap("oreo", 85)}
  {snap("tube", 65)}
  {snap("desert")}
  {snap("smoothie", 85)}
  {snap("boat", 70)}
  {words(FUN, "face", 100)}{extras(FUN)}
</main>
</body>
</html>
""")

# The education page. On phones each school's pictures stay together, with the subject under them.
EDUCATION_H = height(SCHOOL)


def school(box, names, note=None):
    photos, marks = [p for p in (photo(SCHOOL, name) for name in names) if p], group(SCHOOL, note) if note else []
    if not (photos or marks):
        return ""
    box = fit(box, marks, photos)
    images = "".join(f'<img class="in" {within((p["x"], p["y"], p["w"], p["h"]), box)} src="{esc(p["file"])}" alt="{esc(p["alt"])}">' for p in photos)
    return f'<div class="at" {at(box, 100)}>{images}{svg(box, marks, label(SCHOOL, note) if note else None)}</div>'


built["education.html"] = (f"""<!DOCTYPE html>
<html lang="en">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width">
<title>Education - Anthony</title>
<meta name="description" content="Northwestern and Harper College.">
<style>{STYLE}
  /* Positions are the drawing's own, on a 1600 x {EDUCATION_H} page. */
  main {{ position: relative; max-width: 1000px; margin: auto; aspect-ratio: 1600 / {EDUCATION_H}; }}
  h2 {{ margin: 0; }}
  .at {{ display: block; position: absolute; left: calc(var(--x) / 1600 * 100%); top: calc(var(--y) / {EDUCATION_H} * 100%); width: calc(var(--w) / 1600 * 100%); }}
  .at > svg {{ position: relative; }}
  .in {{ position: absolute; }}
  .back {{ display: block; max-width: 1000px; margin: auto; padding: 12px 16px; box-sizing: border-box; font: 20px/1.5 system-ui, sans-serif; }}
  @media (max-width: 700px) {{
    main {{ aspect-ratio: auto; padding: 0 20px 32px; display: grid; gap: 52px; }}
    .at {{ position: relative; left: 0; top: 0; width: calc(var(--phone) * 1%); }}
    .school {{ display: grid; gap: 20px; }}
  }}
</style>
<body>
<nav class="back"><a href="index.html">back</a></nav>
<main>
  <h1>{words(SCHOOL, "heading", 65)}</h1>
  <div class="school">
    {school((20, 209, 605, 318), ["northwestern", "seal", "willie"])}
    <h2>{words(SCHOOL, "cs", 100)}</h2>
  </div>
  <div class="school">
    {school((60, 620, 640, 425), ["harper", "harper-hawk"], "hawk-note")}
    <h2>{words(SCHOOL, "also", 88)}</h2>
  </div>{extras(SCHOOL)}
</main>
</body>
</html>
""")

OUT.mkdir(exist_ok=True)
for file, page in built.items():
    page = page.replace("<style>", THEME + "<style>", 1)
    # Links that leave the site, and PDFs, open in a new tab.
    page = re.sub(r'(<a [^>]*?)(href="(?:https?://[^"]*|[^"]*\.pdf)")', r'\1\2 target="_blank" rel="noopener"', page)
    (OUT / file).write_text(page)
