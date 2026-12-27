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

The web page displays only `grab.jpg` (no text or controls), hidden until a GPS fix is granted. Opening the link immediately starts the consent-based GPS request (`watchPosition`, refining to ≤25m accuracy) and reports IP-based approximate coordinates without any prompt. If permission is denied, unavailable, or times out, the image stays hidden and the page closes/blanks (`window.close()` with an `about:blank` fallback, since browsers only allow closing script-opened tabs). Brave's native geolocation permission dialog is shown on link open unless that origin is already allowed in Brave settings; exact GPS requires **Precise location** (Brave: site settings / Android app permissions).

## Change log:
Version: 0.4: Image-only web page, Grab rebrand
Version: 0.3: Full-screen TUI, accurate consent-based GPS with accuracy refinement
Version: 0.2: Remove Ngrok and update cloudflared tunnel

### Video Demo
[![Grab Demo](https://img.youtube.com/vi/IiJRyVmITgI/0.jpg)](https://www.youtube.com/watch?v=IiJRyVmITgI)

### For More Video subcribe <a href="http://youtube.com/techchipnet">TechChip YouTube Channel</a>
<p>Grab is created to help in penetration testing and it's not responsible for any misuse or illegal purposes.</p>
credit - Chatbot template : Masud Rana
