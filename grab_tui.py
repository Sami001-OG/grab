#!/usr/bin/env python3
"""Grab TUI - full-screen terminal console for Grab.

Launched by `bash grab.sh` (use `bash grab.sh --classic` for the legacy UI).
All server, DNS/proot, tunnel and consent-based location logic lives here;
the web assets (payload, index_chat.html, webhook.php) are shared unchanged.
"""

import curses
import os
import re
import signal
import subprocess
import sys
import threading
import time
from datetime import datetime

BASE = os.path.dirname(os.path.abspath(__file__))
PREFIX = os.environ.get("PREFIX", "")
CF_LOG = os.path.join(BASE, "cf.log")
DATA_FILE = os.path.join(BASE, "data.txt")
LOC_FILE = os.path.join(BASE, "location.txt")
IP_FILE = os.path.join(BASE, "ip.txt")
SAVED_IP = os.path.join(BASE, "saved.ip.txt")
REPORT = os.path.join(BASE, "targetreport.txt")
LINK_RE = re.compile(r"https://[-0-9a-z]+\.trycloudflare\.com")
VER_RE = re.compile(r"cloudflared version\s+([0-9.]+)")

NAV = ["Dashboard", "Targets", "Live Feed", "History", "Settings"]


def now_str():
    return datetime.now().strftime("%H:%M:%S")


def run_cmd(cmd, **kw):
    return subprocess.run(cmd, cwd=BASE, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, text=True, **kw)


class Target:
    def __init__(self, ip="", ua="", when=None):
        self.ip = ip
        self.ua = ua
        self.when = when or now_str()
        self.lines = []
        self.device = []
        self.approx = None      # (lat, lon, map)
        self.gps = None         # dict(lat, lon, acc, alt, map, earth)
        self.error = ""

    @property
    def map_link(self):
        if self.gps:
            return self.gps.get("map", "")
        if self.approx:
            return self.approx[2]
        return ""


class GrabTUI:
    def __init__(self, stdscr):
        self.scr = stdscr
        self.nav = 0
        self.focus = "nav"
        self.sel_target = 0
        self.detail_open = False
        self.scroll = {"feed": 0, "history": 0, "detail": 0, "events": 0}
        self.targets = []
        self.feed = []          # (tag, text)
        self.events = []        # (tag, text)
        self.seen_loc = set()
        self.data_lines = 0
        self.toast = ""
        self.toast_until = 0
        self.running = True

        self.link = ""
        self.tunnel_state = "OFF"       # OFF / STARTING / ON / ERROR / LOCAL
        self.php_state = "OFF"
        self.php_port = 3333
        self.local_port = 8080
        self.cf_proc = None
        self.php_proc = None
        self.tunnel_thread = None
        self.cf_version = ""
        self.download_status = ""
        self.mode_auto = True

        self.pairs = {}
        self.init_colors()
        self.detect_env()
        self.build_index_html()
        self.write_index_php("")
        self.cleanup_stale()
        self.archive_previous()

    # ---------- environment & assets ----------

    def detect_env(self):
        try:
            out = run_cmd([os.path.join(BASE, "cloudflared"), "--version"], timeout=10).stdout
            m = VER_RE.search(out)
            self.cf_version = m.group(1) if m else "unknown"
        except Exception:
            self.cf_version = "not installed"

    @property
    def needs_proot(self):
        return bool(PREFIX) and not os.access("/etc/resolv.conf", os.R_OK)

    @property
    def ca_file(self):
        return os.path.join(PREFIX, "etc", "tls", "cert.pem") if PREFIX else ""

    def build_index_html(self):
        try:
            src = open(os.path.join(BASE, "index_chat.html"), encoding="utf-8").read().splitlines()
            payload = open(os.path.join(BASE, "payload"), encoding="utf-8").read().splitlines()
            out = []
            for line in src:
                out.append(line)
                if "tc_payload" in line:
                    out.extend(payload)
            with open(os.path.join(BASE, "index.html"), "w", encoding="utf-8") as f:
                f.write("\n".join(out) + "\n")
        except Exception as e:
            self.notify("index.html build failed: %s" % e, "err")

    def write_index_php(self, link):
        try:
            tmpl = open(os.path.join(BASE, "template.php"), encoding="utf-8").read()
            with open(os.path.join(BASE, "index.php"), "w", encoding="utf-8") as f:
                f.write(tmpl.replace("forwarding_link", link))
        except Exception as e:
            self.notify("index.php build failed: %s" % e, "err")

    def ensure_cloudflared(self):
        path = os.path.join(BASE, "cloudflared")
        if os.path.exists(path) and os.access(path, os.X_OK):
            return True
        self.download_status = "Downloading cloudflared..."
        arch = os.uname().machine
        if "aarch64" in arch or "arm64" in arch:
            name = "cloudflared-linux-arm64"
        elif "arm" in arch or "Android" in os.uname().release:
            name = "cloudflared-linux-arm"
        elif "x86_64" in arch:
            name = "cloudflared-linux-amd64"
        else:
            name = "cloudflared-linux-386"
        url = "https://github.com/cloudflare/cloudflared/releases/latest/download/" + name
        r = subprocess.run(["wget", "--no-check-certificate", "-q", url, "-O", path], cwd=BASE)
        if r.returncode == 0:
            os.chmod(path, 0o755)
            self.detect_env()
            self.download_status = ""
            return True
        self.download_status = "Download failed (check network)"
        return False

    def archive_previous(self):
        """Match legacy grab(): roll over data.txt / location.txt into report."""
        for name in (DATA_FILE, LOC_FILE):
            if os.path.exists(name) and os.path.getsize(name) > 0:
                try:
                    with open(name, "rb") as src, open(REPORT, "ab") as dst:
                        dst.write(src.read())
                except Exception:
                    pass
        open(DATA_FILE, "w").close()
        open(LOC_FILE, "w").close()
        for name in (IP_FILE,):
            if os.path.exists(name):
                os.remove(name)
        self.data_lines = 0

    def cleanup_stale(self):
        """Stop php / cloudflared left over from a previous run."""
        for pat in ("php -S 127.0.0.1:3333", "cloudflared tunnel -url 127.0.0.1:3333"):
            subprocess.run(["pkill", "-f", pat], stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL)

    # ---------- colors ----------

    def init_colors(self):
        if not curses.has_colors():
            return
        curses.start_color()
        try:
            curses.use_default_colors()
        except Exception:
            pass
        specs = {
            "head":  (curses.COLOR_CYAN, -1, curses.A_BOLD | curses.A_REVERSE),
            "bar":   (-1, -1, curses.A_REVERSE),
            "border":(curses.COLOR_BLUE, -1, curses.A_BOLD),
            "title": (curses.COLOR_CYAN, -1, curses.A_BOLD),
            "sel":   (curses.COLOR_BLACK, curses.COLOR_YELLOW, curses.A_BOLD),
            "ok":    (curses.COLOR_GREEN, -1, curses.A_BOLD),
            "warn":  (curses.COLOR_YELLOW, -1, curses.A_BOLD),
            "err":   (curses.COLOR_RED, -1, curses.A_BOLD),
            "link":  (curses.COLOR_CYAN, -1, curses.A_BOLD | curses.A_UNDERLINE),
            "dim":   (curses.COLOR_WHITE, -1, curses.A_DIM),
            "plain": (-1, -1, curses.A_NORMAL),
            "accent":(curses.COLOR_MAGENTA, -1, curses.A_BOLD),
        }
        for i, (name, (fg, bg, extra)) in enumerate(specs.items(), start=1):
            try:
                if fg == -1 and bg == -1:
                    curses.init_pair(i, curses.COLOR_WHITE, -1)
                else:
                    curses.init_pair(i, fg, bg)
                base = curses.color_pair(i)
                if name in ("head", "bar"):
                    self.pairs[name] = base | extra
                elif name == "sel":
                    self.pairs[name] = base
                else:
                    self.pairs[name] = base | extra
            except Exception:
                self.pairs[name] = curses.A_NORMAL

    def color(self, name):
        return self.pairs.get(name, curses.A_NORMAL)

    # ---------- notifications ----------

    def notify(self, msg, tag="info"):
        self.toast = msg
        self.toast_until = time.time() + 4.0
        self.events.append((tag, "[%s] %s" % (now_str(), msg)))
        if len(self.events) > 200:
            self.events = self.events[-200:]

    # ---------- server control ----------

    def start_php(self, port):
        self.stop_php()
        try:
            self.php_proc = subprocess.Popen(
                ["php", "-S", "127.0.0.1:%d" % port],
                cwd=BASE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
            self.php_port = port
            time.sleep(0.7)
            if self.php_proc.poll() is None:
                self.php_state = "ON"
                self.notify("PHP server started on 127.0.0.1:%d" % port, "ok")
                return True
        except Exception as e:
            self.notify("PHP start failed: %s" % e, "err")
        self.php_state = "ERROR"
        return False

    def stop_php(self):
        self.kill_group(self.php_proc)
        self.php_proc = None
        self.php_state = "OFF"

    def stop_tunnel(self):
        self.kill_group(self.cf_proc)
        self.cf_proc = None
        self.tunnel_state = "OFF"

    def kill_group(self, proc):
        if proc is None:
            return
        try:
            os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
        except Exception:
            try:
                proc.terminate()
            except Exception:
                pass
        try:
            proc.wait(timeout=2)
        except Exception:
            try:
                os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
            except Exception:
                pass

    def stop_all(self):
        self.stop_tunnel()
        self.stop_php()
        self.link = ""
        self.notify("Servers stopped", "warn")

    def start_local(self):
        self.stop_tunnel()
        self.write_index_php("")
        if self.start_php(self.local_port):
            self.tunnel_state = "LOCAL"
            self.link = "http://127.0.0.1:%d/index.html" % self.local_port

    def start_tunnel_async(self):
        if self.tunnel_thread and self.tunnel_thread.is_alive():
            self.notify("Tunnel already starting...", "warn")
            return
        self.tunnel_thread = threading.Thread(target=self._start_tunnel, daemon=True)
        self.tunnel_thread.start()

    def _start_tunnel(self):
        if not self.ensure_cloudflared():
            self.tunnel_state = "ERROR"
            self.notify(self.download_status or "cloudflared unavailable", "err")
            return
        self.tunnel_state = "STARTING"
        self.link = ""
        self.notify("Starting tunnel (DNS via %s)..." % ("proot" if self.needs_proot else "system"), "info")
        self.start_php(self.php_port)
        try:
            if os.path.exists(CF_LOG):
                os.remove(CF_LOG)
        except Exception:
            pass

        cf_cmd = [os.path.join(BASE, "cloudflared"), "tunnel",
                  "-url", "127.0.0.1:%d" % self.php_port, "--logfile", CF_LOG]
        env = os.environ.copy()
        if self.needs_proot:
            cf_cmd = ["proot", "-b", "%s:/etc/resolv.conf" % os.path.join(PREFIX, "etc", "resolv.conf")] + cf_cmd
            if self.ca_file and os.path.exists(self.ca_file):
                env["SSL_CERT_FILE"] = self.ca_file
            if not any(os.access(os.path.join(p, "proot"), os.X_OK)
                       for p in os.environ.get("PATH", "").split(":")):
                self.tunnel_state = "ERROR"
                self.notify("proot missing: pkg install -y proot", "err")
                return
        try:
            self.cf_proc = subprocess.Popen(cf_cmd, cwd=BASE, env=env,
                                            stdout=subprocess.DEVNULL,
                                            stderr=subprocess.DEVNULL,
                                            start_new_session=True)
        except Exception as e:
            self.tunnel_state = "ERROR"
            self.notify("Cloudflared start failed: %s" % e, "err")
            return

        found = ""
        for _ in range(45):
            if self.cf_proc.poll() is not None:
                self.tunnel_state = "ERROR"
                self.notify("cloudflared exited; see cf.log", "err")
                return
            try:
                with open(CF_LOG, encoding="utf-8", errors="replace") as f:
                    m = LINK_RE.search(f.read())
                if m:
                    found = m.group(0)
                    break
            except FileNotFoundError:
                pass
            time.sleep(1)
        if not found:
            self.tunnel_state = "ERROR"
            self.notify("No tunnel link (see cf.log)", "err")
            return
        self.link = found
        self.write_index_php(found)
        self.tunnel_state = "ON"
        self.notify("Tunnel ready: %s" % found, "ok")

    # ---------- file polling & report parsing ----------

    def poll_files(self):
        # New IP hit
        if os.path.exists(IP_FILE):
            try:
                raw = open(IP_FILE, encoding="utf-8", errors="replace").read()
                ip, ua = "", ""
                for line in raw.splitlines():
                    if line.startswith("IP: "):
                        ip = line[4:].strip()
                    elif "User-Agent:" in line:
                        ua = line.split("User-Agent:", 1)[1].strip()
                if ip or ua:
                    t = Target(ip or "unknown", ua)
                    self.targets.append(t)
                    with open(SAVED_IP, "a", encoding="utf-8") as f:
                        f.write(raw)
                    self.notify("Target connected: %s" % (ip or "unknown"), "ok")
                    if not self.targets:
                        self.sel_target = 0
                os.remove(IP_FILE)
            except Exception:
                pass

        # New data.txt lines
        if os.path.exists(DATA_FILE):
            try:
                with open(DATA_FILE, encoding="utf-8", errors="replace") as f:
                    lines = f.read().splitlines()
                if len(lines) > self.data_lines:
                    new = lines[self.data_lines:]
                    self.data_lines = len(lines)
                    for line in new:
                        self.consume_line(line)
            except Exception:
                pass

        # Best GPS lines for toast/events
        if os.path.exists(LOC_FILE):
            try:
                for line in open(LOC_FILE, encoding="utf-8", errors="replace"):
                    line = line.strip()
                    if line and line not in self.seen_loc:
                        self.seen_loc.add(line)
                        if line.startswith("GPS:"):
                            self.notify(line, "ok")
            except Exception:
                pass

    def consume_line(self, line):
        tag = "plain"
        low = line.lower()
        if "gps final" in low or "gps lat long" in low or "latitude:" in low or "longitude:" in low or "map location:" in low:
            tag = "ok"
        elif "consistency warning" in low or "denied" in low or "error" in low or "unavailable" in low or "timeout" in low:
            tag = "err"
        elif "ip (verified)" in low or "ip:" in low or "isp info" in low:
            tag = "link"
        self.feed.append((tag, line))
        if len(self.feed) > 2000:
            self.feed = self.feed[-2000:]

        if not self.targets:
            self.targets.append(Target("pending"))
        t = self.targets[-1]
        t.lines.append(line)
        if len(t.lines) > 500:
            t.lines = t.lines[-500:]

        s = line.strip()
        if s.startswith("Latitude: ") or s.startswith("Longitude: ") or \
           s.startswith("Accuracy (m): ") or s.startswith("Altitude (m): ") or \
           s.startswith("Map Location:") or s.startswith("Google Earth:"):
            recent = "\n".join(t.lines[-14:])
            if "GPS Lat Long Information" not in recent and "GPS FINAL (WEIGHTED ESTIMATE)" not in recent:
                return
            d = t.gps or {}
            if s.startswith("Latitude: "):
                d["lat"] = s.split(": ", 1)[1]
            elif s.startswith("Longitude: "):
                d["lon"] = s.split(": ", 1)[1]
            elif s.startswith("Accuracy (m): "):
                try:
                    d["acc"] = float(s.split(": ", 1)[1])
                except ValueError:
                    pass
            elif s.startswith("Altitude (m): "):
                d["alt"] = s.split(": ", 1)[1]
            elif s.startswith("Map Location:"):
                d["map"] = s.split(":", 2)[2].strip() if s.count(":") >= 2 else s.split("  ", 1)[-1].strip()
            elif s.startswith("Google Earth:"):
                d["earth"] = s.split(":", 2)[2].strip() if s.count(":") >= 2 else s.split("  ", 1)[-1].strip()
            if "lat" in d and "lon" in d:
                prev = t.gps
                if not prev or d.get("acc", 0) < prev.get("acc", float("inf")):
                    t.gps = d
                    if not d.get("map"):
                        d["map"] = "https://www.google.com/maps/place/%s,%s" % (d["lat"], d["lon"])
        elif s.startswith("Approx Map Location: "):
            url = s.split("Approx Map Location: ", 1)[1].strip()
            m = re.search(r"/(-?\d+(?:\.\d+)?),(-?\d+(?:\.\d+)?)", url)
            if m:
                t.approx = (m.group(1), m.group(2), url)
        elif "consistency warning" in low or "denied" in low or "error" in low or "unavailable" in low or "timeout" in low:
            t.error = s

    # ---------- drawing helpers ----------

    def put(self, y, x, text, attr=0, max_x=None):
        h, w = self.scr.getmaxyx()
        if y < 0 or y >= h or x < 0 or x >= w:
            return
        limit = min(w - x - 1, max_x if max_x is not None else w - x)
        if limit <= 0:
            return
        try:
            self.scr.addnstr(y, x, text.replace("\t", "  "), limit, attr)
        except curses.error:
            pass

    def box(self, y0, x0, y1, x1, title="", attr=None):
        h, w = self.scr.getmaxyx()
        y1 = min(y1, h - 1)
        x1 = min(x1, w - 1)
        if y1 - y0 < 2 or x1 - x0 < 2:
            return (y0, x0, y1, x1)
        b = attr if attr is not None else self.color("border")
        try:
            self.scr.addch(y0, x0, curses.ACS_ULCORNER, b)
            self.scr.addch(y0, x1, curses.ACS_URCORNER, b)
            self.scr.addch(y1, x0, curses.ACS_LLCORNER, b)
            self.scr.addch(y1, x1, curses.ACS_LRCORNER, b)
            for x in range(x0 + 1, x1):
                self.scr.addch(y0, x, curses.ACS_HLINE, b)
                self.scr.addch(y1, x, curses.ACS_HLINE, b)
            for y in range(y0 + 1, y1):
                self.scr.addch(y, x0, curses.ACS_VLINE, b)
                self.scr.addch(y, x1, curses.ACS_VLINE, b)
        except curses.error:
            pass
        if title:
            self.put(y0, x0 + 2, " %s " % title, self.color("title"), x1 - x0 - 3)
        return (y0 + 1, x0 + 1, y1 - 1, x1 - 1)

    def render(self):
        h, w = self.scr.getmaxyx()
        self.scr.erase()
        if h < 8 or w < 30:
            self.put(0, 0, "Terminal too small (min 30x8)", self.color("err"))
            self.scr.refresh()
            return

        # Header
        self.put(0, 0, " GRAB v0.3  •  GPS & RECON CONSOLE ", self.color("head"), w)
        status = " PHP:%s  TUNNEL:%s  TARGETS:%d " % (
            self.php_state, self.tunnel_state, len(self.targets))
        self.put(1, 0, status + "  " + (self.link or "no active link"),
                 self.color("ok") if self.tunnel_state in ("ON", "LOCAL") else self.color("dim"), w)

        wide = w >= 78 and h >= 16
        if wide:
            nav_w = 22
            self.render_sidebar(2, 0, h - 2, nav_w)
            main = self.box(2, nav_w, h - 2, w - 1, NAV[self.nav])
            content = (main[0], main[1], main[2], main[3])
        else:
            self.render_topnav(2, 0, w)
            content = (3, 1, h - 3, w - 2)

        if self.nav == 0:
            self.render_dashboard(*content)
        elif self.nav == 1:
            self.render_targets(*content)
        elif self.nav == 2:
            self.render_feed(*content)
        elif self.nav == 3:
            self.render_history(*content)
        else:
            self.render_settings(*content)

        # Footer
        hints = {
            0: "[S] Tunnel  [L] Local  [X] Stop  [Y] Copy  [O] Open  [Q] Quit",
            1: "[↑/↓] Select  [Enter] Detail  [Y] Copy map  [O] Open map  [Q] Quit",
            2: "[↑/↓] Scroll  [PgUp/Dn] Page  [Q] Quit",
            3: "[↑/↓] Scroll  [PgUp/Dn] Page  [Q] Quit",
            4: "[B] Build assets  [Q] Quit",
        }[self.nav]
        self.put(h - 1, 0, " " + hints, self.color("bar"), w)
        if time.time() < self.toast_until and self.toast:
            t = " %s " % self.toast[:w - 4]
            self.put(h - 1, max(0, w - len(t) - 1), t, self.color("warn"), len(t))
        self.scr.refresh()

    def render_sidebar(self, y0, x0, y1, x1):
        self.box(y0, x0, y1, x1, "MENU")
        for i, name in enumerate(NAV):
            y = y0 + 1 + i
            active = self.nav == i
            label = ("▸ " if active else "  ") + "%d %s" % (i + 1, name)
            if i == 1:
                label += " (%d)" % len(self.targets)
            attr = self.color("sel") if active and self.focus == "nav" else (
                self.color("title") if active else self.color("plain"))
            self.put(y, x0 + 1, label, attr, x1 - x0 - 2)
        sep = y0 + 1 + len(NAV)
        self.put(sep, x0 + 2, "─" * max(0, x1 - x0 - 4), self.color("border"))
        actions = [("S", "Tunnel"), ("L", "Local"), ("X", "Stop"), ("Q", "Quit")]
        for j, (key, name) in enumerate(actions):
            self.put(sep + 1 + j, x0 + 2, "[%s] %s" % (key, name), self.color("dim"), x1 - x0 - 3)

    def render_topnav(self, y, x0, w):
        x = x0
        for i, name in enumerate(NAV):
            label = "%d:%s" % (i + 1, name[:5])
            attr = self.color("sel") if self.nav == i else self.color("plain")
            self.put(y, x, " " + label + " ", attr, len(label) + 2)
            x += len(label) + 2
            if x >= w - 10:
                break

    def render_dashboard(self, y0, x0, y1, x1):
        # Server control box
        b = self.box(y0, x0, min(y0 + 5, y1), x1, "SERVER CONTROL")
        by = b[0]
        tag = "ok" if self.tunnel_state in ("ON", "LOCAL") else (
            "warn" if self.tunnel_state == "STARTING" else "dim")
        self.put(by, b[1], "Tunnel: ", self.color("title"))
        self.put(by, b[1] + 8, self.tunnel_state, self.color(tag))
        self.put(by, b[1] + 22, "PHP: %s (127.0.0.1:%d)" % (self.php_state, self.php_port),
                 self.color("ok") if self.php_state == "ON" else self.color("dim"))
        link = self.link or "Press [S] to start a Cloudflare tunnel"
        narrow = (b[3] - b[1]) < 52
        link_attr = self.color("link") if self.link else self.color("dim")
        if narrow:
            self.put(by + 1, b[1], "Link:", self.color("title"))
            maxw = b[3] - b[1]
            self.put(by + 2, b[1], link[:maxw], link_attr, maxw)
            if len(link) > maxw:
                self.put(by + 3, b[1], link[maxw:], link_attr, maxw)
            elif self.download_status:
                self.put(by + 3, b[1], self.download_status, self.color("warn"))
        else:
            self.put(by + 1, b[1], "Link:   ", self.color("title"))
            self.put(by + 1, b[1] + 8, link, link_attr, b[3] - b[1] - 7)
            self.put(by + 2, b[1], self.download_status or "DNS: %s   CA: %s" % (
                "proot (Termux)" if self.needs_proot else "system",
                "ok" if self.ca_file and os.path.exists(self.ca_file) else "default"),
                self.color("warn") if self.download_status else self.color("dim"))

        # Latest GPS box
        gy0 = min(y0 + 6, y1)
        gy1 = min(gy0 + 5, y1)
        if gy1 > gy0 + 1:
            gb = self.box(gy0, x0, gy1, x1, "LATEST GPS FIX")
            gps_target = next((t for t in reversed(self.targets) if t.gps), None)
            if gps_target and gps_target.gps:
                g = gps_target.gps
                acc = " ±%sm" % round(g["acc"]) if isinstance(g.get("acc"), (int, float)) else ""
                self.put(gb[0], gb[1], "Lat: %s   Lon: %s   Accuracy:%s" % (
                    g.get("lat", "?"), g.get("lon", "?"), acc), self.color("ok"), gb[3] - gb[1])
                self.put(gb[0] + 1, gb[1], "Maps:  " + g.get("map", ""), self.color("link"), gb[3] - gb[1])
                if g.get("earth"):
                    self.put(gb[0] + 2, gb[1], "Earth: " + g["earth"], self.color("dim"), gb[3] - gb[1])
            else:
                self.put(gb[0], gb[1], "Waiting for consent-based GPS fix...", self.color("dim"))
                if gb[0] + 1 <= gb[2]:
                    self.put(gb[0] + 1, gb[1], "Brave: allow Precise Location for the link", self.color("warn"))

        # Event log
        ey0 = gy1 + 1
        if ey0 < y1 - 1:
            eb = self.box(ey0, x0, y1, x1, "EVENTS / REPORT")
            self.render_lines(self.events, eb, "events", fallback=self.feed)

    def render_targets(self, y0, x0, y1, x1):
        if not self.targets:
            self.put(y0 + 1, x0 + 1, "No targets yet. Share the link and tap 'Share my location'.",
                     self.color("dim"), x1 - x0 - 1)
            return
        self.sel_target = max(0, min(self.sel_target, len(self.targets) - 1))
        split = y0 + (y1 - y0) // 2
        tb = self.box(y0, x0, split, x1, "CAPTURED TARGETS (%d)" % len(self.targets))
        width = tb[3] - tb[1]
        header = "IP / TIME".ljust(22) + "GPS COORDINATES"
        self.put(tb[0], tb[1], header, self.color("title"), width)
        start = max(0, self.sel_target - (tb[2] - tb[0] - 2))
        for idx in range(start, len(self.targets)):
            row = tb[0] + 1 + (idx - start)
            if row > tb[2]:
                break
            t = self.targets[idx]
            line = "%s %s" % (t.when, t.ip[:18])
            if t.gps:
                acc = " ±%sm" % round(t.gps["acc"]) if isinstance(t.gps.get("acc"), (int, float)) else ""
                line += "  |  %s, %s%s" % (t.gps.get("lat", "?"), t.gps.get("lon", "?"), acc)
            elif t.approx:
                line += "  |  IP approx %s, %s" % t.approx[:2]
            elif t.error:
                line += "  |  " + t.error[:60]
            attr = self.color("sel") if idx == self.sel_target else self.color("plain")
            self.put(row, tb[1], line.ljust(width), attr, width)

        db = self.box(split + 1, x0, y1, x1, "TARGET DETAIL (Enter to expand)")
        t = self.targets[self.sel_target]
        lines = []
        if t.gps:
            g = t.gps
            lines.append(("ok", "GPS: %s, %s  Accuracy: %sm" % (
                g.get("lat", "?"), g.get("lon", "?"), g.get("acc", "?"))))
            lines.append(("link", "Google Maps: " + g.get("map", "")))
            if g.get("earth"):
                lines.append(("dim", "Google Earth: " + g["earth"]))
            lines.append(("plain", ""))
        if t.approx:
            lines.append(("warn", "IP approx: %s, %s (not GPS)" % t.approx[:2]))
            lines.append(("dim", "  " + t.approx[2]))
        if t.ua:
            lines.append(("dim", "UA: " + t.ua))
        if self.detail_open:
            lines.append(("title", "--- Full report ---"))
            lines.extend(("plain", l) for l in t.lines)
        self.render_lines(lines, db, "detail")

    def render_feed(self, y0, x0, y1, x1):
        b = self.box(y0, x0, y1, x1, "LIVE REPORT FEED (data.txt)")
        self.render_lines(self.feed, b, "feed", fallback=[("dim", "Listening for target data...")])

    def render_history(self, y0, x0, y1, x1):
        b = self.box(y0, x0, y1, x1, "HISTORY (saved.ip.txt + targetreport.txt)")
        lines = []
        for path, tag in ((SAVED_IP, "link"), (REPORT, "plain")):
            if os.path.exists(path):
                for l in open(path, encoding="utf-8", errors="replace").read().splitlines():
                    lines.append((tag, l))
        self.render_lines(lines or [("dim", "No history yet.")], b, "history")

    def render_settings(self, y0, x0, y1, x1):
        b = self.box(y0, x0, y1, x1, "ENVIRONMENT & CONFIG")
        items = [
            ("ok", "Entry point:    bash grab.sh  (--classic for legacy UI)"),
            ("plain", "Base directory: " + BASE),
            ("plain", "Python / curses: %s" % sys.version.split()[0]),
            ("plain", "cloudflared:    %s" % self.cf_version),
            ("plain", "Architecture:   %s" % os.uname().machine),
            ("plain", "PREFIX:         %s" % (PREFIX or "(unset)")),
            ("warn" if self.needs_proot else "ok",
             "DNS mode:       %s" % ("proot + Termux resolv.conf" if self.needs_proot else "system /etc/resolv.conf")),
            ("plain", "CA bundle:      %s" % (self.ca_file or "system")),
            ("plain", "PHP port:       %d  |  Local port: %d" % (self.php_port, self.local_port)),
            ("plain", "Tunnel:         Cloudflare Quick Tunnel (trycloudflare.com)"),
            ("title", "Location:       consent-based watchPosition, weighted estimate"),
            ("dim", "  - Coarse fix reveals image; GPS refines up to 180s"),
            ("dim", "  - Outlier rejection + 1/acc^2 weighted average of best 8"),
            ("dim", "  - Stops at <=10m with 3 stable fixes (<=15m apart)"),
            ("dim", "  - Accuracy is 68% confidence radius (W3C spec)"),
            ("warn", "  - IP coords are city-level (~50km), labeled 'IP approx'"),
            ("plain", "IP / GeoIP:     CF-Connecting-IP -> server-side ipwho.is/<ip>"),
            ("dim", "  - Spoofable Client-IP/XFF ignored; timezone mismatch flagged"),
            ("warn", "Brave/OS: enable Precise Location + GPS/Wi-Fi/Bluetooth scan"),
            ("dim", "  - Desktop has no GPS (Wi-Fi/IP accuracy only)"),
            ("dim", "[B] Rebuild index.html & index.php from templates"),
        ]
        for i, (tag, text) in enumerate(items):
            y = b[0] + i
            if y > b[2]:
                break
            self.put(y, b[1], text, self.color(tag), b[3] - b[1])

    def render_lines(self, lines, bounds, key, fallback=None):
        y0, x0, y1, x1 = bounds
        data = lines or fallback or []
        visible = max(0, y1 - y0 + 1)
        max_scroll = max(0, len(data) - visible)
        self.scroll[key] = max(0, min(self.scroll[key], max_scroll))
        off = self.scroll[key]
        for i in range(visible):
            idx = off + i
            if idx >= len(data):
                break
            tag, text = data[idx]
            self.put(y0 + i, x0, text, self.color(tag) if tag in self.pairs else self.color("plain"),
                     x1 - x0)

    # ---------- actions ----------

    def copy_link(self):
        link = ""
        if self.nav == 1 and self.targets:
            link = self.targets[self.sel_target].map_link
        elif self.link:
            link = self.link + "/index.html"
        if not link:
            self.notify("Nothing to copy yet", "warn")
            return
        try:
            subprocess.run(["termux-clipboard-set"], input=link, text=True,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3)
            self.notify("Copied to clipboard", "ok")
        except Exception:
            self.notify("Copy failed (termux-clipboard-set unavailable)", "err")

    def open_map(self):
        if self.nav == 0 and self.link:
            url = self.link + "/index.html"
        elif self.nav == 1 and self.targets:
            url = self.targets[self.sel_target].map_link
        else:
            url = ""
        if not url:
            self.notify("No link available", "warn")
            return
        tool = "termux-open-url" if any(
            os.access(os.path.join(p, "termux-open-url"), os.X_OK)
            for p in os.environ.get("PATH", "").split(":")) else "xdg-open"
        try:
            subprocess.Popen([tool, url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            self.notify("Opened " + url[:50], "ok")
        except Exception as e:
            self.notify("Open failed: %s" % e, "err")

    def scroll_by(self, delta):
        key = {1: "detail", 2: "feed", 3: "history"}.get(self.nav, "events")
        self.scroll[key] = max(0, self.scroll[key] + delta)

    # ---------- main loop ----------

    def run(self):
        self.scr.keypad(True)
        self.scr.timeout(200)
        try:
            curses.curs_set(0)
        except Exception:
            pass
        self.notify("Ready. Press [S] to start a tunnel or [L] for localhost.", "info")
        last_poll = 0
        while self.running:
            now = time.time()
            if now - last_poll > 0.25:
                self.poll_files()
                last_poll = now
            self.render()
            ch = self.scr.getch()
            if ch == -1:
                continue
            self.handle_key(ch)

    def handle_key(self, ch):
        if ch in (ord("q"), ord("Q"), 27):
            if ch == 27 and self.focus == "main":
                self.focus = "nav"
                return
            self.running = False
            return
        if ch in (ord("s"), ord("S")):
            self.start_tunnel_async()
            return
        if ch in (ord("l"), ord("L")):
            self.start_local()
            return
        if ch in (ord("x"), ord("X")):
            self.stop_all()
            return
        if ch in (ord("y"), ord("Y")):
            self.copy_link()
            return
        if ch in (ord("o"), ord("O")):
            self.open_map()
            return
        if ch in (ord("b"), ord("B")) and self.nav == 4:
            self.build_index_html()
            self.write_index_php(self.link if self.tunnel_state == "ON" else "")
            self.notify("Assets rebuilt", "ok")
            return
        if ord("1") <= ch <= ord("5"):
            self.nav = ch - ord("1")
            self.focus = "main"
            self.scroll["detail"] = 0
            return
        if ch == ord("\t"):
            self.focus = "main" if self.focus == "nav" else "nav"
            return
        if ch in (curses.KEY_UP, ord("k")):
            if self.nav == 1:
                self.sel_target = max(0, self.sel_target - 1)
                self.scroll["detail"] = 0
            else:
                self.scroll_by(-1)
            return
        if ch in (curses.KEY_DOWN, ord("j")):
            if self.nav == 1:
                self.sel_target = min(len(self.targets) - 1, self.sel_target + 1)
                self.scroll["detail"] = 0
            else:
                self.scroll_by(1)
            return
        if ch == curses.KEY_PPAGE:
            self.scroll_by(-10)
            return
        if ch == curses.KEY_NPAGE:
            self.scroll_by(10)
            return
        if ch == curses.KEY_HOME:
            self.scroll["feed" if self.nav == 2 else "history" if self.nav == 3 else "events"] = 0
            return
        if ch in (10, 13, curses.KEY_ENTER):
            if self.nav == 1:
                self.detail_open = not self.detail_open
                self.scroll["detail"] = 0
            elif self.focus == "nav":
                self.focus = "main"
            return
        if ch == curses.KEY_RESIZE:
            return


def main():
    try:
        curses.wrapper(lambda s: GrabTUI(s).run())
    except KeyboardInterrupt:
        pass
    finally:
        subprocess.run(["pkill", "-f", "php -S 127.0.0.1:3333"],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        subprocess.run(["pkill", "-f", "cloudflared tunnel -url 127.0.0.1:3333"],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


if __name__ == "__main__":
    main()
