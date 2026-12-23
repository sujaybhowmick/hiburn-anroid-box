"""Partition layout of the eMMC (spec 003, Story 1). Written test-first (Constitution IV)."""
import zlib

import pytest

from hiburn import emmc, utils
from hiburn.u_boot_client import UBootClient
from hiburn.utils import HiburnError
from fakes import BOX_CAPACITY, BOX_LAYOUT, FakeBox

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
    with pytest.raises(RuntimeError, match="echoed"):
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
