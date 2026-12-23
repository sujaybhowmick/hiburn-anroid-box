""" Facts about target devices: defaults that differ from the common ones, and what is safe to do.

Fields:
    config          overrides for the default config, in the same layout
    write_window    [start, end) of RAM that may be written, None - writes aren't checked
    write_alignment addresses to write to must be a multiple of it, checked together with write_window
    mtdparts        flash layout passed to the kernel by `boot`, None - nothing to pass
    has_spi_flash   whether `download_sf` makes sense
    emmc            None - actions for eMMC partitions are refused, otherwise:
        protected               partitions that must never be written: without them the device can't be recovered
        not_in_default_backup   partitions that are backed up only when named
    chip_pattern    how to recognise the device in U-Boot's startup output, None - can't be recognised
"""
import re
from .utils import HiburnError


DEFAULT_DEVICE = "camera"

DEVICES = {
    "camera": {
        "config": {},
        "write_window": None,
        "write_alignment": None,
        "mtdparts": "hi_sfc:512k(boot)",
        "has_spi_flash": True,
        "emmc": None,
        "chip_pattern": None,
    },
    # Set-top box: 1 GB of RAM from address 0, eMMC. U-Boot itself runs at 0x00c00000; what is above
    # 0x3e000000 is left alone because U-Boot allocates its buffers down from the top of RAM.
    "hi3798mv100": {
        "config": {
            "mem": {"start_addr": "0x00000000", "alignment": "64K", "linux_size": "512M", "uboot_size": "512K"},
            "linux_console": "ttyAMA0,115200",
        },
        "write_window": (0x01000000, 0x3E000000),
        "write_alignment": 64,  # CPU cache line; U-Boot itself loads the kernel to 0x01ffbfc0
        "mtdparts": None,
        "has_spi_flash": False,
        "emmc": {
            "protected": ("fastboot", "bootargs", "deviceinfo", "private"),
            "not_in_default_backup": ("userdata", "cache", "sdcard"),
        },
        "chip_pattern": r"CPU:\s+Hi3798Mv100",
    },
}


# -------------------------------------------------------------------------------------------------
def check_writes(device, ranges):
    """ Refuse to write outside of the device's safe RAM, to misaligned or to overlapping places
    `ranges` is a list of (name, start address, size)
    """
    window = DEVICES[device]["write_window"]
    if window is None:
        return

    alignment = DEVICES[device]["write_alignment"]
    for name, start, size in ranges:
        if start < window[0] or start + size > window[1]:
            raise HiburnError(
                "Refused to write {} ({} bytes) at {:#010x}: on {} only addresses from {:#010x} up to {:#010x} "
                "are safe.".format(name, size, start, device, *window)
            )

        if start % alignment:
            raise HiburnError("Refused to write {} at {:#010x}: on {} the address must be a multiple of {}.".format(
                name, start, device, alignment
            ))

    ordered = sorted(ranges, key=lambda r: r[1])
    for (name, start, size), (next_name, next_start, _) in zip(ordered, ordered[1:]):
        if start + size > next_start:
            raise HiburnError("Refused to write: {} at {:#010x} and {} at {:#010x} overlap.".format(
                name, start, next_name, next_start
            ))


# -------------------------------------------------------------------------------------------------
def detect_device(startup_log):
    """ Return name of the device recognised in U-Boot's startup output, or None
    """
    for name, device in DEVICES.items():
        pattern = device["chip_pattern"]
        if pattern and any(re.search(pattern, line, re.IGNORECASE) for line in startup_log):
            return name
    return None
