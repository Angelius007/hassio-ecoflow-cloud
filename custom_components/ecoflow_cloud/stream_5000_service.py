"""Read historical STREAM 5000 system metrics using the official EcoFlow API.

This is an on-demand service, not a polling entity: history quotas describe
a time interval and are not suitable for the real-time coordinator.
"""

import logging

import voluptuous as vol
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse

from . import ECOFLOW_DOMAIN
from .api.public_api import EcoflowPublicApiClient
from .devices.public.stream_5000_history import HISTORY_METRICS

_LOGGER = logging.getLogger(__name__)

SERVICE_NAME = "get_stream_5000_history"

SERVICE_SCHEMA = vol.Schema(
    {
        vol.Required("device_sn"): vol.Match(r"^ES(?:21|22)[A-Za-z0-9]+$"),
        vol.Required("metric"): vol.In(tuple(HISTORY_METRICS)),
        vol.Required("begin_time"): str,
        vol.Required("end_time"): str,
    }
)


def register_history_service(hass: HomeAssistant) -> None:
    """Expose history as a response-only service exactly once per domain."""

    if hass.services.has_service(ECOFLOW_DOMAIN, SERVICE_NAME):
        return

    async def async_history(call: ServiceCall) -> dict:
        sn = call.data["device_sn"]
        clients = [
            client
            for client in hass.data.get(ECOFLOW_DOMAIN, {}).values()
            if isinstance(client, EcoflowPublicApiClient) and sn in client.devices
        ]
        if len(clients) != 1:
            raise ValueError(f"Expected exactly one public EcoFlow entry for {sn}, got {len(clients)}")

        return await clients[0].stream_5000_history(
            sn,
            call.data["metric"],
            call.data["begin_time"],
            call.data["end_time"],
        )

    hass.services.async_register(
        ECOFLOW_DOMAIN,
        SERVICE_NAME,
        async_history,
        schema=SERVICE_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )


def unregister_history_service_if_unused(hass: HomeAssistant) -> None:
    """Remove the shared service after the last public API entry is unloaded."""
    if not any(
        isinstance(client, EcoflowPublicApiClient)
        for client in hass.data.get(ECOFLOW_DOMAIN, {}).values()
    ):
        if hass.services.has_service(ECOFLOW_DOMAIN, SERVICE_NAME):
            hass.services.async_remove(ECOFLOW_DOMAIN, SERVICE_NAME)
