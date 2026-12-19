# Contributing to PocketVault

Thank you for helping improve PocketVault!

## Development Setup

```bash
python -m venv .venv
# Windows:
.venv\Scripts\pip install -r requirements.txt
# Linux/macOS:
.venv/bin/pip install -r requirements.txt
```

## Running Tests

```bash
# Windows:
.venv\Scripts\pytest -v
# Linux/macOS:
.venv/bin/pytest -v
```

## Publishing a New Update (Maintainers)

1. Update `VERSION` (for example, `3.2.1`) and add release notes to `CHANGELOG.md`.
2. Commit your changes and push to GitHub.
3. Create and push a version tag:
   ```bash
   git tag v3.2.1
   git push origin v3.2.1
   ```
4. GitHub Actions (`.github/workflows/release.yml`) automatically runs the test suite, builds the standalone Windows `PocketVault.exe` bundle, and publishes `pocket-cloud-windows-v3.2.1.zip` to GitHub Releases.

## Support Contact

Questions or issues: **shoothk01@gmail.com**
