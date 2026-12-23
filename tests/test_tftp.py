"""TFTP server start (spec 002: gaps found on hardware). Written test-first (Constitution IV)."""
import errno
import socket

import pytest

from hiburn import utils
from fakes import FakeConsole
from test_console import ANSWER, _run_cli


def _free_port():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def test_server_is_listening_once_entered(tmp_path):
    """The device is told to connect right after this, so the port must be open already."""
    port = _free_port()
    with utils.TftpContext(str(tmp_path), "127.0.0.1", port) as context:
        assert context.server.is_running.is_set()
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock, pytest.raises(OSError):
            sock.bind(("127.0.0.1", port))
    assert not context.thread.is_alive()


def test_port_in_use(tmp_path):
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as other:
        other.bind(("0.0.0.0", 0))
        port = other.getsockname()[1]
        with pytest.raises(utils.HiburnError) as error:
            with utils.TftpContext(str(tmp_path), "127.0.0.1", port):
                pytest.fail("entered without a server")
    assert "port {} is already in use".format(port) in str(error.value)


@pytest.mark.parametrize("code,hint", [(errno.EACCES, "sudo"), (errno.EIO, "Input/output error")])
def test_other_failures(tmp_path, monkeypatch, code, hint):
    context = utils.TftpContext(str(tmp_path), "127.0.0.1", 69)

    def listen(*args):
        raise OSError(code, errno.errorcode[code] if code != errno.EIO else "Input/output error")
    monkeypatch.setattr(context.server, "listen", listen)
    with pytest.raises(utils.HiburnError, match=hint):
        context.__enter__()


def test_missing_address_stops_upload_before_the_device_is_told(monkeypatch, capsys, tmp_path):
    """192.0.2.1 is reserved for documentation, so no host has it."""
    image = tmp_path / "image.bin"
    image.write_bytes(b"x")
    console = FakeConsole(replies={"*": b""}, on_ctrl_c=ANSWER)
    with pytest.raises(SystemExit) as error:
        _run_cli(monkeypatch, console, "--no-fetch", "--net-host_ip_mask", "192.0.2.1/24",
                 "upload", "--src", str(image), "--addr", "0x82000000")
    message = capsys.readouterr().err
    assert error.value.code == 1
    assert "doesn't have the address 192.0.2.1" in message and "--net-host_ip_mask" in message
    assert "Traceback" not in message
    assert not any(data.startswith(b"tftp") for data in console.written())
