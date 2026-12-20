"""Bluetooth connection to one lamp of the mesh."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
import logging
from secrets import token_bytes
from typing import Any

from bleak.backends.characteristic import BleakGATTCharacteristic
from bleak.exc import BleakError
from bleak_retry_connector import BleakClientWithServiceCache, establish_connection

from homeassistant.components.bluetooth import async_ble_device_from_address
from homeassistant.core import HomeAssistant

from . import protocol
from .combo import PRODUCT_FAMILY, ComboCodec
from .discovery import async_identify

_LOGGER = logging.getLogger(__name__)

GATT_TIMEOUT = 10
# The lamp needs a moment to store the new mesh
JOIN_DELAY = 1


class LampConnection:
    """A logged in connection, all other lamps are reached through it."""

    def __init__(
        self,
        hass: HomeAssistant,
        address: str,
        mesh_name: str,
        mesh_password: str,
        on_reports: Callable[[list[protocol.Report]], None] | None = None,
    ) -> None:
        """Initialize the connection."""
        self.address = address
        self.disconnected = asyncio.Event()
        self._hass = hass
        self._name = mesh_name
        self._password = mesh_password
        self._on_reports = on_reports
        self.codec: protocol.Codec | None = None
        self._client: BleakClientWithServiceCache | None = None
        self._session_key = b""
        self._write_lock = asyncio.Lock()

    @property
    def scanner_name(self) -> str | None:
        """Return the adapter or proxy that holds the connection."""
        scanner = getattr(self._client, "_connected_scanner", None)
        return getattr(scanner, "name", None)

    async def connect(self) -> None:
        """Connect and log in, plus subscribe if there is a report callback."""
        device = async_ble_device_from_address(self._hass, self.address, True)
        if device is None:
            raise BleakError(f"{self.address} is out of range")
        self._client = await establish_connection(
            BleakClientWithServiceCache,
            device,
            f"AwoX {self.address}",
            disconnected_callback=lambda _: self.disconnected.set(),
            max_attempts=2,
            ble_device_callback=lambda: (
                async_ble_device_from_address(self._hass, self.address, True) or device
            ),
        )
        async with asyncio.timeout(GATT_TIMEOUT):
            await self._login()
        if self._on_reports:
            await self._subscribe()

    async def _login(self) -> None:
        assert self._client
        pair_char = self._char(protocol.CHAR_PAIR)
        random = token_bytes(8)
        await self._client.write_gatt_char(
            pair_char,
            protocol.make_pair_packet(self._name, self._password, random),
            response="write-without-response" not in pair_char.properties,
        )
        reply = bytes(await self._client.read_gatt_char(pair_char))
        key = protocol.make_session_key(self._name, self._password, random, reply)
        self._session_key = key
        identity = async_identify(self._hass, self.address[6:])
        if identity and identity[1] >> 8 == PRODUCT_FAMILY:
            self.codec = ComboCodec(key)
        else:
            self.codec = protocol.ClassicCodec(key, self.address)

    async def join_mesh(self, name: str, password: str, mesh_key: str) -> None:
        """Move the lamp to another mesh."""
        if self._client is None or not self._session_key:
            raise BleakError(f"{self.address} is not connected")
        pair_char = self._char(protocol.CHAR_PAIR)
        packets = protocol.make_mesh_packets(
            self._session_key, name, password, mesh_key
        )
        async with asyncio.timeout(GATT_TIMEOUT):
            for packet in packets:
                await self._client.write_gatt_char(
                    pair_char, packet, response="write" in pair_char.properties
                )
            await asyncio.sleep(JOIN_DELAY)
            reply = bytes(await self._client.read_gatt_char(pair_char))
        if not reply or reply[0] != protocol.PAIR_MESH_SET:
            raise protocol.ProtocolError(f"Unexpected pairing reply {reply[:1].hex()}")

    def _char(self, uuid: str) -> BleakGATTCharacteristic:
        assert self._client
        if char := self._client.services.get_characteristic(uuid):
            return char
        raise protocol.ProtocolError(f"{self.address} has no characteristic {uuid}")

    async def _subscribe(self) -> None:
        """Enable status reports.

        The lamps want a 1 written to the status characteristic itself. They have no
        usable client configuration descriptor, so the regular subscription fails. On
        an ESPHome proxy it is enough to register for the notifications there.
        """
        assert self._client
        status_char = self._char(protocol.CHAR_STATUS)
        if not await self._subscribe_on_proxy(status_char):
            async with asyncio.timeout(GATT_TIMEOUT):
                await self._client.start_notify(
                    status_char, lambda _, data: self._notified(data)
                )
        async with asyncio.timeout(GATT_TIMEOUT):
            await self._client.write_gatt_char(
                status_char,
                b"\x01",
                response="write-without-response" not in status_char.properties,
            )

    async def _subscribe_on_proxy(self, char: BleakGATTCharacteristic) -> bool:
        backend: Any = getattr(self._client, "_backend", None)
        api = getattr(backend, "_client", None)
        start_notify = getattr(api, "bluetooth_gatt_start_notify", None)
        address = getattr(backend, "_address_as_int", None)
        cancels = getattr(backend, "_notify_cancels", None)
        if start_notify is None or address is None or cancels is None:
            return False
        # Stored like the backend does it, so it cleans up on disconnect
        cancels[char.handle] = await start_notify(
            address, char.handle, lambda _, data: self._notified(data), GATT_TIMEOUT
        )
        return True

    def _notified(self, data: bytes | bytearray) -> None:
        if self.codec is None or self._on_reports is None:
            return
        reports = self.codec.decode(bytes(data))
        _LOGGER.debug("%s: received %s: %s", self.address, bytes(data).hex(), reports)
        self._on_reports(reports)

    async def send(self, packet: bytes) -> None:
        """Send a packet into the mesh."""
        async with self._write_lock:
            if self._client is None or self.codec is None or self.disconnected.is_set():
                raise BleakError(f"{self.address} is not connected")
            char = self._char(protocol.CHAR_COMMAND)
            async with asyncio.timeout(GATT_TIMEOUT):
                # The lamps acknowledge commands written with response but ignore them
                await self._client.write_gatt_char(
                    char,
                    packet,
                    response="write-without-response" not in char.properties,
                )
            await asyncio.sleep(self.codec.interval)

    async def send_action(self, dest: int, action: protocol.Action) -> None:
        """Send a command to a lamp or group."""
        if self.codec is None:
            raise BleakError(f"{self.address} is not connected")
        _LOGGER.debug("Send to %s: %s", dest, action)
        await self.send(self.codec.encode(dest, action))

    async def disconnect(self) -> None:
        """Close the connection."""
        self.codec = None
        self.disconnected.set()
        if client := self._client:
            self._client = None
            try:
                async with asyncio.timeout(GATT_TIMEOUT):
                    await client.disconnect()
            except (BleakError, TimeoutError) as err:
                _LOGGER.debug("%s: disconnect failed: %s", self.address, err)
