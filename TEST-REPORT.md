# Pulse 0.2 verification

This is a personal test build. The results below cover the delivered source and artifacts. They do not qualify the app for a public production release.

## Checks completed

| Area | Environment and result |
|---|---|
| Windows installer | NSIS x64 tested under Wine 10 on Linux. Silent install, uninstall and reinstall completed. Checked the desktop shortcut, installed scripts and packaged pythonw launcher. Verified live HTTP data through the desktop key and saw a rejection without it. |
| Windows monitoring | Embedded Windows Python and psutil enumerated processes under Wine. Browser check rendered live measurements, the chip illustration and a Windows application icon. Tailscale installation prompt appeared on the PC without Tailscale installed. |
| Pairing and controls | A local test harness used an example host and test-only key in the Windows tray QR generator. Decoded its output independently. Loaded the signed APK's own web assets in mobile Chromium. Simulated the HTTPS route and Serve identity headers on loopback. The UI displayed live Windows processes, confirmed End Task for a disposable test child and verified the PID disappeared on refresh. |
| QR decoding | The Windows package generated fresh test codes for three PC names. Using ZXing 3.5.3 with the Android luminance input type, all 12 combinations of the three codes and four right-angle rotations decoded to the expected URL and pairing key. This is an image test, so it excludes lens quality, focus and ambient lighting. |
| Repeated recovery | Mobile Chromium discarded a superseded request, recovered from five consecutive simulated network returns, and recovered after an HTTP 403 response. On repeat with 300 application rows, median time to first reading was 0.469 s, p95 was 0.898 s, and maximum was 0.938 s. |
| Offline preview | The self-contained HTML demo passed chart navigation, grouped processes, alerts and hardware tests. No network requests were made. |
| API and sensors | 17 automated tests passed. Coverage includes unpaired and rotated keys, account and origin checks, stale data, process identity changes, unsupported sensors, simulated CPU and GPU values, and alert threshold and cooldown logic. |
| Browser experience | Chromium checks passed from 320 through 1280 px wide. Tested performance charts, live metric details, grouping, search, process details, hardware, alerts, stale rejection, offline mode and automatic recovery. A sensor-rich test fixture added a 310 ms response delay. |
| Connection timing | In one loopback mobile Chromium run, load to first reading was 0.355 seconds, simulated network return to live was 0.060 seconds, and recovery from a hung request took 4.397 seconds. These are individual measurements. No cellular p95 is claimed. |
| Android install | The provided APK installed and displayed the pairing screen on an Android 15 x86_64 emulator. Hardware acceleration was unavailable. Android system services restarted during initial boot. After recovery the OS reported 26.128 s to display MainActivity. This measures an unpaired launch in software emulation, outside the ten-second target. |
| Simulated load | 20 page loads in mobile Chromium with 300 distinct application rows and a fixed 310 ms response delay. Median 0.480 s, p95 0.635 s and maximum 0.931 s to first live state. Verified full list size and search. These figures exclude starting Tailscale, the Android process and WebView. |
| Packaging | APK v2/v3 signature verification passed. Compared the web assets in the signed APK, Windows portable ZIP and workspace byte for byte. Checked portable ZIP integrity and presence of the required Android classes. |

## Native connection test remains open

The packaged APK installed on an Android 15 emulator and showed its pairing screen. To test the WebView without a personal VPN account, a separate diagnostic build used a loopback transport to an agent running under Wine. The agent responded to a local health check. The software emulator had repeated Android system-service timeouts, including two 60-second watchdog terminations after restarting it. No successful WebView request reached the test agent. A live native connection remains unverified. No diagnostic APK or cleartext configuration is in the download. The distributed app requires HTTPS.

## Evidence and limits

The QA folder contains the automated test logs and screenshots. Overview, History, Processes, Hardware, Alerts and Desktop show deterministic sample values to exercise optional sensors. Wine.png shows live readings in a Windows compatibility environment. AndroidPairing.png is the installed APK on the emulator. No user sensor readings were collected.

A physical Windows PC and Android handset signed into the same Tailscale account were unavailable. Actual HTTPS enrollment, camera autofocus, cellular and Wi-Fi handoff, PC sleep and resume, native tray notifications, Android background delivery, long-run overhead and driver-specific power accuracy remain unverified. See BUILD.md for the device acceptance plan. The desktop and mobile installers should be signed with the application owner's credentials before public distribution.
