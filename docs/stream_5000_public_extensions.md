# STREAM 5000 / AC 5000 — public API extensions

This branch builds on `feature/ecoflow-stream-5000` without changing that
branch or the upstream pull request.

## Additions

- The existing public-API PV power entity (`sysEnergyStreamReport.pvPwr`)
  now exposes a derived solar energy sensor in kWh using Home Assistant's
  standard integration helper (`WattsSensorEntity.with_energy()`).
  **This is an estimated accumulated value**, not a manufacturer-provided
  lifetime energy counter. It depends on Home Assistant receiving power
  readings and on the integral sensor's recorder/restore behavior.
- Public quota normalization now recursively flattens *new nested JSON
  sections* into dotted paths even if their group names are not yet known.
  Existing nested > dotted > legacy-hyphen precedence is preserved.
- Dedicated tests cover nested unknown sections and stale mixed-format keys.

## What this does not add

The full developer portal page at
https://developer-eu.ecoflow.com/us/document/PP3?id=2115695633708867585
was not retrievable by the developer environment during this change.
Therefore **no newly published write command** (power limit, charging
schedule, grid control etc.) has been added without confirmed official
payload syntax, allowed ranges, and the correct target serial number.

The published EcoFlow *local Modbus* and *Cloud API V3* manuals describe
**different interfaces** and must not be copied as BKW3 JSON MQTT commands.

For completing the new commands, save a current copy of the complete public
PP3 page (including the command request/response examples and quota keys) and
validate the chosen commands on ES22 hardware before merging.
