"""Site editor: python3 drawing-board/server.py, then draw at http://127.0.0.1:8766

Save keeps your changes on this computer, Preview builds them into preview/, Push puts them online."""
import hashlib
import json
import os
import re
import subprocess
import sys
import threading
import webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
SITE = HERE.parent
PREVIEW = HERE / "preview"
PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8766
ORIGIN = f"http://127.0.0.1:{PORT}"
MAX_BODY = 60 * 1024 * 1024
PAGES = {"home": ("Home", "index.html"), "work": ("Work", "work.html"), "education": ("Education", "education.html"), "projects": ("Projects", "projects.html"),
         "likes": ("Stuff I like", "likes.html"), "hehe": ("hehe", "hehe.html"), "ugly": ("Why this site is ugly", "ugly.html")}
PHOTO_KINDS = {"image/png": "png", "image/jpeg": "jpeg", "image/webp": "webp", "image/gif": "gif", "image/avif": "avif"}
SERVED = {".html": "text/html; charset=utf-8", ".webp": "image/webp", ".png": "image/png", ".jpg": "image/jpeg", ".pdf": "application/pdf"}
busy = threading.Lock()  # one save, build or push at a time


class Problem(Exception):
    """Something to tell the person at the editor."""


def run(*command, **options):
    try:
        return subprocess.run(command, cwd=SITE, capture_output=True, timeout=90, env={**os.environ, "GIT_TERMINAL_PROMPT": "0"}, **options)
    except subprocess.TimeoutExpired:
        raise Problem(f"{command[0]} took too long. Check your internet connection and try again.")


def git(*args, error=None):
    done = run("git", *args)
    if done.returncode:
        raise Problem(f"{error or 'Git had a problem'}: {done.stderr.decode(errors='replace').strip()[-400:]}")
    return done.stdout


def page_file(name):
    if name == "sketch":  # a blank page to draw on, never built or pushed
        file = HERE / "pages/sketch.json"
        if not file.exists():
            groups = {"go-dark": {"label": "Button to go dark (seen in light mode)"}, "go-light": {"label": "Button to go light (seen in dark mode)"}}
            file.write_text(json.dumps({"h": 1290, "groups": groups, "photos": [], "marks": []}))
        return file
    if name not in PAGES:
        raise Problem("There is no page called that")
    return HERE / "pages" / f"{name}.json"


def version(data):
    return hashlib.sha256(data).hexdigest()[:16]


def build(folder):
    done = run(sys.executable, str(HERE / "build.py"), str(folder))
    if done.returncode:
        raise Problem(f"The site could not be built: {done.stderr.decode(errors='replace').strip().splitlines()[-1]}")


def save(name, body, base):
    file = page_file(name)
    page = json.loads(body)
    if not (isinstance(page["marks"], list) and isinstance(page["photos"], list) and isinstance(page["groups"], dict) and page["h"] > 0):
        raise ValueError
    if base != version(file.read_bytes()):
        raise Problem("This page was changed in another tab. Reload to get that version")
    data = json.dumps(page, ensure_ascii=False, separators=(",", ":")).encode()
    draft = file.with_suffix(".tmp")
    draft.write_bytes(data)
    draft.replace(file)
    return version(data)


def add_photo(body, kind):
    if kind not in PHOTO_KINDS:
        raise Problem("Use a JPG, PNG, WebP, GIF or AVIF")
    name = f"photos/{datetime.now():%Y%m%d-%H%M%S-%f}.webp"
    (SITE / "photos").mkdir(exist_ok=True)
    # The site is public, so everything but the color profile goes: phone photos carry the place they were taken.
    done = run("magick", f"{PHOTO_KINDS[kind]}:-[0]", "-auto-orient", "+profile", "!icc,*", "-resize", "1600x1600>", "-quality", "85", str(SITE / name), input=body)
    if done.returncode:
        (SITE / name).unlink(missing_ok=True)
        raise Problem("That photo could not be opened. The file may be damaged")
    return name


def new_photos():
    files = {p["file"] for name in PAGES for p in json.loads(page_file(name).read_bytes())["photos"]}
    files = sorted(f for f in files if re.fullmatch(r"photos/[\w-]+\.webp", f))
    for f in files:
        if not (SITE / f).is_file():
            raise Problem(f"The photo {f} is missing")
    return files


def check_github():
    if git("branch", "--show-current").strip() != b"main":
        raise Problem("The site folder is not on the main branch, so nothing was pushed")
    git("fetch", "origin", "main", error="Could not reach GitHub")
    if run("git", "merge-base", "--is-ancestor", "origin/main", "HEAD").returncode:
        raise Problem("GitHub has changes this computer does not. Pull them first, then push again")


def changes():
    """Page titles whose built version differs from what is online, and commits still waiting to go up."""
    check_github()
    build(PREVIEW)
    titles = [title for title, file in PAGES.values() if (PREVIEW / file).read_bytes() != run("git", "show", f"origin/main:{file}").stdout]
    waiting = git("log", "--format=%s", "origin/main..HEAD").decode().splitlines()
    return {"pages": titles, "waiting": waiting}


def push():
    todo = changes()
    if not (todo["pages"] or todo["waiting"]):
        return "Everything is already online."
    photos = new_photos()
    build(SITE)
    paths = [file for _, file in PAGES.values()] + [f"drawing-board/pages/{name}.json" for name in PAGES] + photos
    git("add", "--", *paths)
    if run("git", "diff", "--cached", "--quiet", "--", *paths).returncode:
        git("commit", "--only", "-m", f"Update {', '.join(todo['pages']) or 'drawings'}", "--", *paths, error="Could not commit")
    git("push", "origin", "HEAD:main", error="Saved here, but not online yet. Press Push to try again")
    return "Pushed. It should be live in a minute or two."


class Handler(BaseHTTPRequestHandler):
    def reply(self, status, body, kind="text/plain; charset=utf-8", **headers):
        self.send_response(status)
        for key, value in {"Content-Type": kind, "Content-Length": len(body), "Cache-Control": "no-store", **headers}.items():
            self.send_header(key, str(value))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = self.path.split("?")[0].split("#")[0]
        if path == "/":
            return self.reply(200, (HERE / "index.html").read_bytes(), SERVED[".html"])
        if path.startswith("/page/") and path[6:] in {*PAGES, "sketch"}:
            data = page_file(path[6:]).read_bytes()
            return self.reply(200, data, "application/json", ETag=version(data))
        # Only site files: one optional folder, never drawing-board or anything hidden.
        match = re.fullmatch(r"/preview/((?!drawing-board/)(?:[\w-]+/)?[\w-]+(\.\w+))", path)
        if match and match[2] in SERVED:
            file = (PREVIEW if match[2] == ".html" else SITE) / match[1]
            if file.is_file():
                return self.reply(200, file.read_bytes(), SERVED[match[2]])
        self.reply(404, b"Not found")

    def do_POST(self):
        # Other websites open in the browser must not be able to change files here.
        if self.headers.get("Origin") != ORIGIN:
            self.close_connection = True
            return self.reply(403, b"Forbidden")
        size = int(self.headers.get("Content-Length") or 0)
        if not 0 <= size <= MAX_BODY:
            self.close_connection = True
            return self.reply(413, b"That is too big (limit is 60 MB)")
        body = self.rfile.read(size)
        try:
            with busy:
                if self.path.startswith("/save/"):
                    answer = save(self.path[6:], body, self.headers.get("If-Match"))
                elif self.path == "/photo":
                    answer = add_photo(body, self.headers.get("Content-Type"))
                elif self.path == "/preview":
                    build(PREVIEW)
                    answer = "Built"
                elif self.path == "/changes":
                    answer = json.dumps(changes())
                elif self.path == "/push":
                    answer = push()
                else:
                    return self.reply(404, b"Not found")
        except Problem as problem:
            return self.reply(409, str(problem).encode())
        except (ValueError, KeyError, TypeError):
            return self.reply(400, b"Could not read that page")
        except OSError as error:
            return self.reply(500, f"Could not write the file: {error}".encode())
        self.reply(200, answer.encode())


if __name__ == "__main__":
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    print(f"Site editor: {ORIGIN}", flush=True)
    if len(sys.argv) == 1:
        webbrowser.open(ORIGIN)
    server.serve_forever()
