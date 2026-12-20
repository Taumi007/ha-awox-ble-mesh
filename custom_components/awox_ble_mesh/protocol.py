"""Login and classic Telink mesh protocol of AwoX/EGLO lamps (no I/O).

Based on the MIT licensed work of Leiaz/python-awox-mesh-light and
fsaris/home-assistant-awox, Copyright (c) the respective authors.
"""

from __future__ import annotations

from dataclasses import dataclass
from secrets import randbelow
from typing import Protocol

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

CHAR_STATUS = "00010203-0405-0607-0809-0a0b0c0d1911"
CHAR_COMMAND = "00010203-0405-0607-0809-0a0b0c0d1912"
CHAR_PAIR = "00010203-0405-0607-0809-0a0b0c0d1914"

CMD_POWER = 0xD0
CMD_PRESET = 0xC8
CMD_CANDLE = 0xC9
CMD_COLOR = 0xE2
CMD_WHITE_TEMPERATURE = 0xF0
CMD_WHITE_BRIGHTNESS = 0xF1
CMD_COLOR_BRIGHTNESS = 0xF2
CMD_STATUS_QUERY = 0xDA
CMD_INFO_QUERY = 0xEA
CMD_GROUP_QUERY = 0xDD

REPORT_STATUS = 0xDB
REPORT_ONLINE = 0xDC
REPORT_ADDRESS = 0xD8
REPORT_INFO = 0xEB
REPORT_GROUPS = 0xD4

DEST_ALL = 0xFFFF
PACKET_LENGTH = 20
VENDOR = b"\x60\x01"

MIN_MIRED = 153
MAX_MIRED = 370
MAX_TEMPERATURE = 0x7F
WHITE_RANGE = (1, 0x7F)
COLOR_RANGE = (0x0A, 0x64)

EFFECT_CANDLE = "candle"
# The lamps only report that a color program runs, not which one
EFFECT_PRESETS = {"color_loop": 0} | {f"program_{num}": num for num in range(1, 7)}

PAIR_OK = 0x0D
PAIR_MESH_SET = 0x07
PAIR_REJECTED = 0x0E


class ProtocolError(Exception):
    """The lamp answered with something unexpected."""


class AuthenticationError(ProtocolError):
    """The lamp rejected the mesh name or password."""


@dataclass(slots=True)
class LampStatus:
    """State of one lamp in Home Assistant units."""

    online: bool = False
    on: bool = False
    color_mode: bool = False
    sequence: bool = False
    candle: bool = False
    brightness: int = 255
    kelvin: int = 2703
    rgb: tuple[int, int, int] = (255, 255, 255)


@dataclass(frozen=True, slots=True)
class StatusReport:
    """Status of a mesh node."""

    mesh_id: int
    status: LampStatus


@dataclass(frozen=True, slots=True)
class InfoReport:
    """Product code, maybe only the low byte, and the last four MAC bytes."""

    mesh_id: int
    product: int
    mac_suffix: str


@dataclass(frozen=True, slots=True)
class GroupReport:
    """Groups a mesh node belongs to."""

    mesh_id: int
    groups: tuple[int, ...]


@dataclass(frozen=True, slots=True)
class PowerReport:
    """Measurement of a plug."""

    mesh_id: int
    voltage: float
    power: float


@dataclass(frozen=True, slots=True)
class Power:
    """Switch on or off."""

    on: bool


@dataclass(frozen=True, slots=True)
class Brightness:
    """Set the brightness, 1..255."""

    value: int
    color_mode: bool


@dataclass(frozen=True, slots=True)
class Color:
    """Show a color."""

    rgb: tuple[int, int, int]


@dataclass(frozen=True, slots=True)
class Temperature:
    """Show white light."""

    kelvin: int


@dataclass(frozen=True, slots=True)
class Effect:
    """Start the candle effect or a color program."""

    name: str


type Action = Power | Brightness | Color | Temperature | Effect
type Report = StatusReport | InfoReport | GroupReport | PowerReport


class Codec(Protocol):
    """Translates between Home Assistant and one generation of lamps."""

    # Pause between commands, the lamps drop them when they come faster
    interval: float
    # The connected lamp passes commands on to all others
    relays: bool

    def encode(self, dest: int, action: Action) -> bytes:
        """Build the packet of a command."""

    def query_status(self, dest: int = DEST_ALL) -> bytes:
        """Build a request for the status."""

    def query_info(self, dest: int) -> list[bytes]:
        """Build requests for product and groups."""

    def query_power(self, dest: int) -> list[bytes]:
        """Build requests for the measurement of a plug."""

    def decode(self, packet: bytes) -> list[Report]:
        """Parse a notification."""


def encrypt(key: bytes, value: bytes) -> bytes:
    """AES-128-ECB with the byte order Telink uses."""
    encryptor = Cipher(algorithms.AES(key[::-1]), modes.ECB()).encryptor()
    return encryptor.update(value.ljust(16, b"\0")[::-1])[::-1]


def _xor(left: bytes, right: bytes) -> bytes:
    return bytes(a ^ b for a, b in zip(left, right, strict=False))


def _checksum(key: bytes, nonce: bytes, payload: bytes) -> bytes:
    check = encrypt(key, nonce + bytes([len(payload)]))
    for pos in range(0, len(payload), 16):
        check = encrypt(key, _xor(check, payload[pos : pos + 16].ljust(16, b"\0")))
    return check[:2]


def _crypt(key: bytes, nonce: bytes, payload: bytes) -> bytes:
    """Encrypt or decrypt a payload."""
    result = b""
    for counter, pos in enumerate(range(0, len(payload), 16)):
        stream = encrypt(key, bytes([counter]) + nonce)
        result += _xor(stream, payload[pos : pos + 16])
    return result


def _reversed_mac(address: str) -> bytes:
    return bytes.fromhex(address.replace(":", ""))[::-1]


def _name_xor_password(name: str, password: str) -> bytes:
    return _xor(name.encode().ljust(16, b"\0"), password.encode().ljust(16, b"\0"))


def make_pair_packet(name: str, password: str, session_random: bytes) -> bytes:
    """Build the login request, session_random has 8 bytes."""
    proof = encrypt(session_random.ljust(16, b"\0"), _name_xor_password(name, password))
    return b"\x0c" + session_random + proof[:8]


def make_mesh_packets(
    session_key: bytes, name: str, password: str, mesh_key: str
) -> list[bytes]:
    """Build the packets that move a lamp to another mesh."""
    return [
        bytes((command,)) + encrypt(session_key, value.encode())
        for command, value in ((0x04, name), (0x05, password), (0x06, mesh_key))
    ]


def make_session_key(
    name: str, password: str, session_random: bytes, reply: bytes
) -> bytes:
    """Derive the session key from the answer to the login request."""
    if reply and reply[0] == PAIR_REJECTED:
        raise AuthenticationError("Mesh name or password rejected")
    if len(reply) < 9 or reply[0] != PAIR_OK:
        raise ProtocolError(f"Unexpected login reply {reply.hex()}")
    return encrypt(_name_xor_password(name, password), session_random + reply[1:9])


def make_command(
    key: bytes, address: str, sequence: int, dest: int, command: int, data: bytes
) -> bytes:
    """Build an encrypted command, address is the lamp we are connected to."""
    seq = (sequence & 0xFFFFFF).to_bytes(3, "little")
    nonce = _reversed_mac(address)[:4] + b"\x01" + seq
    payload = (dest.to_bytes(2, "little") + bytes([command]) + VENDOR + data).ljust(
        15, b"\0"
    )
    return seq + _checksum(key, nonce, payload) + _crypt(key, nonce, payload)


def decrypt_report(key: bytes, address: str, packet: bytes) -> bytes | None:
    """Decrypt a notification, None if it is not valid."""
    if len(packet) != PACKET_LENGTH:
        return None
    nonce = _reversed_mac(address)[:3] + packet[:5]
    payload = _crypt(key, nonce, packet[7:])
    if _checksum(key, nonce, payload) != packet[5:7]:
        return None
    return packet[:7] + payload


def to_range(value: int, limits: tuple[int, int]) -> int:
    """Convert 1..255 to the range of the lamp."""
    low, high = limits
    return low + round((max(value, 1) - 1) * (high - low) / 254)


def from_range(value: int, limits: tuple[int, int]) -> int:
    """Convert the range of the lamp to 1..255."""
    low, high = limits
    return 1 + round((min(max(value, low), high) - low) * 254 / (high - low))


def to_temperature(kelvin: int) -> int:
    """Convert Kelvin to 0 (cold) .. 127 (warm)."""
    value = (1_000_000 / kelvin - MIN_MIRED) * MAX_TEMPERATURE / (MAX_MIRED - MIN_MIRED)
    return min(max(round(value), 0), MAX_TEMPERATURE)


def from_temperature(value: int) -> int:
    """Convert 0 (cold) .. 127 (warm) to Kelvin."""
    value = min(value, MAX_TEMPERATURE)
    return round(
        1_000_000 / (MIN_MIRED + value * (MAX_MIRED - MIN_MIRED) / MAX_TEMPERATURE)
    )


def _status(online: bool, data: bytes) -> LampStatus:
    """Parse mode, white brightness, temperature, color brightness, r, g, b."""
    mode = data[0]
    color_mode = bool(mode & 0x02)
    return LampStatus(
        online=online,
        on=bool(mode & 0x01),
        color_mode=color_mode,
        sequence=bool(mode & 0x04),
        candle=bool(mode & 0x10),
        brightness=(
            from_range(data[3], COLOR_RANGE)
            if color_mode
            else from_range(data[1], WHITE_RANGE)
        ),
        kelvin=from_temperature(data[2]),
        rgb=(data[4], data[5], data[6]),
    )


def parse_report(packet: bytes) -> Report | None:
    """Parse a decrypted notification."""
    command = packet[7]
    source = int.from_bytes(packet[3:5], "little")

    if command == REPORT_ONLINE:
        mesh_id = packet[10] | packet[19] << 8
        if not mesh_id:
            return None
        return StatusReport(mesh_id, _status(packet[11] != 0, packet[12:19]))
    if command == REPORT_STATUS:
        return StatusReport(source, _status(True, packet[10:17]))
    if command == REPORT_ADDRESS and packet[10] == 0x13:
        return PowerReport(
            source,
            int.from_bytes(packet[11:13], "little") / 10,
            int.from_bytes(packet[13:15], "little") / 10,
        )
    if command == REPORT_ADDRESS and packet[10] == 0:
        return InfoReport(source, packet[12], _suffix(packet[13:17]))
    if command == REPORT_INFO and packet[10] == 0x10:
        return InfoReport(source, packet[11], _suffix(packet[12:16]))
    if command == REPORT_GROUPS:
        return GroupReport(source, tuple(packet[10:20].split(b"\xff", 1)[0]))
    return None


def _suffix(data: bytes) -> str:
    return data[::-1].hex(":").upper()


class ClassicCodec:
    """Codec of the lamps that only have Bluetooth."""

    interval = 0.18
    relays = True

    def __init__(self, key: bytes, address: str) -> None:
        """Initialize the codec, address is the lamp we are connected to."""
        self._key = key
        self._address = address
        self._sequence = randbelow(0x1000000)

    def _build(self, dest: int, command: int, data: bytes) -> bytes:
        self._sequence += 1
        return make_command(
            self._key, self._address, self._sequence, dest, command, data
        )

    def encode(self, dest: int, action: Action) -> bytes:
        """Build the packet of a command."""
        match action:
            case Power(on=on):
                return self._build(dest, CMD_POWER, bytes((on,)))
            case Brightness(value=value, color_mode=True):
                data = bytes((to_range(value, COLOR_RANGE),))
                return self._build(dest, CMD_COLOR_BRIGHTNESS, data)
            case Brightness(value=value):
                data = bytes((to_range(value, WHITE_RANGE),))
                return self._build(dest, CMD_WHITE_BRIGHTNESS, data)
            case Color(rgb=rgb):
                return self._build(dest, CMD_COLOR, bytes((0x04, *rgb)))
            case Temperature(kelvin=kelvin):
                data = bytes((to_temperature(kelvin),))
                return self._build(dest, CMD_WHITE_TEMPERATURE, data)
            case Effect(name=name):
                if name == EFFECT_CANDLE:
                    return self._build(dest, CMD_CANDLE, b"\x00")
                return self._build(dest, CMD_PRESET, bytes((EFFECT_PRESETS[name],)))

    def query_status(self, dest: int = DEST_ALL) -> bytes:
        """Build a request for the status."""
        return self._build(dest, CMD_STATUS_QUERY, b"\x10")

    def query_info(self, dest: int) -> list[bytes]:
        """Build requests for product and groups."""
        return [
            self._build(dest, CMD_INFO_QUERY, b"\x10\x00"),
            self._build(dest, CMD_GROUP_QUERY, b"\x0a\x01"),
        ]

    def query_power(self, dest: int) -> list[bytes]:
        """Build requests for the measurement of a plug."""
        return [self._build(dest, CMD_INFO_QUERY, b"\x10\x13")]

    def decode(self, packet: bytes) -> list[Report]:
        """Parse a notification."""
        plain = decrypt_report(self._key, self._address, packet)
        report = parse_report(plain) if plain else None
        return [report] if report else []
