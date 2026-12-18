# Pebble Display · Kindle Fire 2012 USB touchscreen

Turn a second-generation Kindle Fire into a USB touchscreen for Linux. Mirror a whole X11 desktop, a monitor or a selected area, or run a dedicated browser on a headless PC. For example, you can show a login QR code on the Kindle while the browser and its saved sessions stay on the PC.

**Tested with** a 2012 Kindle Fire (KFOT, `otter2`) running stock Fire OS 10.5.1 (Android 4.0.3) and Ubuntu 26.04 with MATE on X11. You need a micro-USB data cable and ADB enabled on the tablet. No rooting, firmware replacement or Wi-Fi connection is required.

**Compatibility** — Desktop sharing requires X11. X2Go sessions are supported by design but haven't been tested on the OptiPlex. Headless mode uses Xvfb with Chrome or Chromium. Other Fire models are unverified, and the launcher checks for KFOT. E-ink Kindles and native Wayland capture are unsupported.

[Install on Ubuntu](#install-on-ubuntu) · [X2Go](#x2go) · [Headless browser](#headless-browser) · [Troubleshooting](#troubleshooting)

## Quick start on the ThinkPad

Connect the Kindle by USB. Stop any previous display process with **Ctrl+C**. In a terminal on the ThinkPad desktop, run the command tested with MATE on X11.

```bash
cd ~/Downloads/pebble-display
./share.sh --display :0 --show-locked --touch
```

Tap to click. Swipe vertically to scroll at the centre of the shared area. **Ctrl+C** stops sharing and leaves the desktop running. If the Kindle shows the QR test page, stop `start.sh` and use `share.sh`.

| What you want to show | Command from the repo |
| --- | --- |
| Current X desktop, view only | `./share.sh --show-locked` |
| One named monitor | `./share.sh --list`, then `./share.sh --monitor eDP-1 --show-locked` |
| A rectangle chosen with the mouse | `./share.sh --select --show-locked` |
| A fixed 1024 × 600 rectangle | `./share.sh --region 1024x600+0+0 --show-locked` |
| A QR code without the pointer | `./share.sh --select --no-cursor --show-locked` |
| [An X2Go desktop](#x2go) | Run `./share.sh --show-locked` inside that session |
| [A dedicated headless browser](#headless-browser) | `./start.sh --show-locked https://example.org` |
| A standalone QR and touch test | `./start.sh --show-locked` |

The first five modes mirror existing pixels. They do not add desktop space. The headless browser has its own virtual display. Native Wayland capture, keyboard forwarding and BIOS output are unsupported.

**Privacy:** `--show-locked` can wake the tablet and dismiss its swipe-only lock. Omit it to handle the lock yourself. Desktop sharing is view-only unless you add `--touch`, which operates the PC’s actual pointer. The standalone browser accepts touch by default. Anyone holding the tablet can see the shared area, including login codes and overlapping notifications. Use ADB only with a trusted host.

## Install on Ubuntu

Enable **More → Security → Enable ADB** on the Kindle, then connect it with a micro-USB data cable. Use one USB Android device at a time. Run these commands as the user who owns the X session.

```bash
# From inside the checkout
./install.sh --check
./install.sh
adb devices
./share.sh --check
```

The first check previews package changes. The installer verifies the APK checksum and uses sudo for missing Ubuntu packages. It runs the software from the checkout. Desktop sharing uses ADB, Android USB rules, xdotool, Pillow, Tk and xrandr. No JDK, Android build tools or browser are needed. The first connection installs the signed viewer if version 1.4 is missing. The final check tests X capture in memory without sending a frame.

### Deploy to the OptiPlex

From the ThinkPad checkout, run `./deploy.sh`. The default SSH destination is `king@king-optiplex3070`. To use another host, run `./deploy.sh user@host`.

The script checks the remote OS and Git, sends the committed `main` branch over SSH and runs the installer in `~/pebble-display`. Repeat to update. Deployment stops for uncommitted tracked changes on the source or a dirty or divergent target checkout. It does not start a display session. No hosted Git remote is needed.

For offline transfer, copy the Git bundle to the destination and run these commands from the directory containing it.

```bash
git clone -b main pebble-display.bundle pebble-display
cd pebble-display
./install.sh
```

## X2Go

**Kindle plugged into the OptiPlex:** open a terminal inside the OptiPlex X2Go desktop. The terminal inherits the correct display number and X authorisation. To show a QR code, bring the login page into view, move the terminal away from it, then run the selector.

```bash
cd ~/pebble-display
echo "$DISPLAY"
./share.sh --select --no-cursor --show-locked
```

**Kindle plugged into the ThinkPad:** run the selector on the ThinkPad and drag around the visible X2Go client. Keep the client visible. Minimising or covering it changes what the Kindle sees.

The selector shows a frozen preview. Drag and release to begin live sharing, or press **Esc** to cancel. The terminal prints the selected geometry. Reuse it with `--region WIDTHxHEIGHT+LEFT+TOP`, measured in pixels from the X desktop’s top-left corner. For example, `--region 1024x600+100+80` starts 100 pixels across and 80 pixels down. A rectangle stays fixed when a window moves.

Use one of `--select`, `--region` or `--monitor` at a time. Without any of them, the whole desktop fits proportionally with black bars. To use a different X session, pass its actual `--display` value and run with that session’s X credentials. Restart sharing after a display resize or monitor rearrangement.

## Headless browser

Install Chrome or Chromium separately. The optional installer adds Xvfb, Openbox, xauth and QR test support. Run one browser command at a time.

```bash
cd ~/pebble-display
./install.sh --browser
./start.sh --show-locked
# Stop the test with Ctrl+C before launching the real page
./start.sh --show-locked https://example.org
```

Replace the URL with the service’s HTTPS login page. Avoid putting credentials or login tokens in the command. The browser uses a separate profile under `~/.local/share/pebble-display/chrome` or `~/snap/chromium/common/pebble-display/chrome` for Snap Chromium. Services can still expire sessions.

Unplugging the Kindle leaves the browser running and the USB connection retries. Ctrl+C closes the browser. For a background session, use the following from the checkout with an active systemd user manager.

```bash
systemd-run --user --unit=pebble-display --collect "$PWD/start.sh" --show-locked https://example.org
journalctl --user -u pebble-display -f
# When finished
systemctl --user stop pebble-display
```

This transient service needs the user manager to remain active after logout. The installer does not enable lingering or start services at boot.

## Picture quality and speed

The ThinkPad and KFOT achieved about **9 fps** during use. The default 30 fps is a target. Actual speed depends on the desktop, USB transport and Kindle decoder. Static images send no duplicate JPEGs. Idle polling drops to 8 Hz after one second.

| Sharing option | Effect |
| --- | --- |
| `--fast` | Send 768 × 450 with reduced colour detail. Default is 1024 × 600. |
| `--quality 85` | JPEG quality from 40 to 95. Higher values preserve more detail. |
| `--fps 30` | Target from 1 to 60. Lower it to limit CPU and power use. |
| `--pipeline 2` | Allow two frames in flight. Try 1 if touch feels delayed. |
| `--stats` | Print five-second averages for changed frames, polling, throughput and timing. |

For QR codes, prefer a small crop at native resolution. To compare motion performance, scroll for ten seconds with each command and compare changed fps. The reply timing includes queueing, transfer and decoding. It does not identify a cable bottleneck on its own.

```bash
./share.sh --show-locked --stats
./share.sh --show-locked --fast --quality 75 --stats
```

## Troubleshooting

| Symptom | Check |
| --- | --- |
| No device or insufficient permissions | Run `adb devices`. Reconnect after USB rule changes, check the cable, ADB setting and `plugdev` membership. |
| Cannot capture X display | Run `echo "$DISPLAY"` and `./share.sh --check` in the intended desktop terminal. An ordinary SSH shell may lack the session’s credentials. |
| Tablet wakes but stays locked | Try `--show-locked` for the swipe-only screen. Otherwise unlock manually. Run `bash lock-check.sh` for diagnostics. |
| Viewer repeatedly restarts | Stop other copies of `share.sh` or `start.sh` using that tablet. |
| QR code is too small or blurry | Select a tighter crop including the white border. Omit `--fast` and add `--no-cursor`. |
| Battery drains while plugged in | Test the intended USB port and cable at normal brightness. USB power alone does not prove the battery is charging. |

### Optional power checks

Run `./power.py status` for a snapshot or `./power.py active 120` in a second terminal for a two-hour active test. For idle charging, stop the viewer, put the connected Kindle to sleep and run `./power.py idle 60`. Browser mode also accepts `./start.sh --show-locked --power-test`.

Logs go to `~/.local/state/pebble-display/`. Start around 40–80% and compare charge over a representative operating cycle. A short flat reading near full is inconclusive. Continuous power on the OptiPlex has not been verified.

## Development

Run `python3 -m unittest` for the offline tests and `./share.sh --help` for all sharing options. To export the current branch, run `git bundle create ../pebble-display.bundle main` after committing.

The APK is built from `Viewer.java` and `AndroidManifest.xml`. Rebuilding is optional. The `--build` branch in `start.sh` lists the Java and Android packages it needs. Run `./start.sh --build` on the development machine. Back up `local.jks` privately. A freshly generated key cannot update an APK signed with the original key. For a new viewer release, update the manifest version and the version check in `display.py`, then commit the signed APK and matching checksum together. Keep keys, browser data and diagnostic logs out of Git.
