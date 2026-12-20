"""Protocol of the lamps with Bluetooth and Zigbee, firmware 3.x (no I/O).

The login is the same as for the classic lamps. After that every packet is a type byte
and one AES block with Zigbee like commands, without counter or nonce.

Based on the protocol description of paul-schoettl/awox-mesh (MIT) and
BastiAKA/awoxble2mqtt-api (Apache-2.0), Copyright (c) the respective authors.
"""

from __future__ import annotations

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

from homeassistant.util.color import color_hs_to_RGB, color_RGB_to_hs

from .protocol import (
    DEST_ALL,
    EFFECT_CANDLE,
    EFFECT_PRESETS,
    MAX_MIRED,
    MIN_MIRED,
    Action,
    Brightness,
    Color,
    Effect,
    InfoReport,
    LampStatus,
    Power,
    Report,
    StatusReport,
    Temperature,
    encrypt,
    from_range,
    to_range,
)

# High byte of the product code
PRODUCT_FAMILY = 0x20

TYPE_COMMAND = 0x00
TYPE_GROUP_COMMAND = 0x01
TYPE_QUERY = 0x02
# Status of the connected lamp and of the ones behind it
TYPES_STATUS = (0x80, 0x82)

CLUSTER_ON_OFF = b"\x06\x00"
CLUSTER_LEVEL = b"\x08\x00"
CLUSTER_COLOR = b"\x00\x03"
QUERY_STATUS = 0x0A

BRIGHTNESS_RANGE = (2, 254)
MAX_HUE_SAT = 254
TRANSITION = b"\x02\x00"
SEQUENCE_STEP = (3072).to_bytes(2, "little")


def crc8(data: bytes) -> int:
    """Reflected CRC-8 with polynomial 0x36."""
    crc = 0
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ 0x6C if crc & 1 else crc >> 1
    return crc


def decrypt(key: bytes, block: bytes) -> bytes:
    """Reverse protocol.encrypt."""
    decryptor = Cipher(algorithms.AES(key[::-1]), modes.ECB()).decryptor()
    return decryptor.update(block[::-1])[::-1]


class ComboCodec:
    """Codec of the lamps with Bluetooth and Zigbee."""

    interval = 0.35
    # Status requests reach the whole mesh, commands only the connected lamp
    relays = False

    def __init__(self, key: bytes) -> None:
        """Initialize the codec."""
        self._key = key

    def _build(self, packet_type: int, body: bytes) -> bytes:
        data = bytes((len(body),)) + body
        data = bytes((crc8(data),)) + data
        return bytes((packet_type,)) + encrypt(self._key, data[:16]) + data[16:]

    def _command(self, dest: int, cluster: bytes, data: bytes) -> bytes:
        return self._build(
            TYPE_GROUP_COMMAND if dest >> 8 == 0x80 else TYPE_COMMAND,
            dest.to_bytes(2, "big") + b"\x01" + cluster + data,
        )

    def encode(self, dest: int, action: Action) -> bytes:
        """Build the packet of a command."""
        match action:
            case Power(on=on):
                return self._command(dest, CLUSTER_ON_OFF, bytes((on,)))
            case Brightness(value=value):
                level = to_range(value, BRIGHTNESS_RANGE)
                data = bytes((0x04, level)) + TRANSITION + bytes(3)
                return self._command(dest, CLUSTER_LEVEL, data)
            case Color(rgb=rgb):
                hue, saturation = color_RGB_to_hs(*rgb)
                data = bytes(
                    (
                        0x06,
                        round(hue * MAX_HUE_SAT / 360),
                        round(saturation * MAX_HUE_SAT / 100),
                    )
                )
                return self._command(dest, CLUSTER_COLOR, data + TRANSITION)
            case Temperature(kelvin=kelvin):
                mired = min(max(round(1_000_000 / kelvin), MIN_MIRED), MAX_MIRED)
                data = b"\x0a" + mired.to_bytes(2, "little") + TRANSITION
                return self._command(dest, CLUSTER_COLOR, data)
            case Effect(name=name):
                if name == EFFECT_CANDLE:
                    return self._command(dest, CLUSTER_LEVEL, b"\x10\x01\x01")
                data = bytes((EFFECT_PRESETS[name], 0x01)) + SEQUENCE_STEP
                return self._command(dest, CLUSTER_COLOR, data)

    def query_status(self, dest: int = DEST_ALL) -> bytes:
        """Build a request for the status."""
        return self._build(
            TYPE_QUERY, bytes((QUERY_STATUS,)) + dest.to_bytes(2, "little")
        )

    def query_info(self, dest: int) -> list[bytes]:
        """Product and address are part of the status."""
        return [self.query_status(dest)]

    def query_power(self, dest: int) -> list[bytes]:
        """No known product of this generation measures."""
        return []

    def decode(self, packet: bytes) -> list[Report]:
        """Parse a notification: status with product and address."""
        if len(packet) < 19 or packet[0] not in TYPES_STATUS:
            return []
        data = decrypt(self._key, packet[1:17]) + packet[17:]
        mesh_id = int.from_bytes(data[:2], "little")
        # There is no checksum, the product family shows if the key was right
        if not mesh_id or data[6] != PRODUCT_FAMILY:
            return []
        mode = data[12]
        color_mode = bool(mode & 0x02)
        status = LampStatus(
            online=True,
            on=bool(mode & 0x01),
            color_mode=color_mode,
            sequence=bool(mode & 0x04),
            candle=bool(mode & 0x10),
            brightness=from_range(data[13], BRIGHTNESS_RANGE),
        )
        mired = int.from_bytes(data[14:16], "little")
        if MIN_MIRED <= mired <= 500:
            status.kelvin = round(1_000_000 / mired)
        if color_mode:
            status.rgb = color_hs_to_RGB(
                min(data[16], MAX_HUE_SAT) * 360 / MAX_HUE_SAT,
                min(data[17], MAX_HUE_SAT) * 100 / MAX_HUE_SAT,
            )
        return [
            StatusReport(mesh_id, status),
            InfoReport(
                mesh_id,
                int.from_bytes(data[5:7], "little"),
                data[7:11][::-1].hex(":").upper(),
            ),
        ]
