<div align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="./assets/termvane-logo-dark.svg" />
    <source media="(prefers-color-scheme: light)" srcset="./assets/termvane-logo-light.svg" />
    <img alt="Termvane" src="./assets/termvane-logo-light.svg" width="264" />
  </picture>

  <p><strong>Local-first App Store Optimization (ASO) workbench.</strong><br />Zero pip dependencies for core features. Zero accounts. Zero keyword limits.</p>

  <p>
    <img src="https://img.shields.io/badge/Python-3.10%2B-141415?style=flat-square&labelColor=232325" alt="Python 3.10+" />
    <img src="https://img.shields.io/badge/Core_Deps-Zero_(stdlib_%2B_SQLite)-e8702a?style=flat-square&labelColor=232325" alt="Zero Dependencies" />
    <img src="https://img.shields.io/badge/Bind-127.0.0.1_Only-141415?style=flat-square&labelColor=232325" alt="Localhost Only" />
    <img src="https://img.shields.io/badge/License-MIT-4cc38a?style=flat-square&labelColor=232325" alt="MIT License" />
  </p>
</div>

---

## Why Termvane?

Most ASO tools lock batch keyword checks behind subscriptions, require cloud accounts, or ship platform-specific binaries (for example Apple Silicon-only desktop apps). **Termvane** is a clean-room, open-source alternative built to run anywhere Python runs — macOS (Intel & Apple Silicon), Linux, and Windows.

- **Local-first by default** — Binds strictly to `127.0.0.1` and stores all keyword snapshots, drafts, and tracked competitors in a single local SQLite file (`data/termvane.db`).
- **Zero core dependencies** — Built with pure Python standard library (`http.server`, `urllib`, `plistlib`, `sqlite3`, `concurrent.futures`) and vanilla HTML/CSS/JS with zero external CDNs.
- **No artificial caps** — Score unlimited keywords across up to 10 App Store storefronts in parallel.
- **Transparent scoring** — Every Demand, Difficulty, and Opportunity score (1–100) uses an explicit, inspectable formula.
- **Multi-app workspace** — Manage multiple apps in a single SQLite database with an inline sidebar app switcher (`project_id` isolation across keywords, listings, and rivals) and automatic migration from single-app databases.
- **Calm, high-contrast UI** — Flat slate-tinted hairline workbench (dark and light) on a 4px grid with `16px` line icons, tabular monospace numbers, inline controls (zero browser popups), and interactive SVG charts.

## Screenshots

### Keywords & Difficulty vs. Demand (Dark)
![Termvane Keywords — Dark Mode](./assets/screenshots/keywords-v3-dark.png)

### Listings & Store Preview (Light)
![Termvane Listings — Light Mode](./assets/screenshots/listings-v3-light.png)

## Features

| Workspace | What it does |
| --- | --- |
| **Keywords** | Concurrent batch scoring for unlimited `keyword × storefront` pairs across 10 Apple storefronts (`US`, `GB`, `DE`, `NL`, `JP`, `ID`, `AU`, `CA`, `FR`, `ES`). Interactive Difficulty-vs-Demand scatter plot, inline metric strip, expandable Top-10 ranking apps, clickable autocomplete hints, SQLite history, search/country filters, and CSV export. |
| **Autocomplete** | Queries live Apple Search Hints plist endpoints with optional `a–z` suffix expansion to uncover long-tail keywords. Select terms and send them straight into batch scoring with one click. |
| **Listings** | Validates **Google Play** (`30 / 80 / 4000 / 500` chars) and **App Store** (`30 / 30 / 100` chars) budgets in real time, shows the **167-character above-the-fold preview**, detects wasted title/short-description overlap, flags keyword stuffing (>3.5% density) and duplicate iOS tokens, tracks comma spacing, and exports drafts to Markdown (`.md`). Includes clean starter drafts for a sample app (*FocusPulse*). |
| **Rivals** | Searches the public iTunes Search & Lookup APIs to track competing apps (icon, rating, review count, version, price), refreshes metadata in one click, and extracts repeated keywords from competitor titles. |
| **Play Sync (Optional)** | Connects your own Google Play Console Service Account JSON key via the official `androidpublisher v3` API to pull published listings, push active drafts, and fetch recent user reviews. |

## Installation & Quick Start

Pick whichever install method fits your setup — then open **`http://127.0.0.1:8000/`** (Termvane automatically opens your browser on interactive launches).

### 1. One-Line Installer (macOS, Linux, Windows)

Downloads the latest standalone binary from GitHub Releases (when available) with SHA256 verification, and automatically falls back to a zero-dependency Python 3.10+ source install if no release binary matches your platform yet.

**macOS & Linux:**
```bash
curl -fsSL https://raw.githubusercontent.com/faridl29/Termvane/main/install.sh | sh
```

**Windows (PowerShell):**
```powershell
irm https://raw.githubusercontent.com/faridl29/Termvane/main/install.ps1 | iex
```

To uninstall (your local SQLite database is preserved):
```bash
# macOS & Linux
curl -fsSL https://raw.githubusercontent.com/faridl29/Termvane/main/install.sh | sh -s -- --uninstall
```
```powershell
# Windows (PowerShell)
& ([scriptblock]::Create((irm https://raw.githubusercontent.com/faridl29/Termvane/main/install.ps1))) -Uninstall
```

### 2. Python Package (`uvx`, `pipx`, `pip`)

Requires **Python 3.10+**.

```bash
# Run once without installing permanently
uvx --from git+https://github.com/faridl29/Termvane.git termvane

# Install globally as an isolated CLI command
pipx install git+https://github.com/faridl29/Termvane.git

# Or install with pip
pip install git+https://github.com/faridl29/Termvane.git
```

Include optional Google Play Developer API dependencies:
```bash
pip install "termvane[gplay] @ git+https://github.com/faridl29/Termvane.git"
```

### 3. Homebrew (macOS & Linux)

Once the tap repository is published (see [packaging/homebrew/README.md](./packaging/homebrew/README.md)):

```bash
brew install faridl29/tap/termvane
termvane
```

### 4. Standalone Binaries (No Python Required)

Every tagged GitHub Release (`v*`) builds single-file binaries via GitHub Actions and publishes SHA256 checksums (`checksums.txt`):

| Platform | Archive |
| --- | --- |
| macOS (Apple Silicon) | `termvane-darwin-arm64.tar.gz` |
| macOS (Intel `x86_64`) | `termvane-darwin-x86_64.tar.gz` |
| Linux (`x86_64`) | `termvane-linux-x86_64.tar.gz` |
| Windows (`x86_64`) | `termvane-windows-x86_64.zip` |

> **Note:** Release binaries are currently unsigned. On first launch, macOS Gatekeeper or Windows SmartScreen may display an "unidentified developer" warning — you can allow it in System Settings → Privacy & Security (macOS) / *More info → Run anyway* (Windows), or use the Python / source install methods above.

### 5. Run from Source

```bash
git clone https://github.com/faridl29/Termvane.git
cd Termvane
./run.sh
```

Or run directly with Python:

```bash
python3 app.py --host 127.0.0.1 --port 8000
# or
python3 -m termvane
```

### CLI Options

| Flag / Env Var | Default | Description |
| --- | --- | --- |
| `--host` | `127.0.0.1` | Bind address (keep loopback for local-only privacy) |
| `--port` | `8000` | HTTP server port (`0` auto-selects a free port) |
| `--db` / `TERMVANE_DB` | *Auto* | Custom SQLite database path |
| `--open` | *Auto* | Always open the default browser on startup |
| `--no-open` / `TERMVANE_NO_OPEN` | Off | Disable automatic browser launch |
| `-V`, `--version` | — | Print Termvane version and exit |

Passing extra flags through `./run.sh`:

```bash
./run.sh 8080 --db ./data/custom.db --no-open
```

## Scoring Methodology

Termvane scores keywords from **1 to 100** using two public Apple endpoints: iTunes Search (`itunes.apple.com/search`) and Search Hints (`search.itunes.apple.com/.../hints`).

### Demand Score (`1–100`)
- **Autocomplete Hint Signal (`0–45` pts):** exact rank `#1` → `45`, `#2–3` → `35`, `#4–6` → `25`, `#7–10` → `15`, partial hint match → `10`.
- **Result Volume (`0–20` pts):** `min(20, round(result_count × 0.8))`.
- **Top-10 Review Volume (`0–35` pts):** `min(35, round(log10(max(1, top10_total_reviews)) × 7))`.

### Difficulty Score (`1–100`)
- **Top-5 Review Strength (`0–55` pts):** `min(55, round(log10(max(1, top5_avg_reviews)) × 12.5))`.
- **Exact Title Matches (`0–35` pts):** `title_matches_in_top5 × 7`.
- **Strong Incumbents (`0–10` pts):** `strong_incumbents_in_top5 × 2` (rating `≥ 4.5` and `≥ 100` reviews).

### Opportunity Score (`1–100`)
```text
opportunity = clamp(1, 100, round(demand * 0.55 + (100 - difficulty) * 0.45))
```

## Optional: Google Play Console Sync

Core Termvane requires zero `pip` installs. If you want to pull/push Google Play listings or read user reviews inside the app:

1. Install the optional Google API dependencies:
   ```bash
   pip install -r requirements-gplay.txt
   ```
2. In **Google Cloud Console**, enable the **Google Play Android Developer API** and create a Service Account JSON key.
3. In **Google Play Console → Users & permissions**, invite the service account email with access to your app package (for example `com.example.yourapp`).
4. In Termvane's **Google Play sync** tab, enter your package name and the local path to your JSON key, then click **Save settings**.

> **Security & API note:** Never commit your service account JSON key to Git (`.gitignore` already excludes `*service-account*.json`, `*credentials*.json`, `*.key`, and `data/`). Also note that Google Play does not expose keyword search volumes through any public API — view exact store search acquisitions inside Play Console → *Grow users → Store performance → Store listing acquisitions*.

## HTTP API Reference

| Method | Endpoint | Description |
| --- | --- | --- |
| `GET` | `/api/meta` | App version, supported storefronts, starter presets, projects, and Google Play client status |
| `GET` | `/api/projects` | List all apps/projects with keyword, listing, and rival counts |
| `POST` | `/api/projects` | Create a new app (`{"name": "...", "package_name": "..."}`) |
| `POST` | `/api/projects/:id` | Rename or update a project's package name |
| `DELETE` | `/api/projects/:id` | Delete an app and its scoped snapshots, listings, and rivals |
| `GET` | `/api/keywords/history` | List saved snapshots (`?country=us&q=term&limit=300`) |
| `POST` | `/api/keywords/batch` | Score & persist `{"keywords": [...], "countries": ["us"]}` |
| `DELETE` | `/api/keywords/history/:id` | Delete a single keyword snapshot |
| `POST` | `/api/keywords/clear` | Clear all saved keyword snapshots |
| `GET` | `/api/keywords/export.csv` | Export snapshots as CSV (`?country=us` optional) |
| `POST` | `/api/autocomplete` | Fetch live hints (`{"seed": "...", "country": "us", "alphabet": false}`) |
| `GET` | `/api/listings` | List saved drafts (`?platform=google_play\|app_store`) |
| `POST` | `/api/listings` | Upsert a listing draft |
| `DELETE` | `/api/listings/:id` | Delete a listing draft |
| `POST` | `/api/listings/analyze` | Live character-budget, fold, density, and duplicate analysis |
| `GET` | `/api/listings/export.md` | Export all listing drafts as Markdown |
| `GET` | `/api/rivals` | List tracked rivals plus extracted title keyword frequencies |
| `POST` | `/api/rivals/search` | Search apps on the public iTunes Search API |
| `POST` | `/api/rivals` | Track an app by `track_id` and `country` |
| `POST` | `/api/rivals/refresh` | Refresh live metadata for all tracked rivals |
| `DELETE` | `/api/rivals/:id` | Stop tracking a rival |
| `GET` / `POST` | `/api/settings` | Read or update local settings (`gplay_package`, `gplay_sa_path`) |
| `POST` | `/api/gplay/pull` | Pull listings from Google Play Developer API |
| `POST` | `/api/gplay/push` | Push the active Google Play draft |
| `POST` | `/api/gplay/reviews` | Fetch recent user reviews from Google Play Developer API |

## Project Structure

```text
termvane/
├── .github/workflows/
│   ├── ci.yml                 # Cross-platform tests, pip install check, sh -n
│   └── release.yml            # Builds Mac/Linux/Win binaries + checksums + formula
├── app.py                     # Source & PyInstaller entrypoint
├── install.sh                 # POSIX one-line installer / uninstaller (macOS & Linux)
├── install.ps1                # PowerShell one-line installer / uninstaller (Windows)
├── pyproject.toml             # PEP 621 package metadata for pipx / uvx / pip
├── run.sh                     # Convenience launcher bound to 127.0.0.1
├── requirements-gplay.txt     # Optional Google Play Developer API deps
├── assets/
│   ├── termvane-mark.svg      # Standalone square brand mark (vector)
│   ├── termvane-logo-dark.svg # Horizontal wordmark for dark backgrounds
│   ├── termvane-logo-light.svg# Horizontal wordmark for light backgrounds
│   ├── termvane-icon.png      # 1024×1024 PNG icon for GitHub/docs
│   ├── social-preview.png     # 1280×640 GitHub Open Graph banner
│   └── screenshots/           # Clean UI screenshots
├── packaging/
│   ├── build_binary.py        # PyInstaller build, smoke-test & archive helper
│   └── homebrew/
│       ├── termvane.rb        # Homebrew formula template
│       └── README.md          # Tap setup & auto-update guide
├── termvane/
│   ├── __init__.py
│   ├── __main__.py            # `python3 -m termvane` entrypoint
│   ├── cli.py                 # CLI argument parser & browser auto-open
│   ├── apple_api.py           # iTunes Search, Lookup, Hints & scoring
│   ├── db.py                  # Thread-safe SQLite WAL persistence & OS data paths
│   ├── gplay_api.py           # Optional androidpublisher v3 wrapper
│   ├── optimizer.py           # Google Play & App Store listing analyzers
│   ├── server.py              # Local ThreadingHTTPServer & JSON API
│   ├── storefronts.py         # 10 storefront definitions & starter packs
│   └── static/                # Bundled UI (favicon.svg, index.html, styles.css, app.js)
└── tests/
    └── test_termvane.py       # Unit, HTTP & packaging tests
```

## Tests

```bash
python3 -m unittest discover -s tests -v
```

## Privacy & Data Notice

- Local SQLite database location (override anytime via `--db` or `TERMVANE_DB`):
  - **Source checkout:** `data/termvane.db` (ignored by Git)
  - **Installed (macOS):** `~/Library/Application Support/Termvane/termvane.db`
  - **Installed (Linux):** `${XDG_DATA_HOME:-~/.local/share}/termvane/termvane.db`
  - **Installed (Windows):** `%LOCALAPPDATA%\Termvane\termvane.db`
- Termvane sends **no telemetry, analytics, or crash reports**. Outbound requests go only to Apple's public iTunes/Hints endpoints when you run research, or to Google's official Play Developer API if you configure your own service account key.
- Keyword scores are derived estimates from public App Store signals, not official Apple Search Ads or Google Play search volumes.

## Credits

- UI design pass informed by **[unslop](https://github.com/heydamir/unslop)** by Damir Sokolovsky (`@heydamir`), licensed under **CC BY 4.0**.

## License

Released under the [MIT License](./LICENSE).
