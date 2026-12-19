# Security Policy

## Reporting a Vulnerability

If you discover a security issue in **pocket-cloud** (PocketVault Windows), please email **shoothk01@gmail.com** or open a private security advisory on GitHub instead of posting exploit details publicly.

## Security Design Summary

- **Passcode Hashing:** All passwords (including pending access requests) are salted and hashed using `scrypt` (`N=16384, r=8, p=1, dklen=64`) and compared in constant time (`hmac.compare_digest`). Plaintext passwords are never stored.
- **Sessions & CSRF:** Signed `HttpOnly`, `SameSite=Lax` cookies (`itsdangerous`) with server-side session revocation, automatic `Secure` flag over HTTPS, and per-session `X-CSRF-Token` verification on all state-changing routes.
- **Brute-Force Protection:** Per-IP login rate limiting and lockout plus a global circuit breaker.
- **Path Containment (`PathSandbox`):** All file operations are restricted to the configured `storage` directory. Traversal (`..`), backslashes, control characters, oversized names, reserved `.pocketvault_tmp_*` names, and symbolic links/junctions are rejected.
- **XSS Prevention:** Strict Content Security Policy (`default-src 'self'`, no `'unsafe-inline'`), `X-Content-Type-Options: nosniff`, `.textContent` rendering in JavaScript, and a strict preview allowlist excluding HTML, SVG, JS, and XML.
- **Host-Only Admin Controls:** Device kicking, IP blocking, user creation, and access-request approval are available only from the local Windows Host Control Panel (`127.0.0.1` loopback admin API).
