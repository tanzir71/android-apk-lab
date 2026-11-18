# Android APK Lab

A collection of small, single-purpose Android apps by Tanzir Rahman, published as downloadable APKs with a static landing page for each. The repository is a GitHub Pages site; the master directory page is at https://tanzir71.github.io/android-apk-lab/.

This repository holds the landing pages and APK artifacts only. App source code is not included here.

## Apps

| App | What it is | Download |
|---|---|---|
| [Bengal Ledger](bengal-ledger/index.html) | An offline Android SMS finance ledger that parses transaction messages into a local ledger with CSV export | [`bengal-ledger.apk`](bengal-ledger/assets/bengal-ledger.apk) |
| [Bluetooth Mouse Jiggler](bluetooth-mouse-jiggler/index.html) | An Android Bluetooth HID utility for paired-device mouse movement and wakefulness testing | [`bluetooth-mouse-jiggler.apk`](bluetooth-mouse-jiggler/assets/bluetooth-mouse-jiggler.apk) |
| [MemoryOS](memoryos/index.html) | An offline Android memory timeline with local nodes, source controls, trails, summaries, and Markdown export | [`memoryos.apk`](memoryos/assets/memoryos.apk) |
| [Pocket CRM](pocket-crm/index.html) | A local Android CRM that syncs contacts, SMS, and call logs into relationship timelines with scheduled SMS | [`pocket-crm.apk`](pocket-crm/assets/pocket-crm.apk) |
| [PromiseQR](promiseqr/index.html) | An offline peer-to-peer borrowing and lending ledger synced by QR codes, Android Nearby, and SMS | [`promiseqr.apk`](promiseqr/assets/promiseqr.apk) |
| [SMS Geolocate](sms-geolocate/index.html) | An Android emergency SMS location utility with trusted contacts, schedules, and connectivity-loss triggers | [`sms-geolocate.apk`](sms-geolocate/assets/sms-geolocate.apk) |
| [SMS Wake-on-LAN](sms-wake-lan/index.html) | An Android utility that triggers WOL magic packets from incoming SMS keywords | [`sms-wake-lan.apk`](sms-wake-lan/assets/sms-wake-lan.apk) |

Each app folder contains an `index.html` landing page with an install guide, the APK under `assets/`, a screenshot, and crawler files (`robots.txt`, `sitemap.xml`, `llms.txt`).

## Installing an APK

Android blocks APKs from outside Google Play until you allow installs from your browser or file manager. Follow the install guide on the app's landing page, since the exact settings vary by phone brand. These are personally distributed builds from outside Google Play: only install them if you trust this repository, and check the checksum first.

## Verify a download

SHA-256 checksums are listed in `llms.txt` at the repository root. Compare with:

```bash
shasum -a 256 path/to/app.apk     # macOS / Linux
certutil -hashfile app.apk SHA256   # Windows
```

| APK | SHA-256 |
|---|---|
| `bengal-ledger.apk` | `0fc40d0a1ce7b7a6692e14b36148d3e36d50fdde3f29f760181d4013d08001e5` |
| `bluetooth-mouse-jiggler.apk` | `a5692bd2039de4a0296b7bf7a00915d37d2e9bf32abd3f40d2aa22fb9df9c056` |
| `memoryos.apk` | `1c337736ca1daa72b291239910c6e1b94f1236e5af5e8f022ac4109615bbafdc` |
| `pocket-crm.apk` | `3b1acbed3cb13e163840eddad03a15721ac871b7fb57acaa85c862f7093c15b3` |
| `promiseqr.apk` | `5f50a5977c51b38a10b6e3dad32af4ae90038bc7988c63edcb0f252b6d6887ff` |
| `sms-geolocate.apk` | `4b07b31c1637c439ae11e0ea9aad32aed20eaca2d187d826634657ec758f5b3c` |
| `sms-wake-lan.apk` | `6ae24e6f3564b9d0d85d02f71bb60437a89541e1c2ed0a2f90e9c3bf0454217f` |

## Repository layout

```text
index.html, styles.css, site.js   Master app directory page and shared assets
llms.txt, robots.txt, sitemap.xml Crawler and AI-agent context
<app>/                            Landing page, assets/<app>.apk, screenshot, per-app README
```

## Preview and deploy

It is plain static HTML, CSS, and JavaScript with no build step. Preview locally with:

```bash
python3 -m http.server 8000
```

Deploy by enabling GitHub Pages from the `main` branch root.
