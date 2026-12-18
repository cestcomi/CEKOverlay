<p align="center"><img src="Logos/CESTCOMI_LOGO_400.png" alt="CEKOverlay" width="160"></p>

<h1 align="center">CEKOverlay</h1>

<p align="center"><b>Your PC sensors, on your desktop, the way you want them.</b><br>
A free, lightweight overlay for Windows 10 and 11: clock, gauges, graphs and sensor readouts that stay on top of
your games and apps.</p>

<p align="center"><img src="screenshots/19_full_dashboard.png" alt="A full dashboard" width="720"></p>

## What it does

CEKOverlay reads your hardware sensors and shows them in a small window you design yourself. Drag blocks onto a
magnetic plan, pick a style for each one, and keep an eye on temperatures, loads, fans, power and frame rate while
you play or work.

- **Three sensor sources**: HWiNFO, LibreHardwareMonitor and Windows itself (no install needed for CPU, GPU,
  memory, disk and network loads).
- **Blocks for everything**: clock and date, sensor lists, gauges, linear gauges, graphs, text and images.
- **Dozens of drawn models**: neon, nixie tubes, flip clocks, oscilloscopes, cockpit dials, HUD frames… some of
  them animated, one or two sensors per gauge or graph.
- **Your look**: colors, fonts, frames, transparency, background images and animated GIFs, block by block.
- **Several overlays per profile**: switch with a global hotkey, by hand, or on a schedule (a gaming overlay in the
  evening, a minimal one during the day).
- **Light on resources**: animations are capped, and everything pauses while the overlay is hidden.
- **Private**: nothing is sent over the Internet.
- **USB screen (experimental)**: also sends an overlay to a Turing / TURZX 3.5″ screen (480 × 320).
- Interface and built-in help in **English and French**.

## Gallery

| | |
|:---:|:---:|
| <img src="screenshots/04_neon_night.png" width="380"> | <img src="screenshots/02_system_column.png" width="230"> |
| Neon gauges and graph on a built-in background | A classic sensor column |
| <img src="screenshots/07_cockpit.png" width="380"> | <img src="screenshots/17_frame_styles.png" width="380"> |
| Cockpit-style gauges | Drawn frames for any block |
| <img src="screenshots/06_graph_models.png" width="380"> | <img src="screenshots/11_clock_models.png" width="260"> |
| Graph models | Flip clock |

<p align="center"><img src="screenshots/16_aurora_banner.png" alt="A wide banner" width="760"><br>
<i>Or a wide banner along the edge of your screen.</i></p>

## Get started

1. Download `CEKOverlay.exe` from the [Releases](../../releases) page: one file, nothing to install.
2. Run it. Windows SmartScreen may warn you the first time: *More info* → *Run anyway* (see
   [First launch](#first-launch-windows-and-antivirus)).
3. Check your sensor sources in the *System* tab, then build your overlay in the *Overlay* tab.

## Requirements

- Windows 10 or 11.
- For temperatures and fans: [HWiNFO](https://www.hwinfo.com/) with *Shared Memory Support* enabled, or
  [LibreHardwareMonitor](https://github.com/LibreHardwareMonitor/LibreHardwareMonitor) with its
  *Remote Web Server* running (port 8085, listen address 127.0.0.1 recommended).
- Tested with HWiNFO 8.60 and LibreHardwareMonitor 0.9.6 on Windows 11.

## First launch: Windows and antivirus

### “Windows protected your PC”

CEKOverlay is not digitally signed: a signature costs several hundred euros a year, too much for a free program.
Windows therefore does not know its publisher and stops it the first time.

1. Click **More info**.
2. Click **Run anyway**.

Windows does not ask again for this version. It may ask again for a new version.

### Your antivirus blocks it or puts it in quarantine

CEKOverlay is built with PyInstaller, which packs Python and the program into a single exe. Malware uses the same
packaging, so some antivirus programs distrust every exe built this way. This is a known false alarm. Restore the
file from your antivirus and allow it.

CEKOverlay only reads your sensors and shows them. It sends nothing over the Internet: it only connects to
LibreHardwareMonitor, on your own PC (and, if you turn it on, to the USB screen plugged into a COM port). It only
writes its settings, its log and its safety copies next to the exe (or in `%APPDATA%\CEKOverlay` if that folder is
protected) and its images in `%APPDATA%\CEKOverlay`. With “Start with Windows”, it adds a startup entry for your
account (Task Manager > Startup apps).

### Check that the exe is the right one

- Its SHA-256 hash must be the one given on the release page:

  ```powershell
  Get-FileHash .\CEKOverlay.exe -Algorithm SHA256
  ```

- Its properties (right-click > Properties > Details) say: CEKOverlay, Cestcomi, and its version.
- You can also upload it to [VirusTotal](https://www.virustotal.com) to see the opinion of many antivirus programs.

## Build from source

Tested with Python 3.15, PySide6 6.12 and PyInstaller 6.22:

```powershell
pip install PySide6 pyserial pyinstaller
python CEKOverlay.py                      # run without building
pyinstaller --noconfirm CEKOverlay.spec   # build dist\CEKOverlay.exe (one file, no console)
dist\CEKOverlay.exe --selftest            # the exe checks itself: result in cekoverlay_selftest.txt
```

`pyserial` is only needed for the USB screen: without it, the program runs without that feature.

## Licence

CEKOverlay is released under the [MIT licence](LICENSE). The fonts in `fonts/` keep their own licences (SIL Open
Font License, or Apache License 2.0 for Special Elite), included in each font's folder.
