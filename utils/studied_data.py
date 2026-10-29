#!/usr/bin/env python3
"""
Open the OS default (Chromium-family) browser, let the user log in manually,
then scrape https://portal.ctdb.hcmus.edu.vn/sinh-vien/ket-qua-hoc-phan

Setup:  pip install playwright     (no `playwright install` needed)
"""
import json, os, re, shlex, shutil, socket, subprocess, sys, time, tempfile
import importlib
from pathlib import Path
from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeoutError

TARGET = "https://portal.ctdb.hcmus.edu.vn/sinh-vien/ket-qua-hoc-phan"
PORT = 9222
# File to persist only the cookies
COOKIES_FILE = Path("cookies.json")
OUT_DIR = Path("ctdb_output")
CHROMIUM_HINTS = ("chrome", "chromium", "msedge", "edge", "brave", "vivaldi", "opera")


def is_chromium(cmd):
    return any(h in " ".join(cmd).lower() for h in CHROMIUM_HINTS)


# ---------- Windows ----------
def default_browser_windows():
    try:
        winreg = importlib.import_module("winreg")
        open_key = getattr(winreg, "OpenKey")
        query_value_ex = getattr(winreg, "QueryValueEx")
        hkey_current_user = getattr(winreg, "HKEY_CURRENT_USER")
        hkey_classes_root = getattr(winreg, "HKEY_CLASSES_ROOT")

        with open_key(
                hkey_current_user,
                r"Software\Microsoft\Windows\Shell\Associations\UrlAssociations\https\UserChoice",
        ) as k:
            prog_id = query_value_ex(k, "ProgId")[0]
        with open_key(hkey_classes_root, prog_id + r"\shell\open\command") as k:
            cmd = query_value_ex(k, None)[0]
    except (ImportError, AttributeError, OSError):
        return None
    m = re.match(r'\s*"([^"]+)"', cmd) or re.match(r"\s*(\S+)", cmd)
    return [m.group(1)] if m else None


def fallback_browsers_windows():
    roots = [os.environ.get(v) for v in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA")]
    rels = [
        r"Google\Chrome\Application\chrome.exe",
        r"Microsoft\Edge\Application\msedge.exe",
        r"BraveSoftware\Brave-Browser\Application\brave.exe",
    ]
    for rel in rels:
        for root in filter(None, roots):
            p = Path(root) / rel
            if p.exists():
                yield [str(p)]


# ---------- Linux ----------
def default_browser_linux():
    try:
        desktop = subprocess.check_output(
            ["xdg-settings", "get", "default-web-browser"], text=True
        ).strip()
    except (subprocess.CalledProcessError, FileNotFoundError, OSError):
        return None
    dirs = [
        Path.home() / ".local/share/applications",
        Path("/usr/local/share/applications"),
        Path("/usr/share/applications"),
        Path("/var/lib/flatpak/exports/share/applications"),
        Path.home() / ".local/share/flatpak/exports/share/applications",
        Path("/var/lib/snapd/desktop/applications"),
    ]
    for d in dirs:
        f = d / desktop
        if f.exists():
            for line in f.read_text(errors="ignore").splitlines():
                if line.startswith("Exec="):
                    parts = shlex.split(line[5:])
                    return [p for p in parts if not p.startswith("%") and not p.startswith("@@")]
    return None


def fallback_browsers_linux():
    for name in ("google-chrome-stable", "google-chrome", "chromium", "chromium-browser",
                 "microsoft-edge", "brave-browser", "vivaldi"):
        path = shutil.which(name)
        if path:
            yield [path]


def find_browser():
    win = sys.platform.startswith("win")
    cmd = default_browser_windows() if win else default_browser_linux()
    if cmd and is_chromium(cmd):
        return cmd
    if cmd:
        print(f"Default browser ({cmd[0]}) isn't Chromium-based; looking for another one...")
    for cand in (fallback_browsers_windows() if win else fallback_browsers_linux()):
        return cand
    sys.exit("No Chromium-family browser found (Chrome, Edge, Brave, Chromium...).")


# ---------- helpers ----------
def wait_for_port(port, timeout=25):
    end = time.time() + timeout
    while time.time() < end:
        with socket.socket() as s:
            s.settimeout(0.5)
            if s.connect_ex(("127.0.0.1", port)) == 0:
                return
        time.sleep(0.3)
    sys.exit("Browser didn't open the debug port. Close other instances using the same profile and retry.")


def on_target(page):
    return page.url.split("?")[0].split("#")[0].rstrip("/").endswith("/sinh-vien/ket-qua-hoc-phan")


def main():
    cmd = find_browser()
    print("Using browser:", " ".join(cmd))

    # Create an ephemeral temp directory for the browser profile
    temp_profile_dir = tempfile.mkdtemp(prefix="ctdb-profile-")

    proc = subprocess.Popen(
        cmd + [
            f"--remote-debugging-port={PORT}",
            f"--user-data-dir={temp_profile_dir}",
            "--no-first-run",
            "--no-default-browser-check",
        ],
        **({} if sys.platform.startswith("win") else {"start_new_session": True}),
    )

    try:
        wait_for_port(PORT)
        with sync_playwright() as p:
            browser = p.chromium.connect_over_cdp(f"http://127.0.0.1:{PORT}")
            ctx = browser.contexts[0]

            # Inject saved cookies into the temporary session
            if COOKIES_FILE.exists():
                try:
                    saved_cookies = json.loads(COOKIES_FILE.read_text(encoding="utf-8"))
                    ctx.add_cookies(saved_cookies)
                    print(f"Loaded {len(saved_cookies)} cookies.")
                except Exception as e:
                    print("Could not load cookies:", e)

            page = next((page for page in ctx.pages if page.url.startswith(("http://", "https://"))), None)
            if page is None:
                page = ctx.new_page()
            page.goto(TARGET, wait_until="domcontentloaded")
            page.wait_for_timeout(3000)

            if not on_target(page):
                input("Log in in the browser window (incl. email verification), "
                      "then press Enter here... ")
                page.wait_for_timeout(2000)
                page.wait_for_load_state("networkidle")
                if not on_target(page):
                    sys.exit(f"Still not on the target page (at {page.url}). Login failed?")

            page.wait_for_load_state("networkidle")

            # Save the session cookies back to the file before closing
            COOKIES_FILE.write_text(json.dumps(ctx.cookies(), indent=2), encoding="utf-8")
            print(f"Cookies persisted to {COOKIES_FILE.resolve()}")

            try:
                page.wait_for_selector("table", timeout=15000)
            except PlaywrightTimeoutError:
                print("Warning: no <table> appeared; saving raw page only.")

            tables = page.evaluate(
                """() => [...document.querySelectorAll('table')].map(t =>
                       [...t.rows].map(r => [...r.cells].map(c => c.innerText.trim())))"""
            )

            OUT_DIR.mkdir(exist_ok=True)
            out_file = OUT_DIR / "tables.json"
            out_file.write_text(
                json.dumps(tables, ensure_ascii=False, indent=2), encoding="utf-8")

            print(f"Saved {len(tables)} table(s) to {out_file.resolve()}")
            browser.close()
    finally:
        proc.terminate()
        proc.wait()  # Ensure process ends so temp files are released
        shutil.rmtree(temp_profile_dir, ignore_errors=True)


if __name__ == "__main__":
    main()