<div align="center">

# WhatsApp OSINT

### Zero-Auth telecom intelligence and self-hosted WhatsApp reconnaissance, in one toolkit

[![Python](https://img.shields.io/badge/Python-3.8%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Platform](https://img.shields.io/badge/Platform-Linux%20%7C%20Windows%20%7C%20macOS-informational)](#supported-platforms)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](#contributing)
[![Maintenance](https://img.shields.io/badge/Maintained-yes-brightgreen.svg)](https://github.com/Mangesh-Bhattacharya/WhatsApp-OSINT/commits/main)

A phone-number reconnaissance toolkit that runs **without a paid API key**. It ships two independent engines: a zero-authentication console that profiles a number from offline telecom data and public web signals, and an optional self-hosted mode that pulls full WhatsApp profile data through a WhatsApp session you own.

![Zero-Auth 3D OSINT Console](assets/img/console.png)

</div>

---

## About

Most "WhatsApp OSINT" projects are thin wrappers around a paid RapidAPI endpoint. Remove the key and they stop working, because the data is really coming from someone else's logged-in WhatsApp account. This project takes the dependency apart and makes the trade-offs explicit:

- **Zero-Auth mode** needs nothing. No key, no login, no QR. It derives everything it can from the number itself and from public, unauthenticated web endpoints.
- **Self-hosted mode** is opt-in. When you want the data that WhatsApp only releases to a signed-in client (profile photo, about text, business profile, linked devices), you link a WhatsApp number *you control* and the tool queries on your own behalf, no third party involved.

The point of the project is to be honest about where each field comes from, which is the part most OSINT tooling glosses over.

---

## Two engines, one toolkit

| | Zero-Auth Console | Self-Hosted Mode |
| --- | --- | --- |
| **File** | `whatslookup_zero_auth.py` + `index.html` | `whatsapp_osint.py` |
| **Needs an API key** | No | No |
| **Needs a WhatsApp login** | No | Yes, one QR scan (your own number) |
| **E.164 validation and normalization** | Yes | Yes |
| **Country / rate-center / carrier / line type / timezone** | Yes | Yes |
| **Public web and `wa.me` probe** | Yes | Yes |
| **Search-engine dork generation** | Yes | No |
| **3D geospatial rate-center view** | Yes | No |
| **Profile photo (download + SHA-256)** | No | Yes |
| **About / status text** | No | Yes |
| **Business profile (address, email, hours)** | No | Yes |
| **Linked device enumeration** | No | Yes |

> The fields in the lower block are only ever sent by WhatsApp to an authenticated client. There is no key-free or login-free way to obtain them; any tool that claims otherwise is relaying them from an account you can't see. Self-hosted mode makes that account yours.

---

## Features

### Zero-Auth Console (`whatslookup_zero_auth.py`)

- **Single-port architecture** on `:8765`, serving the interactive `index.html` console shown above.
- **Offline rate-center geolocation** from numbering-plan prefix metadata, rendered on a 3D globe. This is the original carrier rate center, not live device GPS, and the console labels it as such.
- **Request-lifecycle pipeline** broken into inspectable stages: input sanitization, telecom and rate center, public WA probe, dork engine, and a final JSON report you can export.
- **Google dork generation** for a target number across common surfaces.
- **Fully offline for the telecom stages**, so the number never has to leave your machine to get country, line type and carrier.

### Self-Hosted Mode (`whatsapp_osint.py`)

- All six WhatsApp lookups from the classic tooling: registration, about, profile picture, business profile, linked devices, privacy exposure.
- Profile pictures saved as JPG with a SHA-256 hash for evidence integrity.
- Built-in rate limiting and no bulk mode, to protect the linked account from bans.
- Session persisted locally; scan the QR once, then run straight from the menu.

---

## Screenshots

| 3D OSINT Console | CLI Full Report |
|---|---|
| ![Console](assets/img/console.png) | ![CLI report](assets/img/cli-report.png) |

---

## Install

```bash
git clone https://github.com/Mangesh-Bhattacharya/WhatsApp-OSINT.git
cd WhatsApp-OSINT

python -m venv venv
# Windows:  venv\Scripts\activate
# Linux/macOS:  source venv/bin/activate

pip install -r requirements.txt
```

### Supported platforms

Tested on Windows 11, Kali Linux, Parrot OS, and macOS. Requires Python 3.8 or newer.

---

## Usage

### Zero-Auth Console (no key, no login)

```bash
py whatslookup_zero_auth.py -n 14165550123 --open-browser
```

This validates the number, maps its rate center, runs the public probe and dork stages, opens the 3D console in your browser, and writes a JSON report.

### Self-Hosted Mode (full WhatsApp data, your own session)

```bash
py whatsapp_osint.py
```

On first run a QR code appears. On the phone whose WhatsApp you will use for lookups, open **WhatsApp > Settings > Linked devices > Link a device** and scan it. The session is saved, so later runs skip straight to the menu.

Non-interactive:

```bash
py whatsapp_osint.py -n 14165550123 -m 7     # full report
py whatsapp_osint.py --logout                # unlink and wipe the session
```

---

## Architecture

mermaid

```
flowchart TD
    %% Styling
    classDef inputNode fill:#0f172a,stroke:#38bdf8,stroke-width:2px,color:#f8fafc
    classDef engineNode fill:#0b111e,stroke:#10b981,stroke-width:2px,color:#f8fafc
    classDef layerNode fill:#1e293b,stroke:#22d3ee,stroke-width:1.5px,color:#e2e8f0
    classDef uiNode fill:#090d16,stroke:#a855f7,stroke-width:2px,color:#f8fafc
    classDef exportNode fill:#064e3b,stroke:#34d399,stroke-width:2px,color:#f8fafc

    %% Entry Points
    A[Target Phone Number & Optional Public Address]:::inputNode --> B[Node 01: E.164 Sanitization & Syntax Check]:::engineNode

    %% Backend Processing Pipeline
    subgraph CoreEngine ["Python Single-Port Triage Engine (whatslookup_zero_auth.py :8765)"]
        B --> C[Node 02: Offline Telecom & NPA-NXX Wire-Center Lookup]:::engineNode
        B --> D[Node 03: Zero-Auth WhatsApp Public Probe]:::engineNode
        B --> E[Node 04: OSINT Dork Synthesis & Canary Token Gen]:::engineNode

        %% 4 Geospatial Layers
        subgraph GeoLayers ["4-Layer Geospatial Correlation Engine"]
            L1[Layer 1: NPA-NXX Wire Center\nCyan Uncertainty Ring]:::layerNode
            L2[Layer 2: OSM Nominatim Geocoder\nVerified Public Address Pin]:::layerNode
            L3[Layer 3: OSM Overpass API\nNearby Carrier Cell Masts]:::layerNode
            L4[Layer 4: /track/token Beacon\nAuthorized Canary GeoIP Vector]:::layerNode
        end

        C --> L1
        C --> L3
        D -->|Extracted / Manual Address| L2
        E -->|Consent-Based Triage Click| L4
    end

    %% Dual Output Interfaces
    L1 & L2 & L3 & L4 --> F[Node 05: Unified Case Triage Packet]:::engineNode

    subgraph Interfaces ["Dual-Interface Presentation"]
        CLI[CLI Colorized Report & JSON Export\ncase_number.json]:::exportNode
        WEB[Single-Port Web Console :8765\nindex.html]:::uiNode
        GLOBE[Embedded CesiumJS 3D Globe\nGPU-Safe / Kali VM Mode + GodsEyeView.ai Link]:::uiNode
    end

    F --> CLI
    F --> WEB
    WEB --> GLOBE
```

Self-hosted mode replaces stage 3 with authenticated queries through your own WhatsApp session (via the `neonize` client, a wrapper over the Go library `whatsmeow`).

---

## Legal and ethical use

This toolkit is for authorized work only: investigations you are engaged to perform, your own numbers, or targets who have given explicit consent.

- Do not use it for harassment, stalking, or any lookup without a lawful basis.
- The personal data it can surface is regulated. In Canada this falls under **PIPEDA**; in the EU under **GDPR**. Handle, store, and dispose of it accordingly.
- Running an unofficial WhatsApp client (self-hosted mode) can get the linked number banned. Use a secondary number, never your primary.
- The author and contributors accept no liability for misuse.

---

## Roadmap

Open to collaborators. Good places to jump in:

- [ ] Pluggable offline carrier databases beyond libphonenumber
- [ ] CSV / batch input with built-in rate controls for authorized bulk work
- [ ] Export adapters (STIX, MISP) for threat-intel pipelines
- [ ] Unit tests and CI for the telecom stages
- [ ] Dockerfile for the zero-auth console
- [ ] Additional click-to-chat and public-signal probes

---

## Contributing

Contributions are welcome and genuinely wanted.

1. Fork the repo and create a branch: `git checkout -b feature/your-idea`
2. Keep claims in the code and docs accurate to what the tool actually does.
3. Open a pull request describing the change and the reasoning.

If you are new to OSINT tooling, the roadmap items marked above are a good first contribution. Questions and design discussion are welcome in the issues.

---

## Connect

Built and maintained by **Mangesh Bhattacharya**, an Information Technology Security (AI specialization) graduate student working in cloud security, detection engineering, and ML-based threat detection.

- GitHub: [@Mangesh-Bhattacharya](https://github.com/Mangesh-Bhattacharya)

- LinkedIn: [Mangesh Bhattacharya](https://www.linkedin.com/in/mangesh-bhattacharya/)

- Medium: [TheOrbiter](https://dorbiter.medium.com/)

If this project is useful, a star helps other people find it and signals that the honest-provenance approach is worth maintaining.

---

## Credits

Rebuilt and extended from the WhatsApp OSINT concept by kinghacker0 / HackUnderway, with the paid-API dependency removed in favor of a zero-auth engine and an optional self-hosted session.

## License

Released under the MIT License. See [LICENSE](LICENSE).
