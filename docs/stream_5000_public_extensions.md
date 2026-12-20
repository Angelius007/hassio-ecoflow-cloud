# STREAM 5000 / AC 5000 — public API extensions

Based on the official EcoFlow Developer STREAM 5000 Series specification
(19 pages, exported 20 December 2026):
https://developer-eu.ecoflow.com/us/document/PP3?id=2115695633708867585

This branch builds on `feature/ecoflow-stream-5000` without modifying the
open upstream pull request.

## Device entities

The existing public STREAM 5000 device class in
`devices/public/stream_5000.py` continues to use the project's shared
`SensorEntity`, `SwitchEntity`, `MinMaxLevelEntity`, and `DictSelectEntity`
conventions.

- Solar PV power now uses the shared `WattsSensorEntity.with_energy()` helper,
  which creates a derived Home Assistant energy entity. This integrated
  reading is an estimate based on available power samples, not the EcoFlow
  historical energy quota.
- Disabling backup reserve now sends both `backupSocOnOff: false` and
  `backupSoc: 0` in the same JSON command, as the documentation specifies.
- The existing `devices/public/data_bridge.py` now handles MQTT nested,
  canonical dotted and HTTP hyphenated keys in its existing `to_plain()`
  method (precedence: nested > dotted > hyphenated). There is no separate
  normalization helper.
- Existing STREAM 5000 read / write entities and command formats are kept.

## Historical data — future shared API work

The updated specification describes seven interval-based metrics accessible
via `POST /iot-open/sign/device/quota/data` (energy independence, CO2
impact, energy value, solar generation, load, grid import/export and battery
energy). The data is not a real-time MQTT quota and requires timestamps and
the system's main serial number, resolved with
`GET /iot-open/sign/device/system/main/sn`.

The earlier prototype implemented a STREAM-5000-specific HTTP client,
service, history parser and lifecycle registration. Those were **removed**
from this branch to preserve the established integration architecture:
there is no justification to extend the main integration's startup
path and generic public API client with a one-device custom service.

An appropriate future implementation would first add a shared, tested HTTP
POST client method reusable by other EcoFlow products and define how
time-range results should be requested/exposed (for example reusable
Home Assistant action or statistics coordinator). It should not present
interval energy as a lifetime, monotonically increasing entity.

The PDF warns that the battery `extra` category mapping requires
confirmation before labelling as charge/discharge.

## Tests

`tests/test_stream_5000_data.py` now tests `data_bridge.to_plain()`,
including a real-life anonymized ES22 payload.
No other integration files are changed for this device-specific update.

Run the unit tests before deploying:

```bash
python -m unittest discover -s tests -p test_stream_5000_data.py
```
