# Quickstart: validating eMMC backup and burning

`make test` covers everything below with a simulated box. The hardware steps are done **in order; stop at
the first failure**. Network setup: see the README.

```console
H="sudo .venv/bin/hiburn --device hi3798mv100 --serial /dev/ttyUSB0:115200"
```

## Before implementation (only reads)

- **P1** (passed 2026-12-23): `$H printenv` shows `blkdevparts=` and `ethaddr=`. Don't share the values.
- **P2** (passed 2026-12-23): At the `fastboot#` prompt: `mmcinfo 0`, then `mmc read 0 0x2000000 0x19000 0x8000` (`logobak`,
  first 16 MiB), then `crc32 0x2000000 0x1000000`. Expected: a capacity near 7.28 GiB, `block # 102400,
  count 32768 ... 32768 blocks read: OK`, and a CRC32 line. This confirms research R1 and R2.

## After Stories 1 and 2 (only reads)

- **H1** (passed 2026-12-23): `$H partitions` lists 22 partitions; `kernel` is at 150 MiB, 40 MiB long (SC-001).
- **H2**: Back up `logobak` to 5 folders; `sha256sum` is the same for all (SC-002).
- **H3**: `$H backup --dir DIR`, then `verify_backup`. Record the time (SC-003). Copy DIR elsewhere.

## After Stories 3 and 4 (writes; only after H3 has passed)

- **H4**: `burn --partition fastboot ...` and a burn without `--confirm` are refused.
- **H5**: Burn the unchanged `logobak.img` to `logobak`, 3 times; restore it 3 times (SC-005).
- **H6**: Power cycle without HiBurn. Android starts normally.
- **H7**: Only then a different image, with a stable power supply.
