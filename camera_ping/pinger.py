"""Ping one host with the system `ping` command and count the replies.

Replies are counted by looking for "TTL=" in the output. Windows translates
the rest of the ping output into the system language (Arabic, German, ...),
but "TTL=" stays in English, so this works on any Windows language.
"""

from __future__ import annotations

import re
import subprocess
import sys
from dataclasses import dataclass
from enum import Enum

PING_COUNT = 4
TIMEOUT_MS = 1000

IS_WINDOWS = sys.platform.startswith("win")


class Status(str, Enum):
    UP = "Up"  # every ping answered
    UNSTABLE = "Unstable"  # some pings answered
    DOWN = "Down"  # no answer
    INVALID = "Invalid IP"  # nothing valid to ping
    PENDING = "Pinging"  # waiting for the result
    NOT_RUN = "Not checked"


@dataclass
class PingResult:
    status: Status
    replies: int = 0
    sent: int = PING_COUNT
    avg_ms: float | None = None
    error: str | None = None  # set when ping itself could not run

    @property
    def replies_text(self) -> str:
        if self.status in (Status.INVALID, Status.PENDING, Status.NOT_RUN):
            return ""
        return f"{self.replies}/{self.sent}"


def status_for(replies: int, sent: int) -> Status:
    if replies <= 0:
        return Status.DOWN
    if replies >= sent:
        return Status.UP
    return Status.UNSTABLE


_NUM_AFTER_EQ = re.compile(rb"[=<]\s*(\d+(?:[.,]\d+)?)")
_LINUX_TIME = re.compile(rb"time[=<]\s*(\d+(?:\.\d+)?)", re.I)


def parse_windows_output(out: bytes) -> tuple[int, list[float]]:
    """Reply lines look like (English / Arabic Windows):
        Reply from 10.0.0.5: bytes=32 time=3ms TTL=64
        الرد من 10.0.0.5: البايتات=32 الوقت<1 مللي ثانية TTL=64
    The time is the last "=n" or "<n" before "TTL=", whatever the language.
    """
    replies, times = 0, []
    for line in out.splitlines():
        idx = line.find(b"TTL=")
        if idx < 0:
            continue
        replies += 1
        nums = _NUM_AFTER_EQ.findall(line[:idx])
        if len(nums) >= 2:  # bytes=32 first, then the time
            times.append(float(nums[-1].replace(b",", b".")))
    return replies, times


def parse_unix_output(out: bytes) -> tuple[int, list[float]]:
    """64 bytes from 10.0.0.5: icmp_seq=1 ttl=64 time=0.42 ms"""
    replies, times = 0, []
    for line in out.splitlines():
        if b"ttl=" not in line.lower():
            continue
        replies += 1
        m = _LINUX_TIME.search(line)
        if m:
            times.append(float(m.group(1)))
    return replies, times


def ping_command(ip: str, count: int = PING_COUNT, timeout_ms: int = TIMEOUT_MS) -> list[str]:
    if IS_WINDOWS:
        return ["ping", "-n", str(count), "-w", str(timeout_ms), ip]
    if sys.platform == "darwin":
        return ["ping", "-c", str(count), "-W", str(timeout_ms), "-i", "0.2", ip]
    secs = max(1, round(timeout_ms / 1000))
    return ["ping", "-c", str(count), "-W", str(secs), "-i", "0.2", ip]


def ping(ip: str | None, count: int = PING_COUNT, timeout_ms: int = TIMEOUT_MS) -> PingResult:
    if not ip:
        return PingResult(Status.INVALID, 0, count)
    kwargs = {}
    if IS_WINDOWS:
        kwargs["creationflags"] = 0x08000000  # CREATE_NO_WINDOW: no console flash
    try:
        proc = subprocess.run(
            ping_command(ip, count, timeout_ms),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL,
            timeout=count * (timeout_ms / 1000 + 1) + 5,
            **kwargs,
        )
        out = proc.stdout
    except subprocess.TimeoutExpired as e:
        out = e.stdout or b""
    except OSError as e:
        return PingResult(Status.DOWN, 0, count, error=f"Could not run the ping command: {e}")

    parse = parse_windows_output if IS_WINDOWS else parse_unix_output
    replies, times = parse(out)
    replies = min(replies, count)
    avg = round(sum(times) / len(times), 1) if times else None
    return PingResult(status_for(replies, count), replies, count, avg)
