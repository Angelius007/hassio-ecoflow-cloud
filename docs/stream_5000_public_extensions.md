# STREAM 5000 / AC 5000 — public API extensions

This branch builds on `feature/ecoflow-stream-5000`. It does not update
that branch or the upstream pull request.

Reference: EcoFlow Developer, **STREAM 5000 Series**, 19-page export,
20 December 2026:
https://developer-eu.ecoflow.com/us/document/PP3?id=2115695633708867585

## Existing public functionality

- Six instantaneous electrical measurements and battery state of charge
  via quota HTTP/MQTT.
- Backup reserve on/off and level, operating mode, feed-to-grid limit, AC
  socket switch via MQTT. No private API/protobuf calls.
- Backup reserve **off** now sends both `backupSocOnOff: false` and
  `backupSoc: 0` as required by the updated specification (page 6).
- The public quota normalizer accepts nested fields from newly introduced
  JSON groups while preserving canonical fields and known key precedence.

## New on-demand Home Assistant service: historical metrics

The official endpoint `POST /iot-open/sign/device/quota/data` (PDF pages
6–12) is now accessible via the **response-only** Home Assistant action:
`ecoflow_cloud.get_stream_5000_history`.

Input example (Developer Tools > Actions, use YAML mode):

```yaml
action: ecoflow_cloud.get_stream_5000_history
data:
  device_sn: ES22YOURDEVICE
  metric: solar_generation
  begin_time: "2026-12-19 00:00:00"
  end_time: "2026-12-19 23:59:59"
response_variable: ecoflow_history
```

All input times are **UTC**, not local France/Paris clock time. The service
obtains the system **main serial number** via the documented
`GET /device/system/main/sn` before making the signed POST.

Supported metric names:

| metric | Interpretation | Unit in sample |
|---|---|---|
| `energy_independence` | Energy independence | % |
| `co2_impact` | CO2 impact (monthly metric code) | g |
| `energy_value` | Estimated value/earnings | € |
| `solar_generation` | Solar generation over interval | Wh |
| `load_energy` | Load energy over interval | Wh |
| `grid_energy` | Grid import/export over interval | Wh |
| `battery_energy` | Battery energy over interval | Wh |

The result includes `sn` (resolved main serial), `metric`, `begin_time`,
`end_time`, and `records`. Each record preserves `index_name`,
`value`, `unit`, and `extra` as returned by EcoFlow.

**Grid extra**: 1=import, 2=export (PDF page 12).
**Battery extra**: *not labelled charge/discharge automatically* because
the same PDF warns that the mapping needs confirmation (page 12).
No automatic energy-dashboard statistics are created from interval results;
an interval total should not be misrepresented as a lifetime meter.

`stream_5000_history.py` contains the exact seven official metric codes,
UTC validation and parser; `tests/test_stream_5000_history.py` tests these.

## Derived solar kWh sensor

The public PV power measurement `sysEnergyStreamReport.pvPwr` also has a
derived integral energy entity using Home Assistant's standard integration
sensor. **This is an estimated accumulated value**, not the vendor's
historical energy counter, and depends on Home Assistant receiving power
readings. Keep this distinction in mind when comparing with the history API.

## Validation needed before release

1. Confirm real signed HTTP POST succeeds with ES22 and returns historical
   records for `solar_generation` and `grid_energy`.
2. Verify UTC day boundaries and response units with the official EcoFlow app.
3. Compare energy history against the HA derived kWh sensor if enabled.
4. Only after a known device response, decide how to map battery extras.
5. Check the service and its response using HA Developer Tools.

No physical operations are performed by this read-only service. The new
history endpoint has not yet been tested against a real EcoFlow account.
