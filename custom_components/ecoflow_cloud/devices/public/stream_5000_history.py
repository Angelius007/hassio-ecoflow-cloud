"""Historical metrics from EcoFlow's public STREAM 5000 API.

The endpoint returns interval totals (or a value), not streaming telemetry.
Keep each extra field intact: the official PDF explicitly warns that
battery charge/discharge extra values must be confirmed before labelling.
"""

from datetime import datetime
from typing import Any

HISTORY_METRICS: dict[str, str] = {
    "energy_independence": "BKW3_SYSTEM-Pro_App-INDEPENDENCE-OPEN-MASTER-DATA",
    "co2_impact": "BKW3_SYSTEM-Pro_App-INDEPENDENCE-CO2-ENERGY-FLOW-chart_co2_sys-MONTH-MASTER_DATA",
    "energy_value": "BKW3_SYSTEM-Pro_App-OPEN-ENERGY-VALUE",
    "solar_generation": "BKW3_SYSTEM-Pro_App-SOLAR-PAGE1-PAGE2-SOLAR-ENERGY-FLOW-bigvalue_subpage_energy_from_sys-DAY-MASTER_DATA",
    "load_energy": "BKW3_SYSTEM-Pro_App-LOAD-LOAD-ENERGY-FLOW-chart_general_value_no_filt_es_sys-DAY-MASTER_DATA",
    "grid_energy": "BKW3_SYSTEM-Pro_App-GRID-GRID-ENERGY-FLOW-chart_grid_value_dual_sys-DAY-MASTER_DATA",
    "battery_energy": "BKW3_SYSTEM-Pro_App-BATTERY-BATTERY-ENERGY-FLOW-chart_battery_value_dual_no_color_sys-DAY-MASTER_DATA",
}

DATE_FORMAT = "%Y-%m-%d %H:%M:%S"


def flatten_sign_params(payload: dict[str, Any]) -> str:
    """Canonical JSON parameters for EcoFlow's HMAC-SHA256 header.

    Recursively flatten dictionary keys with dots, then sort by field name.
    The signing string is not URL-encoded and includes all body fields.
    """
    import json

    items: list[tuple[str, str]] = []

    def add(data: Any, prefix: str) -> None:
        if isinstance(data, dict):
            for key, value in data.items():
                add(value, f"{prefix}.{key}" if prefix else str(key))
        elif isinstance(data, list):
            for idx, value in enumerate(data):
                add(value, f"{prefix}[{idx}]")
        else:
            value = (
                json.dumps(data, ensure_ascii=False, separators=(",", ":"))
                if data is None or isinstance(data, bool)
                else str(data)
            )
            items.append((prefix, value))

    add(payload, "")
    return "&".join(f"{key}={value}" for key, value in sorted(items))



def history_request(sn: str, metric: str, begin_time: str, end_time: str) -> dict[str, Any]:
    """Build and validate a public quota/data request (timestamps in UTC)."""
    if metric not in HISTORY_METRICS:
        raise ValueError(f"Unknown STREAM 5000 history metric: {metric}")
    try:
        begin = datetime.strptime(begin_time, DATE_FORMAT)
        end = datetime.strptime(end_time, DATE_FORMAT)
    except ValueError as exc:
        raise ValueError("Times must be UTC in yyyy-MM-dd HH:mm:ss format") from exc
    if end <= begin:
        raise ValueError("end_time must be after begin_time")
    if not sn or not sn.startswith(("ES21", "ES22")):
        raise ValueError("A STREAM 5000 series serial number is required")
    return {
        "sn": sn,
        "params": {
            "beginTime": begin_time,
            "endTime": end_time,
            "code": HISTORY_METRICS[metric],
        },
    }


def history_records(response: dict[str, Any]) -> list[dict[str, Any]]:
    """Extract native records, preserving vendor units, extras and precision.

    Some EcoFlow examples wrap data in a second code/message/data envelope.
    No inference is made for unspecified charge/discharge labels.
    """
    data: Any = response.get("data", [])
    if isinstance(data, dict):
        data = data.get("data", [])
    if not isinstance(data, list):
        return []
    return [
        {
            "index_name": item.get("indexName"),
            "value": item.get("indexValue"),
            "unit": item.get("unit"),
            "extra": item.get("extra"),
        }
        for item in data
        if isinstance(item, dict)
    ]
