"""Hardware-free stand-ins for the device connection (Constitution IV)."""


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
