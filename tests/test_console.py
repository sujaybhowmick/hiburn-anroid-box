"""Reaching the bootloader console (spec 002: Stories 1 and 2). Written test-first (Constitution IV)."""
import sys
from pathlib import Path

import pytest

import hiburn_app
from hiburn import utils
from hiburn.u_boot_client import CTRL_C, UBootClient
from fakes import BOX_CAPACITY, BOX_MMCINFO, FakeConsole

BOOT_LOG = (Path(__file__).parent / "fixtures" / "hi3798mv100_boot.log").read_bytes()
AUTOBOOT = b"Press Ctrl+C to stop autoboot\r\n"
UNTIL_AUTOBOOT = BOOT_LOG[:BOOT_LOG.index(AUTOBOOT) + len(AUTOBOOT)]

PROMPT = b"fastboot# "
ANSWER = b"<INTERRUPT>\r\n" + PROMPT  # to a Ctrl-C at the prompt
# Captured from the box on 2026-12-23: what follows AUTOBOOT when many Ctrl-C are already waiting.
INTERRUPTED = b"fastboot# <INTERRUPT>\r\n" * 16 + PROMPT
ENV = b"bootdelay=0\r\nbaudrate=115200\r\n\r\nEnvironment size: 30/65532 bytes\r\n"
ENV_LINES = ["bootdelay=0", "baudrate=115200", "", "Environment size: 30/65532 bytes"]


def _client(console, **kwargs):
    return UBootClient(console, clock=console.clock, **kwargs)


def _run_cli(monkeypatch, console, *args):
    monkeypatch.setattr("serial.Serial", lambda **kwargs: console)
    monkeypatch.setattr("time.monotonic", console.clock)
    monkeypatch.setattr(sys, "argv", ["hiburn", "--serial", "/dev/fake", *args])
    hiburn_app.main()


# --- reaching the prompt ----------------------------------------------------------

def test_reaches_fastboot_prompt_after_box_startup():
    """FR-001: the box's own startup log and prompts, as captured."""
    console = FakeConsole([UNTIL_AUTOBOOT, INTERRUPTED], replies={"printenv": ENV})
    client = _client(console)
    client.fetch_console()
    assert client.printenv() == ENV_LINES
    assert "CPU:           Hi3798Mv100 " in client.startup_log


@pytest.mark.parametrize("chunks", [
    [b"fast", b"boot# "],
    [b"\x00\x00fastboot# "],
    [b"\x00", b"fastboot# "],
    [b"fastboot# ^C"],
], ids=["split", "nulls", "null-then-prompt", "leftover-input"])
def test_prompt_variants_match(chunks):
    console = FakeConsole([b"boot\r\n", *chunks], replies={"printenv": ENV})
    client = _client(console)
    client.fetch_console()
    assert client.printenv() == ENV_LINES


@pytest.mark.parametrize("text", [b"type fastboot# now", b"root@Hi3798MV100:/ # "],
                         ids=["mid-line", "android-shell"])
def test_lookalikes_do_not_match(text):
    """Text after the lookalike is still read as startup output."""
    console = FakeConsole([text, b"\r\n", b"later\r\n", PROMPT])
    client = _client(console)
    client.fetch_console()
    assert "later" in client.startup_log


# --- interrupting startup ---------------------------------------------------------

def test_ctrl_c_is_sent_at_least_every_50_ms_until_the_prompt():
    """FR-002: with bootdelay=0 the bootloader may look for Ctrl-C only once."""
    console = FakeConsole([2.0, UNTIL_AUTOBOOT, 1.0, PROMPT])
    _client(console).fetch_console()

    times = [0.0] + [when for when, data in console.writes if data == CTRL_C]
    assert times[-1] >= 3.0
    assert max(b - a for a, b in zip(times, times[1:])) <= 0.0501
    prompt_read_at = 3.0 + 0.001 * UNTIL_AUTOBOOT.count(b"\n")
    assert times[-1] <= prompt_read_at + 0.05


def test_leftover_prompts_do_not_reach_the_next_command():
    leftovers = [b"<INTERRUPT>\r\n", PROMPT] * 4
    console = FakeConsole([UNTIL_AUTOBOOT, PROMPT, *leftovers], replies={"printenv": ENV})
    client = _client(console)
    client.fetch_console()
    assert client.printenv() == ENV_LINES


def test_draining_is_bounded():
    """A console that never goes quiet must not block forever."""
    console = FakeConsole([PROMPT] + [b"noise\r\n", 0.1] * 1000)
    _client(console).fetch_console()
    assert console.now < 5


def test_read_timeout_is_restored():
    console = FakeConsole([PROMPT])
    client = _client(console)
    before = console.timeout
    client.fetch_console()
    assert console.timeout == before == 0.5


# --- command line -----------------------------------------------------------------

def test_cli_printenv_after_power_cycle(monkeypatch, capsys):
    console = FakeConsole([UNTIL_AUTOBOOT, PROMPT], replies={"printenv": ENV})
    _run_cli(monkeypatch, console, "--reset-cmd", "true", "printenv")
    assert capsys.readouterr().out == "\n".join(ENV_LINES) + "\n"


def test_cli_no_fetch_printenv(monkeypatch, capsys):
    """FR-007: works at the box's prompt without naming the device."""
    console = FakeConsole(replies={"printenv": ENV}, on_ctrl_c=ANSWER)
    _run_cli(monkeypatch, console, "--no-fetch", "printenv")
    assert capsys.readouterr().out == "\n".join(ENV_LINES) + "\n"


@pytest.mark.parametrize("prompt", [b"myboard> ", b"other$ ", PROMPT, b"hisilicon # "])
def test_cli_extra_prompts_add_to_builtin_ones(monkeypatch, capsys, prompt):
    """FR-003: repeatable, surrounding spaces ignored, built-in prompts kept."""
    console = FakeConsole([b"boot\r\n", prompt], replies={"printenv": ENV}, prompt=prompt)
    _run_cli(monkeypatch, console, "--reset-cmd", "true",
             "--prompt", " myboard> ", "--prompt", "other$", "printenv")
    assert capsys.readouterr().out == "\n".join(ENV_LINES) + "\n"


def test_cli_extra_prompts_over_telnet(monkeypatch, capsys):
    console = FakeConsole(replies={"printenv": ENV}, prompt=b"myboard> ",
                          on_ctrl_c=b"<INTERRUPT>\r\nmyboard> ")
    monkeypatch.setattr("hiburn.serial_over_telnet.SerialOverTelnet", lambda host, port: console)
    monkeypatch.setattr("time.monotonic", console.clock)
    monkeypatch.setattr(sys, "argv", ["hiburn", "--serial-over-telnet", "4000", "--no-fetch",
                                      "--prompt", "myboard>", "printenv"])
    hiburn_app.main()
    assert capsys.readouterr().out == "\n".join(ENV_LINES) + "\n"


@pytest.mark.parametrize("value", ["", "  "])
def test_cli_empty_prompt_is_rejected(monkeypatch, capsys, value):
    with pytest.raises(SystemExit) as error:
        _run_cli(monkeypatch, FakeConsole(), "--no-fetch", "--prompt", value, "printenv")
    assert error.value.code == 2
    assert "prompt must not be empty" in capsys.readouterr().err


# --- existing cameras (characterization: passes before the change too) ------------

def test_camera_printenv_unchanged(monkeypatch, capsys):
    """FR-014."""
    prompt = b"hisilicon # "
    console = FakeConsole([b"U-Boot 2010.06\r\n", b"Hit any key to stop autoboot:  1\r\n",
                           prompt, b"<INTERRUPT>\r\n", prompt],
                          replies={"printenv": ENV}, prompt=prompt)
    _run_cli(monkeypatch, console, "--reset-cmd", "true", "printenv")
    assert capsys.readouterr().out == "\n".join(ENV_LINES) + "\n"


# --- Story 2: explaining why the console was not reached --------------------------

def _fetch_error(script, **kwargs):
    console = FakeConsole(script)
    with pytest.raises(utils.HiburnError) as error:
        _client(console).fetch_console(**kwargs)
    return console, str(error.value)


@pytest.mark.parametrize("script", [[], [b"\x00", b"\x00\r\n"]], ids=["silence", "nulls-only"])
def test_nothing_received(script):
    """FR-005, SC-002."""
    console, message = _fetch_error(script, timeout=60)
    assert 60 <= console.now <= 65
    assert "nothing received" in message.lower()
    for hint in ("power", "wiring", "port", "baud rate"):
        assert hint in message


def test_unknown_prompt_shows_last_lines():
    lines = [b"line %d\r\n" % i for i in range(20)]
    console, message = _fetch_error([*lines, b"mystery# "], timeout=60)
    assert 60 <= console.now <= 65
    assert "--prompt" in message
    assert "mystery#" in message and "line 11" in message
    assert "line 10" not in message, "only the last 10 lines"


def test_time_limit_applies_to_a_console_that_keeps_talking():
    console, message = _fetch_error([b"noise\r\n", 0.5] * 500, timeout=10)
    assert 10 <= console.now <= 15
    assert "--prompt" in message


def test_operating_system_started_fails_at_once():
    """Replays the box's real startup when nothing interrupts it."""
    console, message = _fetch_error([BOOT_LOG], timeout=60)
    assert console.now < 1
    assert "not interrupted" in message and "power cycle" in message.lower()


@pytest.mark.parametrize("on_ctrl_c", [b"", b"^C\r\n130|root@Hi3798MV100:/ # "],
                         ids=["silence", "android-shell"])
def test_no_fetch_without_prompt_fails_and_sends_no_command(monkeypatch, capsys, on_ctrl_c):
    console = FakeConsole(on_ctrl_c=on_ctrl_c)
    with pytest.raises(SystemExit) as error:
        _run_cli(monkeypatch, console, "--no-fetch", "printenv")
    assert error.value.code == 1
    assert console.now <= 5.5
    assert "without --no-fetch" in capsys.readouterr().err
    assert set(console.written()) == {CTRL_C}, "a newline could repeat the last command"


def test_cli_failure_is_a_message_not_a_traceback(monkeypatch, capsys):
    console = FakeConsole()
    with pytest.raises(SystemExit) as error:
        _run_cli(monkeypatch, console, "--reset-cmd", "true", "printenv")
    captured = capsys.readouterr()
    assert error.value.code == 1
    assert 60 <= console.now <= 65, "default limit"
    assert "nothing received" in captured.err.lower() and "Traceback" not in captured.err
    assert captured.out == ""


def test_cli_console_timeout_starts_after_power_reset(monkeypatch):
    console = FakeConsole()

    def slow_reset(cmd):
        console.now += 30
    monkeypatch.setattr(hiburn_app, "reset_power", slow_reset)
    with pytest.raises(SystemExit) as error:
        _run_cli(monkeypatch, console, "--console-timeout", "7.5", "printenv")
    assert error.value.code == 1
    assert 37.5 <= console.now <= 42.5


@pytest.mark.parametrize("value", ["0", "-1", "nan", "soon"])
def test_cli_bad_console_timeout_is_rejected(monkeypatch, capsys, value):
    with pytest.raises(SystemExit) as error:
        _run_cli(monkeypatch, FakeConsole(), "--console-timeout", value, "printenv")
    assert error.value.code == 2
    assert "argument --console-timeout" in capsys.readouterr().err


def test_running_operating_system_is_named_instead_of_suggesting_its_prompt(monkeypatch, capsys):
    """Passing the Android prompt with --prompt would send U-Boot commands to a root shell."""
    console = FakeConsole(on_ctrl_c=b"^C\r\n130|root@Hi3798MV100:/ # ")
    with pytest.raises(SystemExit) as error:
        _run_cli(monkeypatch, console, "--no-fetch", "printenv")
    message = capsys.readouterr().err
    assert error.value.code == 1
    assert "running Android or Linux" in message and "Power cycle" in message
    assert "without --no-fetch" in message and "--prompt" not in message


@pytest.mark.parametrize("text", [b"root@Hi3798MV100:/ # ", b"^C130|root@Hi3798MV100:/ # ",
                                  b"shell@box:/ $ ", b"root@Hi3798MV100:/ # \r\nrtk_btusb: noise\r\n"])
def test_shell_prompts_are_recognised(text):
    _, message = _fetch_error([text], timeout=1)
    assert "running Android or Linux" in message


# --- eMMC commands (spec 003) -----------------------------------------------------

def test_mmc_info_returns_capacity():
    """The box's own output, as captured."""
    console = FakeConsole(replies={"mmcinfo 0": BOX_MMCINFO})
    assert _client(console).mmc_info() == BOX_CAPACITY


@pytest.mark.parametrize("reply", [
    b"", b"No MMC card found\r\n", BOX_MMCINFO.replace(b"Capacity: 7818182656", b"Capacity: 0"),
    BOX_MMCINFO.replace(b"Rd Block Len: 512", b"Rd Block Len: 4096"),
], ids=["silent", "no-card", "zero", "other-block-size"])
def test_mmc_info_without_usable_storage_is_an_error(reply):
    console = FakeConsole(replies={"mmcinfo 0": reply})
    with pytest.raises(utils.HiburnError, match="eMMC"):
        _client(console).mmc_info()


READ_OK = b"\r\nMMC read: dev # 0, block # 102400, count 32768 ... 32768 blocks read: OK\r\n\r\n88288745 Bytes/s\r\n"


def test_mmc_read_sends_hex_and_accepts_the_real_reply():
    """Spec 003, research R1: U-Boot reads all numbers as hex."""
    console = FakeConsole(replies={"mmc read 0 0x2000000 0x19000 0x8000": READ_OK})
    _client(console).mmc_read(0x2000000, 102400, 32768)


@pytest.mark.parametrize("reply", [
    b"",
    READ_OK.replace(b"32768 blocks read: OK", b"100 blocks read: ERROR"),
    READ_OK.replace(b"32768 blocks read: OK", b"100 blocks read: OK"),
    READ_OK.replace(b"# 102400", b"# 102401"),
    READ_OK.replace(b"count 32768", b"count 32767"),
    READ_OK.replace(b"dev # 0", b"dev # 1"),
    READ_OK.replace(b"read", b"written"),
], ids=["silent", "error", "short", "other-block", "other-count", "other-device", "not-a-read"])
def test_mmc_read_failure_is_an_error(reply):
    console = FakeConsole(replies={"*": reply})
    with pytest.raises(utils.HiburnError, match="102400"):
        _client(console).mmc_read(0x2000000, 102400, 32768)


CRC_OK = b"CRC32 for 02000000 ... 02ffffff ==> 86175ebf\r\n"


def test_crc32_accepts_the_real_reply():
    console = FakeConsole(replies={"crc32 0x2000000 0x1000000": CRC_OK})
    assert _client(console).crc32(0x2000000, 0x1000000) == 0x86175EBF


@pytest.mark.parametrize("reply", [
    b"", CRC_OK.replace(b"02000000", b"03000000"), CRC_OK.replace(b"02ffffff", b"02fffffe"),
    CRC_OK.replace(b"86175ebf", b"86175eb"),
], ids=["silent", "other-start", "other-end", "cut"])
def test_crc32_unexpected_reply_is_an_error(reply):
    console = FakeConsole(replies={"*": reply})
    with pytest.raises(utils.HiburnError, match="checksum"):
        _client(console).crc32(0x2000000, 0x1000000)


def test_cli_garbled_echo_has_no_traceback(monkeypatch, capsys):
    """Spec 003, contracts/cli.md: every failure is a message and exit code 1."""
    console = FakeConsole(on_ctrl_c=ANSWER)
    send = console.write

    def write(data):
        send(data)
        if data != CTRL_C:
            console.script.append(b"prinxenv\r\n" + PROMPT)
    console.write = write
    with pytest.raises(SystemExit) as error:
        _run_cli(monkeypatch, console, "--no-fetch", "printenv")
    assert error.value.code == 1
    assert "prinxenv" in capsys.readouterr().err
