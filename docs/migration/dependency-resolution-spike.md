# Step 10 — Windows x64 Dependency Resolution Spike

Target: Windows 11 x64, CPython 3.12.

Scope: read-only cache/index inspection plus isolated temporary Windows-target resolution/download. No production environment, implementation, or project data was modified.

## Result

The current exact data-library versions are available for Windows x64 and should be preserved for initial migration:

- NumPy 2.4.4.
- pandas 3.0.2.
- PyArrow 24.0.0.

The earlier exact-version PyPI JSON endpoint HTTP 404 was an endpoint anomaly, not proof of package unavailability. PyPI's simple index and uv's resolver are authoritative for installation and both exposed/resolved the required Windows wheels.

## uv/index inspection

- uv: `0.11.7 (x86_64-unknown-linux-gnu)`.
- Cache: `/home/lufanfeng/.cache/uv`.
- `UV_*`, `PIP_*`, and `PYPI_*` index environment variable names found: none.
- No private/custom uv config was found.
- Resolver default index: `https://pypi.org/simple`.

No credentials or index values were printed.

## Existing cache

The cache contains unpacked NumPy 2.4.4 and pandas 3.0.2 artifacts, but their WHEEL tags are Linux only:

- NumPy: CPython 3.11/3.12 manylinux x86_64.
- pandas: CPython 3.11/3.12 manylinux x86_64.

These artifacts cannot be copied to Windows and were not treated as Windows evidence.

## PyPI simple-index evidence

Exact Windows x64 wheels found:

```text
numpy-2.4.4-cp312-cp312-win_amd64.whl
pandas-3.0.2-cp312-cp312-win_amd64.whl
pyarrow-24.0.0-cp312-cp312-win_amd64.whl
```

Newer versions were also available:

```text
numpy-2.5.5-cp312-cp312-win_amd64.whl
pandas-3.1.2-cp312-cp312-win_amd64.whl
```

They are not recommended for initial migration because an OS change and a foundational data-library upgrade should not be combined.

## Cross-platform dry-run

Both dependency sets were resolved with these controls:

```text
--dry-run
--no-cache
--no-config
--python-version 3.12
--python-platform x86_64-pc-windows-msvc
--only-binary :all:
```

### Current exact set

Result: success; 47 packages resolved.

Direct versions included:

```text
numpy==2.4.4
pandas==3.0.2
pyarrow==24.0.0
mootdx==0.11.7
pymupdf==2.0
requests==2.34.2
PyYAML==6.0.3
pytest==9.2.0
openai==2.41.1
```

### Newer alternative

Result: success; 47 packages resolved.

Only the data-library candidates changed:

```text
numpy==2.5.5
pandas==3.1.2
```

## Actual Windows-wheel proof

A second isolated operation used a random `/tmp/hermes-win-wheel-proof-*` target and actually downloaded/unpacked the current exact NumPy, pandas, and PyArrow Windows artifacts. It did not install into a venv.

Verified WHEEL tags:

```text
numpy 2.4.4:   cp312-cp312-win_amd64
pandas 3.0.2:  cp312-cp312-win_amd64
pyarrow 24.0.0: cp312-cp312-win_amd64
```

The extracted target contained 85 `.pyd` files and 15 `.dll` files, confirming native Windows binary contents rather than reused Linux artifacts.

The random temporary target was removed after verification.

## Recommendation

Approve the exact current pair for initial migration:

```text
numpy==2.4.4
pandas==3.0.2
```

Reasons:

1. Matches the currently validated WSL environment.
2. Official CPython 3.12 Windows AMD64 wheels are available.
3. Full Windows-target dependency resolution succeeds.
4. Avoids mixing data-library behavioral changes with OS migration.
5. Preserves the cleanest comparison against the 1,272-pass/4-known-failure baseline.

This approval selects versions only. The user approved the exact pair after reviewing the spike result. It does not create `pyproject.toml` or `uv.lock`; those remain Phase 18 after platform implementation and separate confirmation.

## Safety verification

- Production WSL venv modified: no.
- Project implementation modified: no.
- Production data modified: no.
- Tongdaxin modified: no.
- Dependency manifest created: no.
- Temporary targets retained: no.
