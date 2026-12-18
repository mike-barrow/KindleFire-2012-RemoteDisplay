# Pebble Display

Mirror a live X11 session over USB to the 2012 Kindle Fire KFOT running Fire OS 10.5.1. Show the whole desktop, one monitor, or a fixed area. A separate browser-only mode is available on headless machines. Both use the same signed Android viewer. No firmware change or network listener is needed.

## Install and run

On the ThinkPad, run `./deploy.sh` to copy the committed main branch to `king@king-optiplex3070:~/pebble-display` over SSH and run the installer there. To use a different host pass `user@host`. A dirty remote checkout stops deployment. The script uses Git bundles and needs no hosting service. It may ask to install Git on the target.

Alternatively clone the repo on the target and run `./install.sh --check` to inspect dependencies, then `./install.sh`. Run as a normal user. Ubuntu packages are installed with sudo only if missing. Only the optional browser mode requires Chrome or Chromium. No Java or Android build tools are needed. The project runs from the checkout. Re-run deploy to update it.

Connect just the Kindle via a USB data cable, with ADB enabled. After installing new USB rules, unplug and reconnect once. Check `adb devices` if necessary. Stop any previous viewer process with Ctrl+C before starting another.

## Share an X11 or X2Go desktop

Run inside a terminal **in the session to share**, on the machine physically connected to the Kindle. The terminal provides the X display number and session authorisation. USB sharing is view-only by default. Examples below opt in to dismissing the Kindle’s swipe lock.

```bash
./share.sh --show-locked                         # entire desktop
./share.sh --show-locked --select                # pick a rectangle in a preview
./share.sh --show-locked --region 1024x600+0+0   # native size, top left
./share.sh --list                                # monitor names
./share.sh --monitor eDP-1 --show-locked --touch # replace eDP-1 with your monitor
./share.sh --check                               # capture test in memory, no USB
```

In the selector, press Escape to cancel. The preview freezes while you draw. The selected area then updates live. The terminal prints its exact geometry for reuse. Move or minimise any overlapping windows. The region stays in place if you move the application. The picture scales proportionally with black bars. For a crisp QR, use a small crop and add `--no-cursor` to hide the pointer marker.

If the Kindle is plugged into the OptiPlex, open a terminal inside its X2Go desktop and run `cd ~/pebble-display && ./share.sh --show-locked`. If plugged into the ThinkPad instead, run the selector locally and frame the visible X2Go client area. From another shell you can pass e.g. `--display :50` using the actual value of `echo "$DISPLAY"` inside X2Go and that session’s XAUTHORITY. Never disable X access control. The session must stay available. Restart sharing after resizing, reconnecting or rearranging monitors. The script stops if the overall display dimensions change.

With `--touch`, taps move the real desktop pointer and click. Vertical swipes scroll at the centre of the shared area. There is no keyboard forwarding. Leave touch off for unattended display. A viewer can see everything in the selected rectangle, including notifications. Stop with Ctrl+C. This leaves your X session running. A disconnected viewer retries on USB until stopped. This is mirroring, not an extra workspace. Native Wayland is unsupported.

### Frame rate and USB throughput

Both modes target 30 frames per second during motion. After one second without changes or input, the host polls at up to 8 Hz and sends no duplicate JPEGs. The host overlaps capture, transfer and decoding with at most two frames awaiting acknowledgement. Use --pipeline 1 for serial mode or if touch feels delayed. Actual speed depends on capture, compression, transfer and decoding.

```bash
./share.sh --show-locked --touch --stats
./share.sh --show-locked --touch --fast --quality 75 --stats
./share.sh --show-locked --touch --pipeline 1 --stats
```

Scroll continuously for at least ten seconds to measure. Every five seconds, stats show changed JPEG frames acknowledged per second, capture polls per second, encoded throughput and mean timings for changed frames. The last interval includes USB, possible queueing, Kindle decoding and reply time, not screen refresh. With two outstanding frames the intervals overlap. The --fast option scales the image to 768×450 and reduces colour detail, saving transfer and decode work at the cost of fine text clarity. Touch coordinates stay in the original logical space. Use lower quality to reduce data or higher quality for text (default 85, previous 91). Use --fps to cap CPU load and tablet power draw. Higher motion rates may drain the battery faster.

## Optional headless browser

Run `./install.sh --browser` to include Xvfb, Openbox and the QR test dependencies. On the OptiPlex run

```bash
cd ~/pebble-display
./start.sh --show-locked --power-test
```

The first launch installs the included signed APK if version 1.4 is missing. The default page shows a harmless QR and tap target. Use only a trusted PC. The optional --show-locked mode sends Menu once when the viewer reports a blocked swipe lock. Anyone with physical access can then see and interact with the browser. If this is inappropriate, omit the flag and unlock manually. No password handling is provided.

For normal use replace the test with your own HTTPS address:

```bash
./start.sh --show-locked https://example.org
```

The dedicated browser profile persists under ~/.local/share/pebble-display (Snap Chromium uses ~/snap/chromium/common/pebble-display). Keep the process running. Unplugging the tablet leaves Chrome open and the viewer retries. Ctrl+C stops the session. Logging out of SSH may stop it as well. For an unattended session on a system with an active user service manager, run the following from the checkout instead of launching a second copy:

```bash
systemd-run --user --unit=pebble-display --collect "$PWD/start.sh" --show-locked https://example.org
journalctl --user -u pebble-display -f
# To stop
systemctl --user stop pebble-display
```

The user manager must remain active after logout for this to persist. No boot or login settings are changed. The APK and USB link have been used on the ThinkPad. The OptiPlex needs its own test.

## Power qualification

Use the exact cable, port, brightness and workload intended for service. Start around 40–80% for a useful charging test. Set brightness manually. Keep the host awake. The first command above starts a two-hour monitor after USB connects. For representative results include your usual HTTPS page after --power-test. Monitoring ends without closing the display. You can also run these commands separately in another shell:

```bash
./power.py status
./power.py active 120
# After stopping the viewer and putting the Kindle to sleep, still plugged in
./power.py idle 60
```

One sample per minute is saved under ~/.local/state/pebble-display. A drop of two or more percentage points means a net loss. If active use drains but idle gains, continuous use is unsustainable. Compare idle points gained per hour times idle hours against active points lost per hour times active hours. Require surplus and test a complete operating cycle. For continuous use, repeat for 8–24 hours at the intended load. A short flat reading, particularly near full, cannot rule out slow drain. The monitor uses Android's gauge, not a current meter. It checks screen and viewer wake lock, not pixel visibility. A failed or interrupted test needs repeating. Do not leave a failing test unattended. If necessary try lower brightness, a different short cable, or a powered USB hub with a BC 1.2 charging downstream port supporting data. Retest on the actual hardware.

## Development

Run `python3 -m unittest`. Rebuilding is optional. See the build dependencies in start.sh. Run `./start.sh --build` only on a development machine. Keep local.jks private and backed up. A new key cannot replace an APK signed by the original key. Commit the matching Pebble.apk.sha256 with the APK. No ADB logs, browser profiles or keys are required in Git.
