"""Local link to BoxLo devices on your own network (firmware 8.1.0 and later).

Used only when the BoxLo service can't be reached, so finds keep working with the
internet down. Each message is signed with that device's own key from BoxLo
(HMAC-SHA256) and carries a counter, so it can't be faked or replayed.
"""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import time

LOCAL_PORT = 4210
LOCAL_MIN_FW = (8, 1, 0)

_last_ctr = 0


def _ver(v: str | None) -> tuple[int, int, int]:
    parts = [int(p) if p.isdigit() else 0 for p in str(v or "0").split(".")[:3]]
    while len(parts) < 3:
        parts.append(0)
    return tuple(parts)  # type: ignore[return-value]


def can_local(device: dict | None) -> bool:
    """True when this device can take local commands."""
    if not device:
        return False
    return bool(device.get("lan_ip")) and len(device.get("local_key") or "") == 32 and _ver(device.get("fw")) >= LOCAL_MIN_FW


def packet(key: str, cmd: str, led_from: int = 0, led_to: int = 0, hex_colour: str = "000000", flash: int = 0) -> bytes:
    global _last_ctr
    ctr = max(int(time.time() * 1000), _last_ctr + 1)
    _last_ctr = ctr
    body = f"BXL1|{ctr}|{cmd}|{int(led_from)}|{int(led_to)}|{(hex_colour or '000000').lstrip('#')[:6]}|{1 if flash else 0}"
    sig = hmac.new(key.encode(), body.encode(), hashlib.sha256).hexdigest()
    return f"{body}|{sig}".encode()


class _Sender(asyncio.DatagramProtocol):
    pass


async def send(device: dict, cmd: str, led_from: int = 0, led_to: int = 0, hex_colour: str = "000000", flash: int = 0) -> None:
    """Send one signed command to a device on the local network (fire and forget)."""
    loop = asyncio.get_running_loop()
    transport, _ = await loop.create_datagram_endpoint(_Sender, remote_addr=(device["lan_ip"], LOCAL_PORT))
    try:
        transport.sendto(packet(device["local_key"], cmd, led_from, led_to, hex_colour, flash))
    finally:
        transport.close()
