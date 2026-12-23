"""Failed and stuck commands (spec 002: FR-016, FR-017). Written test-first (Constitution IV)."""
import pytest

from hiburn import utils
from hiburn.u_boot_client import CTRL_C, UBootClient
from fakes import FakeConsole
from test_console import ANSWER, PROMPT, _run_cli
from test_devices import RECEIVED, _commands, image, tftp  # noqa: F401 (fixtures)

BOX = ("--device", "hi3798mv100", "--no-fetch")


def _fails(monkeypatch, capsys, console, *args):
    with pytest.raises(SystemExit) as error:
        _run_cli(monkeypatch, console, *args)
    message = capsys.readouterr().err
    assert error.value.code == 1 and "Traceback" not in message
    return message


# --- FR-016: a failed transfer is an error ----------------------------------------

@pytest.mark.parametrize("reply", [
    b"", b"Downloading: *\x08###\r\nAbort\r\n", b"*** ERROR: No ethernet found.\r\n",
    b"Downloading: *\x08#\r\ndone\r\nBytes transferred = 4095 (fff hex)\r\n",
], ids=["silent", "aborted", "no-ethernet", "short"])
def test_failed_upload_is_an_error(monkeypatch, capsys, tftp, image, reply):  # noqa: F811
    console = FakeConsole(replies={"*": b""}, on_ctrl_c=ANSWER)
    original = console.write

    def write(data):
        console.replies["*"] = reply if data.startswith(b"tftp") else b""
        original(data)
    console.write = write
    message = _fails(monkeypatch, capsys, console, *BOX, "upload", "--src", image, "--addr", "0x2000000")
    assert image in message and "4096 bytes" in message


def test_failed_upload_stops_boot(monkeypatch, capsys, tftp, image):  # noqa: F811
    console = FakeConsole(replies={"*": b""}, on_ctrl_c=ANSWER)
    _fails(monkeypatch, capsys, console, *BOX, "boot", "--uimage", image, "--rootfs", image)
    assert not any(line.startswith(("bootm", "setenv bootargs")) for line in _commands(console))


def test_failed_upload_on_camera_is_an_error_too(monkeypatch, capsys, tftp, image):  # noqa: F811
    console = FakeConsole(replies={"*": b""}, on_ctrl_c=ANSWER)
    _fails(monkeypatch, capsys, console, "--no-fetch", "upload", "--src", image, "--addr", "0x82000000")


@pytest.mark.parametrize("size", ["8K", "1K"])
def test_download_of_wrong_size_is_an_error(monkeypatch, capsys, tftp, tmp_path, size):  # noqa: F811
    """The fake device always sends 4 KiB."""
    dst = tmp_path / "dump"
    message = _fails(monkeypatch, capsys, FakeConsole(replies={"*": b""}, on_ctrl_c=ANSWER),
                     *BOX, "download", "--dst", str(dst), "--addr", "0x2000000", "--size", size)
    assert "4096" in message
    assert not dst.exists(), "an incomplete dump must not look like a good one"


def test_download_without_a_file_is_an_error(monkeypatch, capsys, tftp, tmp_path):  # noqa: F811
    from pathlib import Path
    monkeypatch.setattr(Path, "write_bytes", lambda *args: None)
    _fails(monkeypatch, capsys, FakeConsole(replies={"*": b""}, on_ctrl_c=ANSWER),
           *BOX, "download", "--dst", str(tmp_path / "dump"), "--addr", "0x2000000", "--size", "4K")


# --- FR-017: no command waits forever ---------------------------------------------

def _client(script):
    console = FakeConsole(script, max_time=2000)
    return console, UBootClient(console, clock=console.clock)


@pytest.mark.parametrize("call,command", [
    (lambda c: c.ping("192.168.10.2"), "ping 192.168.10.2"), (lambda c: c.printenv(), "printenv"),
    (lambda c: c.setenv(a="b"), "setenv a b")], ids=["ping", "printenv", "setenv"])
@pytest.mark.parametrize("rest", [
    [], [b"ARP Retry count exceeded; starting again\r\n", 5.0] * 300], ids=["silence", "endless-retries"])
def test_stuck_command_is_stopped(call, command, rest):
    """The second case is what the box did while the computer had no address."""
    console, client = _client([command.encode() + b"\r\n", *rest])
    with pytest.raises(utils.HiburnError) as error:
        call(client)
    assert 60 <= console.now <= 66
    assert command in str(error.value)
    assert ("starting again" in str(error.value)) == bool(rest)
    assert console.written()[-1] == CTRL_C, "leave the device at its prompt"


def test_transfer_with_progress_may_take_long():
    console, client = _client([b"tftp 0x2000000 f\r\n"] + [b"#", 10.0] * 60 + [b"\r\ndone\r\n", PROMPT])
    client.tftp(0x2000000, "f")
    assert console.now > 600


@pytest.mark.parametrize("rest", [
    [], [b"T ", 5.0] * 300, [b"\r\nRetry count exceeded; starting again\r\n", 5.0] * 300],
    ids=["silence", "timeouts", "endless-retries"])
def test_transfer_without_progress_is_stopped(rest):
    console, client = _client([b"tftp 0x2000000 f\r\n", b"Downloading: *\x08##", 1.0, *rest])
    with pytest.raises(utils.HiburnError, match="tftp"):
        client.tftp(0x2000000, "f")
    assert 60 <= console.now <= 70
    assert console.written()[-1] == CTRL_C


def test_tftp_error_is_reported_at_once():
    """U-Boot itself would start again forever."""
    console, client = _client([b"tftp 0x2000000 f\r\n", b"TFTP error: 'File not found' (1)\r\n"])
    with pytest.raises(utils.HiburnError, match="File not found"):
        client.tftp(0x2000000, "f")
    assert console.now < 5 and console.written()[-1] == CTRL_C


def test_prompt_split_between_reads_ends_the_reply():
    console, client = _client([b"printenv\r\n", b"a=1\r\nfast", b"boot# "])
    assert client.printenv() == ["a=1"]
