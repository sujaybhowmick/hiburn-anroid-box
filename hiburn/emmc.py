""" Partitions of the device's eMMC and their backup.
"""
import contextlib
import hashlib
import json
import logging
import os
import re
import tempfile
import time
import zlib
from typing import NamedTuple

from . import utils
from .devices import DEVICES, check_writes
from .utils import HiburnError


BLOCK_SIZE = 512
PIECE_SIZE = 16 << 20  # TFTP's block counter would wrap at 32 MiB with the smallest blocks
FILE_WAIT_TRIES = 100
FILE_WAIT_STEP = 0.05  # seconds
SIZE_UNITS = {"": 1, "K": 1 << 10, "M": 1 << 20, "G": 1 << 30}


class Partition(NamedTuple):
    name: str
    offset: int  # in bytes, like size
    size: int
    protected: bool  # must never be written
    in_default_backup: bool


# -------------------------------------------------------------------------------------------------
def parse_layout(env, capacity, device):
    """ Return partitions described by `blkdevparts` in U-Boot's variables `env` (a list of lines).
    Anything unexpected is an error: a wrong layout would make us write to a wrong place.
    """
    layouts = {match for line in env for match in re.findall(r"\bblkdevparts=mmcblk0:([^\s;]*)", line)}
    if not layouts:
        raise HiburnError("The device's variables don't describe the eMMC partitions (no blkdevparts=mmcblk0:...).")
    if len(layouts) > 1:
        raise HiburnError("The device's variables contain different partition layouts (blkdevparts).")

    profile = DEVICES[device]["emmc"]
    items = layouts.pop().split(",")
    partitions = []
    offset = 0
    for number, item in enumerate(items, 1):
        match = re.fullmatch(r"(?:(\d+)([KMG]?)|-)\((\w+)\)", item, re.ASCII | re.IGNORECASE)
        if not match:
            raise HiburnError("Can't understand '{}' in the partition layout (blkdevparts).".format(item))
        digits, unit, name = match.groups()
        if digits is not None:
            size = int(digits) * SIZE_UNITS[unit.upper()]
        elif number == len(items):
            size = capacity - offset
        else:
            raise HiburnError("Bad partition layout: only the last partition may have no size, not {}.".format(name))

        if any(p.name == name for p in partitions):
            raise HiburnError("Bad partition layout: {} appears twice.".format(name))
        if size <= 0 or size % BLOCK_SIZE:
            raise HiburnError("Bad partition layout: size of {} is {} bytes, not a positive multiple of {}.".format(
                name, size, BLOCK_SIZE
            ))
        if offset + size > capacity:
            raise HiburnError("Bad partition layout: {} ends past the end of the storage ({} bytes).".format(
                name, capacity
            ))
        partitions.append(Partition(
            name, offset, size, name in profile["protected"], name not in profile["not_in_default_backup"]
        ))
        offset += size

    missing = set(profile["protected"]) - {p.name for p in partitions}
    if missing:
        raise HiburnError("Unexpected partition layout: no {}.".format(", ".join(sorted(missing))))
    return partitions


# -------------------------------------------------------------------------------------------------
def format_size(size):
    for unit, name in ((1 << 20, "MiB"), (1 << 10, "KiB")):
        if size % unit == 0:
            return "{} {}".format(size // unit, name)
    return "{} B".format(size)


# -------------------------------------------------------------------------------------------------
def get_box_id(env):
    """ Return what tells one device from another: a hash of its Ethernet address from U-Boot's variables
    """
    for line in env:
        match = re.fullmatch(r"ethaddr=((?:[0-9a-f]{2}:){5}[0-9a-f]{2})\s*", line, re.IGNORECASE)
        if match:
            return hashlib.sha256(match[1].lower().encode("ascii")).hexdigest()
    raise HiburnError("The device can't be identified: its variables have no valid ethaddr.")


# -------------------------------------------------------------------------------------------------
def _give_to_user(target):
    """ Under sudo files would belong to root, give them to the user who ran it
    """
    if os.geteuid() == 0 and "SUDO_UID" in os.environ and "SUDO_GID" in os.environ:
        os.chown(target, int(os.environ["SUDO_UID"]), int(os.environ["SUDO_GID"]))


def _create_private(path):
    """ Create a file readable only by its owner, replace an existing one
    """
    with contextlib.suppress(FileNotFoundError):
        os.unlink(path)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    _give_to_user(fd)
    return os.fdopen(fd, "wb")


# -------------------------------------------------------------------------------------------------
class Backup:
    """ Folder with a file per partition and backup.json that describes them.
    Only what is recorded there counts, and it's recorded only when the file is complete.
    """
    VERSION = 1
    RECORD = "backup.json"

    def __init__(self, path, device, box_id, capacity, layout, partitions):
        self.path = path
        self.device = device
        self.box_id = box_id
        self.capacity = capacity
        self.layout = layout  # [{"name", "offset", "size"}]
        self.partitions = partitions  # name -> {"offset", "size", "sha256"}

    @classmethod
    def open(cls, path, device, box_id, capacity, partitions):
        """ Continue the backup in folder `path`, or start a new one
        """
        layout = [{"name": p.name, "offset": p.offset, "size": p.size} for p in partitions]
        if os.path.exists(os.path.join(path, cls.RECORD)):
            backup = cls.load(path)
            backup.check_box(device, box_id, capacity, layout)
            return backup

        backup = cls(path, device, box_id, capacity, layout, {})
        try:
            if not os.path.isdir(path):
                os.mkdir(path, 0o700)
                _give_to_user(path)
            backup._write_record()
        except OSError as error:
            raise HiburnError("Can't create a backup in {}: {}.".format(path, error.strerror)) from None
        return backup

    @classmethod
    def load(cls, path):
        record_path = os.path.join(path, cls.RECORD)
        try:
            with open(record_path, encoding="utf-8") as f:
                record = json.load(f)
            cls._check_record(record)
        except OSError as error:
            raise HiburnError("Can't read the backup {}: {}.".format(record_path, error.strerror)) from None
        except (ValueError, KeyError, TypeError) as error:
            raise HiburnError("{} is damaged or not supported: {!r}.".format(record_path, error)) from None
        return cls(path, *(record[key] for key in ("device", "box_id", "capacity", "layout", "partitions")))

    @classmethod
    def _check_record(cls, record):
        def check(condition, what):
            if not condition:
                raise ValueError("bad " + what)

        def is_size(value):
            return type(value) is int and value >= 0

        def is_hash(value):
            return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value)

        check(isinstance(record, dict) and record["version"] == cls.VERSION, "version")
        check(DEVICES[record["device"]]["emmc"] is not None, "device")
        check(is_hash(record["box_id"]), "box_id")
        check(is_size(record["capacity"]), "capacity")
        check(isinstance(record["layout"], list) and record["layout"], "layout")
        places = {}
        for item in record["layout"]:
            check(re.fullmatch(r"\w+", item["name"], re.ASCII), "name")  # it's used as a file name
            check(is_size(item["offset"]) and is_size(item["size"]), "layout")
            places[item["name"]] = (item["offset"], item["size"])
        check(isinstance(record["partitions"], dict), "partitions")
        for name, item in record["partitions"].items():
            check(places.get(name) == (item["offset"], item["size"]) and is_hash(item["sha256"]), "partition " + name)

    def check_box(self, device, box_id, capacity, layout):
        if (self.device, self.box_id, self.capacity, self.layout) != (device, box_id, capacity, layout):
            raise HiburnError("The backup in {} is of another box, or its partition layout has changed.".format(self.path))

    def _write_record(self):
        record = {"version": self.VERSION}
        record.update({key: getattr(self, key) for key in ("device", "box_id", "capacity", "layout", "partitions")})
        self._replace_file(os.path.join(self.path, self.RECORD), json.dumps(record, indent=2).encode("utf-8"))

    @staticmethod
    def _replace_file(path, data):
        with _create_private(path + ".part") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(path + ".part", path)

    def get_file(self, name):
        return os.path.join(self.path, name + ".img")

    def verify(self, name):
        """ Raise HiburnError unless the partition is recorded and its file is unchanged
        """
        if name not in self.partitions:
            raise HiburnError("{} is not in the backup {}.".format(name, self.path))
        path, expected = self.get_file(name), self.partitions[name]
        try:
            with open(path, "rb") as f:
                size = os.fstat(f.fileno()).st_size
                if size != expected["size"]:
                    raise HiburnError("{} is damaged: it has {} bytes instead of {}.".format(path, size, expected["size"]))
                if hashlib.file_digest(f, "sha256").hexdigest() != expected["sha256"]:
                    raise HiburnError("{} is damaged: its content has changed.".format(path))
        except OSError as error:
            raise HiburnError("Can't read {}: {}.".format(path, error.strerror)) from None

    def check_can_save(self, name):
        if os.path.lexists(self.get_file(name)):
            raise HiburnError("{} already exists but isn't recorded in the backup, it will not be overwritten.\n"
                              "Move it away or use another folder.".format(self.get_file(name)))

    @contextlib.contextmanager
    def saving(self, name):
        """ Give a file to write the partition to. It's kept and recorded only if everything went well
        """
        self.check_can_save(name)
        place = next(item for item in self.layout if item["name"] == name)
        part_path = self.get_file(name) + ".part"
        try:
            with _create_private(part_path) as f:
                yield f
                f.flush()
                os.fsync(f.fileno())
                if f.tell() != place["size"]:
                    raise HiburnError("Backup of {} is incomplete: {} of {} bytes.".format(name, f.tell(), place["size"]))
            with open(part_path, "rb") as f:
                sha256 = hashlib.file_digest(f, "sha256").hexdigest()
            os.replace(part_path, self.get_file(name))
        except OSError as error:
            # a full disk, but also a lost serial port
            raise HiburnError("Backup of {} failed: {}.".format(name, error)) from None
        finally:
            with contextlib.suppress(FileNotFoundError):
                os.unlink(part_path)
        self.partitions[name] = {"offset": place["offset"], "size": place["size"], "sha256": sha256}
        self._write_record()


# -------------------------------------------------------------------------------------------------
def _read_received(path, size):
    """ Return content of a file that the TFTP server may still be finishing
    """
    for _ in range(FILE_WAIT_TRIES):
        if os.path.exists(path) and os.path.getsize(path) >= size:
            break
        time.sleep(FILE_WAIT_STEP)
    else:
        raise HiburnError("The device sent {} of {} bytes.".format(
            os.path.getsize(path) if os.path.exists(path) else 0, size
        ))
    with open(path, "rb") as f:
        return f.read()


def read_partition(client, device, partition, output, listen_ip):
    """ Copy a partition from eMMC to file `output` piece by piece, through device's RAM.
    Each piece is compared with the device's memory by checksum.
    """
    addr = DEVICES[device]["write_window"][0]
    check_writes(device, [(partition.name, addr, PIECE_SIZE)])

    with tempfile.TemporaryDirectory() as tmpdir, utils.TftpContext(tmpdir, listen_ip=listen_ip):
        for start in range(0, partition.size, PIECE_SIZE):
            size = min(PIECE_SIZE, partition.size - start)
            client.mmc_read(addr, (partition.offset + start) // BLOCK_SIZE, size // BLOCK_SIZE)
            expected = client.crc32(addr, size)

            path = os.path.join(tmpdir, str(start))
            client.tftp(addr, path, size)
            data = _read_received(path, size)
            os.unlink(path)
            if len(data) != size or zlib.crc32(data) != expected:
                raise HiburnError("Backup of {} failed: data at {} was damaged on the way.\nRun the same command "
                                  "again to continue.".format(partition.name, format_size(start)))
            output.write(data)
            logging.info("{}: {} of {}".format(partition.name, format_size(start + size), format_size(partition.size)))
