# Contributing to PocketVault Linux

## Setup

```bash
./install.sh
```

## Running Tests

```bash
.venv/bin/pytest -v
bash -n install.sh start.sh start-ui.sh stop.sh status.sh devices.sh users.sh setup-password.sh update.sh bin/run-sandboxed.sh
.venv/bin/python -m compileall -q app host scripts tests
```

## Publishing a Release

1. Update `VERSION` and `CHANGELOG.md`.
2. Commit and push with a tag:
   ```bash
   git tag v3.2.1
   git push origin main --tags
   ```
3. `.github/workflows/release.yml` automatically verifies tests and publishes `pocket-cloud-linux-v3.2.1.tar.gz` to GitHub Releases.

## Support Contact

Questions or issues: **shoothk01@gmail.com**
