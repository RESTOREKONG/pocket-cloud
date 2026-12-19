# Contributing & Release Workflow

## Running Tests Locally

### Windows Edition (`pocket-cloud-windows/`)
```powershell
cd pocket-cloud-windows
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\pytest -v
```

### Linux Edition (`pocket-cloud-linux/`)
```bash
cd pocket-cloud-linux
./install.sh
.venv/bin/pytest -v
bash -n install.sh start.sh start-ui.sh stop.sh status.sh devices.sh users.sh setup-password.sh update.sh bin/run-sandboxed.sh
```

## Publishing a Release (Maintainers)

Use the automated helper from the repository root:
```bash
./publish-release.sh 3.2.1
```
This updates `VERSION` across both editions, commits, pushes `main`, and pushes tag `v3.2.1`. GitHub Actions (`.github/workflows/release.yml`) automatically runs all tests and attaches:
- `pocket-cloud-windows-v3.2.1.zip` (with `PocketVault.exe`)
- `pocket-cloud-linux-v3.2.1.tar.gz`
- `SHA256SUMS.txt`

## Support Contact

Questions, bug reports, or security inquiries: **shoothk01@gmail.com**
