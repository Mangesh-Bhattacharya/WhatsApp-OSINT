#!/usr/bin/env python3
"""
WhatsLookup Zero-Auth - Cross-Platform CLI + Local Web Dashboard + God's Eye View Bridge
Connects offline telecom metadata, static rate-center coordinates & public WhatsApp probes to index.html.
"""

import argparse
import functools
import http.server
import json
import os
import platform
import re
import socketserver
import sys
import webbrowser
from pathlib import Path
from urllib.parse import parse_qs, quote, urlparse

import phonenumbers
import requests
from colorama import Fore, Style, init as colorama_init
from phonenumbers import carrier, geocoder, timezone as pn_timezone

# Ensure UTF-8 stdout/stderr across Windows (cp1252) and POSIX terminals
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

colorama_init(autoreset=True)

APP_DIR = Path(__file__).resolve().parent
INDEX_HTML = APP_DIR / "index.html"

BANNER = rf"""{Fore.GREEN}
 __        ___           _       _                  _
 \ \      / / |__   __ _| |_ ___| |    ___   ___ | | ___   _ _ __
  \ \ /\ / /| '_ \ / _` | __/ __| |   / _ \ / _ \| |/ / | | | '_ \
   \ V  V / | | | | (_| | |_\__ \ |__| (_) | (_) |   <| |_| | |_) |
    \_/\_/  |_| |_|\__,_|\__|___/_____\___/ \___/|_|\_\\__,_| .__/
                                                            |_|
    Zero-Auth OSINT | Cross-Platform ({platform.system()}) + Web UI + 3D Globe
{Style.RESET_ALL}"""

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}

REGION_CENTROIDS = {
    # NANP Area Codes (Static Rate Centers - Non-GPS)
    "416": {"lat": 43.6532, "lon": -79.3832, "alt": 35000, "label": "Toronto, ON (NANP 416)"},
    "647": {"lat": 43.6532, "lon": -79.3832, "alt": 35000, "label": "Toronto, ON (NANP 647)"},
    "437": {"lat": 43.6532, "lon": -79.3832, "alt": 35000, "label": "Toronto, ON (NANP 437)"},
    "905": {"lat": 43.5890, "lon": -79.6441, "alt": 45000, "label": "Greater Toronto Area, ON (NANP 905)"},
    "604": {"lat": 49.2827, "lon": -123.1207, "alt": 35000, "label": "Vancouver, BC (NANP 604)"},
    "514": {"lat": 45.5017, "lon": -73.5673, "alt": 35000, "label": "Montreal, QC (NANP 514)"},
    "212": {"lat": 40.7128, "lon": -74.0060, "alt": 35000, "label": "New York, NY (NANP 212)"},
    "415": {"lat": 37.7749, "lon": -122.4194, "alt": 35000, "label": "San Francisco, CA (NANP 415)"},
    "310": {"lat": 34.0522, "lon": -118.2437, "alt": 40000, "label": "Los Angeles, CA (NANP 310)"},
    "305": {"lat": 25.7617, "lon": -80.1918, "alt": 35000, "label": "Miami, FL (NANP 305)"},
    "312": {"lat": 41.8781, "lon": -87.6298, "alt": 35000, "label": "Chicago, IL (NANP 312)"},
    # Country Centroids (Fallback)
    "CA": {"lat": 45.4215, "lon": -75.6972, "alt": 850000, "label": "Canada (Country Prefix)"},
    "US": {"lat": 38.9072, "lon": -77.0369, "alt": 1200000, "label": "United States (Country Prefix)"},
    "GB": {"lat": 51.5074, "lon": -0.1278, "alt": 150000, "label": "United Kingdom (Country Prefix)"},
    "PE": {"lat": -12.0464, "lon": -77.0428, "alt": 350000, "label": "Peru (Country Prefix)"},
    "IN": {"lat": 28.6139, "lon": 77.2090, "alt": 950000, "label": "India (Country Prefix)"},
    "DE": {"lat": 52.5200, "lon": 13.4050, "alt": 450000, "label": "Germany (Country Prefix)"},
    "FR": {"lat": 48.8566, "lon": 2.3522, "alt": 450000, "label": "France (Country Prefix)"},
    "AU": {"lat": -33.8688, "lon": 151.2093, "alt": 950000, "label": "Australia (Country Prefix)"},
    "JP": {"lat": 35.6762, "lon": 139.6503, "alt": 450000, "label": "Japan (Country Prefix)"},
}


def get_line_type(number_type: int) -> str:
    mapping = {
        v: k for k, v in vars(phonenumbers.PhoneNumberType).items() if k.isupper()
    }
    return mapping.get(number_type, "UNKNOWN")


def analyze_telecom_metadata(raw_number: str) -> dict:
    """Parse E.164 phone number and extract offline carrier, region, and timezone info."""
    digits = re.sub(r"\D", "", raw_number)
    if not (7 <= len(digits) <= 15):
        raise ValueError("Phone number must contain 7 to 15 digits including country code.")

    try:
        parsed = phonenumbers.parse("+" + digits)
    except phonenumbers.NumberParseException as exc:
        raise ValueError(f"Could not parse phone number: {exc}") from exc

    return {
        "valid_syntax": phonenumbers.is_valid_number(parsed),
        "possible_number": phonenumbers.is_possible_number(parsed),
        "e164": phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.E164),
        "international": phonenumbers.format_number(
            parsed, phonenumbers.PhoneNumberFormat.INTERNATIONAL
        ),
        "digits_only": digits,
        "country_code": parsed.country_code,
        "region_code": phonenumbers.region_code_for_number(parsed) or "Unknown",
        "location": geocoder.description_for_number(parsed, "en") or "Unknown",
        "original_carrier": carrier.name_for_number(parsed, "en") or "Unknown / Unlisted",
        "line_type": get_line_type(phonenumbers.number_type(parsed)),
        "timezones": list(pn_timezone.time_zones_for_number(parsed)),
    }


def resolve_static_geospatial(digits: str, region_code: str, location: str, gev_port: int = 5173) -> dict:
    """Maps static numbering-plan prefix to approximate rate-center coordinates (Non-GPS)."""
    area_code = digits[1:4] if digits.startswith("1") and len(digits) == 11 else ""
    geo = (
        REGION_CENTROIDS.get(area_code)
        or REGION_CENTROIDS.get(region_code)
        or {
            "lat": 0.0,
            "lon": 0.0,
            "alt": 5000000,
            "label": location or "Unmapped Prefix Region",
        }
    )
    gev_url = (
        f"http://localhost:{gev_port}/?lat={geo['lat']}&lon={geo['lon']}"
        f"&alt={geo['alt']}&label={quote(geo['label'])}"
    )
    return {
        "precision_disclaimer": "STATIC_NUMBERING_PLAN_RATE_CENTER_ONLY_NOT_LIVE_GPS",
        "latitude": geo["lat"],
        "longitude": geo["lon"],
        "camera_altitude_m": geo["alt"],
        "region_label": geo["label"],
        "gods_eye_view_url": gev_url,
    }


def check_public_whatsapp_endpoints(digits: str) -> dict:
    """Probes public WhatsApp click-to-chat endpoints without authentication."""
    wa_me_url = f"https://wa.me/{digits}"
    api_send_url = (
        f"https://api.whatsapp.com/send/?phone={digits}&text&type=phone_number&app_absent=0"
    )

    result = {
        "wa_me_link": wa_me_url,
        "web_client_check_url": f"https://web.whatsapp.com/send?phone={digits}",
        "public_business_name": None,
        "http_status": None,
        "registration_signal": "Inconclusive via unauthenticated HTTP",
        "note": (
            "Unauthenticated HTTP requests return the generic Click-to-Chat landing page "
            "unless a public WhatsApp Business display name is exposed in og:title. "
            "Open 'web_client_check_url' in a logged-in browser to verify private accounts."
        ),
    }

    try:
        resp = requests.get(api_send_url, headers=HEADERS, timeout=12, allow_redirects=True)
        result["http_status"] = resp.status_code

        og_match = re.search(
            r'<meta\s+property="og:title"\s+content="([^"]+)"', resp.text, re.IGNORECASE
        )
        if og_match:
            title = og_match.group(1).strip()
            generic_titles = {"WhatsApp", "Share on WhatsApp", "WhatsApp Web"}
            if title and title not in generic_titles:
                result["public_business_name"] = title
                result["registration_signal"] = "Confirmed (Public Business Profile detected)"
            else:
                result["registration_signal"] = (
                    "Inconclusive via unauthenticated HTTP (generic landing page)"
                )
    except requests.RequestException as exc:
        result["error"] = str(exc)

    return result


def generate_osint_dorks(e164: str, digits: str) -> dict:
    """Generates targeted search queries to find public web footprints of the number."""
    queries = {
        "wa_me_mentions": f'site:wa.me "{digits}"',
        "whatsapp_api_links": f'site:api.whatsapp.com "{digits}"',
        "exact_number_web": f'"{e164}" OR "{digits}"',
        "social_platforms": (
            f'("{e164}" OR "{digits}") '
            "(site:facebook.com OR site:instagram.com OR site:linkedin.com OR site:t.me)"
        ),
    }
    return {
        label: f"https://www.google.com/search?q={quote(q)}"
        for label, q in queries.items()
    }


def run_lookup(raw_number: str, output_file: str | None = None, gev_port: int = 5173) -> dict:
    telecom = analyze_telecom_metadata(raw_number)
    digits = telecom["digits_only"]
    e164 = telecom["e164"]

    geospatial = resolve_static_geospatial(
        digits, telecom["region_code"], telecom["location"], gev_port=gev_port
    )
    whatsapp_public = check_public_whatsapp_endpoints(digits)
    dorks = generate_osint_dorks(e164, digits)

    report = {
        "host_os": platform.system(),
        "telecom_metadata": telecom,
        "geospatial_prefix_locator": geospatial,
        "whatsapp_public_probe": whatsapp_public,
        "osint_search_links": dorks,
    }

    if output_file:
        out_path = Path(output_file).expanduser().resolve()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
        report["saved_to"] = str(out_path)

    return report


def safe_open_browser(url: str) -> bool:
    """Safely opens a URL only if a GUI/display session is available."""
    system = platform.system()
    if system not in {"Windows", "Darwin"}:
        if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
            return False
    try:
        return webbrowser.open(url)
    except Exception:
        return False


class OSINTRequestHandler(http.server.SimpleHTTPRequestHandler):
    """Serves index.html from APP_DIR and exposes /api/lookup?phone=... for live Python queries."""

    gev_port = 5173

    def log_message(self, format: str, *args) -> None:
        pass

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/api/lookup":
            qs = parse_qs(parsed.query)
            phone = qs.get("phone", [""])[0]
            try:
                data = run_lookup(phone, gev_port=self.gev_port)
                payload = json.dumps(data, ensure_ascii=False).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)
            except ValueError as exc:
                err = json.dumps({"error": str(exc)}).encode("utf-8")
                self.send_response(400)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(err)))
                self.end_headers()
                self.wfile.write(err)
            return

        if parsed.path in {"", "/"}:
            self.path = "/index.html"
        return super().do_GET()


class ReusableTCPServer(socketserver.TCPServer):
    allow_reuse_address = True


def launch_dashboard_server(
    initial_number: str | None = None,
    port: int = 8765,
    gev_port: int = 5173,
    open_gev: bool = False,
) -> None:
    if not INDEX_HTML.exists():
        print(
            f"{Fore.RED}[-] Missing {INDEX_HTML}. Save index.html in {APP_DIR} first.{Style.RESET_ALL}",
            file=sys.stderr,
        )
        sys.exit(1)

    OSINTRequestHandler.gev_port = gev_port
    handler = functools.partial(OSINTRequestHandler, directory=str(APP_DIR))
    with ReusableTCPServer(("127.0.0.1", port), handler) as httpd:
        target_query = f"?phone={quote(initial_number)}" if initial_number else ""
        url = f"http://127.0.0.1:{port}/{target_query}"
        print(f"{Fore.GREEN}[+] Web Dashboard running at:{Style.RESET_ALL} {url}")
        print(f"{Fore.CYAN}[*] Press Ctrl+C in this terminal to stop the server.{Style.RESET_ALL}")

        if not safe_open_browser(url):
            print(f"{Fore.YELLOW}[!] Headless session detected — open {url} manually.{Style.RESET_ALL}")

        if open_gev and initial_number:
            try:
                rep = run_lookup(initial_number, gev_port=gev_port)
                gev_url = rep["geospatial_prefix_locator"]["gods_eye_view_url"]
                print(f"{Fore.CYAN}[+] Opening God's Eye View 3D Globe:{Style.RESET_ALL} {gev_url}")
                safe_open_browser(gev_url)
            except ValueError:
                pass

        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print(f"\n{Fore.CYAN}[*] Shutting down web dashboard.{Style.RESET_ALL}")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Cross-Platform Zero-Auth WhatsApp & Telecom OSINT + Web Dashboard + God's Eye View."
    )
    parser.add_argument(
        "-n", "--number", help="Phone number with country code (e.g., 14165550123)"
    )
    parser.add_argument(
        "-o", "--output", help="Optional path to save JSON report (e.g., report.json)"
    )
    parser.add_argument(
        "-p", "--port", type=int, default=8765, help="Local web server port (default: 8765)"
    )
    parser.add_argument(
        "--gev-port", type=int, default=5173, help="God's Eye View Vite server port (default: 5173)"
    )
    parser.add_argument(
        "--gods-eye",
        action="store_true",
        help="Open Bilawal Sidhu's God's Eye View 3D globe at the static rate-center region.",
    )
    parser.add_argument(
        "--open-browser",
        "--web",
        dest="open_browser",
        action="store_true",
        help="Start local web server and open the OSINT Request-Lifecycle Dashboard in your browser.",
    )
    args = parser.parse_args()

    print(BANNER)

    if args.number:
        try:
            report = run_lookup(args.number, output_file=args.output, gev_port=args.gev_port)
            print(json.dumps(report, indent=2, ensure_ascii=False))
        except ValueError as exc:
            print(f"{Fore.RED}[-] Error: {exc}{Style.RESET_ALL}", file=sys.stderr)
            sys.exit(1)

        if args.open_browser:
            launch_dashboard_server(
                initial_number=args.number,
                port=args.port,
                gev_port=args.gev_port,
                open_gev=args.gods_eye,
            )
        elif args.gods_eye:
            gev_url = report["geospatial_prefix_locator"]["gods_eye_view_url"]
            print(f"{Fore.CYAN}[+] Opening God's Eye View 3D Globe:{Style.RESET_ALL} {gev_url}")
            safe_open_browser(gev_url)
        return

    if args.open_browser:
        launch_dashboard_server(port=args.port, gev_port=args.gev_port)
        return

    try:
        while True:
            raw = input(
                f"{Fore.CYAN}Enter phone number with country code (or 'q' to quit) > {Style.RESET_ALL}"
            ).strip()
            if raw.lower() in {"q", "quit", "exit"}:
                break
            if not raw:
                continue
            try:
                print(
                    f"{Fore.YELLOW}[*] Analyzing offline telecom data & probing public endpoints...{Style.RESET_ALL}"
                )
                report = run_lookup(raw, output_file=args.output, gev_port=args.gev_port)
                print(json.dumps(report, indent=2, ensure_ascii=False))
                print()
            except ValueError as exc:
                print(f"{Fore.RED}[-] {exc}{Style.RESET_ALL}\n")
    except (EOFError, KeyboardInterrupt):
        print(f"\n{Fore.CYAN}[*] Exiting.{Style.RESET_ALL}")


if __name__ == "__main__":
    main()