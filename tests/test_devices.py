"""Device profiles and safe memory access (spec 002: Stories 3 and 4). Written test-first (Constitution IV)."""
import argparse
import json
from pathlib import Path

import pytest

import hiburn_app
from hiburn import config, devices, utils
from hiburn.u_boot_client import CTRL_C, UBootClient
from fakes import FakeConsole, FakeBox, small_box
from test_console import ANSWER, ENV, INTERRUPTED, UNTIL_AUTOBOOT, _run_cli

BOX = ("--device", "hi3798mv100")
WINDOW_START, WINDOW_END = 0x01000000, 0x3E000000


@pytest.fixture
def tftp(monkeypatch):
    """Replaces the TFTP server; records its starts and creates the 4 KiB file a device would send."""
    starts = []

    class FakeTftp:
        def __init__(self, root_dir, **kwargs):
            starts.append(kwargs)
            (Path(root_dir) / "0").write_bytes(b"d" * 0x1000)

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

    monkeypatch.setattr(utils, "TftpContext", FakeTftp)
    return starts


@pytest.fixture
def image(tmp_path):
    path = tmp_path / "image.bin"
    path.write_bytes(b"x" * 0x1000)
    return str(path)


def _config(*argv, device):
    parser = argparse.ArgumentParser()
    config.add_arguments_from_config_desc(parser, hiburn_app.DEFAULT_CONFIG_DESC)
    return config.get_config_from_args(parser.parse_args(argv), hiburn_app.DEFAULT_CONFIG_DESC,
                                       devices.DEVICES[device]["config"])


def _commands(console):
    return [data.decode().strip() for data in console.written() if data != CTRL_C]


# What U-Boot prints after receiving the `image` fixture.
RECEIVED = b"Downloading: *\x08####\r\ndone\r\nBytes transferred = 4096 (1000 hex)\r\n"


def _console(**replies):
    return FakeConsole(replies={"*": RECEIVED, **replies}, on_ctrl_c=ANSWER)


# --- profiles ---------------------------------------------------------------------

def test_camera_profile_matches_data_model():
    assert _config(device="camera") == {
        "net": {"device_ip": "192.168.10.101", "host_ip_mask": "192.168.10.2/24"},
        "mem": {"start_addr": 0x80000000, "alignment": 64 << 10, "linux_size": 256 << 20,
                "uboot_size": 512 << 10},
        "linux_console": "ttyAMA0,115200",
    }
    camera = devices.DEVICES["camera"]
    assert camera["write_window"] is None and camera["chip_pattern"] is None
    assert camera["mtdparts"] == "hi_sfc:512k(boot)" and camera["has_spi_flash"] is True


def test_box_profile_matches_data_model():
    assert _config(device="hi3798mv100")["mem"] == {
        "start_addr": 0, "alignment": 64 << 10, "linux_size": 512 << 20, "uboot_size": 512 << 10}
    assert _config(device="hi3798mv100")["linux_console"] == "ttyAMA0,115200"
    box = devices.DEVICES["hi3798mv100"]
    assert box["write_window"] == (WINDOW_START, WINDOW_END)
    assert box["mtdparts"] is None and box["has_spi_flash"] is False


def test_config_precedence(tmp_path):
    """defaults < profile < config file < command line"""
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"mem": {"linux_size": "128M", "alignment": "128K"}}))
    result = _config("--config", str(path), "--mem-alignment", "1M", device="hi3798mv100")
    assert result["mem"] == {"start_addr": 0, "linux_size": 128 << 20, "alignment": 1 << 20,
                             "uboot_size": 512 << 10}


# --- write window -----------------------------------------------------------------

@pytest.mark.parametrize("start,size", [
    (WINDOW_START, 1), (WINDOW_END - 0x1000, 0x1000), (WINDOW_START, WINDOW_END - WINDOW_START)])
def test_writes_inside_the_window_are_accepted(start, size):
    devices.check_writes("hi3798mv100", [("image", start, size)])


@pytest.mark.parametrize("start,size", [
    (WINDOW_START - 1, 1), (WINDOW_START - 1, 0x1000), (WINDOW_END - 0x1000, 0x1001),
    (0x00C00000, 0x1000), (0x80000000, 1)])
def test_writes_outside_the_window_are_refused(start, size):
    with pytest.raises(utils.HiburnError) as error:
        devices.check_writes("hi3798mv100", [("image", start, size)])
    for text in ("image", "{:#010x}".format(start), "0x01000000", "0x3e000000"):
        assert text in str(error.value)


@pytest.mark.parametrize("start", [0x02000001, 0x02000004, 0x02000020])
def test_misaligned_writes_are_refused(start):
    """Constitution I. 64 bytes is the CPU's cache line."""
    with pytest.raises(utils.HiburnError, match="multiple of 64") as error:
        devices.check_writes("hi3798mv100", [("image", start, 1)])
    assert "{:#010x}".format(start) in str(error.value)


def test_address_used_by_the_box_itself_is_accepted():
    """Its own `bootcmd` loads the kernel here: a uImage header is 64 bytes."""
    devices.check_writes("hi3798mv100", [("image", 0x01FFBFC0, 0x1000)])


def test_overlapping_writes_are_refused():
    adjacent = [("kernel", 0x02000000, 0x1000), ("rootfs", 0x02001000, 0x1000)]
    devices.check_writes("hi3798mv100", adjacent)
    for ranges in ([("kernel", 0x02000000, 0x1001), adjacent[1]],
                   [adjacent[1], ("kernel", 0x02000000, 0x1001)]):
        with pytest.raises(utils.HiburnError, match="overlap"):
            devices.check_writes("hi3798mv100", ranges)


def test_camera_writes_are_not_checked():
    """FR-014."""
    devices.check_writes("camera", [("misaligned", 0x82000001, 1)])
    devices.check_writes("camera", [("a", 0, 0x1000), ("b", 0, 0x1000)])


# --- upload and download ----------------------------------------------------------

@pytest.mark.parametrize("extra", [(), ("--mem-start_addr", "0x0", "--mem-uboot_size", "1")])
def test_refused_upload_touches_nothing(monkeypatch, capsys, tftp, image, extra):
    """FR-009. It is refused before the user is asked to power cycle."""
    monkeypatch.setattr(hiburn_app, "reset_power", lambda cmd: pytest.fail("asked to power cycle"))
    console = _console()
    with pytest.raises(SystemExit) as error:
        _run_cli(monkeypatch, console, *BOX, *extra, "upload", "--src", image, "--addr", "0xC00000")
    assert error.value.code == 1
    assert "0x00c00000" in capsys.readouterr().err
    assert console.writes == [] and tftp == []


def test_box_upload_inside_the_window(monkeypatch, tftp, image):
    console = _console()
    _run_cli(monkeypatch, console, *BOX, "--no-fetch", "upload", "--src", image, "--addr", "0x2000000")
    assert _commands(console)[-1].startswith("tftp 0x2000000 ")
    assert len(tftp) == 1


def test_box_download_may_read_outside_the_window(monkeypatch, tftp, tmp_path):
    console, dst = _console(), tmp_path / "dump"
    _run_cli(monkeypatch, console, *BOX, "--no-fetch", "download", "--dst", str(dst),
             "--addr", "0xC00000", "--size", "4K")
    assert dst.read_bytes() == b"d" * 0x1000


def test_camera_upload_commands_unchanged(monkeypatch, tftp, image):
    """FR-014 (characterization: passes before the change too)."""
    console = _console()
    _run_cli(monkeypatch, console, "--no-fetch", "upload", "--src", image, "--addr", "0x82000000")
    commands = _commands(console)
    assert commands[:3] == ["setenv ipaddr 192.168.10.101", "setenv serverip 192.168.10.2",
                            "setenv netmask 255.255.255.0"]
    assert commands[3].startswith("tftp 0x82000000 ") and len(commands) == 4


# --- wrong device selected --------------------------------------------------------

def _box_startup(**replies):
    return FakeConsole([UNTIL_AUTOBOOT, INTERRUPTED], replies={"*": RECEIVED, **replies})


@pytest.mark.parametrize("action", ["upload", "boot"])
def test_box_with_camera_defaults_refuses_writes(monkeypatch, capsys, tftp, image, action):
    """FR-010."""
    options = {"upload": ["--src", image, "--addr", "0x82000000"],
               "boot": ["--uimage", image, "--rootfs", image, "--no-wait"]}[action]
    console = _box_startup()
    with pytest.raises(SystemExit) as error:
        _run_cli(monkeypatch, console, "--reset-cmd", "true", action, *options)
    assert error.value.code == 1
    assert "--device hi3798mv100" in capsys.readouterr().err
    assert _commands(console) == [] and tftp == []


def test_box_with_camera_defaults_allows_harmless_actions(monkeypatch, capsys, tftp, tmp_path):
    for options in (["printenv"], ["ping"],
                    ["download", "--dst", str(tmp_path / "d"), "--addr", "0", "--size", "4K"]):
        console = _box_startup(printenv=ENV, **{"ping 192.168.10.2": b"host 192.168.10.2 is alive\r\n"})
        _run_cli(monkeypatch, console, "--reset-cmd", "true", *options)
    assert "Network is fine" in capsys.readouterr().out


def test_box_upload_accepted_when_device_matches_startup_log(monkeypatch, tftp, image):
    console = _box_startup()
    _run_cli(monkeypatch, console, *BOX, "--reset-cmd", "true",
             "upload", "--src", image, "--addr", "0x2000000")
    assert len(tftp) == 1


# --- unsupported actions and commands ---------------------------------------------

@pytest.mark.parametrize("options,reason", [
    (["download_sf", "--probe", "0", "--size", "1K"], "eMMC"), (["upload_y"], "not supported")])
def test_box_refuses_unsupported_actions(monkeypatch, capsys, tftp, options, reason):
    """FR-013."""
    console = _console()
    with pytest.raises(SystemExit) as error:
        _run_cli(monkeypatch, console, *BOX, "--no-fetch", *options)
    assert error.value.code == 1
    assert reason in capsys.readouterr().err
    assert console.writes == []


@pytest.mark.parametrize("call", [
    lambda client: client.ping("192.168.10.2"), lambda client: client.setenv(a="b"),
    lambda client: client.tftp(0x2000000, "f"), lambda client: client.loady(0x2000000, b"data"),
    lambda client: client.bootm(0x2000000)], ids=["ping", "setenv", "tftp", "loady", "bootm"])
def test_unknown_command_is_an_error(call, request):
    name = request.node.callspec.id
    console = FakeConsole(replies={
        "*": "Unknown command '{}' - try 'help'\r\n".format(name).encode()})
    with pytest.raises(utils.HiburnError, match=name):
        call(UBootClient(console, clock=console.clock))


def test_help_explains_device(monkeypatch, capsys):
    with pytest.raises(SystemExit):
        _run_cli(monkeypatch, FakeConsole(), "--help")
    text = "".join(capsys.readouterr().out.split())  # argparse may wrap anywhere, even inside options
    assert "--device" in text and "hi3798mv100" in text and "default:camera" in text
    assert "with--no-fetch" in text


# --- Story 4: boot ----------------------------------------------------------------

IP_ARG = "ip=192.168.10.101:192.168.10.2:192.168.10.2:255.255.255.0:camera1::off:192.168.10.2:: "


def _boot(monkeypatch, image, *options, device=()):
    console = _console()
    _run_cli(monkeypatch, console, *device, "--no-fetch", "boot", "--uimage", image, "--rootfs", image,
             *options)
    return _commands(console)


def test_camera_boot_unchanged(monkeypatch, tftp, image):
    """FR-014 (characterization, written before `boot` was changed)."""
    commands = _boot(monkeypatch, image)
    assert [c.split()[1] for c in commands if c.startswith("tftp")] == ["0x8ffe0000", "0x8fff0000"]
    assert commands[-2:] == [
        "setenv bootargs mem=268435456 console=ttyAMA0,115200 " + IP_ARG +
        "mtdparts=hi_sfc:512k(boot) root=/dev/ram0 ro initrd=0x8fff0000,4096",
        "bootm 0x8ffe0000"]


def test_box_boot(monkeypatch, tftp, image):
    """FR-011: the box's own memory and console, and no camera flash layout."""
    commands = _boot(monkeypatch, image, device=BOX)
    assert [c.split()[1] for c in commands if c.startswith("tftp")] == ["0x1ffe0000", "0x1fff0000"]
    assert commands[-2:] == [
        "setenv bootargs mem=536870912 console=ttyAMA0,115200 " + IP_ARG +
        "root=/dev/ram0 ro initrd=0x1fff0000,4096",
        "bootm 0x1ffe0000"]


def test_box_boot_at_a_chosen_address(monkeypatch, tftp, image):
    commands = _boot(monkeypatch, image, "--upload-addr", "0x01000000", device=BOX)
    assert [c.split()[1] for c in commands if c.startswith("tftp")] == ["0x1000000", "0x1010000"]


@pytest.mark.parametrize("transfer", [(), ("--ymodem",)], ids=["tftp", "ymodem"])
@pytest.mark.parametrize("options", [
    ("--upload-addr", "0x00C00000"),
    ("--upload-addr", "0x3DFF0000"),
    ("--upload-addr", "0x82000000"),
    ("--initrd-size", "500M"),
    ("--upload-addr", "0x3D000000", "--initrd-size", "16M"),
], ids=["over-u-boot", "rootfs-past-end", "camera-address", "too-big", "initrd-past-end"])
def test_box_boot_refuses_unsafe_places(monkeypatch, capsys, tftp, image, options, transfer):
    """FR-009: refused before asking for a power cycle, nothing sent."""
    monkeypatch.setattr(hiburn_app, "reset_power", lambda cmd: pytest.fail("asked to power cycle"))
    console = _console()
    with pytest.raises(SystemExit) as error:
        _run_cli(monkeypatch, console, *BOX, "boot", "--uimage", image, "--rootfs", image,
                 *options, *transfer)
    assert error.value.code == 1
    assert "Refused to write" in capsys.readouterr().err
    assert console.writes == [] and tftp == []


def test_box_boot_checks_the_file_even_if_initrd_size_is_smaller(monkeypatch, capsys, tftp, image, tmp_path):
    """The whole file is uploaded, whatever size the kernel is told: here it ends 1 byte too far."""
    rootfs = tmp_path / "rootfs.img"
    rootfs.write_bytes(b"x" * 0x10001)
    console = _console()
    with pytest.raises(SystemExit) as error:
        _run_cli(monkeypatch, console, *BOX, "--no-fetch", "boot", "--uimage", image,
                 "--rootfs", str(rootfs), "--upload-addr", "0x3DFE0000", "--initrd-size", "1")
    assert error.value.code == 1
    assert "rootfs.img (65537 bytes) at 0x3dff0000" in capsys.readouterr().err
    assert console.writes == []


# --- persistent storage is never written ------------------------------------------

BOX_ACTIONS = {
    "printenv": [],
    "ping": [],
    "download": ["--dst", "{tmp}/dump", "--addr", "0x2000000", "--size", "4K"],
    "upload": ["--src", "{image}", "--addr", "0x2000000"],
    "boot": ["--uimage", "{image}", "--rootfs", "{image}"],
    "boot --ymodem": ["--uimage", "{image}", "--rootfs", "{image}", "--ymodem"],
    "partitions": [],
    "backup": ["--dir", "{tmp}/backup"],
}
RAM_COMMANDS = {"printenv", "setenv", "ping", "tftp", "loady", "bootm"}
ALLOWED_COMMANDS = {  # RAM_COMMANDS for all others
    "partitions": {"printenv", "mmcinfo"},
    "backup": {"printenv", "mmcinfo", "setenv", "mmc read", "crc32", "tftp"},
}


@pytest.mark.parametrize("name", BOX_ACTIONS)
def test_box_actions_send_only_ram_commands(monkeypatch, tftp, image, tmp_path, name):
    """FR-012. An allow-list, so `saveenv`, `mmc`, `nand`, `otp...` and anything new must fail here."""
    monkeypatch.setattr("hiburn.ymodem.YModem.transmit", lambda *args, **kwargs: None)
    ready = b"## Ready for binary (ymodem) download\r\n"
    console = _console(**{"ping 192.168.10.2": b"host 192.168.10.2 is alive\r\n",
                          "loady 0x1ffe0000": ready, "loady 0x1fff0000": ready})
    if name in ALLOWED_COMMANDS:
        console = small_box()
        monkeypatch.setattr(utils, "TftpContext", console.tftp_server())
    options = [option.format(tmp=tmp_path, image=image) for option in BOX_ACTIONS[name]]
    _run_cli(monkeypatch, console, *BOX, "--no-fetch", name.split()[0], *options)

    sent = [FakeBox._name(line) for line in _commands(console)]
    # a third argument would make crc32 write to memory
    assert all(len(line.split()) == 3 for line in _commands(console) if line.startswith("crc32"))
    assert sent, "the action did nothing"
    assert set(sent) <= ALLOWED_COMMANDS.get(name, RAM_COMMANDS)
    assert not any(";" in line for line in _commands(console)), "a second command could hide after ';'"


def test_every_box_action_is_covered_above(capsys, monkeypatch):
    with pytest.raises(SystemExit):
        _run_cli(monkeypatch, FakeConsole(), "--help")
    listed = capsys.readouterr().out.split("Action:")[1].split("{")[1].split("}")[0].split(",")
    refused = {"download_sf", "upload_y"}  # test_box_refuses_unsupported_actions
    offline = {"verify_backup"}  # test_verify_backup_works_without_the_box
    assert set(listed) == {name.split()[0] for name in BOX_ACTIONS} | refused | offline


# --- listing partitions (spec 003, Story 1) ---------------------------------------

def test_partitions_lists_the_box(monkeypatch, capsys):
    """SC-001."""
    _run_cli(monkeypatch, FakeBox(), *BOX, "--no-fetch", "partitions")
    rows = {line.split()[0]: line.split(maxsplit=5) for line in capsys.readouterr().out.splitlines()}
    assert len(rows) == 23, "a heading and 22 partitions"
    assert rows["kernel"] == ["kernel", "150", "MiB", "40", "MiB"]
    assert rows["sdcard"][:5] == ["sdcard", "3048", "MiB", "4408", "MiB"]
    protected = {name for name, row in rows.items() if "never written" in " ".join(row[5:])}
    assert protected == {"fastboot", "bootargs", "deviceinfo", "private"}
    left_out = {name for name, row in rows.items() if "not in default backup" in " ".join(row[5:])}
    assert left_out == {"userdata", "cache", "sdcard"}


def test_partitions_refused_for_camera_before_connecting(monkeypatch, capsys):
    """FR-019."""
    console = FakeBox()
    with pytest.raises(SystemExit) as error:
        _run_cli(monkeypatch, console, "partitions")
    message = capsys.readouterr().err
    assert error.value.code == 1 and "partitions" in message and "camera" in message
    assert console.writes == []


def test_partitions_reports_bad_layout(monkeypatch, capsys):
    """FR-002."""
    with pytest.raises(SystemExit) as error:
        _run_cli(monkeypatch, FakeBox(layout=None), *BOX, "--no-fetch", "partitions")
    assert error.value.code == 1
    assert "blkdevparts" in capsys.readouterr().err
