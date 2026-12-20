"""Normalize STREAM 5000 quotas from the official EcoFlow Developer API.

The public API sends a mixture of nested JSON, canonical dotted keys and
legacy hyphenated keys. Values can conflict when collected at different
timestamps. Prioritize nested payloads, then dotted, then hyphenated.
"""

from collections.abc import Mapping
from typing import Any

# Prefixes for which EcoFlow is known to publish hyphen-separated HTTP keys.
# Unknown prefixes remain untouched unless an equivalent nested group is
# present: this avoids interpreting arbitrary names with hyphens as paths.
GROUPS = frozenset({
    "sysEnergyStreamReport",
    "bpBackupConfig",
    "powerParameterConfig",
    "devSwitch",
})


def _flatten_nested(prefix: str, data: Mapping[str, Any], result: dict[str, Any]) -> None:
    """Expand new quota groups without needing a code update per field."""
    for name, value in data.items():
        if not isinstance(name, str):
            continue
        key = f"{prefix}.{name}"
        if isinstance(value, Mapping):
            _flatten_nested(key, value, result)
        else:
            result[key] = value


def normalize_quota(raw: Mapping[str, Any]) -> dict[str, Any]:
    """Merge HTTP/MQTT quotas in deterministic order without mutating input.

    Unknown nested sections introduced by EcoFlow are automatically expanded
    into dotted keys. Existing dotted keys remain higher priority than
    hyphenated keys; structured groups take the highest priority.
    """
    params = raw.get("params", raw)
    if not isinstance(params, Mapping):
        return {}

    nested_groups = {k for k, v in params.items() if isinstance(k, str) and isinstance(v, Mapping)}
    result: dict[str, Any] = {}

    # Legacy HTTP shape: least reliable in accumulated diagnostics.
    for key, value in params.items():
        if not isinstance(key, str) or "-" not in key:
            continue
        group, field = key.split("-", 1)
        if group in GROUPS or group in nested_groups:
            result[f"{group}.{field}"] = value

    # Canonical dotted fields and unchanged unrelated scalars.
    for key, value in params.items():
        if not isinstance(key, str):
            continue
        if key in nested_groups:
            continue
        if "-" in key and key.split("-", 1)[0] in GROUPS | nested_groups:
            continue
        result[key] = value

    # Nested MQTT shape: highest priority, even for newly introduced groups.
    for group in nested_groups:
        _flatten_nested(group, params[group], result)

    return result
