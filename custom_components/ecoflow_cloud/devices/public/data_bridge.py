from typing import Any
import logging

_LOGGER = logging.getLogger(__name__)

plain_to_status: dict[str, str] = {
    "pd": "pdStatus",
    "mppt": "mpptStatus",
    "bms_emsStatus": "emsStatus",
    "bms_bmsStatus": "bmsStatus",
    "bms_bmsInfo": "bmsInfo",
    "inv": "invStatus",
    "bms_slave": "bmsSlaveStatus",
    "bms_slave_bmsSlaveStatus_1": "bmsSlaveStatus_1",
    "bms_slave_bmsSlaveStatus_2": "bmsSlaveStatus_2",
}

status_to_plain = dict((v, k) for (k, v) in plain_to_status.items())


def to_plain(raw_data: dict[str, Any]) -> dict[str, Any]:
    new_params = {}
    prefix = ""
    if "typeCode" in raw_data:
        prefix1 = status_to_plain.get(raw_data["typeCode"], "unknown_" + raw_data["typeCode"])
        prefix += f"{prefix1}."
    elif "cmdFunc" in raw_data and "cmdId" in raw_data:
        prefix += f"{raw_data['cmdFunc']}_{raw_data['cmdId']}."
    else:
        prefix += ""

    if "param" in raw_data:
        for k, v in raw_data["param"].items():
            new_params[f"{prefix}{k}"] = v

    if "params" in raw_data:
        for k, v in raw_data["params"].items():
            new_params[f"{prefix}{k}"] = v

    for k, v in raw_data.items():
        if k != "param" and k != "params":
            new_params[f"{prefix}{k}"] = v

    new_params2 = {}
    for k, v in new_params.items():
        new_params2[k] = v
        if isinstance(v, dict):
            for k2, v2 in v.items():
                new_params2[f"{k}.{k2}"] = v2

    result = {"params": new_params2, "raw_data": raw_data}
    _LOGGER.debug(str(result))

    return result


def normalize_quota(raw: dict[str, Any], legacy_groups: frozenset[str] = frozenset()) -> dict[str, Any]:
    """Normalize public API quota formats with deterministic field precedence.

    EcoFlow publishes nested MQTT groups, dotted names and HTTP group-field
    names. Reuse this helper across public devices when the same shapes occur.
    """
    from collections.abc import Mapping

    params = raw.get("params", raw)
    if not isinstance(params, Mapping):
        return {}

    nested_groups = {key for key, value in params.items() if isinstance(key, str) and isinstance(value, Mapping)}
    groups = nested_groups | legacy_groups
    result: dict[str, Any] = {}

    # Lowest priority: legacy HTTP fields.
    for key, value in params.items():
        if isinstance(key, str) and "-" in key:
            group, field = key.split("-", 1)
            if group in groups:
                result[f"{group}.{field}"] = value

    # Explicit dotted fields override legacy HTTP fields.
    for key, value in params.items():
        if not isinstance(key, str) or key in nested_groups:
            continue
        if "-" in key and key.split("-", 1)[0] in groups:
            continue
        result[key] = value

    # Structured MQTT data takes precedence over any flattened counterpart.
    def flatten(prefix: str, values: Mapping[str, Any]) -> None:
        for name, value in values.items():
            if not isinstance(name, str):
                continue
            path = f"{prefix}.{name}"
            if isinstance(value, Mapping):
                flatten(path, value)
            else:
                result[path] = value

    for group in nested_groups:
        flatten(group, params[group])

    return result
