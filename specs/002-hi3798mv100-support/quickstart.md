# Quickstart: Validating Hi3798MV100 Support

See [contracts/cli.md](./contracts/cli.md) for options and messages.

## Without hardware

```console
make test
```

Expected: all tests pass, including replays of the Hi3798MV100 startup log.

## On the box

Record results in the pull request. If your user is not in `dialout`, replace `uv run hiburn` with
`sudo .venv/bin/hiburn`. Close picocom first.

### H1. Reach the console (Story 1)

This can be tried **before any code is written**, using the current version:

```console
sudo .venv/bin/hiburn -v --serial /dev/ttyUSB0:115200 printenv 2>&1 | tee hiburn-debug.txt
```

- Log settles on `fastboot# `: interruption works and only the prompt is missing. Press Ctrl-C.
- Log reaches `Starting kernel`: Ctrl-C was missed. Retry after the faster sending is implemented.

After implementation, 10 power cycles in a row must each print the variables within 30 seconds:

```console
uv run hiburn --serial /dev/ttyUSB0:115200 printenv
```

**Fallback if startup is never interrupted**: read the saved bootloader variables from the Android
root shell. This only reads. Look for `bootdelay`, and remove the MAC before sharing.

```console
dd if=/dev/block/mmcblk0p2 bs=1024 count=4
```

### H2. Confirm free memory (before any upload)

At the `fastboot#` prompt in picocom, run `getinfo ddrfree`. Expected: base `0x1000000`. If it is
higher, stop and correct the profile.

### H3. Network and transfers (Story 3)

Connect Ethernet and give the PC's interface `192.168.10.2/24`. TFTP uses port 69, so this needs root.

```console
head -c 10M /dev/urandom > /tmp/t.bin
H="sudo .venv/bin/hiburn --device hi3798mv100 --serial /dev/ttyUSB0:115200"
$H ping
$H --no-fetch upload --src /tmp/t.bin --addr 0x02000000
$H --no-fetch download --dst /tmp/t.out --addr 0x02000000 --size 10M
cmp /tmp/t.bin /tmp/t.out && echo identical
```

Expected: `Network is fine`, then `identical`, 5 times out of 5.

### H4. Failures (Story 2)

1. Disconnect the adapter's receive wire and run `printenv`: "nothing received" after 60 seconds.
2. `$H --no-fetch upload --src /tmp/t.bin --addr 0x00C00000`: refused, nothing sent.

### H5. Boot (Story 4, needs compatible images)

```console
$H boot --uimage uImage --rootfs rootfs.img
```

Expected: kernel output on the console.

### H6. Android is untouched

Power cycle without HiBurn. Expected: Android starts normally.
