# Security Policy

## Reporting a Vulnerability

If you discover a security issue in **pocket-cloud**, please report it privately by emailing **shoothk01@gmail.com** or opening a private GitHub Security Advisory instead of posting exploit details publicly.

## Security Architecture Highlights

- **Password Hashing:** All passwords (including pending guest access requests) are salted and hashed using `scrypt` (`N=16384, r=8, p=1, dklen=64`) and compared in constant time (`hmac.compare_digest`). Plaintext passwords are never stored.
- **Sessions & CSRF:** Signed `HttpOnly`, `SameSite=Lax` cookies (`itsdangerous`) with server-side session revocation, automatic `Secure` flag over HTTPS, and per-session `X-CSRF-Token` checks on all state-changing routes.
- **Brute-Force Protection:** Per-IP login rate limiting and lockout plus a global circuit breaker.
- **Path Containment (`PathSandbox`):** Traversal (`..`), backslashes, control characters, oversized names, reserved `.pocketvault_tmp_*` names, and symbolic links/junctions inside `storage/` are rejected.
- **XSS Prevention:** Strict Content Security Policy (`default-src 'self'`, no `'unsafe-inline'`), `X-Content-Type-Options: nosniff`, `.textContent` rendering in JavaScript, and a safe preview allowlist excluding HTML, SVG, JS, and XML.
- **Linux OS Isolation:** On Linux, both the Terminal CLI and Desktop UI run the web server inside Bubblewrap (`bwrap`) with `--unshare-all --share-net --die-with-parent --new-session --cap-drop ALL --clearenv` and read-only `app/` and `config/` mounts.
- **Safe File Policy:** Web-based rename and web-based delete are omitted by design.
