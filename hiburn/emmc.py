""" Partitions of the device's eMMC.
"""
import re
from typing import NamedTuple

from .devices import DEVICES
from .utils import HiburnError


BLOCK_SIZE = 512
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
