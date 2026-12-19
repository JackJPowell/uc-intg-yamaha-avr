"""Model-specific numeric capabilities and commands without receiver network I/O."""

import asyncio
from contextlib import contextmanager
from unittest.mock import AsyncMock, MagicMock, patch
from urllib.parse import parse_qs, urlsplit

import pytest
from ucapi import StatusCodes, media_player, number, sensor
from ucapi_framework import BaseIntegrationDriver, DeviceEvents

from avr import YamahaAVR
from const import SENSORS, YamahaConfig
from number_entity import YamahaNumber
from sensor import YamahaSensor


@pytest.fixture
def device():
    """Keep framework event handling on a private loop."""
    loop = asyncio.new_event_loop()
    avr = YamahaAVR(YamahaConfig("test", "Receiver", "192.0.2.1"), loop=loop)
    avr._state = media_player.States.ON
    avr.push_update = MagicMock()
    yield avr
    loop.close()


def features(tone_min=-6, tone_max=6, tone_step=0.5):
    """Represent a receiver advertising only a subset of possible controls."""
    return {
        "response_code": 0,
        "zone": [
            {
                "id": "main",
                "func_list": ["tone_control", "subwoofer_volume", "dialogue_level", "dialogue_lift"],
                "range_step": [
                    {"id": "tone_control", "min": tone_min, "max": tone_max, "step": tone_step},
                    {"id": "subwoofer_volume", "min": -10, "max": 10, "step": 0.5},
                    {"id": "dialogue_level", "min": 0, "max": 3, "step": 1},
                    {"id": "dialogue_lift", "min": 0, "max": 5, "step": 1},
                ],
            }
        ],
    }


def entity_for(device, identifier="bass"):
    device._discover_numbers(features())
    return YamahaNumber(device.device_config, device, device.numbers[identifier])


@contextmanager
def receiver_responses(device, *payloads):
    """Use actual pyamaha URI construction and fake only HTTP transport."""
    responses = []
    for payload in payloads:
        response = MagicMock()
        response.json = AsyncMock(return_value=payload)
        responses.append(response)
    client = MagicMock()
    client.request = AsyncMock(side_effect=responses)
    session = MagicMock()
    session.__aenter__ = AsyncMock(return_value=MagicMock())
    session.__aexit__ = AsyncMock(return_value=False)
    with patch.object(device, "_session", return_value=session), patch("avr.AsyncDevice", return_value=client):
        yield client


def test_ranges_are_per_model_and_state_is_per_receiver(device):
    device._discover_numbers(features())
    other = YamahaAVR(YamahaConfig("other", "Other", "192.0.2.2"), loop=device._loop)
    other._discover_numbers(features(-10, 10, 1))
    assert (device.numbers["bass"].minimum, device.numbers["bass"].step) == (-6, 0.5)
    assert (other.numbers["bass"].minimum, other.numbers["bass"].step) == (-10, 1)
    device.sensors["bass"].value = 3
    assert other.sensors["bass"].value is None
    device.selects["sound_program"].options = ["stereo"]
    assert other.selects["sound_program"].options is None


@pytest.mark.parametrize(
    "bounds",
    [
        None,
        {},
        {"min": 0, "max": 3},
        {"min": 5, "max": 0, "step": 1},
        {"min": 0, "max": 3, "step": 0},
        {"min": 0, "max": 3, "step": -1},
        {"min": False, "max": 3, "step": 1},
        {"min": 0, "max": float("inf"), "step": 1},
    ],
)
def test_missing_or_invalid_ranges_do_not_create_controls(device, bounds):
    data = features()
    data["zone"][0]["range_step"] = [] if bounds is None else [{"id": "tone_control", **bounds}]
    device._discover_numbers(data)
    assert not device.numbers


def test_absent_functions_and_other_zone_ranges_are_not_used(device):
    data = features()
    data["zone"][0]["func_list"] = ["dialogue_level"]
    device._discover_numbers(data)
    assert set(device.numbers) == {"dialogue_level"}
    data["zone"][0]["id"] = "zone2"
    device._discover_numbers(data)
    assert not device.numbers


def test_numbers_are_discovered_and_registered_only_once(device):
    driver = BaseIntegrationDriver(YamahaAVR, [], loop=device._loop)
    device._driver = driver
    with patch.object(device, "_register_numbers", wraps=device._register_numbers) as register:
        device._initialize_numbers({"response_code": 0, "zone": []})
        register.assert_not_called()
        device._initialize_numbers(features())
        identifiers = driver.api.available_entities.get_ids()
        assert len(identifiers) == 5
        first = driver.api.available_entities.get(identifiers[0])
        device._initialize_numbers(features())
        device._initialize_numbers(features(-10, 10, 1))
        register.assert_called_once()
    assert driver.api.available_entities.get(identifiers[0]) is first
    assert first.options[number.Options.MIN] == -6
    assert first.options[number.Options.STEP] == 0.5
    assert device.numbers["bass"].minimum == -6


def test_successful_probe_without_numeric_controls_is_not_repeated(device):
    device._driver = BaseIntegrationDriver(YamahaAVR, [], loop=device._loop)
    empty = {"response_code": 0, "zone": [{"id": "main", "func_list": [], "range_step": []}]}
    with patch.object(device, "_discover_numbers", wraps=device._discover_numbers) as discover:
        device._initialize_numbers(empty)
        device._initialize_numbers(empty)
        discover.assert_called_once_with(empty)
    assert device._numbers_initialized
    assert not device.numbers


@pytest.mark.parametrize("data", [{"response_code": 3}, {}, {"response_code": 0, "zone": []}])
def test_failed_number_probes_can_be_retried(device, data):
    device._driver = BaseIntegrationDriver(YamahaAVR, [], loop=device._loop)
    device._initialize_numbers(data)
    assert not device._numbers_initialized
    device._initialize_numbers(features())
    assert device._numbers_initialized
    assert len(device.numbers) == 5


@pytest.mark.parametrize("value", [True, None, "1", float("nan"), float("inf"), 10**500, 6.5, -6.5, 0.25])
def test_set_rejects_invalid_values_without_io(device, value):
    entity = entity_for(device)
    device.set_number_value = AsyncMock()
    result = asyncio.run(entity.number_cmd_handler(entity, number.Commands.SET_VALUE, {"value": value}))
    assert result == StatusCodes.BAD_REQUEST
    device.set_number_value.assert_not_awaited()


@pytest.mark.parametrize(
    "command,params,expected",
    [
        (number.Commands.INCREMENT, None, 6),
        (number.Commands.INCREMENT, {"step": 2}, 6),
        (number.Commands.DECREMENT, None, 5),
        (number.Commands.DECREMENT, {"step": 1.5}, 4),
        (number.Commands.SET_VALUE, {"value": -6}, -6),
    ],
)
def test_set_and_increment_use_receiver_steps_and_clamp(device, command, params, expected):
    entity = entity_for(device)
    device.sensors["bass"].value = 5.5
    device.set_number_value = AsyncMock()
    assert asyncio.run(entity.number_cmd_handler(entity, command, params)) == StatusCodes.OK
    device.set_number_value.assert_awaited_once_with("bass", expected)


@pytest.mark.parametrize("params", [{"step": 0}, {"step": -1}, {"step": 0.25}, {"step": True}])
def test_increment_rejects_invalid_steps(device, params):
    entity = entity_for(device)
    device.sensors["bass"].value = 0
    device.set_number_value = AsyncMock()
    assert asyncio.run(entity.number_cmd_handler(entity, number.Commands.INCREMENT, params)) == StatusCodes.BAD_REQUEST
    device.set_number_value.assert_not_awaited()


def test_unknown_and_unavailable_states(device):
    entity = entity_for(device)
    attrs = device.get_number_attributes(device.identifier, "bass")
    assert attrs[number.Attributes.VALUE] is None
    assert asyncio.run(entity.number_cmd_handler(entity, number.Commands.INCREMENT, None)) == StatusCodes.BAD_REQUEST
    device._state = media_player.States.STANDBY
    attrs = device.get_number_attributes(device.identifier, "bass")
    assert attrs == {number.Attributes.STATE: number.States.UNAVAILABLE, number.Attributes.VALUE: None}
    assert asyncio.run(entity.number_cmd_handler(entity, number.Commands.SET_VALUE, {"value": 1})) == (
        StatusCodes.SERVICE_UNAVAILABLE
    )
    device._state = media_player.States.ON
    device._discover_numbers({})
    assert asyncio.run(entity.number_cmd_handler(entity, number.Commands.SET_VALUE, {"value": 1})) == (
        StatusCodes.SERVICE_UNAVAILABLE
    )


@pytest.mark.parametrize(
    "identifier,value,other,mode",
    [
        ("bass", 1.5, -2, "manual"),
        ("treble", -1, 3, "auto"),
        ("bass", 0, 2, None),
    ],
)
def test_tone_write_preserves_other_channel_and_mode(device, identifier, value, other, mode):
    entity = entity_for(device, identifier)
    tone = {"bass": other if identifier == "treble" else 0, "treble": other if identifier == "bass" else 0}
    if mode:
        tone["mode"] = mode
    after = {**tone, identifier: value}
    with receiver_responses(
        device,
        {"response_code": 0, "tone_control": tone},
        {"response_code": 0},
        {"response_code": 0, "tone_control": after},
    ) as client:
        result = asyncio.run(entity.number_cmd_handler(entity, number.Commands.SET_VALUE, {"value": value}))
    assert result == StatusCodes.OK
    uris = [call.args[0] for call in client.request.await_args_list]
    assert "/getStatus" in uris[0] and "/getStatus" in uris[2]
    assert "/setToneControl" in uris[1]
    query = parse_qs(urlsplit(uris[1]).query)
    assert float(query[identifier][0]) == value
    assert float(query["treble" if identifier == "bass" else "bass"][0]) == other
    assert query.get("mode") == ([mode] if mode else None)
    assert device.sensors[identifier].value == value
    assert device.get_number_attributes(device.identifier, identifier)[number.Attributes.VALUE] == value
    device.push_update.assert_called_once()


@pytest.mark.parametrize(
    "identifier,value,endpoint,param",
    [
        ("subwoofer_volume", -2.5, "setSubwooferVolume", "volume"),
        ("dialogue_level", 2, "setDialogueLevel", "value"),
        ("dialogue_lift", 3, "setDialogueLift", "value"),
    ],
)
def test_numeric_setters_and_readback(device, identifier, value, endpoint, param):
    entity = entity_for(device, identifier)
    # Readback wins even if the AVR reports a different value than requested.
    actual = value + 1
    with receiver_responses(device, {"response_code": 0}, {"response_code": 0, identifier: actual}) as client:
        assert (
            asyncio.run(entity.number_cmd_handler(entity, number.Commands.SET_VALUE, {"value": value}))
            == StatusCodes.OK
        )
    uri = client.request.await_args_list[0].args[0]
    assert f"/{endpoint}?" in uri
    assert float(parse_qs(urlsplit(uri).query)[param][0]) == value
    assert device.sensors[identifier].value == actual
    device.push_update.assert_called_once()


def test_yamaha_errors_are_not_reported_as_success(device):
    entity = entity_for(device, "dialogue_level")
    device.sensors["dialogue_level"].value = 1
    with receiver_responses(device, {"response_code": 3}):
        result = asyncio.run(entity.number_cmd_handler(entity, number.Commands.SET_VALUE, {"value": 2}))
    assert result == StatusCodes.SERVER_ERROR
    assert device.sensors["dialogue_level"].value == 1
    device.push_update.assert_not_called()


def test_tone_write_with_unknown_other_channel_is_rejected(device):
    entity = entity_for(device)
    with receiver_responses(device, {"response_code": 0, "tone_control": {"bass": 1}}) as client:
        assert asyncio.run(entity.number_cmd_handler(entity, number.Commands.SET_VALUE, {"value": 2})) == (
            StatusCodes.BAD_REQUEST
        )
    assert client.request.await_count == 1


def test_sleep_labels_and_unmodified_raw_volume(device):
    sensors = {config.identifier: YamahaSensor(device.device_config, device, config) for config in SENSORS}
    assert sensors["sleep"].device_class == sensor.DeviceClasses.DURATION
    assert sensors["sleep"].name == {"en": "Sleep timer"}
    assert sensors["sleep"].attributes[sensor.Attributes.UNIT] == "min"
    for identifier, label in [
        ("subwoofer_volume", "Subwoofer"),
        ("dialogue_level", "Dialogue"),
        ("surr_decoder_type", "Decoder"),
    ]:
        assert sensors[identifier].options[sensor.Options.CUSTOM_LABEL] == label
    device._update_sensors_from_status({"volume": 81, "sleep": 30, "actual_volume": {"value": -40, "mode": "db"}})
    assert device.sensors["volume"].value == 81
    assert sensors["volume"].attributes.get(sensor.Attributes.UNIT) is None
    assert device.sensors["sleep"].value == 30
    assert "link_audio_delay" in device.selects
    assert "link_audio_delay" not in device.numbers


def test_poll_discovers_numbers_after_an_initially_unavailable_feature_response(device):
    driver = BaseIntegrationDriver(YamahaAVR, [], loop=device._loop)
    device._driver = driver
    status = {"response_code": 0, "power": "on", "tone_control": {"bass": 1, "treble": -1}}
    with receiver_responses(device, status, {"response_code": 0, "zone": []}):
        device._loop.run_until_complete(device._update_attributes())
    assert not driver.api.available_entities.get_ids()
    with receiver_responses(device, status, features()):
        device._loop.run_until_complete(device._update_attributes())
    assert len(driver.api.available_entities.get_ids()) == 5
    bass = driver.get_entity_by_id(entity_type="number", device_id=device.identifier, sub_device_id="bass")
    assert bass.attributes == {number.Attributes.STATE: number.States.ON, number.Attributes.VALUE: 1.0}
    assert device.sensors["bass"].value == 1
    assert device.get_number_attributes(device.identifier, "treble")[number.Attributes.VALUE] == -1


def test_readback_clears_unknown_numbers_instead_of_retaining_stale_values(device):
    entity = entity_for(device, "dialogue_level")
    device.sensors["dialogue_level"].value = 1
    with receiver_responses(device, {"response_code": 0}, {"response_code": 0}):
        assert asyncio.run(entity.number_cmd_handler(entity, number.Commands.SET_VALUE, {"value": 2})) == StatusCodes.OK
    assert device.get_number_attributes(device.identifier, "dialogue_level")[number.Attributes.VALUE] is None


def test_network_errors_do_not_publish_optimistic_values(device):
    entity = entity_for(device, "dialogue_level")
    with receiver_responses(device, {"response_code": 0}) as client:
        client.request.side_effect = OSError("Receiver connection lost")
        result = asyncio.run(entity.number_cmd_handler(entity, number.Commands.SET_VALUE, {"value": 2}))
    assert result == StatusCodes.SERVER_ERROR
    device.push_update.assert_not_called()


def test_number_sync_publishes_shared_sensor_state(device):
    entity = entity_for(device)
    device.sensors["bass"].value = 2.5
    entity.update = MagicMock()
    asyncio.run(entity.sync_state())
    entity.update.assert_called_once_with({number.Attributes.STATE: number.States.ON, number.Attributes.VALUE: 2.5})


def test_decimal_steps_do_not_accumulate_float_rounding_errors(device):
    device._discover_numbers(features(-0.3, 0.3, 0.1))
    entity = YamahaNumber(device.device_config, device, device.numbers["bass"])
    device.sensors["bass"].value = 0.2
    device.set_number_value = AsyncMock()
    assert asyncio.run(entity.number_cmd_handler(entity, number.Commands.INCREMENT, None)) == StatusCodes.OK
    device.set_number_value.assert_awaited_once_with("bass", 0.3)


def test_poll_updates_configured_number_and_sensor_from_one_shared_value(device):
    driver = BaseIntegrationDriver(YamahaAVR, [], loop=device._loop)
    device._driver = driver
    device._discover_numbers(features())
    device._register_numbers()
    numeric_entity = driver.get_entity_by_id(entity_type="number", device_id=device.identifier, sub_device_id="bass")
    sensor_config = next(config for config in SENSORS if config.identifier == "bass")
    sensor_entity = YamahaSensor(device.device_config, device, sensor_config)
    driver.add_entity(sensor_entity, notify=False)
    driver.api.configured_entities.add(numeric_entity)
    driver.api.configured_entities.add(sensor_entity)

    async def publish():
        device._update_sensors_from_status({"tone_control": {"bass": 1.5}})
        YamahaAVR.push_update(device)
        await asyncio.sleep(0)
        assert numeric_entity.attributes[number.Attributes.VALUE] == 1.5
        assert sensor_entity.attributes[sensor.Attributes.VALUE] == 1.5
        device._state = media_player.States.STANDBY
        YamahaAVR.push_update(device)
        await asyncio.sleep(0)
        assert numeric_entity.attributes[number.Attributes.STATE] == number.States.UNAVAILABLE
        assert numeric_entity.attributes[number.Attributes.VALUE] is None

    device._loop.run_until_complete(publish())


def test_reconnect_reuses_number_definitions_while_state_keeps_updating(device):
    device._driver = BaseIntegrationDriver(YamahaAVR, [], loop=device._loop)
    first_status = {"response_code": 0, "power": "on", "tone_control": {"bass": 1, "treble": 0}}
    second_status = {"response_code": 0, "power": "on", "tone_control": {"bass": 2, "treble": 0}}
    with (
        patch.object(device, "_register_numbers", wraps=device._register_numbers) as register,
        receiver_responses(
            device, first_status, first_status, features(), second_status, second_status, features(-10, 10, 1)
        ),
    ):
        assert device._loop.run_until_complete(device.connect())
        device._loop.run_until_complete(device.disconnect())
        assert device._loop.run_until_complete(device.connect())
        register.assert_called_once()
    assert device.numbers["bass"].minimum == -6
    assert device.numbers["bass"].step == 0.5
    assert device.sensors["bass"].value == 2


def test_concurrent_connections_share_the_complete_state_refresh(device):
    async def exercise():
        refreshing = asyncio.Event()
        release = asyncio.Event()

        async def refresh():
            refreshing.set()
            await release.wait()

        with receiver_responses(device, {"response_code": 0}) as client:
            with patch.object(device, "_update_attributes", new=AsyncMock(side_effect=refresh)) as update:
                first = asyncio.create_task(device.connect())
                await asyncio.wait_for(refreshing.wait(), timeout=1)
                second = asyncio.create_task(device.connect())
                await asyncio.sleep(0)
                release.set()
                assert await asyncio.gather(first, second) == [True, True]
                assert client.request.await_count == 1
                update.assert_awaited_once()

    device._loop.run_until_complete(exercise())


def test_disconnect_cancels_initial_state_refresh_before_connected(device):
    async def exercise():
        refreshing = asyncio.Event()
        cancelled = asyncio.Event()
        connected = MagicMock()
        device.events.on(DeviceEvents.CONNECTED, connected)

        async def refresh():
            refreshing.set()
            try:
                await asyncio.Future()
            finally:
                cancelled.set()

        with receiver_responses(device, {"response_code": 0}):
            with patch.object(device, "_update_attributes", new=AsyncMock(side_effect=refresh)):
                connection = asyncio.create_task(device.connect())
                await asyncio.wait_for(refreshing.wait(), timeout=1)
                await device.disconnect()
                with pytest.raises(asyncio.CancelledError):
                    await asyncio.wait_for(connection, timeout=1)
                assert cancelled.is_set()
                assert not device.is_connected
                connected.assert_not_called()

    device._loop.run_until_complete(exercise())


def test_connected_event_observes_initialized_receiver_state(device):
    connected_states = []
    device.events.on(DeviceEvents.CONNECTED, lambda _: connected_states.append(device.source))
    status = {"response_code": 0, "power": "on", "input": "hdmi1"}
    with receiver_responses(device, status, status, features()):
        assert device._loop.run_until_complete(device.connect())
    assert connected_states == ["hdmi1"]
