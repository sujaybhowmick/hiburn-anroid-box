#!/usr/bin/env python3
import logging
import argparse
import json
import os
import subprocess
import sys
from hiburn.u_boot_client import UBootClient
from hiburn.config import add_arguments_from_config_desc, get_config_from_args
from hiburn import utils
from hiburn import actions
from hiburn import devices



# -------------------------------------------------------------------------------------------------
DEFAULT_CONFIG_DESC = {
    "net": {
        "device_ip": ("192.168.10.101", str, "Target IP address"),
        "host_ip_mask": ("192.168.10.2/24", str, "Host IP address and mask's length")
    },
    "mem": {
        "start_addr": ("0x80000000", utils.hsize2int, "RAM start address"),
        "alignment": ("64K", utils.hsize2int, "RAM alignment for uploading"),
        "linux_size": ("256M", utils.hsize2int, "Amount of RAM for Linux"),
        "uboot_size": ("512K", utils.hsize2int, ""),
    },
    "linux_console": ("ttyAMA0,115200", str, "Linux load console")
}


# -------------------------------------------------------------------------------------------------
def reset_power(cmd=None):
    if cmd is None:
        print("Please, swith OFF the device's power and press Enter")
        input()
        print("Please, swith ON the device's power")
    else:
        logging.debug("Run '{}' shell command to reset power...".format(cmd))
        subprocess.check_call(cmd, shell=True)


# -------------------------------------------------------------------------------------------------
def prompt_arg(val):
    val = val.strip()
    if not val:
        raise argparse.ArgumentTypeError("prompt must not be empty")
    return val


# -------------------------------------------------------------------------------------------------
def timeout_arg(val):
    seconds = float(val)
    if not seconds > 0:  # also rejects NaN
        raise argparse.ArgumentTypeError("must be above 0")
    return seconds


# -------------------------------------------------------------------------------------------------
def main():
    try:
        run()
    except utils.HiburnError as error:
        print("Error: {}".format(error), file=sys.stderr)
        sys.exit(1)


# -------------------------------------------------------------------------------------------------
def run():
    parser = argparse.ArgumentParser()
    parser.add_argument("--verbose", "-v", action="store_true",
        help="Print debug output"
    )

    mutexg = parser.add_mutually_exclusive_group()
    mutexg.add_argument("--serial", type=utils.str2serial_kwargs, metavar="V",
        help="Serial port 'port[:baudrate[:DPS]]'")
    mutexg.add_argument("--serial-over-telnet", type=utils.str2endpoint, metavar="V",
        help="Serial-over-telnet endpoint '[host:]port'")

    parser.add_argument("--no-fetch", "-n", action="store_true",
        help="Assume U-Boot's console is already fetched"
    )
    parser.add_argument("--reset-cmd", type=str,
        help="Shell command to reset device's power"
    )
    parser.add_argument("--prompt", type=prompt_arg, action="append", default=[], metavar="TEXT",
        help="Extra U-Boot console prompt to recognise, may be repeated, default: built-in prompts only"
    )
    parser.add_argument("--console-timeout", type=timeout_arg, default=60, metavar="SECONDS",
        help="Time limit for reaching U-Boot's console, default: 60"
    )

    parser.add_argument("--device", choices=tuple(devices.DEVICES), default=devices.DEFAULT_DEVICE,
        help="Target device, sets memory and boot defaults (the ones shown below are for camera). "
            "Always name it with --no-fetch: the device can't be recognised then, default: camera"
    )

    add_arguments_from_config_desc(parser, DEFAULT_CONFIG_DESC)
    actions.add_actions(parser,
        actions.printenv,
        actions.ping,
        actions.download,
        actions.download_sf,
        actions.upload,
        actions.upload_y,
        actions.boot,
        actions.partitions,
        actions.backup,
        actions.verify_backup
    )

    args = parser.parse_args()
    logging.basicConfig(level=(logging.DEBUG if args.verbose else logging.INFO))
    config = get_config_from_args(args, DEFAULT_CONFIG_DESC, devices.DEVICES[args.device]["config"])

    action = getattr(args, "action", None)
    needs_connection = action is None or action.needs_connection
    if needs_connection and args.serial is None and args.serial_over_telnet is None:
        parser.error("one of the arguments --serial --serial-over-telnet is required")
    if action is not None:
        action(None, config, args.device).check(args)
    if not needs_connection:
        action(None, config, args.device).run(args)
        return

    if args.serial is not None:
        client = UBootClient.create_with_serial(extra_prompts=args.prompt, **args.serial)
    else:
        client = UBootClient.create_with_serial_over_telnet(*args.serial_over_telnet, extra_prompts=args.prompt)

    if args.no_fetch:
        client.check_console(args.console_timeout)
    else:
        reset_power(args.reset_cmd)
        client.fetch_console(args.console_timeout)

    if action is not None:
        detected = devices.detect_device(client.startup_log)
        if action.writes_memory and detected not in (None, args.device):
            raise utils.HiburnError(
                "This device is {0}, but settings for {1} are in use. "
                "Retry with --device {0}.".format(detected, args.device)
            )
        action(client, config, args.device).run(args)
    else:
        print("Nothing to do here...")


if __name__ == "__main__":
    main()
