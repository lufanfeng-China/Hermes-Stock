# Project Data Backup Receipt

Completed locally: 2026-12-09T09:59:51.632051+08:00

## Scope

- Included: `/home/lufanfeng/Project-Hermes-Stock/data`
- Excluded by user direction: Tongdaxin `C:/new_tdx64`
- Excluded for separate later handling: Git code and Hermes full backup

## Source snapshot

- Files: 8,860
- Bytes: 24,919,293,916
- Symlinks: 1
- Source inventory was identical before and after archive creation.
- Source Git worktree remained clean.
- No project service or data-update writer was running.

## Archive

- Local staging archive: `/home/lufanfeng/migration-backups/Project-Hermes-Stock-data-20261209/project-data.tar.gz`
- Archive bytes: 6,668,402,515
- Archive SHA-256: `fe80baf059b58d55440f6d647c1f11b1af502e865da47402d81705e987d445d5`
- Tar stderr log: empty (zero bytes)

## OneDrive local sync directory

`C:/Users/Sky.Lu/OneDrive - Thermo Fisher Scientific/Notebooks/Databackup/Project-Hermes-Stock-data-20261209`

Parts:

1. `project-data.tar.gz.part-000`
   - Bytes: 4,294,967,296
   - SHA-256: `624153661af5d0b63ec931ba8fbce9f29ab124b3454dcdc1e23311ddcc2453a7`
2. `project-data.tar.gz.part-001`
   - Bytes: 2,373,435,219
   - SHA-256: `125176cd7d7fc58b5ac555574439ff1a50527933ef6d3793b5b392b4b33df8dc`

Part-byte total: 6,668,402,515.

The two OneDrive-local parts were read back in sorted order. Their reconstructed stream SHA-256 was:

`fe80baf059b58d55440f6d647c1f11b1af502e865da47402d81705e987d445d5`

This exactly matches the staging archive hash.

The directory also contains:

- `backup-summary.json`
- `parts.sha256.json`
- `project-data.tar.gz.sha256`
- `source-manifest.json`
- `RESTORE-INSTRUCTIONS.txt`
- `tar.stderr.log`

## Cloud-sync status

- Windows OneDrive process was running after local backup creation.
- Files exist in the local OneDrive directory with expected sizes.
- The user subsequently confirmed that OneDrive synchronization completed.
- Cloud backup status: **confirmed complete by the user**.

The WSL staging archive remains retained as an additional recovery copy; it is not deleted automatically.

## Restore warning

The archive preserves the recorded Linux symlink `data/derived/financial_ts/by_quarter/latest.parquet -> 2026Q1.parquet`. Do not extract directly into the native-Windows production path until the Windows compatibility implementation defines portable latest-quarter handling.
