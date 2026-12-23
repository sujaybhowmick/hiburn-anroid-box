import logging
import ipaddress
import os
import shutil
from . import emmc
from . import utils
from . import ymodem
from .devices import DEFAULT_DEVICE, DEVICES, check_writes
from .utils import HiburnError


# -------------------------------------------------------------------------------------------------
class Action:
    writes_memory = False  # whether it writes to device's RAM
    needs_connection = True

    def __init__(self, client, config, device=DEFAULT_DEVICE):
        self.client = client
        self.config = config
        self.device = device

    @classmethod
    def add_arguments(cls, parser):
        pass

    def check(self, args):
        """ Raise HiburnError if the action must be refused. Called before connecting to the device
        """

    def run(self, args):
        raise NotImplementedError()

    # some helper methods are below
    @property
    def host_ip(self):
        return ipaddress.ip_interface(self.config["net"]["host_ip_mask"]).ip

    @property
    def host_netmask(self):
        return ipaddress.ip_interface(self.config["net"]["host_ip_mask"]).netmask

    @property
    def device_ip(self):
        return ipaddress.ip_address(self.config["net"]["device_ip"])

    def configure_network(self):
        """ Common method to configure network on target device
        """
        self.client.setenv(
            ipaddr=self.device_ip,
            serverip=self.host_ip,
            netmask=self.host_netmask
        )
    
    def upload_files(self, *args):
        utils.upload_files_via_tftp(self.client, args, listen_ip=str(self.host_ip))

    def upload_y_files(self, *args):
        for fname, addr in args:
            with open(fname, "rb") as f:
                data = f.read()
            self.client.loady(addr, data)


class EmmcAction(Action):
    """ Base for actions that work with eMMC partitions
    """
    def check(self, args):
        if DEVICES[self.device]["emmc"] is None:
            raise HiburnError("{} works only with devices that have eMMC, not with {}. Name yours with --device.".format(
                type(self).__name__, self.device
            ))

    def read_box(self):
        """ Return (U-Boot's variables, capacity of eMMC, its partitions)
        """
        env = self.client.printenv()
        capacity = self.client.mmc_info()
        return env, capacity, emmc.parse_layout(env, capacity, self.device)


def add_actions(parser, *actions):
    subparsers = parser.add_subparsers(title="Action")
    for action in actions:
        action_parser = subparsers.add_parser(action.__name__,
            help=action.__doc__.strip() if action.__doc__ else None
        )
        action.add_arguments(action_parser)
        action_parser.set_defaults(action=action)


# -------------------------------------------------------------------------------------------------
class printenv(Action):
    """ Print U-Boot environment variables
    """
    def run(self, args):
        result = self.client.printenv()
        print("\n".join(result))


# -------------------------------------------------------------------------------------------------
class ping(Action):
    """ Configure network on device and ping host
    """
    def run(self, args):
        self.configure_network()
        result = self.client.ping(self.host_ip)[-1]
        if not result.endswith("is alive"):
            raise RuntimeError("network is unavailable")
        print("Network is fine")


# -------------------------------------------------------------------------------------------------
class download(Action):
    """ Download data from device's RAM via TFTP
    """
    @classmethod
    def add_arguments(cls, parser):
        parser.add_argument("--dst", type=str, default="./dump", help="Destination file")
        parser.add_argument("--addr", type=utils.hsize2int, required=True, help="Address to start downloading from")
        parser.add_argument("--size", type=utils.hsize2int, required=True, help="Amount of bytes to be downloaded")

    def run(self, args):
        self.configure_network()
        utils.download_files_via_tftp(self.client, (
            (args.dst, args.addr, args.size),
        ), listen_ip=str(self.host_ip))


# -------------------------------------------------------------------------------------------------
class upload(Action):
    """ Upload data to device's RAM via TFTP
    """
    writes_memory = True

    @classmethod
    def add_arguments(cls, parser):
        parser.add_argument("--src", type=str, required=True, help="File to be uploaded")
        parser.add_argument("--addr", type=utils.hsize2int, required=True, help="Destination address in device's memory")

    def check(self, args):
        check_writes(self.device, [(args.src, args.addr, os.path.getsize(args.src))])

    def run(self, args):
        self.check(args)
        self.configure_network()
        self.upload_files((args.src, args.addr))


# -------------------------------------------------------------------------------------------------
class boot(Action):
    """ Upload Kernel and RootFS images into device's RAM and boot it
    """
    writes_memory = True

    @classmethod
    def add_arguments(cls, parser):
        parser.add_argument("--uimage", type=str, required=True, help="Kernel UImage file")
        parser.add_argument("--rootfs", type=str, required=True, help="RootFS image file")
        parser.add_argument("--upload-addr", type=utils.hsize2int,
            help="Start address to upload into")
        parser.add_argument("--initrd-size", type=utils.hsize2int,
            help="Amount of RAM for initrd (actual size of RootFS image file by default)")
        parser.add_argument("--no-wait", action="store_true",
            help="Don't wait end of serial output and exit immediately after sending 'bootm' command")
        parser.add_argument("--ymodem", action="store_true",
            help="Upload via serial (ymodem protocol)")

        bootargs_group = parser.add_argument_group("bootargs", "Kernel's boot arguments")
        bootargs_group.add_argument("--bootargs-ip", metavar="IP", type=str,
            help="Literal value for `ip=` parameter")
        bootargs_group.add_argument("--bootargs-ip-gw", metavar="IP",type=str,
            help="Value for <gw-ip> of `ip=` parameter")
        bootargs_group.add_argument("--bootargs-ip-hostname", metavar="HOSTNAME", type=str,
            help="Value for <hostname> of `ip=` parameter")
        bootargs_group.add_argument("--bootargs-ip-dns1", metavar="IP", type=str,
            help="Value for <dns0-ip> of `ip=` parameter")
        bootargs_group.add_argument("--bootargs-ip-dns2", metavar="IP", type=str,
            help="Value for <dns1-ip> of `ip=` parameter")

    def get_bootargs_ip(self, args):
        if args.bootargs_ip is not None:
            return args.bootargs_ip
        fmt = "{client_ip}:{server_ip}:{gw_ip}:{netmask}:{hostname}:{device}:{autoconf}:{dns0_ip}:{dns1_ip}:{ntp0_ip}"
        return fmt.format(
            client_ip=self.device_ip,
            server_ip=self.host_ip,
            gw_ip=args.bootargs_ip_gw or self.host_ip,
            netmask=self.host_netmask,
            hostname=args.bootargs_ip_hostname or "camera1",
            device="",
            autoconf="off",
            dns0_ip=args.bootargs_ip_dns1 or self.host_ip,
            dns1_ip=args.bootargs_ip_dns2 or "",
            ntp0_ip=""
        )

    def get_layout(self, args):
        """ Return (uimage_addr, rootfs_addr, rootfs_size)
        """
        uimage_size = os.path.getsize(args.uimage)
        rootfs_size = os.path.getsize(args.rootfs) if args.initrd_size is None else args.initrd_size

        alignment = self.config["mem"]["alignment"]
        if args.upload_addr is None:
            mem_end_addr = self.config["mem"]["start_addr"] + self.config["mem"]["linux_size"]
            rootfs_addr = utils.align_address_down(alignment, mem_end_addr - rootfs_size)
            uimage_addr = utils.align_address_down(alignment, rootfs_addr - uimage_size)
        else:
            uimage_addr = utils.align_address_up(alignment, args.upload_addr)  # to ensure alignment
            rootfs_addr = utils.align_address_up(alignment, uimage_addr + uimage_size)

        return uimage_addr, rootfs_addr, rootfs_size

    def check(self, args):
        uimage_addr, rootfs_addr, rootfs_size = self.get_layout(args)
        check_writes(self.device, [
            (args.uimage, uimage_addr, os.path.getsize(args.uimage)),
            # the whole file is uploaded even if --initrd-size is smaller
            (args.rootfs, rootfs_addr, max(rootfs_size, os.path.getsize(args.rootfs))),
        ])

    def run(self, args):
        self.check(args)
        uimage_addr, rootfs_addr, rootfs_size = self.get_layout(args)

        logging.info("Kernel uImage upload addr {:#x}; RootFS image upload addr {:#x}".format(
            uimage_addr, rootfs_addr
        ))

        if args.ymodem:
            self.upload_y_files((args.uimage, uimage_addr), (args.rootfs, rootfs_addr))
        else:
            self.configure_network()
            self.upload_files((args.uimage, uimage_addr), (args.rootfs, rootfs_addr))

        bootargs = ""
        bootargs += "mem={} ".format(self.config["mem"]["linux_size"])
        bootargs += "console={} ".format(self.config["linux_console"])
        bootargs += "ip=" + self.get_bootargs_ip(args) + " "

        mtdparts = DEVICES[self.device]["mtdparts"]
        if mtdparts is not None:
            bootargs += "mtdparts={} ".format(mtdparts)
        bootargs += "root=/dev/ram0 ro initrd={:#x},{}".format(rootfs_addr, rootfs_size)

        logging.info("Load kernel with bootargs: {}".format(bootargs))

        self.client.setenv(bootargs=bootargs)
        resp = self.client.bootm(uimage_addr, wait=(not args.no_wait))
        if resp is None:
            print("'bootm' command has been sent. Hopefully booting is going on well...")
        else:
            print(
                "Output ended with next lines:\n" +
                "... {} lines above\n".format(len(resp)) +
                "----------------------------------------\n" +
                "\n".join("  {}".format(l.strip()) for l in resp[-10:]) +
                "\n----------------------------------------"
            )


# -------------------------------------------------------------------------------------------------
class download_sf(Action):
    """ Download data from device's SPI flasg via TFTP
    """
    @classmethod
    def add_arguments(cls, parser):
        parser.add_argument("--probe", type=str, required=True, help="'sf probe' arguments")
        parser.add_argument("--size", type=utils.hsize2int, required=True, help="Amount of bytes to be downloaded")
        parser.add_argument("--offset", type=utils.hsize2int, default=0, help="Flash offset")
        parser.add_argument("--dst", type=str, default="./dump.bin", help="Destination file")
        parser.add_argument("--addr", type=utils.hsize2int, help="Devices's RAM address read data from flash into")

    def check(self, args):
        if not DEVICES[self.device]["has_spi_flash"]:
            raise HiburnError("download_sf reads SPI flash, but {} has eMMC instead.".format(self.device))

    def run(self, args):
        DEFAULT_MEM_ADDR = self.config["mem"]["start_addr"] + (1 << 20)  # 1Mb

        self.configure_network()
        self.client.sf_probe(args.probe)

        mem_addr = DEFAULT_MEM_ADDR if args.addr is None else args.addr
        logging.info("Read {} bytes from {} offset of SPI flash into memory at {}...".format(args.size, args.offset, mem_addr))
        self.client.sf_read(mem_addr, args.offset, args.size)

        utils.download_files_via_tftp(self.client, (
            (args.dst, mem_addr, args.size),
        ), listen_ip=str(self.host_ip))


# -------------------------------------------------------------------------------------------------
class upload_y(Action):
    """ Upload data to device's RAM via serial (ymodem)
    """
    @classmethod
    def add_arguments(cls, parser):
        pass
        # parser.add_argument("--src", type=str, required=True, help="File to be uploaded")
        # parser.add_argument("--addr", type=utils.hsize2int, required=True, help="Destination address in device's memory")

    def check(self, args):
        if self.device != DEFAULT_DEVICE:
            raise HiburnError("upload_y is unfinished and not supported on {}.".format(self.device))

    def run(self, args):
        self.client.loady(b"bla bla bla!")


# -------------------------------------------------------------------------------------------------
class partitions(EmmcAction):
    """ List partitions of device's eMMC
    """
    def run(self, args):
        row = "{:<14}{:>12}{:>12}  {}"
        print(row.format("name", "offset", "size", "notes").rstrip())
        _, _, partitions = self.read_box()
        for partition in partitions:
            notes = []
            if partition.protected:
                notes.append("never written")
            if not partition.in_default_backup:
                notes.append("not in default backup")
            print(row.format(
                partition.name, emmc.format_size(partition.offset), emmc.format_size(partition.size), ", ".join(notes)
            ).rstrip())


# -------------------------------------------------------------------------------------------------
class backup(EmmcAction):
    """ Save partitions of device's eMMC to files. Reads eMMC, never writes to it
    """
    writes_memory = True

    @classmethod
    def add_arguments(cls, parser):
        parser.add_argument("--dir", type=str, required=True,
            help="Folder for the backup, its parent must exist. Run again with the same folder to continue")
        parser.add_argument("--partition", type=str, action="append", metavar="NAME",
            help="Partition to save, may be repeated, default: all but those marked by `partitions`")

    def select(self, partitions, names):
        known = [p.name for p in partitions]
        for name in names or ():
            if name not in known:
                raise HiburnError("There is no partition {}. The device has: {}.".format(name, ", ".join(known)))
        return [p for p in partitions if (p.name in names if names else p.in_default_backup)]

    def run(self, args):
        env, capacity, partitions = self.read_box()
        selected = self.select(partitions, args.partition)
        backup = emmc.Backup.open(args.dir, self.device, emmc.get_box_id(env), capacity, partitions)

        missing = []
        for partition in selected:
            if partition.name in backup.partitions:
                backup.verify(partition.name)
                print("{} is already saved".format(partition.name))
            else:
                backup.check_can_save(partition.name)
                missing.append(partition)

        needed = sum(p.size for p in missing)
        free = shutil.disk_usage(args.dir).free
        if free < needed:
            raise HiburnError("Not enough disk space in {}: {} needed, {} free.".format(
                args.dir, emmc.format_size(needed), emmc.format_size(free >> 20 << 20)
            ))

        print("Saving {} partitions, {}".format(len(missing), emmc.format_size(needed)))
        if missing:
            self.configure_network()
        for partition in missing:
            with backup.saving(partition.name) as output:
                emmc.read_partition(self.client, self.device, partition, output, str(self.host_ip))

        print("Backup is complete and verified: {}".format(args.dir))
        left_out = [p.name for p in partitions if p.name not in backup.partitions]
        if left_out:
            print("Not in this backup: {}".format(", ".join(left_out)))
        print("Keep it private: it identifies your device and may contain personal data.")


# -------------------------------------------------------------------------------------------------
class verify_backup(EmmcAction):
    """ Check files of a backup, the device isn't needed
    """
    needs_connection = False

    @classmethod
    def add_arguments(cls, parser):
        parser.add_argument("--dir", type=str, required=True, help="Folder with the backup")

    def run(self, args):
        backup = emmc.Backup.load(args.dir)
        if not backup.partitions:
            raise HiburnError("The backup in {} is empty.".format(args.dir))

        problems = []
        for item in backup.layout:
            if item["name"] in backup.partitions:
                try:
                    backup.verify(item["name"])
                    print("{}: OK".format(item["name"]))
                except HiburnError as error:
                    problems.append(str(error))
        left_out = [item["name"] for item in backup.layout if item["name"] not in backup.partitions]
        if left_out:
            print("Not in this backup: {}".format(", ".join(left_out)))
        if problems:
            raise HiburnError("\n".join(problems))
        print("All saved partitions are intact")
