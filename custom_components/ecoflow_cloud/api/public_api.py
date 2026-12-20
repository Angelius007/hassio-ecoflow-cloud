import hashlib
import hmac
import logging
import random
import time
from typing import Any

import aiohttp
from homeassistant.components.diagnostics import async_redact_data

from custom_components.ecoflow_cloud.devices.data_holder import PreparedData

from ..devices import EcoflowDeviceInfo
from . import API_RESPONSE_TO_REDACT, EcoflowApiClient

_LOGGER = logging.getLogger(__name__)

# from FB
# client_id limits for MQTT connections
# If you are using MQTT to connect to the API be aware that only 10 unique client IDs are allowed per day.
# As such, it is suggested that you choose a static client_id for your application or integration to use consistently.
# If your code generates a unique client_id (as mine did) for each connection,
# you can exceed this limit very quickly when testing or debugging code.


class EcoflowPublicApiClient(EcoflowApiClient):
    def __init__(self, api_domain: str, access_key: str, secret_key: str, group: str):
        super().__init__()
        self.api_domain = api_domain
        # strip here too: entries stored before the config flow sanitized them
        self.access_key = access_key.strip()
        self.secret_key = secret_key.strip()
        self.group = group
        self.nonce = str(random.randint(10000, 1000000))
        self.timestamp = str(int(time.time() * 1000))

    async def login(self):
        _LOGGER.info("Requesting IoT MQTT credentials")
        response = await self.call_api("/certification")
        self._accept_mqqt_certification(response)
        self.mqtt_info.client_id = f"Hassio-{self.mqtt_info.username}-{self.group.replace(' ', '-')}"

    async def fetch_all_available_devices(self) -> list[EcoflowDeviceInfo]:
        _LOGGER.info("Requesting all devices")
        response = await self.call_api("/device/list")
        _LOGGER.info(f"Received devices: \n {response}")
        result = []
        for device in response["data"]:
            _LOGGER.debug(str(device))
            sn = device["sn"]
            product_name = device.get("productName", "undefined")
            if sn.startswith("ES21"):
                product_name = "Stream 5000"
            elif sn.startswith("ES22"):
                product_name = "Stream AC 5000"
            if product_name == "undefined":
                from ..devices.registry import device_by_product

                device_list = list(device_by_product.keys())
                device_list.sort(key=len, reverse=True)
                for devicetype in device_list:
                    if "deviceName" in device and device["deviceName"].lower().startswith(devicetype.lower()):
                        product_name = devicetype
                        break
            device_name = device.get("deviceName", f"{product_name}-{sn}")
            status = int(device["online"])
            result.append(self._create_device_info(sn, device_name, product_name, status))

        return result

    def _device_registry(self) -> dict[str, Any]:
        from custom_components.ecoflow_cloud.devices.registry import device_by_product
        return device_by_product

    async def quota_all(self, device_sn: str | None):
        target_devices = [device_sn] if device_sn else list(self.devices)

        for sn in target_devices:
            try:
                raw = await self.call_api("/device/quota/all", {"sn": sn})
                if "data" in raw:
                    device = self.devices[sn]
                    quota = raw["data"]
                    if hasattr(device, "normalize_quota") and isinstance(quota, dict):
                        quota = device.normalize_quota(quota)
                    device.data.add_data(PreparedData(None, {"params": quota}, raw, False))
            except Exception:
                _LOGGER.exception("Error retrieving %s", sn)

    async def call_api(self, endpoint: str, params: dict[str, str] | None = None) -> dict:
        self.nonce = str(random.randint(10000, 1000000))
        self.timestamp = str(int(time.time() * 1000))
        async with aiohttp.ClientSession() as session:
            params_str = ""
            if params is not None:
                params_str = self.__sort_and_concat_params(params)

            sign = self.__gen_sign(params_str)

            headers = {
                "accessKey": self.access_key,
                "nonce": self.nonce,
                "timestamp": self.timestamp,
                "sign": sign,
            }

            _LOGGER.debug("Request: %s %s.", str(endpoint), str(params_str))
            resp = await session.get(
                f"https://{self.api_domain}/iot-open/sign{endpoint}?{params_str}",
                headers=headers,
            )
            json_resp = await self._get_json_response(resp)
            _LOGGER.debug(
                "Request: %s %s. Response : %s",
                str(endpoint),
                str(params_str),
                async_redact_data(json_resp, API_RESPONSE_TO_REDACT),
            )
            return json_resp

    async def stream_5000_main_sn(self, device_sn: str) -> str:
        """Resolve the system's main device through the official Open API.

        The STREAM 5000 may manage an entire set of older STREAM AC devices.
        Do not guess the main unit based on the serial prefix.
        """
        if not device_sn.startswith(("ES21", "ES22")):
            raise ValueError("A STREAM 5000 series serial is required")
        result = await self.call_api("/device/system/main/sn", {"sn": device_sn})
        main_sn = result.get("data", {}).get("sn")
        if not isinstance(main_sn, str) or not main_sn:
            raise ValueError("No main STREAM 5000 serial returned by EcoFlow")
        return main_sn

    async def stream_5000_history(
        self, device_sn: str, metric: str, begin_time: str, end_time: str
    ) -> dict[str, Any]:
        """Get historical system metrics via signed public HTTP POST.

        Parameters are UTC timestamps in the format yyyy-MM-dd HH:mm:ss.
        The device serial is resolved to the system's main serial first.
        """
        from ..devices.public.stream_5000_history import history_records, history_request

        main_sn = await self.stream_5000_main_sn(device_sn)
        body = history_request(main_sn, metric, begin_time, end_time)
        response = await self.call_api_post("/device/quota/data", body)
        return {
            "sn": main_sn,
            "metric": metric,
            "begin_time": begin_time,
            "end_time": end_time,
            "records": history_records(response),
        }

    async def call_api_post(self, endpoint: str, body: dict[str, Any]) -> dict:
        """Send a JSON POST with EcoFlow's sorted, flattened HMAC signature."""
        import json

        def flatten(data: dict[str, Any], prefix: str = "") -> list[tuple[str, str]]:
            result: list[tuple[str, str]] = []
            for key, value in data.items():
                full_key = f"{prefix}.{key}" if prefix else key
                if isinstance(value, dict):
                    result.extend(flatten(value, full_key))
                elif isinstance(value, list):
                    for index, item in enumerate(value):
                        path = f"{full_key}[{index}]"
                        result.extend(flatten(item, path)) if isinstance(item, dict) else result.append((path, str(item)))
                else:
                    # JSON booleans and null must not be encoded as Python True/None.
                    rendered = json.dumps(value, separators=(",", ":"), ensure_ascii=False) if isinstance(value, (bool, type(None))) else str(value)
                    result.append((full_key, rendered))
            return result

        self.nonce = str(random.randint(10000, 1000000))
        self.timestamp = str(int(time.time() * 1000))
        params_str = "&".join(f"{key}={value}" for key, value in sorted(flatten(body)))
        headers = {
            "accessKey": self.access_key,
            "nonce": self.nonce,
            "timestamp": self.timestamp,
            "sign": self.__gen_sign(params_str),
        }
        async with aiohttp.ClientSession() as session:
            async with session.post(
                f"https://{self.api_domain}/iot-open/sign{endpoint}",
                headers=headers,
                json=body,
            ) as response:
                return await self._get_json_response(response)

    def _create_device_info(
        self, device_sn: str, device_name: str, device_type: str, status: int = -1
    ) -> EcoflowDeviceInfo:
        return EcoflowDeviceInfo(
            public_api=True,
            sn=device_sn,
            name=device_name,
            device_type=device_type,
            status=status,
            data_topic=f"/open/{self.mqtt_info.username}/{device_sn}/quota",
            set_topic=f"/open/{self.mqtt_info.username}/{device_sn}/set",
            set_reply_topic=f"/open/{self.mqtt_info.username}/{device_sn}/set_reply",
            get_topic=None,
            get_reply_topic=None,
            status_topic=f"/open/{self.mqtt_info.username}/{device_sn}/status",
        )

    def __gen_sign(self, query_params: str | None) -> str:
        target_str = f"accessKey={self.access_key}&nonce={self.nonce}&timestamp={self.timestamp}"
        if query_params:
            target_str = query_params + "&" + target_str

        return self.__encrypt_hmac_sha256(target_str, self.secret_key)

    def __sort_and_concat_params(self, params: dict[str, str]) -> str:
        # Sort the dictionary items by key
        sorted_items = sorted(params.items(), key=lambda x: x[0])

        # Create a list of "key=value" strings
        param_strings = [f"{key}={value}" for key, value in sorted_items]

        # Join the strings with '&'
        return "&".join(param_strings)

    def __encrypt_hmac_sha256(self, message: str, secret_key: str) -> str:
        # Convert the message and secret key to bytes
        message_bytes = message.encode("utf-8")
        secret_bytes = secret_key.encode("utf-8")

        # Create the HMAC
        hmac_obj = hmac.new(secret_bytes, message_bytes, hashlib.sha256)

        # Get the hexadecimal representation of the HMAC
        hmac_digest = hmac_obj.hexdigest()

        return hmac_digest
