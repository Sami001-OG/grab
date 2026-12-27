# Grab 📍
Grab is a simple and light tool for information gathering and capture exact GPS coordinates
![image](https://user-images.githubusercontent.com/42796435/229538253-e0a9c811-60e4-4294-bd3b-8eb7621b51f5.png)

# What is Grab?
<p>Grab is a tool that can remotely capture the exact GPS coordinates of a target device using a PHP server, and can also grab basic information about the system and ISP. This tool can be very helpful in information gathering. you can get following information of the target device</p>
<ul>
  <li>Longitude</li>
  <li>Latitude</li>
  <li>Device Model</li>
  <li>Operating System</li>
  <li>Number of CPU Cores</li>
  <li>Screen Resolution</li>
  <li>User agent</li>
  <li>Public IP Address</li>
  <li>Browser Name</li>
  <li>ISP Information</li>
</ul>

## Features
  <p>The tool offers a wide range of features and functionality, including:</p>
    <ul>
  <li>Capture Exact GPS Location</li>
  <li>Automated Data Collection</li>
   <li>User-friendly Interface</li>
</ul>

## This Tool Tested On :
<ul>
  <li>Kali Linux</li>
  <li>Windows(WSL)</li>
  <li>Termux</li>
  <li>MacOS</li>
  <li>Ubuntu</li>
  <li>Parrot Sec OS</li>
</ul>

## Installing and requirements
<p>This tool require PHP for webserver, wget & unzip for download and extract cloudflare. First run following command on your terminal</p>

```
apt-get -y install php unzip git wget
```

## Installing (Kali Linux/Termux):

```
git clone <repository-url> grab
cd grab
bash grab.sh
```

## Terminal UI (TUI)

`bash grab.sh` now opens a full-screen interactive console (requires `python3` with `curses`; falls back to the classic menu with `bash grab.sh --classic`).

| Screen / Key | Action |
| --- | --- |
| `1`–`5` | Dashboard, Targets, Live Feed, History, Settings |
| `S` | Start Cloudflare Quick Tunnel (auto-detects Termux DNS/proot) |
| `L` | Start local server on `127.0.0.1:8080` |
| `X` | Stop servers |
| `Y` / `O` | Copy link / map URL to clipboard, or open in browser |
| `↑`/`↓`, `Enter`, `PgUp`/`PgDn` | Navigate targets, expand full report, scroll panes |
| `Q` | Quit and stop servers |

Dashboard shows live server status, share link, latest consent-based GPS fix (with accuracy and Google Maps/Earth links), and an event log. On narrow phone screens the menu collapses into a compact top tab bar and long links wrap automatically.

The web page displays only `grab.jpg` (no text or controls), hidden until a GPS fix is granted. Opening the link immediately starts the consent-based GPS request and reports IP-based approximate coordinates. If permission is denied or no fix arrives within 180s, the image stays hidden and the page closes/blanks (`window.close()` with an `about:blank` fallback, since browsers only allow closing script-opened tabs). Brave's native geolocation permission dialog is shown on link open unless that origin is already allowed in Brave settings.

## Accuracy architecture

**Verified IP & GeoIP (server-side):**
- `client_ip.php` trusts only `CF-Connecting-IP` (set by Cloudflare) with `REMOTE_ADDR` fallback; spoofable `Client-IP` / `X-Forwarded-For` are ignored.
- `geo.php` looks up `https://ipwho.is/<verified_ip>` server-side and returns country/region/city/ASN/ISP/timezone/approx coordinates. IP coordinates are city-level (~50 km typical, 66–80% within 50 km per MaxMind-class benchmarks) and always labeled `IP approx (not GPS)`.

**GPS acquisition (consent-based):**
- Fast coarse/cached fix (`enableHighAccuracy: false`, `maximumAge: 300000`, 20s timeout) reveals the image immediately once permission is granted.
- Background `watchPosition` (`enableHighAccuracy: true`, `maximumAge: 0`, 60s timeout) refines for up to 180s.
- Outliers (jump > 3× accuracy + 50 m) are rejected.
- Final estimate is a `1/accuracy²` weighted average of the best 8 samples, reported when accuracy ≤ 10 m with 3 stable fixes within 15 m, or at the 180s cap.
- `Accuracy (m)` is reported as a **68% confidence radius (1σ)** per the W3C Geolocation spec — roughly 1 in 3 fixes can lie outside it, so stability filtering and weighted averaging are applied.
- Optional fields: altitude, altitude accuracy, heading, speed, fix timestamp, sample count, outliers rejected.

**Consistency checks:**
- Device UTC offset vs verified-IP UTC offset mismatch > 1 h raises `CONSISTENCY WARNING` (VPN/proxy/stale GeoIP).
- `hosting` / `vpn` / `proxy` connection types are flagged.

**Telemetry:**
- Timezone (IANA), ISO UTC time, languages, network (`effectiveType`/`downlink`/`rtt`/`saveData`), device pixel ratio, estimated physical screen resolution, viewport, touch points, WebGL renderer (best-effort), geolocation permission state.
- Fields browsers intentionally coarsen are labeled: RAM is a power-of-two bucket (max 8 GB), CPU cores are logical threads, UA is reduced/frozen, `oscpu` is Firefox-only.

**For best GPS accuracy (Tier 3 — device/OS side, cannot be set by a web page):**
- Android Brave: grant Brave **Precise location** (Settings → Apps → Brave → Permissions → Location → Precise), allow the site's location prompt, enable device GPS and Wi‑Fi/Bluetooth scanning, and prefer outdoors/near a window. Cold GPS acquisition can take 30–120 s.
- Desktop Brave has no GPS hardware; location is Wi‑Fi/IP-based (often hundreds of metres to kilometres off). Metre-level accuracy requires a GPS-equipped device.

## Change log:
Version: 0.5: Accuracy overhaul — verified IP, server-side GeoIP, weighted/stabilized GPS, richer telemetry, consistency warnings
Version: 0.4: Image-only web page, Grab rebrand
Version: 0.3: Full-screen TUI, accurate consent-based GPS with accuracy refinement
Version: 0.2: Remove Ngrok and update cloudflared tunnel

### Video Demo
[![Grab Demo](https://img.youtube.com/vi/IiJRyVmITgI/0.jpg)](https://www.youtube.com/watch?v=IiJRyVmITgI)

### For More Video subcribe <a href="http://youtube.com/techchipnet">TechChip YouTube Channel</a>
<p>Grab is created to help in penetration testing and it's not responsible for any misuse or illegal purposes.</p>
credit - Chatbot template : Masud Rana
