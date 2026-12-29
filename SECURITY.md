# Security Policy

## Threat model

LabDesk is designed for a **trusted home or lab LAN**. It does not defend against a hostile network.

- The web UI, LAN monitoring (`/monitor`) and appearance upload (`/desktop/art`) use **plain HTTP**. Anyone on the same network can read the traffic.
- Ports 80 and 8765 must never be exposed to the internet. There is no TLS, no rate limiting beyond a login attempt cap, and no protection against a determined local attacker.

## Credentials

| Secret | Where it lives | Notes |
| --- | --- | --- |
| Web access code | Board SQLite | 4–12 digits, changeable from the board's Settings page |
| Monitor pairing key | Board `data/` + Windows `config/monitor.key` | Independent of the web access code |
| Daily sync key | Board `data/daily.key` + Windows `config/daily.key` | 32 random bytes, AES-GCM, must match on both ends |
| DeepSeek API key | Board `data/deepseek.key` | Entered from the Windows host, never editable on the board |
| Studio SSH key | Windows `studio/keys/`, DPAPI-encrypted per user | Never copy between machines |
| LCSC OAuth token | Board `data/mall-oauth.json`, mode 0600 | Only used when public queries are rate-limited |

None of these belong in version control, screenshots or shared archives.

## Built-in protections

- **Web login**: random HttpOnly, SameSite=Strict session cookie; only a hash is stored. 10 failed attempts per minute per source address. Changing the code revokes every session.
- **Studio connections**: the board shows a confirmation dialog with the computer name and an 8-digit verification code, and rejects the request after 60 seconds. The board's SSH host key is pinned in `studio/hosts`.
- **Voice assistant**: on-device speech recognition by default, so recordings stay on the board. Deleting schedules and changing sensitive settings require on-screen confirmation. Actions are constrained by a local allowlist.
- **Component data fetching**: only official LCSC HTTPS domains are accepted, redirects are not followed, and downloads are size-capped and validated before an atomic replace.

## Optional external services

Enabling these sends data off the board:

- **DeepSeek API** (voice assistant): the recorded WAV and the recognized text, plus whatever fields the answer needs.
- **DeepSeek ASR**: the recording itself, billed by audio duration.
- **Weather and geolocation**: the city name or public IP to the China National Meteorological Center, Open-Meteo and ipwho.is.
- **LCSC**: component part numbers and product page URLs.

Do not dictate credentials to the voice assistant.

## Reporting a vulnerability

Please do not open a public issue for security problems.

Use GitHub's private vulnerability reporting on this repository if it is enabled. Otherwise, contact the maintainer through the channel listed on the repository page. Include:

- What an attacker can achieve, and what access they need
- Steps to reproduce
- Affected component (board / desktop / studio) and version or commit

Expect a reply within a reasonable time, but note this is a personal project without an SLA.

## Hardening suggestions for your own deployment

- Put the board on a dedicated VLAN or a router with client isolation.
- Use a firewall rule so only your workstation and phone can reach ports 80, 8765 and 8766.
- Prefer Bluetooth for monitoring when you do not need the web UI or appearance upload.
- Back up `data/` regularly; it holds the only copy of your component inventory and schedule history.
