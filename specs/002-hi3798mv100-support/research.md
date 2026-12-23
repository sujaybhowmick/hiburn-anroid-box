# Research: Hi3798MV100 Set-Top Box Support

**Date**: 2026-12-23 | **Spec**: [spec.md](./spec.md)

## Evidence

- **LOG**: `box.log`, captured from the user's box. Not to be committed: it contains the box's MAC.
- **SDK**: public HiSTBLinux V100R005C00SPC041B020 bootloader source in
  [glinuz/hi3798mv100](https://github.com/glinuz/hi3798mv100), under `source/boot/fastboot`. It prints
  the same autoboot message, but the box runs an Android SDK build (`HiSTBAndroidV600R001C00SPC064`),
  so treat it as strong evidence, not proof.
- **WIKI**: [histb-mainline fastboot notes](https://histb-mainline.github.io/software/vendor/fastboot.html)
  and its [HC2910 board page](https://histb-mainline.github.io/appendix/boards/hc2910-sdgd.html), a
  sibling board that also runs Fastboot 3.3.0.

"Confirmed" below means seen on this box. "Expected" means taken from SDK or WIKI only.

## R1. Console prompt

- **Decision**: Add `fastboot#` to the built-in prompts, and add `--prompt` for other boards.
- **Rationale**: SDK `include/configs/hi3798mx.h:452` defines `"fastboot# "`; WIKI shows the same.
  Expected: LOG never reaches the prompt.
- **Alternatives considered**: Matching any line ending in `#`. Rejected because the box's Android
  shell prompt, `root@Hi3798MV100:/ #`, would match and HiBurn would type commands into a root shell.

## R2. Interrupting startup

- **Decision**: Keep Ctrl-C. While waiting, use a 40 ms read timeout and send Ctrl-C after every read. With
  the time a line takes to arrive, that keeps Ctrl-C at most 50 ms apart.
- **Rationale**:
  - Confirmed: LOG prints `Press Ctrl+C to stop autoboot`. The key is right; Enter and Space are not.
  - SDK `common/main.c:104-205` waits for `bootdelay` seconds. At `bootdelay=0` it checks for input
    about once, so a Ctrl-C must already be waiting when the check runs. WIKI's board has
    `bootdelay=0`. This box's value is unknown.
  - The current code can go 500 ms between Ctrl-Cs when no text arrives.
- **Alternatives considered**: Sending Ctrl-C only after the autoboot message. Rejected: too late if
  `bootdelay=0`.
- **Risk**: In LOG, manual Ctrl-C did not stop startup. The timing of the key presses is not recorded,
  so this does not show that interruption is disabled. Hardware step H1 settles it.

## R3. Serial wiring

- **Finding**: Confirmed working both ways. LOG shows the Android shell answering typed input
  (`/system/bin/sh: help: not found`), so the adapter's transmit wire reaches the box.

## R4. Memory layout

- **Decision**: Profile values: RAM `0x00000000`-`0x40000000`; writable window
  `0x01000000`-`0x3E000000`; Linux size 512M.
- **Rationale**:
  - RAM base 0: SDK `platform.h:199`. Confirmed by LOG, which loads the kernel at `0x02000000`.
  - RAM size 1 GB: confirmed by LOG.
  - The bootloader runs at `0x00C00000` (SDK `board/hi3798mx/config.mk:4`), and free memory starts at
    `0x01000000` (SDK `hi3798mx.h:429`; WIKI `getinfo ddrfree`).
  - LOG shows the bootloader allocating downwards from the top of RAM to `0x3ED48000`. `0x3E000000`
    leaves about 13 MB of margin. `getinfo ddrfree` does not subtract these allocations.
  - With 512M, `boot` places images just below `0x20000000`, well inside the window.
- **Alternatives considered**: Camera default `0x80000000`. Rejected: outside this box's RAM.

## R5. Bootloader commands

- **Decision**: Reuse the existing commands unchanged.
- **Rationale**: Expected from SDK and WIKI: `printenv`, `setenv`, `ping`, `loady`, `bootm`, and
  `tftp <addr> <file> [<upload_size>]`, which matches HiBurn's download form. `ping` prints
  `host X is alive`, which HiBurn already checks for. `bdinfo` is not listed; use `getinfo ddrfree`.
- **Consequence**: `Unknown command` in a reply must become an error; today it is ignored.

## R6. Selecting a device

- **Decision**: `--device {camera,hi3798mv100}`, default `camera`. Profiles are plain dictionaries in
  a new `hiburn/devices.py`. Precedence: defaults, then profile, then `--config` file, then
  command-line options.
- **Rationale**: Reuses the single config description (Principle II) with little new code.
- **Alternatives considered**: Choosing the device automatically from the startup log. Rejected:
  silently changing write addresses is risky, and there is no log with `--no-fetch`. The log is used
  only to refuse a mismatch (FR-010).

## R7. Failing clearly

- **Decision**: `--console-timeout`, default 60 seconds, counted from the power-on message or the end
  of `--reset-cmd`. Report one of three causes: nothing received; no known prompt; or the operating
  system started (`Starting kernel` seen), which fails at once.
- **Rationale**: FR-004 and FR-005. The third case is what LOG shows, and has a different remedy.
- **Also**: `--no-fetch` sends Ctrl-C and waits up to 5 seconds for a prompt. A newline is unsafe: on
  an empty line U-Boot repeats the last command (SDK `common/main.c:479`), such as a transfer. This stops HiBurn
  hanging, or sending commands to the Android shell.

## R8. Reading the prompt reliably

- **Decision**: Join partial reads into a line before matching, and drop leading null bytes. Match
  only at the start of a line. After a match, stop sending Ctrl-C and read until the line is quiet.
- **Rationale**: The prompt has no newline, so a short read timeout can split it. Extra Ctrl-Cs produce
  extra prompts that would otherwise be mistaken for the next command's reply.

## R9. Kernel boot settings

- **Decision**: Move the camera-only `mtdparts=hi_sfc:512k(boot)` into the camera profile; the
  Hi3798MV100 profile has none. The console stays `ttyAMA0,115200`.
- **Rationale**: Confirmed: LOG's kernel command line uses that console, and storage is eMMC.
- **Limit**: WIKI says that with Secure Boot enabled only Android boot images are accepted. This box's
  state is unknown. LOG shows it booting a legacy image, which is encouraging.

## Hardware results

**2026-12-23, H1, first power cycle: passed.** `printenv` returned all variables. This confirms:

- The prompt is `fastboot# ` (R1). Each extra Ctrl-C prints `<INTERRUPT>` and a new prompt.
- Ctrl-C stops startup (R2). The box has `bootdelay=0`, so the Ctrl-C must already be waiting.
- `bootcmd` loads the kernel at `0x1FFBFC0`, just below `0x02000000`, consistent with R4.

**2026-12-23, H2: passed.** `getinfo ddrfree` printed `DDR free region baseaddr:0x1000000 size:0x3F000000`,
which confirms the start of the write window (R4).

**2026-12-23, H3: passed, number of repeats not recorded (5 needed for SC-003).** `ping` reported the host
alive over the box's "up" port (PHY 1). The user reported that the 10 MB upload and download worked as
expected.

PC setup problems met on the way, both outside HiBurn:

- The box drops the link between commands, so NetworkManager removed the PC's address. The port has to
  be unmanaged, with a fixed address.
- `tftpd-hpa` was already using port 69 and has to be stopped.

HiBurn gaps found this way, now fixed with tests:

- If the TFTP server couldn't start, HiBurn printed a thread traceback and still sent `tftp` to the box.
- With `--no-fetch` while Android was running, the error wrongly suggested `--prompt`.

**H3 repeated with the code of commit `2f1b5c8`: passed, 5 of 5 (SC-003, T059).** The user reported that
the 10 MB upload and download returned `identical` 5 times. It also shows that the box confirms uploads
with the `Bytes transferred` message HiBurn now requires.

**H4.2: passed.** The user reported that the upload to `0x00C00000` was refused.

**H5: not run.** No `boot` was tried on the box. FR-011 and Story 4 are covered only by automated
tests, and the `signature_check` question below stays open.

**H6: passed.** The user reported that Android starts normally after `printenv`, `ping`, `upload` and
`download` had been used. SC-004 is met for these actions; `boot` was not tried.

New facts for later stories:

- Story 3: the box's own network defaults are `192.168.1.10` and server `192.168.1.1`. HiBurn sets its
  own values in RAM only. `phy_addr=2,1` lists two network ports; H3 must show which one works.
- Story 4: the box has `verify=n` and a `signature_check` variable naming `recovery` and `kernel`. Its
  effect on kernels booted from memory is unknown, so R9's Secure Boot question stays open.

## Still to confirm on the box

| Item | Settled by | If it differs |
|------|------------|---------------|
| Ctrl-C stops startup (**1 of 10 cycles passed**) | H1 | See the fallback in quickstart.md; Stories 1, 3 and 4 are blocked |

None of these changes the design, so planning can proceed.
