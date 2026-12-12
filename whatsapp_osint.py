#!/usr/bin/env python3
"""
WhatsLookup Zero-Auth - Offline Telecom Metadata + Public Web/WhatsApp Check
No API keys, no QR codes, and no WhatsApp account login required.
"""

import argparse
import json
import re
import sys
import webbrowser
from urllib.parse import quote

import phonenumbers
import requests
from colorama import Fore, Style, init as colorama_init
from phonenumbers import carrier, geocoder, timezone as pn_timezone

colorama_init(autoreset=True)

BANNER = rf"""{Fore.GREEN}
 __        ___           _       _                  _
 \ \      / / |__   __ _| |_ ___| |    ___   ___ | | ___   _ _ __
  \ \ /\ / /| '_ \ / _` | __/ __| |   / _ \ / _ \| |/ / | | | '_ \
   \ V  V / | | | | (_| | |_\__ \ |__| (_) | (_) |   <| |_| | |_) |
    \_/\_/  |_| |_|\__,_|\__|___/_____\___/ \___/|_|\_\\__,_| .__/
                                                            |_|
    Zero-Auth OSINT: Offline Telecom + Public Link Check
{Style.RESET_ALL}"""

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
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

    is_valid = phonenumbers.is_valid_number(parsed)
    is_possible = phonenumbers.is_possible_number(parsed)

    return {
        "valid_syntax": is_valid,
        "possible_number": is_possible,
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


def check_public_whatsapp_endpoints(digits: str) -> dict:
    """
    Probes public WhatsApp click-to-chat endpoints without authentication.
    Note: Unauthenticated HTTP responses cannot confirm private account registration
    on their own, as WhatsApp only validates registration inside an authenticated
    client/Web session. This checks public business link metadata & web endpoint reachability.
    """
    wa_me_url = f"https://wa.me/{digits}"
    api_send_url = f"https://api.whatsapp.com/send/?phone={digits}&text&type=phone_number&app_absent=0"

    result = {
        "wa_me_link": wa_me_url,
        "web_client_check_url": f"https://web.whatsapp.com/send?phone={digits}",
        "public_business_name": None,
        "http_status": None,
        "note": (
            "Unauthenticated HTTP requests always return the generic Click-to-Chat landing page. "
            "If a public WhatsApp Business display name is exposed in the OpenGraph title, it is captured below. "
            "Otherwise, open 'web_client_check_url' in a logged-in browser to verify registration."
        ),
    }

    try:
        resp = requests.get(api_send_url, headers=HEADERS, timeout=12, allow_redirects=True)
        result["http_status"] = resp.status_code

        # Public Business accounts sometimes expose their business name in og:title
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
                result["registration_signal"] = "Inconclusive via unauthenticated HTTP (generic landing page)"
        else:
            result["registration_signal"] = "Inconclusive via unauthenticated HTTP"

    except requests.RequestException as exc:
        result["error"] = str(exc)

    return result


def generate_osint_dorks(e164: str, digits: str) -> dict:
    """Generates targeted search queries to find public web footprints of the number."""
    queries = {
        "wa_me_mentions": f'site:wa.me "{digits}"',
        "whatsapp_api_links": f'site:api.whatsapp.com "{digits}"',
        "exact_number_web": f'"{e164}" OR "{digits}"',
        "social_platforms": f'("{e164}" OR "{digits}") (site:facebook.com OR site:instagram.com OR site:linkedin.com OR site:t.me)',
    }
    return {
        label: f"https://www.google.com/search?q={quote(q)}"
        for label, q in queries.items()
    }


def run_lookup(raw_number: str, open_browser: bool = False) -> dict:
    telecom = analyze_telecom_metadata(raw_number)
    digits = telecom["digits_only"]
    e164 = telecom["e164"]

    whatsapp_public = check_public_whatsapp_endpoints(digits)
    dorks = generate_osint_dorks(e164, digits)

    if open_browser:
        webbrowser.open(whatsapp_public["web_client_check_url"])

    return {
        "telecom_metadata": telecom,
        "whatsapp_public_probe": whatsapp_public,
        "osint_search_links": dorks,
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Zero-Auth WhatsApp & Telecom OSINT (No API key or login required)."
    )
    parser.add_argument(
        "-n", "--number", help="Phone number with country code (e.g., 14165550123)"
    )
    parser.add_argument(
        "--open-browser",
        action="store_true",
        help="Automatically open web.whatsapp.com/send?phone=... in your browser to verify registration.",
    )
    args = parser.parse_args()

    print(BANNER)

    if args.number:
        try:
            report = run_lookup(args.number, open_browser=args.open_browser)
            print(json.dumps(report, indent=2, ensure_ascii=False))
        except ValueError as exc:
            print(f"{Fore.RED}[-] Error: {exc}{Style.RESET_ALL}")
            sys.exit(1)
        return

    # Interactive mode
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
                print(f"{Fore.YELLOW}[*] Analyzing offline telecom data & probing public endpoints...{Style.RESET_ALL}")
                report = run_lookup(raw, open_browser=args.open_browser)
                print(json.dumps(report, indent=2, ensure_ascii=False))
                print()
            except ValueError as exc:
                print(f"{Fore.RED}[-] {exc}{Style.RESET_ALL}\n")
    except (EOFError, KeyboardInterrupt):
        print(f"\n{Fore.CYAN}[*] Exiting.{Style.RESET_ALL}")


if __name__ == "__main__":
    main()