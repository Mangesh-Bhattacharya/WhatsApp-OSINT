# WhatsApp OSINT (self-hosted, no API key)

A rebuild of kinghacker0/WhatsApp-OSINT that drops the paid RapidAPI dependency.
Instead of calling someone else's API, it runs its own WhatsApp client
(neonize, a Python wrapper over the Go library whatsmeow). That client signs in
as a linked device on a WhatsApp account you own and queries WhatsApp directly.

## Features (same 6 lookups as the original, plus a full report)

| # | Lookup | Source |
|---|--------|--------|
| 1 | Registration check (doublecheck) | `IsOnWhatsApp` |
| 2 | About / status text | `GetUserInfo` |
| 3 | Profile picture: saved as JPG with SHA-256 | `GetProfilePicture` |
| 4 | Business check and profile (address, email, categories, hours) | verified name and `GetBusinessProfile` |
| 5 | Linked device count | `GetUserInfo` device list |
| 6 | Privacy exposure (inferred from what a stranger can see) | derived |
| 7 | Full report saved to `output/<number>_report_<time>.json` | all |

Offline enrichment with libphonenumber adds the region, city or area,
original carrier, time zones and line type.

## Setup

```bash
python3 -m venv myvenv && source myvenv/bin/activate
pip install -r requirements.txt
python3 whatsapp_osint.py
```

On first run a QR code is shown in the terminal. On the phone you will use for
lookups, go to WhatsApp > Settings > Linked devices > Link a device and scan it.
The session is stored in `session.sqlite3`, so later runs connect without a QR.

Non-interactive mode: `python3 whatsapp_osint.py -n 14165550123 -m 7`
Unlink and delete the session: `python3 whatsapp_osint.py --logout`

## Important

- **Use a secondary number.** Unofficial clients break WhatsApp's Terms of Service.
  Accounts that do many lookups get rate-limited or banned. The tool enforces a
  4-second gap between lookups and has no bulk mode on purpose.
- The tool sees only what WhatsApp shows any stranger who has the number. Hidden
  fields stay hidden. "Hidden" and "never set" look the same.
- Last-seen and online-presence tracking is deliberately left out.
- Use it only on your own numbers, with consent, or within an authorized
  engagement. Laws such as PIPEDA in Canada and GDPR in the EU apply to the
  personal data this tool collects.
