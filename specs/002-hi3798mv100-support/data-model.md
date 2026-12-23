# Data Model: Hi3798MV100 Set-Top Box Support

HiBurn stores nothing. These are in-memory structures.

## Device profile (`hiburn/devices.py`)

| Field | `camera` (default) | `hi3798mv100` |
|-------|--------------------|---------------|
| `config.mem.start_addr` | `0x80000000` | `0x00000000` |
| `config.mem.linux_size` | `256M` | `512M` |
| `config.mem.alignment` | `64K` | `64K` |
| `config.mem.uboot_size` | `512K` | `512K` (unused) |
| `config.linux_console` | `ttyAMA0,115200` | `ttyAMA0,115200` |
| `write_window` | none (not checked, as today) | `0x01000000` to `0x3E000000`, end exclusive |
| `write_alignment` | none (not checked, as today) | 64 bytes |
| `mtdparts` | `hi_sfc:512k(boot)` | none |
| `has_spi_flash` | yes | no |
| `chip_pattern` | none | `CPU:\s+Hi3798Mv100`, ignoring case |

**Rules**

- Config precedence: defaults < profile < `--config` file < command-line options.
- `write_window` is not a config value, so overriding `--mem-*` does not weaken the check.
- For each write: `start` is a multiple of `write_alignment`, `start >= window.start` and `start + size <= window.end`. Ranges in one action must
  not overlap. All ranges are checked before any command is sent.
- For `boot`, the root filesystem range uses the larger of the file size and `--initrd-size`.

## Console session (`UBootClient`)

| Field | Meaning |
|-------|---------|
| `prompts` | Built-in prompts plus any given with `--prompt` |
| `startup_log` | Lines received while waiting; used for messages and the chip check |

```text
WAITING --prompt at line start--> DRAINING --line quiet--> READY
WAITING --"Starting kernel"-----> FAILED (operating system started)
WAITING --time limit, no data---> FAILED (nothing received)
WAITING --time limit, data------> FAILED (no known prompt)
```

With `--no-fetch`, the session sends Ctrl-C and goes to READY if a prompt arrives within 5 seconds,
otherwise to FAILED.
