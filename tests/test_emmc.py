"""Partition layout and backup folder (spec 003, Stories 1 and 2). Written test-first (Constitution IV)."""
import hashlib
import json
import os
import stat
import zlib

import pytest

from hiburn import emmc, utils
from hiburn.u_boot_client import UBootClient
from hiburn.utils import HiburnError
from fakes import BOX_CAPACITY, BOX_LAYOUT, SMALL_CAPACITY, SMALL_LAYOUT, FakeBox

MIB = 1 << 20
PROTECTED = "1M(fastboot),1M(bootargs),1M(deviceinfo),1M(private)"


def _parse(layout, capacity=BOX_CAPACITY, before="bootargs=console=ttyAMA0 "):
    return emmc.parse_layout(["bootdelay=0", "{}blkdevparts=mmcblk0:{} quiet".format(before, layout), ""],
                             capacity, "hi3798mv100")


def test_layout_of_the_box():
    """SC-001, FR-001: as captured from the box."""
    partitions = _parse(BOX_LAYOUT)
    assert len(partitions) == 22
    by_name = {p.name: p for p in partitions}
    assert (by_name["fastboot"].offset, by_name["fastboot"].size) == (0, MIB)
    assert (by_name["logobak"].offset, by_name["logobak"].size) == (50 * MIB, 20 * MIB)
    assert (by_name["kernel"].offset, by_name["kernel"].size) == (150 * MIB, 40 * MIB)
    assert (by_name["sdcard"].offset, by_name["sdcard"].size) == (3048 * MIB, 4408 * MIB)
    assert partitions[-1].offset + partitions[-1].size == BOX_CAPACITY
    assert {p.name for p in partitions if p.protected} == {"fastboot", "bootargs", "deviceinfo", "private"}
    assert {p.name for p in partitions if not p.in_default_backup} == {"userdata", "cache", "sdcard"}
    assert sum(p.size for p in partitions if p.in_default_backup) == 1424 * MIB


def test_size_units():
    partitions = _parse(PROTECTED + ",512K(a),1024(b),1G(c),512k(d)")
    assert [p.size for p in partitions[4:]] == [512 << 10, 1024, 1 << 30, 512 << 10]
    assert partitions[-1].offset == 4 * MIB + (512 << 10) + 1024 + (1 << 30)


def test_same_layout_in_several_variables_is_accepted():
    line = "bootargs{}=blkdevparts=mmcblk0:" + BOX_LAYOUT
    assert len(emmc.parse_layout([line.format(""), line.format("_1G")], BOX_CAPACITY, "hi3798mv100")) == 22


def test_different_layouts_are_refused():
    lines = ["a=blkdevparts=mmcblk0:" + BOX_LAYOUT, "b=blkdevparts=mmcblk0:" + PROTECTED]
    with pytest.raises(HiburnError, match="different"):
        emmc.parse_layout(lines, BOX_CAPACITY, "hi3798mv100")


@pytest.mark.parametrize("layout,reason", [
    ("", "''"),
    (PROTECTED + ",", "''"),
    (PROTECTED + ",10M", "10M"),
    (PROTECTED + ",xM(a)", "xM"),
    (PROTECTED + ",1M@5M(a)", "1M@5M"),
    (PROTECTED + ",1M(../a)", "../a"),
    (PROTECTED + ",1M(a/b)", "a/b"),
    (PROTECTED + ",0M(a)", "a"),
    (PROTECTED + ",100(a)", "512"),
    (PROTECTED + ",1M(a),1M(a)", "twice"),
    (PROTECTED + ",-(a),1M(b)", "last"),
    (PROTECTED + ",8G(a)", "storage"),
    (PROTECTED + ",7452M(a),-(b)", "b"),
    ("1M(fastboot),1M(bootargs),1M(deviceinfo)", "private"),
], ids=["empty", "trailing-comma", "no-name", "bad-size", "explicit-offset", "parent-dir", "slash", "zero",
        "part-of-block", "repeated", "rest-not-last", "past-end", "nothing-left", "no-private"])
def test_bad_layouts_are_refused(layout, reason):
    """FR-002."""
    with pytest.raises(HiburnError) as error:
        _parse(layout)
    assert reason in str(error.value)


@pytest.mark.parametrize("lines", [[], ["bootargs=console=ttyAMA0"], ["bootargs=blkdevparts=mmcblk1:1M(a)"]],
                         ids=["no-variables", "no-layout", "other-storage"])
def test_missing_layout_is_refused(lines):
    """FR-002."""
    with pytest.raises(HiburnError, match="blkdevparts"):
        emmc.parse_layout(lines, BOX_CAPACITY, "hi3798mv100")


# --- the simulated box itself: later tests rely on it -----------------------------

def _client(box):
    return UBootClient(box, clock=box.clock)


def _run(client, command):
    client.write_command(command)
    return client.read_response()


def test_fake_box_replies_like_the_real_one():
    """Compared with the output captured from the box (research.md)."""
    client = _client(FakeBox())
    assert client.mmc_info() == BOX_CAPACITY
    assert _run(client, "mmc read 0 0x2000000 0x19000 0x8000")[:2] == [
        "", "MMC read: dev # 0, block # 102400, count 32768 ... 32768 blocks read: OK"]
    line, = _run(client, "crc32 0x2000000 0x1000000")
    assert line == "CRC32 for 02000000 ... 02ffffff ==> {:08x}".format(zlib.crc32(bytes(0x1000000)))


def test_fake_box_moves_data():
    box = FakeBox()
    client = _client(box)
    box.memory.write(0x2000000, b"a" * 1000 + b"b" * 24)
    _run(client, "mmc write 0 0x2000000 0x10 0x2")
    _run(client, "mmc read 0 0x3000000 0x10 0x1")
    assert box.emmc.read(0x10 * 512, 1024) == b"a" * 1000 + b"b" * 24
    assert box.memory.read(0x3000000, 1024) == b"a" * 512 + bytes(512)
    _run(client, "mw.l 0x3000000 0x5a5a5a5a 0x2")
    assert box.memory.read(0x3000000, 9) == b"\x5a" * 8 + b"a"


@pytest.mark.parametrize("fault,ok", [("error", False), ("skip", True), ("corrupt", True)])
def test_fake_box_faults(fault, ok):
    box = FakeBox()
    box.memory.write(0, b"a" * 1024)
    box.add_fault("mmc write", fault)
    reply = "\n".join(_run(_client(box), "mmc write 0 0x0 0x0 0x2"))
    data = box.emmc.read(0, 1024)
    assert ("OK" in reply) == ok and data != b"a" * 1024
    if fault == "error":
        assert data == b"a" * 512 + bytes(512)
    if fault == "skip":
        assert data == bytes(1024)


def test_fake_box_runs_a_garbled_command():
    """The danger that later stories must prevent: another block is written."""
    box = FakeBox()
    box.add_fault("mmc write", "garbled")
    with pytest.raises(HiburnError, match="echoed"):
        _run(_client(box), "mmc write 0 0x0 0x0 0x2")
    assert box.commands == ["mmc write 0 0x0 0x0 0x1"]


def test_fake_box_transfers_files(tmp_path, monkeypatch):
    box = FakeBox()
    client = _client(box)
    monkeypatch.setattr(utils, "TftpContext", box.tftp_server())
    source, copy = tmp_path / "in", tmp_path / "out"
    source.write_bytes(bytes(range(256)) * 16)
    utils.upload_files_via_tftp(client, [(str(source), 0x2000000)], "127.0.0.1")
    utils.download_files_via_tftp(client, [(str(copy), 0x2000000, 4096)], "127.0.0.1")
    assert copy.read_bytes() == source.read_bytes()

    box.add_fault("tftp", "error", at=2)
    with pytest.raises(HiburnError):
        utils.upload_files_via_tftp(client, [(str(source), 0x2000000)], "127.0.0.1")


# --- backup folder (Story 2) ------------------------------------------------------

MAC = "00:11:22:33:44:55"
BOX_ID = emmc.get_box_id(["bootdelay=0", "ethaddr=" + MAC]) if hasattr(emmc, "get_box_id") else None


def _open(path, box_id=BOX_ID, capacity=SMALL_CAPACITY, layout=SMALL_LAYOUT):
    return emmc.Backup.open(str(path), "hi3798mv100", box_id, capacity, _parse(layout, capacity))


def _save(backup, name="bootargs", data=b"x" * MIB):
    with backup.saving(name) as f:
        f.write(data)


def _edit(path, **changes):
    record = json.loads((path / "backup.json").read_text())
    record.update(changes)
    (path / "backup.json").write_text(json.dumps(record))


def test_box_id_is_a_hash():
    assert BOX_ID == hashlib.sha256(MAC.encode()).hexdigest()
    assert emmc.get_box_id(["ethaddr=" + MAC.upper()]) == BOX_ID
    for env in ([], ["ethaddr="], ["eth1addr=" + MAC], ["ethaddr=unknown"]):
        with pytest.raises(HiburnError, match="ethaddr"):
            emmc.get_box_id(env)


def test_backup_round_trip(tmp_path):
    path = tmp_path / "b"
    _save(_open(path))
    backup = emmc.Backup.load(str(path))
    backup.verify("bootargs")
    assert list(backup.partitions) == ["bootargs"]
    record = json.loads((path / "backup.json").read_text())
    assert (record["version"], record["device"], record["box_id"]) == (1, "hi3798mv100", BOX_ID)
    assert record["capacity"] == SMALL_CAPACITY and len(record["layout"]) == 8
    assert record["partitions"]["bootargs"] == {
        "offset": MIB, "size": MIB, "sha256": hashlib.sha256(b"x" * MIB).hexdigest()}
    assert MAC not in (path / "backup.json").read_text()
    assert sorted(os.listdir(path)) == ["backup.json", "bootargs.img"]


def test_backup_is_private(tmp_path):
    """FR-010."""
    old = os.umask(0)
    try:
        _save(_open(tmp_path / "b"))
    finally:
        os.umask(old)
    modes = {p.name: stat.S_IMODE(p.stat().st_mode) for p in [tmp_path / "b", *(tmp_path / "b").iterdir()]}
    assert modes == {"b": 0o700, "backup.json": 0o600, "bootargs.img": 0o600}


def test_backup_under_sudo_belongs_to_the_user(tmp_path, monkeypatch):
    owned = []
    monkeypatch.setattr(os, "geteuid", lambda: 0)
    monkeypatch.setattr(os, "chown", lambda target, uid, gid: owned.append((uid, gid)))
    monkeypatch.setenv("SUDO_UID", "1234")
    monkeypatch.setenv("SUDO_GID", "5678")
    _save(_open(tmp_path / "b"))
    assert len(owned) >= 3 and set(owned) == {(1234, 5678)}


def test_failed_saving_records_nothing(tmp_path):
    """FR-008."""
    backup = _open(tmp_path / "b")
    with pytest.raises(ZeroDivisionError):
        with backup.saving("bootargs") as f:
            f.write(b"x" * MIB)
            1 / 0
    with pytest.raises(HiburnError, match="bootargs"):
        _save(backup, data=b"x")
    assert "bootargs" not in _open(tmp_path / "b").partitions
    assert not list((tmp_path / "b").glob("bootargs*"))


def test_leftover_part_file_is_replaced(tmp_path):
    """The computer lost power while saving."""
    backup = _open(tmp_path / "b")
    (tmp_path / "b" / "bootargs.img.part").write_bytes(b"old")
    _save(backup)
    backup.verify("bootargs")


def test_unrecorded_file_is_not_overwritten(tmp_path):
    path = tmp_path / "b"
    backup = _open(path)
    (path / "bootargs.img").write_bytes(b"precious")
    with pytest.raises(HiburnError, match="bootargs.img"):
        _save(backup)
    assert (path / "bootargs.img").read_bytes() == b"precious"


@pytest.mark.parametrize("damage", [
    lambda f: f.write_bytes(b"x" * (MIB - 1) + b"y"), lambda f: f.write_bytes(b"x"), lambda f: f.unlink()],
    ids=["changed", "short", "missing"])
def test_damaged_file_is_found(tmp_path, damage):
    """FR-007."""
    _save(_open(tmp_path / "b"))
    damage(tmp_path / "b" / "bootargs.img")
    with pytest.raises(HiburnError, match="bootargs.img"):
        emmc.Backup.load(str(tmp_path / "b")).verify("bootargs")


def test_partition_without_a_record_is_not_verified(tmp_path):
    _open(tmp_path / "b")
    with pytest.raises(HiburnError, match="system"):
        emmc.Backup.load(str(tmp_path / "b")).verify("system")


@pytest.mark.parametrize("other", [
    {"box_id": "0" * 64}, {"capacity": SMALL_CAPACITY * 2}, {"layout": SMALL_LAYOUT.replace("17M", "16M")}],
    ids=["box", "capacity", "layout"])
def test_folder_of_another_box_is_refused(tmp_path, other):
    _open(tmp_path / "b")
    with pytest.raises(HiburnError, match="another box"):
        _open(tmp_path / "b", **other)


@pytest.mark.parametrize("changes", [
    {"version": 2}, {"device": "camera"}, {"box_id": "x"}, {"capacity": "1"}, {"layout": []}, {"layout": None},
    {"partitions": []},
    {"partitions": {"../evil": {"offset": 0, "size": 1, "sha256": "0" * 64}}},
    {"partitions": {"system": {"offset": 0, "size": 17 * MIB, "sha256": "0" * 64}}},
    {"partitions": {"system": {"offset": 3 * MIB, "size": 1, "sha256": "0" * 64}}},
    {"partitions": {"system": {"offset": 3 * MIB, "size": 17 * MIB, "sha256": "0"}}},
    {"partitions": {"system": {}}},
], ids=["version", "device", "box-id", "capacity", "empty-layout", "no-layout", "partitions", "unknown-name",
        "offset", "size", "sha256", "no-fields"])
def test_invalid_record_is_refused(tmp_path, changes):
    _open(tmp_path / "b")
    _edit(tmp_path / "b", **changes)
    with pytest.raises(HiburnError, match="backup.json"):
        emmc.Backup.load(str(tmp_path / "b"))


@pytest.mark.parametrize("text", ["", "{", "[]", "\udcff"], ids=["empty", "cut", "list", "not-text"])
def test_unreadable_record_is_refused(tmp_path, text):
    _open(tmp_path / "b")
    (tmp_path / "b" / "backup.json").write_bytes(text.encode("utf-8", "surrogateescape"))
    with pytest.raises(HiburnError, match="backup.json"):
        emmc.Backup.load(str(tmp_path / "b"))


def test_missing_folder_is_an_error(tmp_path):
    with pytest.raises(HiburnError, match="nothere"):
        emmc.Backup.load(str(tmp_path / "nothere"))
    with pytest.raises(HiburnError, match="nothere"):
        _open(tmp_path / "nothere" / "b")
