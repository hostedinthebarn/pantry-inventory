"""HA-16 against real HA: the panel's Undo over the websocket, and the service twin."""
import pytest
from homeassistant.exceptions import HomeAssistantError
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry

DOMAIN = "pantry_inventory"
CODE = "036000291452"  # the standard UPC-A example number


async def test_undo_over_the_websocket_and_the_service(hass, hass_ws_client):
    assert await async_setup_component(hass, "http", {})
    assert await async_setup_component(hass, "websocket_api", {})
    entry = MockConfigEntry(domain=DOMAIN, unique_id=DOMAIN)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    ws = await hass_ws_client(hass)

    async def call(cmd, **data):
        await ws.send_json_auto_id({"type": f"{DOMAIN}/{cmd}", **data})
        return await ws.receive_json()

    scan = (await call("scan", code=CODE, direction="stock_in"))["result"]
    assert scan["state"]["on_hand"] == 1
    undone = await call("void_event", event_id=scan["event_id"])
    assert undone["success"], undone
    assert undone["result"]["on_hand"] == 0

    again = await call("void_event", event_id=scan["event_id"])
    assert not again["success"]
    assert "already undone" in again["error"]["message"]

    # an undone product counts as new, so a first use_up seeds and lands at 0
    used = (await call("scan", code=CODE, direction="use_up"))["result"]
    assert used["state"]["on_hand"] == 0

    resp = await hass.services.async_call(
        DOMAIN, "void_event", {"event_id": used["event_id"]},
        blocking=True, return_response=True)
    assert resp["on_hand"] == 0
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(DOMAIN, "void_event", {"event_id": "nope"}, blocking=True)
