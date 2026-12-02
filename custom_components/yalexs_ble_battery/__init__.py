"""The Yale Access Bluetooth Battery integration."""

from typing import TYPE_CHECKING, NamedTuple

from yalexs_ble_activity_log import Brand

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_ADDRESS, Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryNotReady

from .const import CONF_READ_ACTIVITY_LOG, DOMAIN, OWNER_DOMAIN

if TYPE_CHECKING:
    from yalexs_ble import PushLock

    from homeassistant.components.yalexs_ble import YALEXSBLEConfigEntry

PLATFORMS = [Platform.SENSOR]


class YaleXSBLEBatteryData(NamedTuple):
    """The lock of core's entry, and the brand its activity log is decoded in."""

    lock: PushLock
    brand: Brand


type YaleXSBLEBatteryConfigEntry = ConfigEntry[YaleXSBLEBatteryData | None]


@callback
def async_loaded_owners(hass: HomeAssistant) -> dict[str, YALEXSBLEConfigEntry]:
    """Return the loaded entries of core's yalexs_ble by lock address."""
    return {
        owner.data[CONF_ADDRESS]: owner
        for owner in hass.config_entries.async_loaded_entries(OWNER_DOMAIN)
    }


async def async_setup_entry(
    hass: HomeAssistant, entry: YaleXSBLEBatteryConfigEntry
) -> bool:
    """Set up the battery entry, which runs nothing while its option is off."""
    if not entry.options[CONF_READ_ACTIVITY_LOG]:
        entry.runtime_data = None
        return True
    if (owner := async_loaded_owners(hass).get(entry.data[CONF_ADDRESS])) is None:
        raise ConfigEntryNotReady(
            translation_domain=DOMAIN, translation_key="owner_not_loaded"
        )
    # The runtime data of core's entry may have no brand, and the records are then decoded in Yale's numbering.
    brand = getattr(owner.runtime_data, "brand", None)
    entry.runtime_data = YaleXSBLEBatteryData(
        owner.runtime_data.lock, Brand.YALE if brand is None else Brand(brand)
    )

    reload_scheduled = False

    @callback
    def _async_owner_changed() -> None:
        """Schedule one reload of this entry when core's entry changes state."""
        nonlocal reload_scheduled
        if reload_scheduled:
            return
        reload_scheduled = True
        # A reload started inside the listener loop of core's entry can remove this
        # listener while the loop runs, and the loop then skips the listener after it.
        hass.loop.call_soon(hass.config_entries.async_schedule_reload, entry.entry_id)

    entry.async_on_unload(owner.async_on_state_change(_async_owner_changed))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(
    hass: HomeAssistant, entry: YaleXSBLEBatteryConfigEntry
) -> bool:
    """Unload a config entry."""
    if entry.runtime_data is None:
        # Setup forwarded no platform. The option is not checked here: the options
        # flow stores its new value before the reload that runs this unload.
        return True
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
