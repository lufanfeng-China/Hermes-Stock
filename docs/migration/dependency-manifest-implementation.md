# Step 18 — Reproducible Python Dependency Manifest

Target: native Windows 11 x64 (AMD64), CPython 3.12. The lock remains universal enough to validate on the old WSL host while requiring Windows AMD64 artifact availability.

## Files

Created:

```text
pyproject.toml
uv.lock
```

This is an application repository, not a distributable Python package:

```toml
[tool.uv]
package = false
```

Python is constrained to the migration baseline:

```toml
requires-python = ">=3.12,<3.13"
```

The lock records this as `==3.12.*`.

## Import audit

AST scanning covered:

- 108 Python files under `app/` (107 importable modules plus package/root layout).
- 25 scripts registered by `app.pipeline.commands` for production data updates.
- 117 total scripts, including historical research/backtest utilities.
- 181 Python tests.

### Core runtime

The dashboard and registered daily-update scripts require:

```text
mootdx==0.11.7
numpy==2.4.4
pandas==3.0.2
pyarrow==24.0.0
pymupdf==2.0
pyyaml==6.0.3
requests==2.34.2
```

NumPy, pandas, and PyArrow retain the exact user-approved Phase 10 versions with known CPython 3.12 Windows AMD64 wheels.

PyMuPDF and requests are required by the registered bank/securities external-report updater. PyYAML is directly imported by dashboard modules. mootdx is required by dashboard data loaders and four registered scripts.

### Optional AI

```text
openai==2.41.1
```

is in the optional `ai` extra. `app.competitive_edge` imports `OpenAI` lazily inside `_get_deepseek_client`, so the dashboard's non-AI paths do not require the SDK at module-import time.

### Development

```text
pytest==9.2.0
```

is in the PEP 735 `dev` dependency group.

### Excluded historical research dependencies

`akshare` and `openpyxl` occur only in unregistered historical research/backtest scripts. They are intentionally not part of the native-Windows dashboard/daily-update migration baseline. This avoids making the reproducible production environment depend on archival experiments.

The external Kronos `model` import remains a separately configured local repository capability and is not a PyPI dependency.

## Lock generation

Command:

```text
uv lock --no-cache
```

Result:

```text
uv 0.11.7
CPython 3.12.3 resolver
48 packages resolved (including the virtual project)
```

`uv lock --check` passed.

The manifest declares:

```toml
required-environments = [
    "sys_platform == 'win32' and platform_machine == 'AMD64'",
]
```

so lock generation verifies availability for the intended native-Windows architecture.

## Windows binary-only proof

The locked core+AI+dev requirements were exported to a random temporary file, then resolved with:

```text
--python-version 3.12
--python-platform x86_64-pc-windows-msvc
--only-binary :all:
--dry-run
--no-cache
--no-config
```

Result:

```text
47 install packages resolved
Would download 30 packages
```

No source distribution was needed. This extends the Phase 10 exact-wheel proof from the three foundational data libraries to the complete locked environment.

The temporary requirements file was removed.

## Optional-AI boundary proof

A fresh process installed a meta-path blocker that raises if `openai` is imported. It then imported all application modules.

Result:

```text
OpenAI: intentionally blocked
Application modules: 107
Import failures: 0
```

Therefore the core dashboard can import without the optional AI extra.

## Clean temporary environment proof

After explicit user authorization, a random `/tmp/hermes-lock-install-*` Python 3.12 venv was created. The locked core+AI+dev export was actually installed into that environment.

Results:

```text
uv pip check:
  Checked 46 packages
  All installed packages are compatible

Application modules:
  107 discovered
  0 import failures
```

The Linux install count is one below the Windows dry-run count because `colorama` is guarded by `sys_platform == 'win32'`.

Direct versions in the clean environment:

```text
NumPy 2.4.4
pandas 3.0.2
PyArrow 24.0.0
mootdx 0.11.7
requests 2.34.2
PyYAML 6.0.3
PyMuPDF 2.0
OpenAI 2.41.1
pytest 9.2.0
```

The random temporary environment and exported requirements were removed after verification.

## Safety

- Existing WSL project venv modified: no.
- System Python packages modified: no.
- Project-local `.venv` created: no.
- Production data modified: no.
- Tongdaxin data modified: no.
- Services or data updates run: no.
- Commit or push performed: no.
- Full regression suite run: no; deferred to Phase 20.
