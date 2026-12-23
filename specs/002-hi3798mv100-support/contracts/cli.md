# CLI Contract: Hi3798MV100 Set-Top Box Support

## New global options (placed before the action)

| Option | Default | Meaning |
|--------|---------|---------|
| `--device NAME` | `camera` | `camera` or `hi3798mv100`; sets memory and boot defaults |
| `--prompt TEXT` | none | Extra console prompt to recognise; repeatable; surrounding spaces ignored; empty is an error |
| `--console-timeout SECONDS` | `60` | Limit on waiting for the console; must be above 0 |

All existing options keep their names and defaults.

## Actions by device

| Action | `camera` | `hi3798mv100` |
|--------|----------|---------------|
| `printenv`, `ping`, `download` | unchanged | supported |
| `upload`, `boot` | unchanged | supported, with the write window checked |
| `download_sf` | unchanged | refused: no SPI flash |
| `upload_y` | unchanged (unfinished placeholder) | not supported |

`printenv` works on the box without `--device`.

## Failures

Message on stderr, no traceback, exit status 1. Invalid options keep argparse's status 2.

| Cause | Message must include |
|-------|----------------------|
| Nothing received | "nothing received"; check power, wiring, port and baud rate |
| No known prompt | last 10 lines received; how to use `--prompt` |
| Operating system started | that startup was not interrupted; power cycle and retry |
| Android or Linux shell prompt seen | that the device is not in U-Boot; power cycle it. Must not suggest `--prompt` |
| TFTP server can't start | port in use, address missing or no permission, with the remedy. No `tftp` command is sent |
| `--no-fetch` without a prompt | retry without `--no-fetch` |
| Box detected with `--device camera`, for `upload` or `boot` | `--device hi3798mv100` |
| Write outside the window, or overlapping ranges | the range and the allowed window |
| `download_sf` on `hi3798mv100` | that the box has eMMC, not SPI flash |
| Write to an address that isn't a multiple of 64 (`hi3798mv100`) | the address and the required multiple |
| Upload not confirmed, or a different size confirmed | file, its size, what the device received |
| Download of a wrong size | received and expected sizes; the destination file isn't written |
| `TFTP error` from the bootloader | the error itself; reported at once |
| No reply in 60 seconds, or no transfer progress for 60 seconds | the command and the last lines received. Ctrl-C is sent to the device |
| Bootloader replies `Unknown command` | the command's name |

The box cannot be detected with `--no-fetch`, because there is no startup log. The help text must say
to pass `--device` in that case.

## Safety

No action sends `saveenv`, `mmc write`, `mmc erase`, or any flash or OTP command.
