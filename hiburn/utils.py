import errno
import logging
import os
import re


# -------------------------------------------------------------------------------------------------
class HiburnError(Exception):
    """ Expected failure: its message is shown to the user without a traceback
    """


# -------------------------------------------------------------------------------------------------
_INT_BASES = {"0b": 2, "0o": 8, "0x": 16}
_HSIZE_SUFFIXES = {"b": 1, "k": 1 << 10, "m": 1 << 20, "g": 1 << 30}


def str2bool(val: str):
    return val.lower() in ("y", "yes", "on", "true", "1")


def str2int(val: str):
    return int(val, base=_INT_BASES.get(val[:2].lower(), 10))


def hsize2int(val: str):
    if val[-1].isalpha():
        mul = _HSIZE_SUFFIXES.get(val[-1].lower())
        if mul is None:
            raise ValueError("Couldn't parse {}".format(val))
        return mul * str2int(val[:-1])
    else:
        return str2int(val)


# -------------------------------------------------------------------------------------------------
def str2serial_kwargs(val):
    """ Convert string to a dict applicable as kwargs for serial.Serial
    Format: port[:baudrate[:DPS]]
    default baudrate is 115200, default DPS is '8N1'
    """

    splited = val.split(":")
    port = splited[0]
    baudrate = 115200
    dps = "8N1"

    if len(splited) > 1 and splited[1]:
        baudrate = int(splited[1])

    if len(splited) > 2 and splited[2]:
        dps = splited[2]

    return dict(
        port=port,
        baudrate=baudrate,
        bytesize=int(dps[0]),
        parity=dps[1],
        stopbits=float(dps[2:])
    )


# -------------------------------------------------------------------------------------------------
def str2endpoint(val):
    """ Convert string to (host, port) tuple
    Format: [host:]port
    default host is 'localhost'
    """

    splited = val.split(":")
    if len(splited) > 2:
        raise RuntimeError("Invalid argument")
    if len(splited) == 2:
        return (splited[0], int(splited[1]))
    return ("localhost", int(splited[0]))


# -------------------------------------------------------------------------------------------------
def align_address_down(alignment, addr):
    return addr // alignment * alignment


# -------------------------------------------------------------------------------------------------
def align_address_up(alignment, addr):
    return align_address_down(alignment, addr + alignment - 1)


# -------------------------------------------------------------------------------------------------
TFTP_SERVER_DEFAULT_PORT = 69


class TftpContext:
    """ Context manager for TFTP server, which is already listening when the context is entered
    """

    def __enter__(self):
        self.thread.start()
        while not self.server.is_running.wait(0.01):
            if not self.thread.is_alive():
                raise HiburnError(self._explain_error())
        return self

    def _explain_error(self):
        code = self.error.errno if isinstance(self.error, OSError) else None
        if code == errno.EADDRINUSE:
            reason = (
                "port {} is already in use.\nStop the other TFTP server first, "
                "for example: sudo systemctl stop tftpd-hpa".format(self.listen_port)
            )
        elif code == errno.EADDRNOTAVAIL:
            reason = (
                "this computer doesn't have the address {}.\nAssign it to the network port connected to "
                "the device, or pass another one with --net-host_ip_mask".format(self.listen_ip)
            )
        elif code == errno.EACCES:
            reason = "no permission to use port {}.\nRun hiburn with sudo".format(self.listen_port)
        else:
            reason = str(self.error)
        return "Can't start the TFTP server: {}.".format(reason)

    def __exit__(self, *args, **kwargs):
        self.server.stop()
        self.thread.join()

    def __init__(self, root_dir, listen_ip, listen_port=TFTP_SERVER_DEFAULT_PORT):
        import tftpy
        import threading

        logging.getLogger("tftpy").setLevel(logging.WARN)

        self.server = tftpy.TftpServer(root_dir)
        self.listen_ip = listen_ip
        self.listen_port = listen_port
        self.error = None

        def run():
            try:
                self.server.listen(listen_ip, listen_port)
            except Exception as error:
                if self.server.is_running.is_set():
                    raise  # failed later, while serving
                self.error = error

        self.thread = threading.Thread(target=run)


# -------------------------------------------------------------------------------------------------
def check_received(filename, size, response):
    """ Make sure U-Boot's reply to `tftp` confirms that it has received the whole file
    """
    received = [int(n) for n in re.findall(r"Bytes transferred = (\d+)", "\n".join(response))]
    if received[-1:] != [size]:
        raise HiburnError("Upload of {} ({} bytes) failed: the device {}.{}".format(
            filename, size,
            "received {} bytes".format(received[-1]) if received else "didn't confirm it",
            "".join("\n  " + line for line in response[-10:] if line.strip())
        ))


# -------------------------------------------------------------------------------------------------
def upload_files_via_tftp(u_boot_client, files_and_addrs, listen_ip, listen_port=TFTP_SERVER_DEFAULT_PORT):
    import tempfile
    import shutil

    with tempfile.TemporaryDirectory() as tmpdir:
        num = 0
        with TftpContext(tmpdir, listen_ip=listen_ip, listen_port=listen_port):
            for filename, addr in files_and_addrs:
                logging.info("Upload '{}' via TFTP to address {:#x}".format(filename, addr))
                tmp_filename = os.path.join(tmpdir, str(num))
                num += 1
                shutil.copyfile(filename, tmp_filename)
                check_received(filename, os.path.getsize(tmp_filename), u_boot_client.tftp(addr, tmp_filename))


# -------------------------------------------------------------------------------------------------
def download_files_via_tftp(uboot, files_addrs_sizes, listen_ip, listen_port=TFTP_SERVER_DEFAULT_PORT):
    import tempfile
    import shutil

    with tempfile.TemporaryDirectory() as tmpdir:
        num = 0
        received = []
        with TftpContext(tmpdir, listen_ip=listen_ip, listen_port=listen_port):
            for filename, addr, size in files_addrs_sizes:
                logging.info("Download {} bytes from {:#x} to '{}' via TFTP".format(size, addr, filename))
                tmp_filename = os.path.join(tmpdir, str(num))
                num += 1
                uboot.tftp(addr, tmp_filename, size)
                received.append((tmp_filename, filename, size))

        # The server is stopped now, so the files are complete
        for tmp_filename, filename, size in received:
            actual = os.path.getsize(tmp_filename) if os.path.exists(tmp_filename) else 0
            if actual != size:
                raise HiburnError("Download to {} failed: received {} of {} bytes.".format(filename, actual, size))
            shutil.copyfile(tmp_filename, filename)
