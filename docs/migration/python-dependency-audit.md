# Python Dependency Audit for Native Windows

Audit base commit: `085be5ad85a08670e9f7fcb614322a7daf0f71a4`

Current project interpreter: Python 3.12.3 at `/home/lufanfeng/.venvs/moontdx-china-stock-data/bin/python`.

This step inspected imports and package metadata only. It did not install, remove, or upgrade packages and did not create a virtual environment. Machine-readable results are in `dependency-audit.json`.

## Executive conclusion

The project has no dependency manifest (`requirements*.txt`, `pyproject.toml`, or `uv.lock`). The current WSL virtual environment is healthy but contains many unrelated AI/browser/research packages and cannot be copied to Windows.

The core application dependency set is relatively small. The initial exact-version JSON endpoint checks for `numpy==2.4.4` and `pandas==3.0.2` returned HTTP 404, but the later dependency-resolution spike proved that this was not an availability blocker: PyPI's simple index contains CPython 3.12 Windows AMD64 wheels for both versions, and uv resolved, downloaded, and unpacked them in an isolated temporary Windows-target directory. The lowest-risk Windows candidate is therefore the current exact NumPy/pandas pair rather than a silent upgrade.

The plan should target native Windows x64 unless the new computer is confirmed ARM64. Windows ARM64 has additional blockers because the audited `pyarrow==24.0.0` and `pymupdf==2.0` releases did not expose ARM64 wheels in PyPI metadata.

## Current environment health

Command:

```text
python -m pip check
```

Result:

```text
No broken requirements found.
```

Production import smoke:

- Application modules discovered: 104.
- Successfully imported: 104.
- Import failures: 0.

This proves the current WSL environment is internally usable. It does not prove it is reproducible from a manifest or portable to Windows.

## Direct runtime imports

### Core

- `numpy`
- `pandas`
- `pyarrow`
- `mootdx`
- `requests`
- `pymupdf`
- `yaml` (distribution: `PyYAML`)

### Feature-optional but imported by application code

- `openai` — competitive-edge/AI feature path.

### External optional integration

- `model` — Kronos checkout/module, not a normal core PyPI dependency. It is dynamically used by the optional Kronos feature and should not block the base dashboard.

### Test

- `pytest`
- Core data packages are also imported directly by tests.

## Current installed direct versions

| Distribution | Installed version |
|---|---:|
| numpy | 2.4.4 |
| pandas | 3.0.2 |
| pyarrow | 24.0.0 |
| mootdx | 0.11.7 |
| pymupdf | 2.0 |
| requests | 2.34.2 |
| openai | 2.41.1 |
| PyYAML | 6.0.3 |
| pytest | 9.2.0 |

These are audit observations, not yet the approved Windows lock.

## Windows x64 / Python 3.12 availability

### Confirmed from PyPI release metadata

- `pyarrow==24.0.0`
  - `Requires-Python >=3.10`.
  - Has `cp312-win_amd64` wheel.
- `mootdx==0.11.7`
  - `Requires-Python >=3.8,<4.0`.
  - Has universal `py3-none-any` wheel.
- `pymupdf==2.0`
  - `Requires-Python >=3.11`.
  - Has Windows AMD64 `abi3` wheel.
- `requests==2.34.2`
  - `Requires-Python >=3.10`.
  - Universal wheel.
- `openai==2.41.1`
  - `Requires-Python >=3.9`.
  - Universal wheel.
- `PyYAML==6.0.3`
  - `Requires-Python >=3.8`.
  - Has `cp312-win_amd64` wheel.
- `pytest==9.2.0`
  - `Requires-Python >=3.10`.
  - Universal wheel.

### Exact-version resolution result

The PyPI exact-version JSON endpoints returned HTTP 404 for `numpy==2.4.4` and `pandas==3.0.2`, but that endpoint result was not authoritative for package installation. Follow-up checks against PyPI's simple index found:

- `numpy-2.4.4-cp312-cp312-win_amd64.whl`
- `pandas-3.0.2-cp312-cp312-win_amd64.whl`

An isolated uv Windows-target dry-run resolved the complete 47-package stack with the current exact versions. A second isolated test downloaded and unpacked the exact NumPy, pandas, and PyArrow wheels and verified these tags:

- NumPy 2.4.4: `cp312-cp312-win_amd64`.
- pandas 3.0.2: `cp312-cp312-win_amd64`.
- PyArrow 24.0.0: `cp312-cp312-win_amd64`.

The temporary directory was deleted after verification. No production environment was changed.

Public newer versions observed during the audit remain optional upgrade candidates, not migration requirements:

- NumPy 2.5.5.
- pandas 3.1.2.

Recommendation:

1. Preserve the current exact NumPy 2.4.4 and pandas 3.0.2 versions for the initial Windows migration.
2. Do not combine dependency upgrades with OS compatibility changes.
3. Still run the clean Windows install, full tests, snapshot schema, representative value, and WSL regression gates before accepting the lock.
4. Treat the earlier exact JSON endpoint 404 only as an API anomaly; use the resolver/simple-index/download proof for availability.

## Important transitive dependencies

### pandas on Windows

Installed pandas metadata declares:

- NumPy.
- `python-dateutil`.
- `tzdata` when `sys_platform == "win32"`.

`tzdata` should be resolved automatically on Windows and should be present in the final lock.

### mootdx

Installed metadata declares:

- click.
- httpx 0.25.x.
- prettytable.
- py-mini-racer.
- tdxpy.
- tenacity 8.x.
- tqdm.
- typing-extensions.

These should remain resolver-managed rather than copied manually from WSL.

### pymupdf 2.0

Installed metadata declares a materially larger stack than traditional minimal PyMuPDF releases, including:

- networkx.
- numpy.
- onnxruntime.
- PyYAML.
- pymupdf-layout / pymupdf_layout.
- psutil.
- tabulate.
- pymupdf4llm.

The project currently imports only `pymupdf` for PDF opening/text extraction in the financial-sector updater. We should pin/test the current package behavior first and avoid assuming a smaller package is interchangeable.

### openai

The OpenAI client brings httpx, pydantic, anyio, jiter, and related dependencies. It is not required for core local stock data calculation, but `app/competitive_edge.py` imports it. Two viable contracts exist:

- Include `openai` in the base runtime for import continuity; or
- Guard that optional feature's import and move it to an optional dependency group.

The migration specification must choose explicitly; it should not fail at runtime because an optional package was silently omitted.

## Why `pip freeze` is rejected

The current environment includes many packages not required by the dashboard or daily pipeline, including browser automation, scraping, plotting, local ML, transformers, Torch, ONNX Runtime, and research providers.

A blind freeze would:

- Inflate Windows setup.
- Increase wheel/native-library failures.
- Mix optional Kronos/AI research dependencies into the core runtime.
- Preserve Linux-specific transitive choices.
- Make security and upgrade review difficult.

The final environment is built from audited direct dependencies and a generated lock, not from copying the current venv or freezing every installed distribution.

## Proposed dependency groups (not created in this step)

### Core runtime

- NumPy — version pending reproducibility resolution.
- pandas — version pending reproducibility resolution.
- pyarrow 24.0.0 candidate.
- mootdx 0.11.7 candidate.
- requests 2.34.2 candidate.
- pymupdf 2.0 candidate.
- PyYAML 6.0.3 candidate.

### AI/optional feature

- openai 2.41.1 candidate.
- Kronos stack in a separate optional group/environment if retained.

### Development/test

- pytest 9.2.0 candidate.
- Add only test tools actually required; current baseline does not require pytest-xdist.

The exact syntax (`pyproject.toml` + `uv.lock` versus requirements files) is decided in the migration specification step.

## Hermes and project Python isolation

Native Hermes includes/manages its own runtime. The stock project must not install packages into Hermes's bundled Python and must not rely on Hermes's internal environment.

Required Windows layout:

```text
C:/StockSystem/venvs/hermes-stock
```

The dashboard and all child update commands use that project's interpreter (`sys.executable`). Hermes merely launches/edits/operates the project; it is not the project's dependency container.

## Target architecture gate

### Windows x64

The audited compiled packages have a viable wheel path, subject to NumPy/pandas exact-version resolution. This is the recommended target.

### Windows ARM64

Additional blockers were observed:

- `pyarrow==24.0.0`: no `win_arm64` wheel in the release metadata.
- `pymupdf==2.0`: no `win_arm64` wheel in the release metadata.

If the new computer is ARM64, dependency versions or architecture strategy must be redesigned before implementation. Do not fall back to local source compilation silently.

## Required clean-environment verification

Before declaring a dependency lock:

1. Create a fresh temporary environment, not the production WSL venv.
2. Install only declared groups.
3. Run `pip check`/`uv pip check`.
4. Import all 104 application modules.
5. Import every actual registered update script without executing `main`.
6. Run the 1,276-test baseline and compare against the four known failures.
7. Read representative JSON and Parquet data.
8. Compare RPS row count/date range and selected values.
9. Verify mootdx can open representative TDX raw/CW files.
10. Verify pymupdf can open and extract one preserved regulatory PDF.
11. Repeat the import/smoke set on native Windows x64.

## Acceptance rule

No dependency file is accepted until it can recreate a clean environment on both:

- The old WSL machine without new regressions.
- The new native-Windows machine with production imports and source-reader smoke tests.

A version change is explicitly disclosed and validated; it is never hidden inside migration setup.
