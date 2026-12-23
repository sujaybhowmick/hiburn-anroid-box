"""Hardware-free stand-ins for the device connection (Constitution IV)."""
import random
import zlib
from pathlib import Path


class ConsoleIdle(AssertionError):
    """The code under test kept waiting on a console that has nothing more to say."""


class FakeConsole:
    """ Replays a scripted device on a fake clock, so nothing sleeps for real.

    Script items: bytes are received data, numbers are seconds of silence. Data without a newline at
    the end of an item is returned as a partial line after the read timeout, like pyserial does.
    `on_ctrl_c` is the answer to each Ctrl-C.
    `replies` maps a command to its output; the echo and the prompt are added automatically. The key "*" answers any other command.
    """

    def __init__(self, script=(), replies=None, prompt=b"fastboot# ", max_time=120, on_ctrl_c=b""):
        self.script = list(script)
        self.replies = replies or {}
        self.prompt = prompt
        self.max_time = max_time
        self.on_ctrl_c = on_ctrl_c
        self.timeout = None
        self.now = 0.0
        self.writes = []  # (time, data)

    def clock(self):
        return self.now

    def _pass_time(self, seconds):
        self.now += seconds
        if self.now > self.max_time:
            raise ConsoleIdle("still waiting after {} fake seconds".format(self.max_time))

    def _next_data(self):
        """ Return the next data item, or None if the read times out first
        """
        if not self.script:
            self._pass_time(self.timeout)
            return None
        item = self.script.pop(0)
        if isinstance(item, bytes):
            return item
        self._pass_time(min(item, self.timeout))
        if item > self.timeout:
            self.script.insert(0, item - self.timeout)
            return None
        return self._next_data()

    def readline(self):
        data = self._next_data()
        if data is None:
            return b""
        line, newline, rest = data.partition(b"\n")
        if newline:
            if rest:
                self.script.insert(0, rest)
            self.now += 0.001
        else:
            self._pass_time(self.timeout)
        return line + newline

    def read(self, size):
        data = self._next_data() or b""
        if data[size:]:
            self.script.insert(0, data[size:])
        return data[:size]

    def write(self, data):
        self.writes.append((self.now, data))
        if data == b"\x03" and self.on_ctrl_c:
            self.script.append(self.on_ctrl_c)
        command = data.decode("ascii").strip()
        reply = self.replies.get(command, self.replies.get("*"))
        if data.endswith(b"\n") and reply is not None:
            self.script.append(data.replace(b"\n", b"\r\n") + reply + self.prompt)

    def reset_input_buffer(self):
        pass

    def written(self):
        return [data for _, data in self.writes]


# Partition layout and storage of the user's Hi3798MV100 box, captured on 2026-12-23.
BOX_LAYOUT = (
    "1M(fastboot),1M(bootargs),10M(recovery),2M(deviceinfo),8M(baseparam),8M(pqparam),20M(logo),20M(logobak),"
    "40M(fastplay),40M(fastplaybak),40M(kernel),20M(misc),8M(userapi),8M(hibdrv),8M(qbflag),300M(qbdata),"
    "800M(system),1024M(userdata),600M(cache),50M(private),40M(tpspec),-(sdcard)"
)
BOX_CAPACITY = 7818182656
BOX_MMCINFO = (
    b"Device: himci v200\r\nManufacturer ID: 15\r\nOEM: 100\r\nName: 8GTF4 \r\nTran Speed: 52000000\r\n"
    b"Rd Block Len: 512\r\nMMC version 4.0\r\nHigh Capacity: Yes\r\nCapacity: 7818182656\r\nBus Width: 8-bit\r\n"
)
BLOCK = 512
SMALL_LAYOUT = "1M(fastboot),1M(bootargs),1M(deviceinfo),17M(system),1M(userdata),1M(cache),1M(private),-(sdcard)"
SMALL_CAPACITY = 32 << 20


class SparseBytes:
    """ Big memory of which only the written pages exist, the rest is zeros
    """
    PAGE = 4096

    def __init__(self):
        self.pages = {}

    def read(self, start, size):
        first, end = start // self.PAGE, start + size
        data = b"".join(self.pages.get(n, bytes(self.PAGE)) for n in range(first, -(-end // self.PAGE)))
        return data[start - first * self.PAGE:][:size]

    def write(self, start, data):
        view, pos = memoryview(data), 0
        while pos < len(view):
            number, offset = divmod(start + pos, self.PAGE)
            part = view[pos:pos + self.PAGE - offset]
            page = self.pages.get(number, bytes(self.PAGE))
            page = page[:offset] + bytes(part) + page[offset + len(part):]
            if any(page):
                self.pages[number] = page
            else:
                self.pages.pop(number, None)
            pos += len(part)


class FakeBox(FakeConsole):
    """ Simulated Hi3798MV100 box with memory and eMMC. Numbers are read as hex and printed in decimal,
    and an empty line repeats the last command, like on the real one.

    `add_fault` makes the n-th use of a command go wrong:
        error     stops halfway and says so
        skip      says OK but does nothing
        corrupt   one byte of the result is wrong
        no-reply  hangs before doing anything
        garbled   the last character is received wrong, and the box runs what it received
    """

    def __init__(self, layout=BOX_LAYOUT, capacity=BOX_CAPACITY, ethaddr="00:00:00:00:00:01", **kwargs):
        super().__init__(on_ctrl_c=b"<INTERRUPT>\r\nfastboot# ", **kwargs)
        self.capacity = capacity
        self.env = {"bootdelay": "0", "ethaddr": ethaddr}
        if layout is not None:
            self.env["bootargs"] = "console=ttyAMA0,115200 blkdevparts=mmcblk0:{} quiet".format(layout)
        self.memory = SparseBytes()
        self.emmc = SparseBytes()
        self.commands = []  # what the box has run
        self.faults = {}  # (command, number of the use) -> kind
        self.uses = {}
        self.tftp_running = False
        self._typed = ""
        self._last = ""

    def add_fault(self, command, kind, at=0):
        assert kind in ("error", "skip", "corrupt", "no-reply", "garbled")
        self.faults[command, at] = kind

    @staticmethod
    def _name(line):
        words = line.split()
        return " ".join(words[:2]) if words[:1] == ["mmc"] else "".join(words[:1])

    def write(self, data):
        self.writes.append((self.now, data))
        if data == b"\x03":
            self._typed = ""
            self.script.append(self.on_ctrl_c)
            return
        text = data.decode("ascii")
        typed, newline, rest = text.partition("\n")
        assert not rest, "commands must be sent one at a time"
        if typed:
            name = self._name(typed)
            if self.faults.get((name, self.uses.get(name, 0))) == "garbled":
                typed = typed[:-1] + ("1" if typed[-1] != "1" else "2")
        self._typed += typed
        self.script.append(typed.encode() + (b"\r\n" if newline else b""))
        if newline:
            line, self._typed = self._typed or self._last, ""
            self._last = line
            self._run(line)

    def _run(self, line):
        self.commands.append(line)
        name, args = self._name(line), line.split()
        use = self.uses[name] = self.uses.get(name, 0) + 1
        fault = self.faults.get((name, use - 1))
        if fault == "no-reply":
            return
        handler = getattr(self, "_do_" + name.replace(" ", "_").replace(".", "_"), None)
        reply = handler(args, fault) if handler else "Unknown command '{}' - try 'help'\n".format(args[0])
        self.script.append(reply.replace("\n", "\r\n").encode("ascii") + self.prompt)

    def _do_printenv(self, args, fault):
        lines = ["{}={}".format(*item) for item in self.env.items()]
        return "\n".join(lines) + "\n\nEnvironment size: {}/65532 bytes\n".format(sum(map(len, lines)))

    def _do_setenv(self, args, fault):
        self.env[args[1]] = " ".join(args[2:])
        return ""

    def _do_mmcinfo(self, args, fault):
        return BOX_MMCINFO.decode().replace("\r\n", "\n").replace(str(BOX_CAPACITY), str(self.capacity))

    @staticmethod
    def _flip(data):
        return bytes([data[0] ^ 1]) + data[1:]

    def _copy(self, args, fault, source, target, to_emmc):
        address, block, count = (int(arg, 16) for arg in args[3:6])
        assert args[2] == "0" and (block + count) * BLOCK <= self.capacity
        done = count // 2 if fault == "error" else count
        start, end = (address, block * BLOCK) if to_emmc else (block * BLOCK, address)
        if fault != "skip":
            data = source.read(start, done * BLOCK)
            target.write(end, self._flip(data) if fault == "corrupt" else data)
        return block, count, done, "OK" if done == count else "ERROR"

    def _do_mmc_read(self, args, fault):
        result = self._copy(args, fault, self.emmc, self.memory, to_emmc=False)
        return "\nMMC read: dev # 0, block # {}, count {} ... {} blocks read: {}\n\n88288745 Bytes/s\n".format(*result)

    def _do_mmc_write(self, args, fault):
        result = self._copy(args, fault, self.memory, self.emmc, to_emmc=True)
        return "\nMMC write: dev # 0, block # {}, count {} ... {} blocks written: {}\n".format(*result)

    def _do_crc32(self, args, fault):
        address, size = int(args[1], 16), int(args[2], 16)
        return "CRC32 for {:08x} ... {:08x} ==> {:08x}\n".format(
            address, address + size - 1, zlib.crc32(self.memory.read(address, size)))

    def _do_mw_l(self, args, fault):
        address, value, count = (int(arg, 16) for arg in args[1:4])
        self.memory.write(address, value.to_bytes(4, "little") * count)
        return ""

    def _do_tftp(self, args, fault):
        """ Moves real bytes between the served folder and memory, see `FakeTftpServer`
        """
        if not self.tftp_running:
            return "\nTFTP error: 'no server' (0)\n"
        address, path = int(args[1], 16), Path(args[2])
        if len(args) == 3:
            data = path.read_bytes()
            received = data[:len(data) // 2] if fault == "error" else data
            self.memory.write(address, self._flip(received) if fault == "corrupt" else received)
            return "Downloading: *\b####\ndone\nBytes transferred = {0} ({0:x} hex)\n".format(len(received))
        data = self.memory.read(address, int(args[3], 16))
        path.write_bytes(data[:len(data) // 2] if fault == "error" else
                         self._flip(data) if fault == "corrupt" else data)
        return "Uploading: *\b####\n\t {}.000 MB upload ok.\n".format(len(data) >> 20)

    def tftp_server(self):
        """ Return a stand-in for `utils.TftpContext`
        """
        box = self

        class FakeTftpServer:
            def __init__(self, root_dir, **kwargs):
                pass

            def __enter__(self):
                box.tftp_running = True
                return self

            def __exit__(self, *args):
                box.tftp_running = False

        return FakeTftpServer


def small_box(**kwargs):
    """ A box with little storage, filled with data, `system` needs two pieces
    """
    box = FakeBox(layout=SMALL_LAYOUT, capacity=SMALL_CAPACITY, **kwargs)
    box.emmc.write(0, random.Random(1).randbytes(SMALL_CAPACITY))
    return box
