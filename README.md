<p align="center">
 <img src="https://raw.githubusercontent.com/OpenHisiIpCam/hiburn/master/images/hiburn200.png" alt="hiburn">
</p>

<h3 align="center">HiBurn</h3>

---

<p align="center">Deploy automation tool for HiSilicon`s ip camera modules</p>
<p align="center"><em>Part of OpenHisiIpCam project</em></p>

## :pencil: Table of Contents
- [About](#about)
- [Installation](#installation)
- [Usage](#usage)
- [Hi3798MV100 set-top boxes](#hi3798mv100)
- [Development](#development)
- [Releasing](#releasing)

## :eyeglasses: About
To deploy custom firmware (Kernel & RootFS images) onto a HiSilicon camera you usually need to do a number of actions: reset the camera's power, "catch" U-Boot console, configure network, launch TFTP server etc. It becomes especially irritating when you do it over and over again.
The tool is intended to automate this routine. All you need is to launch **hiburn**, reset camera's power and press Enter. We believe it may save your time and nerves =)

## :cd: Installation <a name="installation"></a>

HiBurn needs Python 3.14+ and is managed with [uv](https://docs.astral.sh/uv/getting-started/installation/).
uv downloads a matching Python automatically if you don't have one, and nothing needs `sudo`.

**From PyPI** (no checkout needed):
```console
foo@bar:~$ uv tool install hiburn      # installs the `hiburn` command
foo@bar:~$ uvx hiburn --help           # or run it once without installing
```
`pipx install hiburn` or `pip install hiburn` work too.

**From source:**
```console
foo@bar:~$ git clone https://github.com/OpenHisiIpCam/hiburn.git && cd hiburn
foo@bar:~/hiburn$ uv sync              # or: make install (fails if uv.lock is out of date)
foo@bar:~/hiburn$ uv run hiburn --help # ./hiburn_app.py works too, via `uv run ./hiburn_app.py`
```
Dependencies (pyserial, tftpy, and `standard-telnetlib` for serial-over-telnet on Python 3.13+)
are pinned in `uv.lock`, so every install gets the same versions.
For a runtime-only environment without the test tools, use `uv sync --no-dev`.

**Running as root (TFTP on port 69):** U-Boot talks to the default TFTP port, which needs root.
Call the environment's binary directly, so root doesn't need uv:
```console
foo@bar:~/hiburn$ sudo .venv/bin/hiburn --serial /dev/ttyCAM1:115200 boot --uimage uImage --rootfs rootfs.squashfs
```

**Without root:** `printenv`, `ping` and `boot --ymodem` only need the serial port. Join the group that
owns it, then log out and back in:
```console
foo@bar:~$ sudo usermod -aG dialout $USER
```

## :hammer: Usage <a name="usage"></a>

The actual description of capabilities and options you may get via `hiburn --help` (or `./hiburn_app.py --help`):

```console
foo@bar:~/hiburn$ ./hiburn_app.py --help
usage: hiburn_app.py [-h] [--verbose] (--serial V | --serial-over-telnet V) [--no-fetch]
                     [--reset-cmd RESET_CMD] [--prompt TEXT] [--console-timeout SECONDS]
                     [--device {camera,hi3798mv100}] [--config PATH] [--net-device_ip V]
                     [--net-host_ip_mask V] [--mem-start_addr V] [--mem-alignment V]
                     [--mem-linux_size V] [--mem-uboot_size V] [--linux_console V]
                     {printenv,ping,download,download_sf,upload,upload_y,boot} ...

options:
  -h, --help            show this help message and exit
  --verbose, -v         Print debug output
  --serial V            Serial port 'port[:baudrate[:DPS]]'
  --serial-over-telnet V
                        Serial-over-telnet endpoint '[host:]port'
  --no-fetch, -n        Assume U-Boot's console is already fetched
  --reset-cmd RESET_CMD
                        Shell command to reset device's power
  --prompt TEXT         Extra U-Boot console prompt to recognise, may be repeated, default: built-
                        in prompts only
  --console-timeout SECONDS
                        Time limit for reaching U-Boot's console, default: 60
  --device {camera,hi3798mv100}
                        Target device, sets memory and boot defaults (the ones shown below are for
                        camera). Always name it with --no-fetch: the device can't be recognised
                        then, default: camera
  --config, -C PATH     Config path
  --net-device_ip V     Target IP address, default: 192.168.10.101
  --net-host_ip_mask V  Host IP address and mask's length, default: 192.168.10.2/24
  --mem-start_addr V    RAM start address, default: 0x80000000
  --mem-alignment V     RAM alignment for uploading, default: 64K
  --mem-linux_size V    Amount of RAM for Linux, default: 256M
  --mem-uboot_size V    , default: 512K
  --linux_console V     Linux load console, default: ttyAMA0,115200

Action:
  {printenv,ping,download,download_sf,upload,upload_y,boot}
    printenv            Print U-Boot environment variables
    ping                Configure network on device and ping host
    download            Download data from device's RAM via TFTP
    download_sf         Download data from device's SPI flasg via TFTP
    upload              Upload data to device's RAM via TFTP
    upload_y            Upload data to device's RAM via serial (ymodem)
    boot                Upload Kernel and RootFS images into device's RAM and boot it
```

### Examples

There is an example command to upload images into device's memory via TFTP and boot it  

```console
foo@bar:~/hiburn$ ./hiburn_app.py --serial /dev/ttyCAM1:115200 --net-device_ip 192.168.10.101 --net-host_ip_mask 192.168.10.2/24 --mem-start_addr 0x80000000 --mem-linux_size 256M boot --uimage /path/to/my/kernel/uImage --rootfs /path/yo/my/rootfs.squashfs`
```

### Notes
- Since U-Boot usually connects to default TFTP server's port (69) you will need to be a root (or find some workaround like `authbind`). Another option is ```--ymodem```-mode for uploading via serial port.
- Existing commands write into your device's RAM only; its flash stays pristine. So the device won't turn into a brick if something goes wrong - just reset it.

- HiBurn stops with an error and exit status 1 if it can't reach U-Boot's console within `--console-timeout` seconds. If the error shows your board's own prompt, pass it with `--prompt 'myboard #'`.
- With `--no-fetch` the device must already be at U-Boot's prompt, as it is after any action except `boot`.

*The tool is written on Python and it should be easy to check sources and fix/modify it for your needs :smirk:*

## :tv: Hi3798MV100 set-top boxes <a name="hi3798mv100"></a>

HiBurn also supports Hi3798MV100 boxes with 1 GB of RAM, eMMC and the vendor's *Fastboot 3.3.0*
(a U-Boot variant, not Android's fastboot). Pass `--device hi3798mv100`:

```console
foo@bar:~/hiburn$ uv run hiburn --serial /dev/ttyUSB0:115200 --device hi3798mv100 printenv
```

| Action | `camera` (default) | `hi3798mv100` |
|--------|--------------------|---------------|
| `printenv`, `ping`, `download` | yes | yes |
| `upload` | yes | yes, only to addresses from `0x01000000` up to `0x3e000000` |
| `boot` | yes | yes, same limits. **Not tested on a real box yet** |
| `download_sf` | yes | no, the box has no SPI flash |
| `upload_y` | unfinished | no |
| `partitions`, `backup`, `verify_backup` | no | yes, see [below](#backup) |

- Always pass `--device` together with `--no-fetch`. Without a startup log HiBurn can't notice that the
  wrong device is selected.
- HiBurn never writes to the box's eMMC, so a power cycle brings the original system back. A system
  you start with `boot` can still write to it.
- `boot` needs a kernel and root filesystem built for Hi3798MV100. HiBurn doesn't check the load
  address stored in the uImage; the box's own kernel uses `0x02000000`.

**Network setup for `ping`, `upload`, `download`, `boot` and `backup`.** Connect the box's Ethernet port to the
computer. The box drops the link between commands, which makes NetworkManager remove the address, so
take the port out of its control (replace `eth0` with your port from `ip -br link`):

```console
foo@bar:~$ sudo nmcli device set eth0 managed no
foo@bar:~$ sudo ip link set eth0 up
foo@bar:~$ sudo ip addr replace 192.168.10.2/24 dev eth0
```

If HiBurn says that port 69 is in use, stop the other TFTP server, for example with
`sudo systemctl stop tftpd-hpa`. To undo the network change:

```console
foo@bar:~$ sudo ip addr del 192.168.10.2/24 dev eth0
foo@bar:~$ sudo nmcli device set eth0 managed yes
```

### Backing up the eMMC <a name="backup"></a>

These actions only read from the eMMC. `partitions` lists what is on the box, `backup` saves partitions to a
folder, and `verify_backup` checks the files later, without the box:

```console
foo@bar:~/hiburn$ H=".venv/bin/python -B .venv/bin/hiburn --device hi3798mv100"
foo@bar:~/hiburn$ sudo $H --serial /dev/ttyUSB0:115200 partitions
foo@bar:~/hiburn$ sudo $H --serial /dev/ttyUSB0:115200 backup --dir ~/box-backup
foo@bar:~/hiburn$ $H verify_backup --dir ~/box-backup
```

- `backup` saves everything except `userdata`, `cache` and `sdcard`, about 1.4 GB. **Your apps, settings and
  personal files are not included.** Name partitions to save only those: `--partition kernel --partition logo`.
- Every piece is compared with the box's memory by checksum. If something fails, run the same command
  again: partitions that are already saved are kept.
- Files belong to you and are readable only by you. **Keep the backup private**: it contains data that
  identifies the box, such as its MAC address, and may contain personal data.
- `python -B` stops `sudo` from leaving cache folders that belong to root in the project.

## :wrench: Development <a name="development"></a>

Routine tasks are `make` targets that wrap uv. Run `make` to list them:

| Target | What it does |
|--------|--------------|
| `make install` | Create/update `.venv/` from `uv.lock` (fails if the lock is stale) |
| `make test` | Run the full test suite (`make run-tests` is an alias) |
| `make build` | Build the sdist and wheel into a clean `dist/` |
| `make check-dist` | `twine check --strict`, then run `hiburn --help` from the built wheel in a clean env |
| `make publish-test` | Upload to TestPyPI (needs `TEST_PYPI_TOKEN`) |
| `make publish` | Prints how to release. Real PyPI uploads happen only from CI |
| `make check-tag TAG=vX.Y.Z` | Check a release tag matches the package version |
| `make clean` | Remove build outputs and caches |

Tests are hardware-independent and run in CI on every pull request. The project follows a
test-first workflow: write a failing test, then make it pass.

## :rocket: Releasing <a name="releasing"></a>

The version lives only in `pyproject.toml`.

1. Bump it: `uv version --bump patch` (or `minor`/`major`), run `uv lock`, and commit.
2. Optional dry run: `export TEST_PYPI_TOKEN=…` then `make publish-test`, and check
   `uvx --index-url https://test.pypi.org/simple/ --extra-index-url https://pypi.org/simple/ hiburn --help`.
3. Tag and push: `git tag vX.Y.Z && git push origin vX.Y.Z`. The *Release* workflow checks that
   the tag matches the version, runs the tests and `check-dist`, and publishes to PyPI through
   trusted publishing. No API token is stored anywhere.

Never commit PyPI tokens or a `.pypirc`.

**PyPI name:** the `hiburn` name is used by agreement with the upstream
[OpenHisiIpCam/hiburn](https://github.com/OpenHisiIpCam/hiburn) maintainers.
Agreement: *TODO: link the upstream issue/PR before the first PyPI release.*
