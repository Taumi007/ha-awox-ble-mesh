# AwoX BLE Mesh

Home Assistant integration for AwoX and EGLO connect lamps and plugs that form a Bluetooth mesh
(EGLO connect.C, AwoX SmartLIGHT, and the newer connect.Z lamps with Bluetooth and Zigbee).

It talks to the mesh through the Bluetooth adapters and ESPHome Bluetooth proxies Home Assistant
already has, so no separate hub is needed.

> **Status: beta.** Tested with connect.Z combo lamps and with connect.C lamps behind an ESPHome
> proxy. Please report problems with the diagnostics of the integration attached.

## Features

- Lights with on/off, brightness, color temperature, RGB and the built-in effects
- Plugs, with power and voltage where the plug reports them
- The zones of the AwoX app as light groups
- Status pushed by the mesh, no polling of every lamp
- Several connections to the mesh at the same time, so lamps far from one entry point stay reachable
- Lamps that drop out of the mesh for a few seconds stay available (60 s debounce)
- Setup with the AwoX/EGLO account or with the mesh credentials
- Adding factory-new lamps to the mesh from the options of the integration

## Requirements

- Home Assistant 2025.6 or newer with Bluetooth set up
- At least one Bluetooth adapter or **active** ESPHome Bluetooth proxy within reach of a lamp.
  Passive scanners (for example Shelly devices) only see the lamps, they cannot connect.

ESPHome proxy example:

```yaml
esp32_ble_tracker:
  scan_parameters:
    active: true

bluetooth_proxy:
  active: true
  connection_slots: 3
```

The integration keeps up to two connections to the mesh and opens one more for a short time
when a connect.Z lamp without its own connection gets a command. Three connection slots are enough.

Do not run the ESPHome "AwoX BLE mesh hub" against the same lamps at the same time.

## Installation

### HACS

1. HACS → three dots → *Custom repositories* → add `https://github.com/Taumi007/ha-awox-ble-mesh`
   as type *Integration*.
2. Search for **AwoX BLE Mesh** and download it. For beta versions, enable *Show beta versions*
   in the repository's options first.
3. Restart Home Assistant.

### Manual

Copy `custom_components/awox_ble_mesh` from the latest release into the `custom_components`
folder of your configuration and restart Home Assistant.

## Setup

*Settings → Devices & services → Add integration → AwoX BLE Mesh*, then either

- **Sign in with the AwoX/EGLO account**: the mesh name, password and key are read from the account.
  The account password is not stored.
- **Enter the mesh credentials**: mesh name and password (at most 16 characters each), optionally
  the mesh key, which is needed to add new lamps.

Lamps appear as soon as the mesh reports them. If a lamp is also known to Home Assistant through
Zigbee (for example via Hue), its BLE device takes over that name and area.

### Adding a new lamp

*Configure* on the integration searches for lamps in their factory state ("unpaired"). Switch the
lamp on shortly before: it is only visible for about 100 seconds after power-up.

## Troubleshooting

- The *Connectivity* sensor of the mesh shows which lamps and adapters hold the connections.
- *Download diagnostics* lists the lamps, their state and how often the mesh reported them missing.
- Debug log:

  ```yaml
  logger:
    logs:
      custom_components.awox_ble_mesh: debug
  ```

## Credits

The protocol implementation builds on the work of others:

- [Leiaz/python-awox-mesh-light](https://github.com/Leiaz/python-awox-mesh-light) (MIT)
- [fsaris/home-assistant-awox](https://github.com/fsaris/home-assistant-awox) (MIT), also the
  cloud addresses and app keys
- [fsaris/EspHome-AwoX-BLE-mesh-hub](https://github.com/fsaris/EspHome-AwoX-BLE-mesh-hub), the list
  of product codes and the idea of several mesh connections
- [paul-schoettl/awox-mesh](https://github.com/paul-schoettl/awox-mesh) (MIT) and
  [BastiAKA/awoxble2mqtt-api](https://github.com/BastiAKA/awoxble2mqtt-api) (Apache-2.0), the
  protocol of the connect.Z lamps

This project is not affiliated with AwoX or EGLO.

## License

MIT, see [LICENSE](LICENSE).
