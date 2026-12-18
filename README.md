# Pebble Display

USB touchscreen viewer for a headless Ubuntu PC and a 2012 Kindle Fire KFOT running Fire OS 10.5.1. The Linux side creates a 1024×600 virtual X desktop and launches a browser. It does not extend an existing desktop or show the BIOS. Taps click, vertical swipes scroll. The viewer sends no keyboard input.

## Install and run

On the ThinkPad, run `./deploy.sh` to copy the committed main branch to `king@king-optiplex3070:~/pebble-display` over SSH and run the installer there. To use a different host pass `user@host`. A dirty remote checkout stops deployment. The script uses Git bundles and needs no hosting service. It may ask to install Git on the target.

Alternatively clone the repo on the target and run `./install.sh --check` to inspect dependencies, then `./install.sh`. Run as a normal user. Ubuntu packages are installed with sudo only if missing. Chrome or Chromium must be present. No Java or Android build tools are needed. The project runs from the checkout. Re-run deploy to update it.

Connect just the Kindle via a USB data cable, with ADB enabled. After installing new USB rules, unplug and reconnect once. Check `adb devices` if necessary. On the OptiPlex:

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
