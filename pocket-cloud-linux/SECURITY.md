# Security Policy

## Reporting a Vulnerability

Please report security issues privately by emailing **shoothk01@gmail.com** or via GitHub Security Advisories instead of opening public issues.

## Security Architecture

- **Bubblewrap (`bwrap`) OS Sandbox:** Both Terminal Edition (`./start.sh`) and UI Edition (`./start-ui.sh`) run the FastAPI web server inside Bubblewrap with `--unshare-all --share-net --die-with-parent --new-session --cap-drop ALL --clearenv`. `app/`, `.venv/`, and `config/` (`auth.json`, `settings.json`, `blocked_ips.json`) are mounted **read-only**.
- **Access Requests Isolation:** Pending guest access requests from `/api/request-access` are pre-hashed with `scrypt` and written to `logs/access_requests.json`; only the host outside `bwrap` (`./users.sh` or the Host GUI) can approve requests into `config/auth.json`.
- **Web Hardening:** `scrypt` password hashing, signed `HttpOnly` `SameSite=Lax` cookies, CSRF protection, per-IP rate limiting + global circuit breaker, strict `PathSandbox` containment, CSP without `'unsafe-inline'`, and safe preview allowlist excluding HTML/SVG/JS/XML.
- **No Rename / No Web Delete:** Rename is removed completely and web-based delete is omitted from the web UI.
