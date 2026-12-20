"""Keeps the connection to the mesh and the state of its lamps."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass, field, replace
import logging
from time import monotonic
from typing import Any

from bleak.exc import BleakError

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.storage import Store

from . import protocol
from .connection import LampConnection
from .const import CONF_MESH_NAME, CONF_MESH_PASSWORD, DOMAIN, GROUP_OFFSET
from .discovery import (
    async_connectable,
    async_entry_lamps,
    async_identify,
    async_is_unpaired,
)
from .products import Kind, Product, get_product
from .protocol import LampStatus

_LOGGER = logging.getLogger(__name__)

type AwoxConfigEntry = ConfigEntry[AwoxMesh]

POLL_INTERVAL = 60
# Not every answer arrives, so ask more often until all lamps were heard
START_POLL_INTERVAL = 10
START_PERIOD = 120
PLUG_INTERVAL = 30
# Asked directly after this time without a report, offline after the second one
ASK_AFTER = 130
OFFLINE_AFTER = 250
# The mesh often reports lamps offline for a few seconds: only believe it this long
OFFLINE_DEBOUNCE = 60
# Lamps the mesh is entered through at the same time: each one reports the lamps it
# reaches, and a lamp with a connection of its own gets commands without an extra one
ENTRY_CONNECTIONS = 2
# A connection that delivers nothing for this long is replaced
SILENCE_LIMIT = 150
SEARCH_INTERVAL = 10
RETRY_DELAY = 3
# A lamp that failed is not used as entry lamp for this time, unless it is the last
FAILURE_PENALTY = 120
# Entities stay available this long while the connection is re-established
GRACE_PERIOD = 45
COMMAND_TIMEOUT = 20
# Proxies have few connections: one extra at a time, kept for the next command
DIRECT_IDLE = 10
DIRECT_ATTEMPTS = 2
DIRECT_TIMEOUT = 12
CONFIRM_TIMEOUT = 3
CONFIRM_INTERVAL = 1

CONNECTION_ERRORS = (BleakError, TimeoutError, protocol.ProtocolError)


@dataclass
class MeshTarget:
    """Something commands can be sent to."""

    target_id: int
    status: LampStatus = field(default_factory=LampStatus)
    listeners: set[CALLBACK_TYPE] = field(default_factory=set)

    @property
    def dest(self) -> int:
        """Return the mesh destination."""
        return self.target_id

    @callback
    def notify(self) -> None:
        """Update the entities."""
        for listener in list(self.listeners):
            listener()


@dataclass
class MeshDevice(MeshTarget):
    """A lamp or plug."""

    product_code: int | None = None
    address: str | None = None
    groups: set[int] = field(default_factory=set)
    last_seen: float = 0
    offline_since: float | None = None
    flaps: int = 0
    voltage: float | None = None
    power: float | None = None
    reported: asyncio.Event = field(default_factory=asyncio.Event)

    @property
    def product(self) -> Product:
        """Return the product description."""
        return get_product(self.product_code or 0)


@dataclass
class MeshGroup(MeshTarget):
    """A zone from the AwoX app."""

    kind: Kind = Kind.DIM

    @property
    def dest(self) -> int:
        """Return the mesh destination."""
        return GROUP_OFFSET + self.target_id


class AwoxMesh:
    """One AwoX mesh network."""

    def __init__(self, hass: HomeAssistant, entry: AwoxConfigEntry) -> None:
        """Initialize the mesh."""
        self.hass = hass
        self.entry = entry
        self.name: str = entry.data[CONF_MESH_NAME]
        self.devices: dict[int, MeshDevice] = {}
        self.groups: dict[int, MeshGroup] = {}
        # The first one is used for commands to lamps without a connection of their own
        self.connections: dict[str, LampConnection] = {}
        self.hub_device_id: str | None = None
        self.available = False
        self.connection_listeners: set[CALLBACK_TYPE] = set()
        self.new_target_listeners: set[Callable[[MeshTarget], None]] = set()
        self._connected = asyncio.Event()
        self._wake = asyncio.Event()
        self._reauth = False
        self._last_packet: dict[str, float] = {}
        self._failures: dict[str, float] = {}
        self._rejected: set[str] = set()
        self._cancel_grace: CALLBACK_TYPE | None = None
        self._direct: LampConnection | None = None
        self._direct_lock = asyncio.Lock()
        self._cancel_direct: CALLBACK_TYPE | None = None
        self._task: asyncio.Task[None] | None = None
        self._store: Store[dict[str, Any]] = Store(
            hass, 1, f"{DOMAIN}.{entry.entry_id}"
        )

    async def async_load(self) -> None:
        """Restore the known lamps, so their entities exist before they answer."""
        for item in (await self._store.async_load() or {}).get("devices", []):
            device = MeshDevice(
                item["mesh_id"],
                product_code=item["product_code"],
                address=item["address"],
                groups=set(item["groups"]),
            )
            self.devices[device.target_id] = device
        self._rebuild_groups()

    @callback
    def async_start(self) -> None:
        """Start connecting in the background."""
        self._task = self.entry.async_create_background_task(
            self.hass, self._run(), f"{DOMAIN} {self.name}"
        )

    async def async_stop(self) -> None:
        """Disconnect."""
        if task := self._task:
            self._task = None
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        async with self._direct_lock:
            await self._close_direct()
        # The end of the session has started it
        if self._cancel_grace:
            self._cancel_grace()
            self._cancel_grace = None
        await self._store.async_save(self._data())

    async def async_remove_store(self) -> None:
        """Forget the known lamps."""
        await self._store.async_remove()

    @callback
    def async_forget(self, mesh_id: int) -> None:
        """Remove a lamp."""
        self.devices.pop(mesh_id, None)
        self._save()

    @callback
    def _data(self) -> dict[str, Any]:
        return {
            "devices": [
                {
                    "mesh_id": device.target_id,
                    "product_code": device.product_code,
                    "address": device.address,
                    "groups": sorted(device.groups),
                }
                for device in self.devices.values()
                if device.product_code is not None
            ]
        }

    @callback
    def _save(self) -> None:
        self._store.async_delay_save(self._data, 5)

    # Connections

    @property
    def connection(self) -> LampConnection | None:
        """Return the connection used for commands."""
        return next(iter(self.connections.values()), None)

    async def _run(self) -> None:
        """Keep up to ENTRY_CONNECTIONS sessions, starting one at a time."""
        sessions: dict[str, asyncio.Task[None]] = {}
        try:
            while not self._reauth:
                # Before looking: a task may start eagerly and signal at once
                self._wake.clear()
                for address, task in list(sessions.items()):
                    if task.done():
                        del sessions[address]
                connecting = any(a not in self.connections for a in sessions)
                if not connecting and len(sessions) < ENTRY_CONNECTIONS:
                    if address := self._next_entry_lamp(set(sessions)):
                        sessions[address] = self.hass.async_create_background_task(
                            self._guarded_session(address), f"{DOMAIN} {address}"
                        )
                try:
                    async with asyncio.timeout(SEARCH_INTERVAL):
                        await self._wake.wait()
                except TimeoutError:
                    pass
        finally:
            for task in sessions.values():
                task.cancel()
            await asyncio.gather(*sessions.values(), return_exceptions=True)

    async def _guarded_session(self, address: str) -> None:
        try:
            await self._session(address)
        except protocol.AuthenticationError:
            self._rejected.add(address)
            self._failures[address] = monotonic()
            _LOGGER.debug("%s rejected the mesh credentials", address)
            # A single lamp may belong to an old mesh with the same name
            lamps = async_entry_lamps(self.hass, self.name)
            if not self.connections and lamps and self._rejected.issuperset(lamps):
                _LOGGER.warning("All lamps reject the credentials of %s", self.name)
                self._reauth = True
                self.entry.async_start_reauth(self.hass)
        except CONNECTION_ERRORS as err:
            self._failures[address] = monotonic()
            _LOGGER.debug("Connection to %s: %s", address, err or type(err))
        except Exception:
            self._failures[address] = monotonic()
            _LOGGER.exception("Unexpected error with lamp %s", address)
        try:
            await asyncio.sleep(RETRY_DELAY)
        finally:
            self._wake.set()

    @callback
    def _next_entry_lamp(self, busy: set[str]) -> str | None:
        """Return the best lamp; more connections go to lamps the mesh loses."""
        lamps = [a for a in async_entry_lamps(self.hass, self.name) if a not in busy]
        if not lamps:
            return None
        now = monotonic()
        rested = [
            address
            for address in lamps
            if (failed := self._failures.get(address)) is None
            or now - failed > FAILURE_PENALTY
        ]
        if not rested:
            if busy:
                return None
            return min(lamps, key=lambda address: self._failures[address])
        if not busy:
            return rested[0]
        flaps = {d.address: d.flaps for d in self.devices.values() if d.address}
        # sorted() keeps the signal order among lamps with as many drops
        return sorted(rested, key=lambda address: -flaps.get(address, 0))[0]

    async def _session(self, address: str) -> None:
        """Connect to a lamp and stay until the connection is lost."""
        data = self.entry.data
        connection = LampConnection(
            self.hass,
            address,
            data[CONF_MESH_NAME],
            data[CONF_MESH_PASSWORD],
            lambda reports: self._handle_reports(address, reports),
        )
        try:
            await connection.connect()
            self._add_connection(connection)
            _LOGGER.debug("Connected to %s via %s", address, connection.scanner_name)
            await self._poll_until_lost(connection)
        finally:
            self._remove_connection(connection)
            await connection.disconnect()

    async def _poll_until_lost(self, connection: LampConnection) -> None:
        assert (codec := connection.codec)
        address = connection.address
        self._last_packet[address] = started = monotonic()
        next_status = next_power = 0.0
        while not connection.disconnected.is_set():
            now = monotonic()
            if now - self._last_packet.get(address, now) > SILENCE_LIMIT:
                raise protocol.ProtocolError("no reports from the mesh")
            self._check_offline(now)
            if now >= next_status:
                missing = any(not lamp.status.online for lamp in self.devices.values())
                next_status = now + (
                    START_POLL_INTERVAL
                    if now - started < START_PERIOD and (missing or not self.devices)
                    else POLL_INTERVAL
                )
                await connection.send(codec.query_status())
                await asyncio.sleep(2)
                await self._refresh_devices(connection, codec)
            if now >= next_power and connection is self.connection:
                next_power = now + PLUG_INTERVAL
                for device in list(self.devices.values()):
                    if device.product.kind is Kind.PLUG and device.status.online:
                        for packet in codec.query_power(device.dest):
                            await connection.send(packet)
            try:
                async with asyncio.timeout(5):
                    await connection.disconnected.wait()
            except TimeoutError:
                pass
        raise BleakError("connection lost")

    async def _refresh_devices(
        self, connection: LampConnection, codec: protocol.Codec
    ) -> None:
        """Ask for missing data and find lamps that are gone."""
        now = monotonic()
        self._complete_product_codes()
        for device in list(self.devices.values()):
            if device.status.online:
                silent = now - device.last_seen
                if silent > OFFLINE_AFTER:
                    self._set_offline(device)
                elif silent > ASK_AFTER:
                    await connection.send(codec.query_status(device.dest))
            if device.status.online and device.product_code is None:
                for packet in codec.query_info(device.dest):
                    await connection.send(packet)

    @callback
    def _check_offline(self, now: float) -> None:
        """Take lamps offline that the mesh has reported missing for long enough."""
        for device in list(self.devices.values()):
            if (
                device.offline_since is not None
                and now - device.offline_since >= OFFLINE_DEBOUNCE
                and now - device.last_seen >= OFFLINE_DEBOUNCE
            ):
                self._set_offline(device)

    @callback
    def _set_offline(self, device: MeshDevice) -> None:
        device.offline_since = None
        if device.status.online:
            device.status = replace(device.status, online=False)
            self._publish(device)

    @callback
    def _add_connection(self, connection: LampConnection) -> None:
        self.connections[connection.address] = connection
        self._rejected.clear()
        self._failures.pop(connection.address, None)
        if self._cancel_grace:
            self._cancel_grace()
            self._cancel_grace = None
        if len(self.connections) == 1:
            self._connected.set()
            # Lamps must prove that they are reachable through the new entry lamp
            now = monotonic()
            for device in self.devices.values():
                if device.status.online:
                    device.last_seen = min(device.last_seen, now - ASK_AFTER)
            self._set_available(True)
        self._wake.set()
        for listener in list(self.connection_listeners):
            listener()

    @callback
    def _remove_connection(self, connection: LampConnection) -> None:
        if self.connections.get(connection.address) is not connection:
            return
        del self.connections[connection.address]
        self._last_packet.pop(connection.address, None)
        if not self.connections:
            self._connected.clear()
            self._cancel_grace = async_call_later(
                self.hass, GRACE_PERIOD, self._grace_over
            )
        self._wake.set()
        for listener in list(self.connection_listeners):
            listener()

    @callback
    def _grace_over(self, _: Any) -> None:
        self._cancel_grace = None
        self._set_available(False)

    @callback
    def _set_available(self, available: bool) -> None:
        if self.available == available:
            return
        self.available = available
        for target in (*self.devices.values(), *self.groups.values()):
            target.notify()

    # Reports

    @callback
    def _handle_reports(self, address: str, reports: list[protocol.Report]) -> None:
        if reports:
            self._last_packet[address] = monotonic()
        self._handle_direct_reports(reports)

    @callback
    def _handle_direct_reports(self, reports: list[protocol.Report]) -> None:
        for report in reports:
            self._handle_report(report)

    @callback
    def _handle_report(self, report: protocol.Report) -> None:
        device = self.devices.get(report.mesh_id)
        if device is None:
            if not isinstance(report, protocol.StatusReport):
                return
            device = self.devices[report.mesh_id] = MeshDevice(report.mesh_id)

        match report:
            case protocol.StatusReport(status=status) if status.online:
                device.last_seen = monotonic()
                device.offline_since = None
                if device.status != status:
                    device.status = status
                    self._publish(device)
                device.reported.set()
            case protocol.StatusReport():
                # Often only a few seconds, the lamp keeps its state
                if not device.status.online:
                    return
                now = monotonic()
                if device.offline_since is None:
                    device.offline_since = now
                    device.flaps += 1
                if now - device.last_seen >= OFFLINE_DEBOUNCE:
                    self._set_offline(device)
            case protocol.PowerReport(voltage=voltage, power=power):
                device.voltage = voltage
                device.power = power
                device.notify()
            case protocol.GroupReport(groups=groups):
                if device.groups != set(groups):
                    device.groups = set(groups)
                    self._rebuild_groups()
                    self._save()
            case protocol.InfoReport():
                self._identified(device, report)

    @callback
    def _identified(self, device: MeshDevice, report: protocol.InfoReport) -> None:
        # The advertisement has the complete product code, the report only a part
        address, code = async_identify(self.hass, report.mac_suffix) or (
            f"A4:C1:{report.mac_suffix}",
            report.product,
        )
        if (device.address, device.product_code) == (address, code):
            return
        is_new = device.product_code is None
        device.address = address
        device.product_code = code
        self._save()
        if is_new:
            _LOGGER.debug("Found lamp %s: %s", device.target_id, device.product)
            self._rebuild_groups()
            self._announce(device)

    @callback
    def _complete_product_codes(self) -> None:
        """Correct lamps whose advertisement was not received when they were found."""
        changed = False
        for device in self.devices.values():
            if device.product_code is None or device.product_code > 0xFF:
                continue
            if device.address and (
                found := async_identify(self.hass, device.address[6:])
            ):
                kind = device.product.kind
                if found[1] != device.product_code:
                    device.address, device.product_code = found
                    self._save()
                    changed |= device.product.kind is not kind
        if changed:
            self.hass.config_entries.async_schedule_reload(self.entry.entry_id)

    @callback
    def _rebuild_groups(self) -> None:
        """Create the groups of all identified lamps."""
        order = (Kind.PLUG, Kind.DIM, Kind.WHITE_TEMP, Kind.RGB)
        for group_id in sorted({g for d in self.devices.values() for g in d.groups}):
            kinds = [
                device.product.kind
                for device in self.members(group_id)
                if device.product.kind is not Kind.PLUG
            ]
            if group_id not in self.groups and kinds:
                group = MeshGroup(group_id, kind=max(kinds, key=order.index))
                self.groups[group_id] = group
                self._sync_group(group)
                self._announce(group)

    @callback
    def _announce(self, target: MeshTarget) -> None:
        for listener in list(self.new_target_listeners):
            listener(target)

    def members(self, group_id: int) -> list[MeshDevice]:
        """Return the identified lamps of a group."""
        return [
            device
            for device in self.devices.values()
            if group_id in device.groups and device.product_code is not None
        ]

    @callback
    def _sync_group(self, group: MeshGroup) -> None:
        """Derive the state of a group, preferring lamps that are on."""
        members = [d for d in self.members(group.target_id) if d.status.online]
        members.sort(key=lambda device: not device.status.on)
        if members:
            group.status = replace(members[0].status)
        else:
            group.status.online = False

    @callback
    def _publish(self, device: MeshDevice) -> None:
        device.notify()
        for group_id in device.groups:
            if group := self.groups.get(group_id):
                self._sync_group(group)
                group.notify()

    # Commands

    async def async_send(
        self, target: MeshTarget, actions: list[protocol.Action], **changes: Any
    ) -> None:
        """Send commands and assume the new state until the lamp reports it."""
        try:
            async with asyncio.timeout(COMMAND_TIMEOUT):
                await self._connected.wait()
                address = target.address if isinstance(target, MeshDevice) else None
                # A lamp with a connection of its own gets commands through it
                connection = self.connections.get(address or "") or self.connection
                relayed = (
                    isinstance(target, MeshDevice)
                    and connection is not None
                    and connection.codec is not None
                    and not connection.codec.relays
                    and connection.address != target.address
                )
                if not relayed:
                    for action in actions:
                        await self._send_with_retry(target.dest, action, address)
        except TimeoutError as err:
            raise HomeAssistantError(
                f"No connection to the AwoX mesh {self.name}"
            ) from err
        if relayed and isinstance(target, MeshDevice):
            await self._send_to_lamp(target, actions, changes)
        devices = (
            self.members(target.target_id)
            if isinstance(target, MeshGroup)
            else [target]
        )
        for device in devices:
            device.status = replace(device.status, **changes)
            self._publish(device)

    async def _send_to_lamp(
        self, device: MeshDevice, actions: list[protocol.Action], changes: dict
    ) -> None:
        """Send to a lamp that does not get commands through the entry lamp."""
        name = device.address or device.target_id
        if async_is_unpaired(self.hass, device.address):
            raise HomeAssistantError(
                f"Lamp {name} does not belong to the mesh, add it in the options of "
                "the integration"
            )
        if not async_connectable(self.hass, device.address):
            raise HomeAssistantError(
                f"No Bluetooth signal from lamp {name}. It is out of range or does not "
                "belong to the mesh, see the options of the integration"
            )
        for _ in range(DIRECT_ATTEMPTS):
            try:
                await self._send_direct(device, actions, changes)
            except CONNECTION_ERRORS as err:
                _LOGGER.debug("Direct: %s failed: %r", name, err)
            else:
                return
        raise HomeAssistantError(f"Lamp {name} did not react")

    async def _send_direct(
        self, device: MeshDevice, actions: list[protocol.Action], changes: dict
    ) -> None:
        assert device.address
        async with self._direct_lock:
            if self._cancel_direct:
                self._cancel_direct()
                self._cancel_direct = None
            try:
                async with asyncio.timeout(DIRECT_TIMEOUT):
                    connection = await self._connect_direct(device.address)
                    for action in actions:
                        await connection.send_action(device.dest, action)
                    if not await self._confirmed(connection, device, changes):
                        raise protocol.ProtocolError("command not confirmed")
            except BaseException:
                await self._close_direct()
                raise
            self._cancel_direct = async_call_later(
                self.hass, DIRECT_IDLE, self._direct_idle
            )

    async def _connect_direct(self, address: str) -> LampConnection:
        if self._direct:
            if (
                self._direct.address == address
                and not self._direct.disconnected.is_set()
            ):
                return self._direct
            await self._close_direct()
        data = self.entry.data
        for attempt in range(2):
            self._direct = connection = LampConnection(
                self.hass,
                address,
                data[CONF_MESH_NAME],
                data[CONF_MESH_PASSWORD],
                self._handle_direct_reports,
            )
            try:
                await connection.connect()
            except protocol.AuthenticationError:
                # Lamps sometimes reject the first login after another session
                await self._close_direct()
                if attempt:
                    raise
            else:
                _LOGGER.debug("Direct: %s via %s", address, connection.scanner_name)
                return connection
        raise AssertionError

    async def _close_direct(self) -> None:
        if self._cancel_direct:
            self._cancel_direct()
            self._cancel_direct = None
        if connection := self._direct:
            self._direct = None
            await connection.disconnect()

    async def _direct_idle(self, _: Any) -> None:
        self._cancel_direct = None
        async with self._direct_lock:
            # Another command may have used the connection while we waited
            if self._cancel_direct is None:
                await self._close_direct()

    async def _confirmed(
        self, connection: LampConnection, device: MeshDevice, changes: dict
    ) -> bool:
        """Ask the lamp until it reports the new state."""

        def reached() -> bool:
            status = device.status
            return (
                status.on == changes.get("on", status.on)
                and abs(
                    status.brightness - changes.get("brightness", status.brightness)
                )
                <= 3
                and status.color_mode == changes.get("color_mode", status.color_mode)
                and abs(status.kelvin - changes.get("kelvin", status.kelvin))
                <= status.kelvin * 0.05
            )

        deadline = monotonic() + CONFIRM_TIMEOUT
        while monotonic() < deadline:
            device.reported.clear()
            if connection.codec is None:
                raise BleakError(f"{connection.address} disconnected")
            await connection.send(connection.codec.query_status(device.dest))
            try:
                async with asyncio.timeout(CONFIRM_INTERVAL):
                    while True:
                        await device.reported.wait()
                        if reached():
                            return True
                        device.reported.clear()
            except TimeoutError:
                pass
        return False

    async def _send_with_retry(
        self, dest: int, action: protocol.Action, address: str | None = None
    ) -> None:
        while True:
            await self._connected.wait()
            connection = self.connections.get(address or "") or self.connection
            if connection is None:
                continue
            try:
                await connection.send_action(dest, action)
            except (BleakError, TimeoutError) as err:
                _LOGGER.debug("Command via %s failed: %s", connection.address, err)
                # Its session ends, another connection or the next session takes over
                connection.disconnected.set()
                self._remove_connection(connection)
            else:
                return
