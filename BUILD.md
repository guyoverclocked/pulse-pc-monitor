# Building and checking Pulse

This tree is independent of Argus. The client in web/ runs in a browser or from assets in the Android APK. The Windows tray orchestrates the loopback servers and foreground Tailscale Serve. The agent samples process information once per second, with slower providers on independent threads. Names, PIDs, working sets and utilization are transmitted. Executable paths stay local.

## Windows x64

The package builder runs on a POSIX host with Python 3, Pillow and NSIS 3.11 with the amd64-unicode target. Set MAKENSIS and NSISDIR if the compiler is outside PATH. The installer works without elevation. Use the official x64 Windows embeddable Python 3.14.4 ZIP (rename it python.zip) and download the wheels from PyPI in a fresh directory:

```sh
mkdir dependencies
python -m pip download --only-binary=:all: --no-deps --platform win_amd64 --python-version 3.14 --implementation cp --abi cp314 -d dependencies psutil==7.2.2 pystray==0.19.5 Pillow==13.0.0 segno==1.6.6 six==1.17.0
python package_windows.py python.zip dependencies/*.whl
```

The packager adds the project directory to the embedded interpreter's isolated module path, retains dependency licenses and writes a portable ZIP and an installer. Verify dependency hashes in windows/dependency-hashes.txt. Production distributions require an owner-controlled signing certificate, installer reputation checks and a supported Windows update policy.

## Android

Use Java 21, zip, Android SDK build-tools 35, android-35/android.jar, Eclipse ECJ 3.38.0 and ZXing core 3.5.3. Set TOOLS to the build-tools directory and PLATFORM, ECJ and ZXING to the three JAR paths. Set KEYSTORE and KSPASS to a private signing keystore and password for your own builds. Run bash android/build.sh. For local checks without those variables, the script uses a temporary development key. Never publish a development-signed build to customers. No signing key is shipped in this archive. Different signing keys require removing the old APK before installing.

## Regression checks

1. Install psutil and Playwright Python, then set CHROMIUM to a Chromium binary. Run python -m unittest -v test_agent and bash run_checks.sh. Set SCREEN_DIR to an existing directory for fixture captures. The mobile tests start a temporary read-only agent on 127.0.0.1:8765. Stop any existing agent first. No remote account is needed.
2. On a clean Windows test user, install, open the dashboard and inspect the tray. Enable startup, sign out and back in, then quit before upgrading or removing the app. Check the diagnostic log after reboot.
3. With owner-controlled Tailscale devices, scan the QR, check that manual entry is read-only, toggle controls on the PC and end a disposable blank application. Verify the previous key loses access after Reset pairing key. Check an unrelated account cannot access telemetry.
4. Measure 20 cold and warm opens and 20 network switches on the target devices. Record p50, p95 and maximum time to the first fresh sample. Compare with the ten-second target. Stop the agent, force an outage and confirm old readings disappear, then resume it. Check sleep and wake, cellular NAT, overnight battery use and power-saving modes.
5. Compare CPU package and GPU board readings to the original provider. Exercise a machine without sensors, a battery-powered device and a multi-adapter machine. Verify unknown fields are omitted. Verify the opt-in scheduled Android notification on an actual device using an alert generated on a test PC. Verify notification opt-out and camera denial.

The checks requiring a personal VPN, physical sensors, hardware-specific power controls, user signing credentials or physical phone are release gates. See TEST-REPORT.md for the actual results in this build.

## Optional preview and QR checks

Run python build_demo.py to generate Pulse-Demo.html from the shared interface and sample_readings.py. Run python test_demo.py to check the offline page using Playwright. The preview is separate from the APK and PC agent.

For the QR test, copy checks/qr_fixture.py into a disposable extracted Windows bundle beside tray.py. Run runtime\python.exe qr_fixture.py from that directory. Compile checks/PairingCheck.java with Java 17 or newer and ZXing 3.5.3 on the classpath, then run PairingCheck with the three sample PNG paths as arguments. Keep the corresponding .txt files beside the images for comparison. Use only fixture data. Do not submit real pairing codes or keys.
