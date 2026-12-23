import serial
import logging
import re
import time
from . import ymodem
from .utils import HiburnError


ENCODING = "ascii"
LF = b"\n"
CTRL_C = b"\x03"
PROMPTS = ("hisilicon #", "Zview #", "xmtech #", "hi3516dv300 #", "hi3519a #", "U-Boot>", "hi3516d #", "XiaoYi#", "hi3516cv500 #", "16dv300 #", "fastboot#")
READ_TIMEOUT = 0.5
FETCH_READ_TIMEOUT = 0.04  # plus the time to receive a line, keeps Ctrl-C at most 50 ms apart
DRAIN_QUIET_TIME = 0.3
DRAIN_MAX_TIME = 3
CHECK_CONSOLE_TIMEOUT = 5
SHOWN_LOG_LINES = 10
OS_SHELL_PROMPT = re.compile(r"(^|\||\^C)[\w.-]+@[\w.-]+:\S*\s*[#$]")  # e.g. "130|root@Hi3798MV100:/ #"


def bytes_to_string(line):
    return line.decode(ENCODING, errors="replace").rstrip("\r\n")


class UBootClient:
    @classmethod
    def create_with_serial(cls, extra_prompts=(), **kwargs):
        return cls(serial.Serial(**kwargs), extra_prompts=extra_prompts)

    @classmethod
    def create_with_serial_over_telnet(cls, host, port, extra_prompts=()):
        from .serial_over_telnet import SerialOverTelnet
        return cls(SerialOverTelnet(host, port), extra_prompts=extra_prompts)

    def __init__(self, conn, prompts=PROMPTS, extra_prompts=(), clock=None):
        self.s = conn
        self.s.timeout = READ_TIMEOUT
        self.prompts = tuple(prompts) + tuple(extra_prompts)
        self.clock = clock or time.monotonic
        self.startup_log = []  # lines received while waiting for the console
        logging.debug("UBootClient for {} constructed".format(self.s))

    def _is_prompt(self, line):
        for prompt in self.prompts:
            if line.startswith(prompt):
                return True
        return False

    def _readline(self, raw=False):
        line = self.s.readline()
        if line:
            logging.debug("<< {}".format(line))
        return line if raw else bytes_to_string(line)

    def _write(self, data):
        if isinstance(data, str):
            data = data.encode(ENCODING)
        self.s.write(data)
        logging.debug(">> {}".format(data))

    def fetch_console(self, timeout=60):
        """ Wait for running U-Boot and try to enter console mode, give up after `timeout` seconds
        """
        self.startup_log = []
        self.s.reset_input_buffer()
        self.s.timeout = FETCH_READ_TIMEOUT
        try:
            self._interrupt_startup(timeout)
            self._drain()
        finally:
            self.s.timeout = READ_TIMEOUT

        logging.info("U-Boot console is fetched")

    def check_console(self, timeout=CHECK_CONSOLE_TIMEOUT):
        """ Make sure U-Boot's console is already there.
        Ctrl-C is used because U-Boot repeats the last command when it gets an empty line.
        """
        try:
            self.fetch_console(timeout=min(timeout, CHECK_CONSOLE_TIMEOUT))
        except HiburnError as error:
            raise HiburnError("{}\nThe console is not ready, retry without --no-fetch.".format(error)) from None

    def _interrupt_startup(self, timeout):
        """ Keep sending Ctrl-C until a prompt appears at the start of a line.
        With 'bootdelay=0' U-Boot may check for a key only once, so one has to be already waiting.
        """
        logging.debug("Wait for prompt...")
        deadline = self.clock() + timeout
        pending = b""  # a prompt has no line ending, so it may arrive in several reads
        while True:
            self._write(CTRL_C)
            pending += self._readline(raw=True)
            line = bytes_to_string(pending).lstrip("\x00")
            if self._is_prompt(line):
                logging.debug("Prompt received")
                return
            if pending.endswith(LF):
                self.startup_log.append(line)
                pending = b""
                if line.startswith("Starting kernel"):
                    raise HiburnError(
                        "Startup was not interrupted: the operating system is starting.\n"
                        "Power cycle the device and retry."
                    )
            if self.clock() >= deadline:
                raise HiburnError(self._explain_timeout(timeout, self.startup_log + [line] * bool(pending)))

    @staticmethod
    def _explain_timeout(timeout, lines):
        lines = [line for line in (l.strip("\x00").rstrip() for l in lines) if line]
        if not lines:
            return (
                "Nothing received from the device in {:g} seconds.\n"
                "Check its power, the wiring, the serial port and the baud rate.".format(timeout)
            )
        if any(OS_SHELL_PROMPT.search(line) for line in lines[-SHOWN_LOG_LINES:]):
            return (
                "The device is running Android or Linux, not U-Boot.\n"
                "Power cycle it when hiburn asks for that."
            )
        return (
            "No known U-Boot prompt appeared in {:g} seconds. Last lines received:\n{}\n"
            "If the last one is your device's prompt, pass it with --prompt."
        ).format(timeout, "\n".join("  " + line for line in lines[-SHOWN_LOG_LINES:]))

    def _drain(self):
        """ Drop the extra prompts caused by repeated Ctrl-C, so the next command doesn't read them
        """
        deadline = self.clock() + DRAIN_MAX_TIME
        quiet_since = self.clock()
        while self.clock() < deadline and self.clock() - quiet_since < DRAIN_QUIET_TIME:
            if self._readline(raw=True):
                quiet_since = self.clock()

    def write_command(self, cmd):
        self._write(cmd + "\n")
        echoed = self._readline()
        if not echoed.endswith(cmd):
            raise RuntimeError("echoed data '{}' doesn't match input '{}'".format(echoed, cmd))

    @staticmethod
    def _check_known_command(line):
        if line.startswith("Unknown command '"):
            raise HiburnError("The device's U-Boot can't do this: {}".format(line))

    def read_response(self, timeout=None, raw=False):
        """ Read lines from serial port till prompt line is received or timeout exceeded
        """

        response = []
        if timeout is not None:
            logging.debug("Read response with timeout={}...".format(timeout))
            self.s.timeout = timeout
        
        while True:
            line = self._readline(raw=True)
            if (not line) and (timeout is not None):
                break  # readline timeout exceeded
            line = bytes_to_string(line)
            if line.strip() in self.prompts:
                break  # prompt line is received
            self._check_known_command(line)
            response.append(line)

        self.s.timeout = READ_TIMEOUT  # restore original timeout
        return response

    # simple wraps for U-Boot commands are below
    def printenv(self):
        self.write_command("printenv")
        return self.read_response()

    def setenv(self, **kwargs):
        for k, v in kwargs.items():
            sv = str(v)
            sv = sv.replace(";", "\\;")
            self.write_command("setenv {} {}".format(k, sv))
            self.read_response()

    def ping(self, addr):
        self.write_command("ping {}".format(addr))
        return self.read_response()

    def tftp(self, addr, file_name, size=None):
        if size is None:  # host -> device
            self.write_command("tftp {:#x} {}".format(addr, file_name))
        else:  # device -> host
            self.write_command("tftp {:#x} {} {:#x}".format(addr, file_name, size))
        return self.read_response()

    def bootm(self, uimage_addr, wait=True):
        self.write_command("bootm {:#x}".format(uimage_addr))
        if not wait:
            return
        return self.read_response(timeout=5)

    def sf_probe(self, args):
        self.write_command("sf probe {}".format(args))
        return self.read_response()

    def sf_read(self, dst_addr, flash_offset, size):
        self.write_command("sf read {:#x} {:#x}".format(dst_addr, flash_offset, size))
        return self.read_response()

    def loady(self, addr, data, long=True):
        self.write_command("loady {:#x}".format(addr))
        self._check_known_command(self._readline())
        ymodem.YModem(self.s).transmit(data, long=long)
        return self.read_response()
