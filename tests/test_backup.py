"""`backup` and `verify_backup` (spec 003, Story 2). Written test-first (Constitution IV)."""
import collections
import json
import shutil
import sys

import pytest
import serial

import hiburn_app
from hiburn import utils
from fakes import small_box
from test_console import _run_cli

BOX = ("--device", "hi3798mv100", "--no-fetch")
MIB = 1 << 20
DEFAULT = {"fastboot": (0, 1), "bootargs": (1, 1), "deviceinfo": (2, 1), "system": (3, 17), "private": (22, 1)}


@pytest.fixture
def box(monkeypatch):
    return _use(monkeypatch, small_box())


def _use(monkeypatch, box):
    monkeypatch.setattr(utils, "TftpContext", box.tftp_server())
    monkeypatch.setattr("hiburn.emmc.FILE_WAIT_TRIES", 1, raising=False)
    return box


def _backup(monkeypatch, box, path, *names):
    options = [option for name in names for option in ("--partition", name)]
    _run_cli(monkeypatch, box, *BOX, "backup", "--dir", str(path), *options)


def _fails(monkeypatch, capsys, box, path, *names):
    capsys.readouterr()
    with pytest.raises(SystemExit) as error:
        _backup(monkeypatch, box, path, *names)
    message = capsys.readouterr().err
    assert error.value.code == 1 and "Traceback" not in message
    return message


def _verify(monkeypatch, path):
    monkeypatch.setattr("serial.Serial", lambda **kwargs: pytest.fail("connected to the box"))
    monkeypatch.setattr(sys, "argv", ["hiburn", "--device", "hi3798mv100", "verify_backup", "--dir", str(path)])
    hiburn_app.main()


def _recorded(path):
    return set(json.loads((path / "backup.json").read_text())["partitions"])


def _reads(box):
    return [line for line in box.commands if line.startswith("mmc read")]


def test_default_backup(monkeypatch, box, tmp_path, capsys, caplog):
    """FR-003, FR-004: all but userdata, cache and sdcard, equal to the box's content."""
    caplog.set_level("INFO")
    path = tmp_path / "b"
    _backup(monkeypatch, box, path)
    assert _recorded(path) == set(DEFAULT)
    assert sorted(p.name for p in path.iterdir()) == sorted(["backup.json", *(n + ".img" for n in DEFAULT)])
    for name, (offset, size) in DEFAULT.items():
        assert (path / (name + ".img")).read_bytes() == box.emmc.read(offset * MIB, size * MIB), name
    out = capsys.readouterr().out
    assert "21 MiB" in out, "expected amount of data (FR-020)"
    assert "personal" in out and "userdata" in out, "privacy warning (FR-010) and what is left out"
    assert "system: 16 MiB of 17 MiB" in caplog.text


def test_pieces(monkeypatch, box, tmp_path):
    """Research R3: 16 MiB, the last one is shorter."""
    _backup(monkeypatch, box, tmp_path / "b", "system")
    assert [line.split()[4:] for line in _reads(box)] == [["0x1800", "0x8000"], ["0x9800", "0x800"]]


def test_only_named_partitions(monkeypatch, box, tmp_path):
    _backup(monkeypatch, box, tmp_path / "b", "userdata", "bootargs", "bootargs")
    assert _recorded(tmp_path / "b") == {"userdata", "bootargs"}
    assert len(_reads(box)) == 2


def test_unknown_partition(monkeypatch, capsys, box, tmp_path):
    message = _fails(monkeypatch, capsys, box, tmp_path / "b", "kernal")
    assert "kernal" in message and "system" in message
    assert not _reads(box) and not (tmp_path / "b").exists()


@pytest.mark.parametrize("command,kind,at", [
    ("mmc read", "error", 1), ("mmc read", "no-reply", 1), ("tftp", "corrupt", 1), ("tftp", "error", 1),
    ("tftp", "no-reply", 1), ("crc32", "garbled", 1), ("mmc read", "garbled", 1)])
def test_failure_records_nothing_and_can_be_resumed(monkeypatch, capsys, box, tmp_path, command, kind, at):
    """FR-005, FR-008. The second piece of `system` fails, `bootargs` is saved before it."""
    path = tmp_path / "b"
    _backup(monkeypatch, box, path, "bootargs")
    box = _use(monkeypatch, small_box())
    box.add_fault(command, kind, at)
    message = _fails(monkeypatch, capsys, box, path, "bootargs", "system")
    assert message.strip() != "Error:"
    assert _recorded(path) == {"bootargs"}
    assert not list(path.glob("system*"))

    box = _use(monkeypatch, small_box())
    _backup(monkeypatch, box, path, "bootargs", "system")
    assert _recorded(path) == {"bootargs", "system"}
    assert len(_reads(box)) == 2, "bootargs isn't read again"


def test_lost_serial_port_is_not_blamed_on_the_file(monkeypatch, capsys, box, tmp_path):
    def lost(*args):
        raise serial.SerialException("device disconnected")
    monkeypatch.setattr("hiburn.u_boot_client.UBootClient.crc32", lost)
    message = _fails(monkeypatch, capsys, box, tmp_path / "b", "bootargs")
    assert "device disconnected" in message and "Can't save" not in message
    assert _recorded(tmp_path / "b") == set()


def test_damaged_file_is_reported_not_replaced(monkeypatch, capsys, box, tmp_path):
    path = tmp_path / "b"
    _backup(monkeypatch, box, path, "bootargs")
    (path / "bootargs.img").write_bytes(b"damaged")
    assert "bootargs.img" in _fails(monkeypatch, capsys, _use(monkeypatch, small_box()), path, "bootargs")
    assert (path / "bootargs.img").read_bytes() == b"damaged"


def test_refusals_before_reading(monkeypatch, capsys, tmp_path):
    path = tmp_path / "b"
    _backup(monkeypatch, _use(monkeypatch, small_box()), path, "bootargs")

    other = _use(monkeypatch, small_box(ethaddr="00:00:00:00:00:02"))
    assert "another box" in _fails(monkeypatch, capsys, other, path)

    (path / "private.img").write_bytes(b"precious")
    box = _use(monkeypatch, small_box())
    assert "private.img" in _fails(monkeypatch, capsys, box, path)

    no_id = _use(monkeypatch, small_box(ethaddr=""))
    assert "ethaddr" in _fails(monkeypatch, capsys, no_id, tmp_path / "c")
    assert not _reads(other) and not _reads(box) and not _reads(no_id)


def test_too_little_disk_space(monkeypatch, capsys, box, tmp_path):
    usage = collections.namedtuple("usage", "total used free")
    monkeypatch.setattr(shutil, "disk_usage", lambda path: usage(0, 0, 20 * MIB))
    message = _fails(monkeypatch, capsys, box, tmp_path / "b")
    assert "21 MiB" in message and "20 MiB" in message
    assert not _reads(box)


def test_verify_backup_works_without_the_box(monkeypatch, capsys, box, tmp_path):
    """FR-007."""
    path = tmp_path / "b"
    _backup(monkeypatch, box, path, "bootargs", "system")
    capsys.readouterr()
    _verify(monkeypatch, path)
    out = capsys.readouterr().out
    assert "bootargs" in out and "system" in out
    missing = out.split("Not in this backup:")[1]
    assert "fastboot" in missing and "userdata" in missing and "system" not in missing


def test_verify_backup_names_every_damaged_file(monkeypatch, capsys, box, tmp_path):
    path = tmp_path / "b"
    _backup(monkeypatch, box, path)
    (path / "bootargs.img").write_bytes(b"x")
    (path / "private.img").unlink()
    with pytest.raises(SystemExit) as error:
        _verify(monkeypatch, path)
    message = capsys.readouterr().err
    assert error.value.code == 1
    assert "bootargs.img" in message and "private.img" in message and "system.img" not in message


def test_verify_empty_backup_fails(monkeypatch, capsys, box, tmp_path):
    box.add_fault("mmc read", "error")
    _fails(monkeypatch, capsys, box, tmp_path / "b")
    with pytest.raises(SystemExit) as error:
        _verify(monkeypatch, tmp_path / "b")
    assert error.value.code == 1


@pytest.mark.parametrize("action", [[], ["printenv"], ["partitions"], ["backup", "--dir", "x"]])
def test_other_actions_still_need_a_connection(monkeypatch, capsys, action):
    monkeypatch.setattr(sys, "argv", ["hiburn", "--device", "hi3798mv100", *action])
    with pytest.raises(SystemExit) as error:
        hiburn_app.main()
    assert error.value.code == 2
    assert "--serial" in capsys.readouterr().err
