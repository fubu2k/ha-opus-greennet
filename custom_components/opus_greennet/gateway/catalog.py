"""What the gateway knows about types of devices: profiles and product names."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable, Iterable

from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr

from .. import protocol
from ..api import REQUEST_TIMEOUT, OpusApiError, OpusAuthError, OpusGatewayClient
from ..const import DOMAIN, log_eurid, log_text
from ..enocean_device import DeviceProfile, EnOceanDevice

_LOGGER = logging.getLogger(__name__)

# Setup waits for the product names, which are for display only.
PRODUCT_NAMES_TIMEOUT = 3.0
# Setup waits for all profiles together, which a gateway answers from its memory.
# Without them the EEP tables decide.
PROFILES_TIMEOUT = 60.0


class DeviceCatalog:
    """Read and keep the profiles and product names, without radio traffic."""

    def __init__(
        self,
        hass: HomeAssistant,
        client: OpusGatewayClient,
        eag_id: str,
        *,
        config_entry_id: str | None,
        get_devices: Callable[[], Iterable[EnOceanDevice]],
        is_available: Callable[[], bool],
        mask: Callable[[str], str],
    ) -> None:
        """Initialize a catalog that was not read yet.

        ``get_devices`` returns the known devices, ``is_available`` whether the
        gateway answers, and ``mask`` hides its identifiers in a text. Without
        ``config_entry_id`` names read later are not shown in the registry.
        """
        self._hass = hass
        self._client = client
        self._eag_id = eag_id
        self._config_entry_id = config_entry_id
        self._get_devices = get_devices
        self._is_available = is_available
        self._mask = mask
        # Gateway profiles per announced EEP combination, read once at setup
        # (GET /devices/<id>/profile, no radio telegram). Devices with the
        # same EEPs share one profile. None marks a profile that could not be
        # read; such devices use the EEP tables.
        self._profiles: dict[tuple[str, ...], DeviceProfile | None] = {}
        # Names of the gateway's product catalog by product ID, None until read.
        self._product_names: dict[str, str] | None = None

    def diagnostics(self) -> dict[str, object]:
        """Return counts of what this part holds: no identifier, no request."""
        return {
            "profiles": len(self._profiles),
            "product_names": (
                None if self._product_names is None else len(self._product_names)
            ),
        }

    @property
    def profiles(self) -> dict[tuple[str, ...], DeviceProfile | None]:
        """Return the profiles by announced EEP combination."""
        return self._profiles

    async def async_load_profiles(self) -> None:
        """Read one gateway profile per announced EEP combination.

        The profile is static gateway data (no radio telegram). A failure only
        means the EEP tables decide for these devices. Devices paired later
        take a profile read here when their EEPs match, otherwise the tables;
        a reload reads the profiles again.
        """
        samples: dict[tuple[str, ...], str] = {}
        for device in self._get_devices():
            signature = device.eep_names
            if signature and signature not in self._profiles:
                samples.setdefault(signature, device.device_id)
        try:
            async with asyncio.timeout(PROFILES_TIMEOUT):
                await self._async_read_profiles(samples)
        except TimeoutError:
            _LOGGER.warning(
                "OPUS gateway %s did not send all device profiles within %.0f s; "
                "reloading the entry reads them again",
                log_eurid(self._eag_id),
                PROFILES_TIMEOUT,
            )
        for device in self._get_devices():
            device.profile = self._profiles.get(device.eep_names)

    async def _async_read_profiles(self, samples: dict[tuple[str, ...], str]) -> None:
        """Read the profile of each of these devices, one after the other."""
        for signature, device_id in samples.items():
            profile: DeviceProfile | None = None
            try:
                profile = protocol.device_profile(
                    await self._client.async_get(
                        OpusGatewayClient.device_path(device_id, "profile")
                    )
                )
            except OpusAuthError:
                raise
            except OpusApiError as err:
                _LOGGER.debug(
                    "Could not read the OPUS profile of %s (%s): %s",
                    device_id,
                    log_text(", ".join(signature)),
                    err,
                )
            self._profiles[signature] = profile

    async def async_load_product_names(self, timeout: float = REQUEST_TIMEOUT) -> bool:
        """Read the names of the products the gateway knows (no radio telegram).

        Without them the devices show their EEP only, as before, until the next
        periodic refresh. That includes a gateway that refuses just this list: the
        login itself was accepted before. Returns whether they were read.
        """
        try:
            document = await self._client.async_get("/productIds", timeout=timeout)
        except OpusApiError as err:
            _LOGGER.debug(
                "Could not read the OPUS product names: %s",
                self._mask(str(err)),
            )
            return False
        self._product_names = protocol.product_names(document)
        return True

    async def async_retry_product_names(self) -> None:
        """Read the names again if that failed, and show them."""
        if self._product_names is not None or not self._is_available():
            return
        if not await self.async_load_product_names() or self._config_entry_id is None:
            return
        registry = dr.async_get(self._hass)
        for device in self._get_devices():
            entry = registry.async_get_device_by_identifier(
                (DOMAIN, f"{self._eag_id}_{device.device_id}"), self._config_entry_id
            )
            if entry is not None and (model := self.device_model(device)):
                registry.async_update_device(entry.id, model=model)

    def device_model(self, device: EnOceanDevice) -> str | None:
        """Return the product name with the EEP, or what is known of both."""
        name = (self._product_names or {}).get(device.product_id.upper())
        if name and device.primary_eep:
            return f"{name} ({device.primary_eep})"
        return name or device.primary_eep
