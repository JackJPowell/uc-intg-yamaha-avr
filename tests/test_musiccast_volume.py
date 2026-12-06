"""Regression coverage for MusicCast status without an actual_volume object."""

import asyncio
from contextlib import contextmanager
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from pyamaha import Zone
from ucapi import StatusCodes, media_player

from avr import YamahaAVR
from const import YamahaConfig
from media_player import YamahaMediaPlayer


@pytest.fixture
def device():
    loop = asyncio.new_event_loop()
    avr = YamahaAVR(YamahaConfig("speaker", "MusicCast", "192.0.2.1"), loop=loop)
    avr._state = media_player.States.ON
    avr.push_update = MagicMock()
    yield avr
    loop.close()


@contextmanager
def receiver_responses(device, *payloads):
    """Simulate HTTP responses while retaining the actual Yamaha command builders."""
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


@pytest.mark.parametrize("mode", ["absolute", "relative"])
@pytest.mark.parametrize("actual", [None, {}, {"mode": "db"}, {"value": None}])
def test_missing_actual_volume_never_invents_a_db_conversion(device, mode, actual):
    device.device_config.volume_mode = mode
    status = {"volume": 34, "max_volume": 60}
    if actual is not None:
        status["actual_volume"] = actual
    device._update_volume_from_status(status)
    assert device.get_display_volume() == 56
    assert device.get_media_player_attributes(device.identifier).VOLUME == 56


@pytest.mark.parametrize("raw,expected", [(0, 0), (30, 50), (34, 56), (60, 100), (-1, 0), (61, 100)])
def test_musiccast_percentage_uses_status_maximum(device, raw, expected):
    device._update_volume_from_status({"volume": raw, "max_volume": 60})
    assert device.max_volume == 60
    assert device.volume_percent == expected
    assert device.get_display_volume() == expected


@pytest.mark.parametrize("maximum", [None, 0, -1, True, "60"])
def test_absent_or_invalid_status_maximum_uses_feature_range(device, maximum):
    device._max_volume_level = 60
    device._update_volume_from_status({"volume": 30, "max_volume": maximum})
    assert device.max_volume == 60
    assert device.get_display_volume() == 50


def test_reported_feature_range_is_used_when_status_maximum_is_absent(device):
    status = {"response_code": 0, "power": "on", "volume": 34}
    features = {"response_code": 0, "zone": [{"id": "main", "range_step": [{"id": "volume", "min": 0, "max": 60}]}]}
    with receiver_responses(device, status, features):
        asyncio.run(device._update_attributes())
    assert device.get_display_volume() == 56


def test_issue_20_and_21_status_is_reported_consistently_at_creation_and_polling(device):
    # WX-010 payload from the duplicate reports, with no usable feature range.
    status = {"response_code": 0, "power": "on", "volume": 34, "max_volume": 60}
    with receiver_responses(device, status, {"response_code": 0, "zone": []}):
        asyncio.run(device._update_attributes())
    entity = YamahaMediaPlayer(device.device_config, device)
    assert entity.attributes[media_player.Attributes.VOLUME] == 56
    entity.update = MagicMock()
    asyncio.run(entity.sync_state())
    assert entity.update.call_args.args[0].VOLUME == 56
    assert device.sensors["volume"].value == 34
    assert device.sensors["volume"].unit is None


@pytest.mark.parametrize(
    "kwargs,target", [({"volume": "up"}, 35), ({"volume": "down"}, 33), ({"volume_level": 50}, 30)]
)
def test_volume_command_readback_uses_the_same_scale(device, kwargs, target):
    device._update_volume_from_status({"volume": 34, "max_volume": 60})
    with receiver_responses(device, {"response_code": 0}, {"volume": target, "max_volume": 60}) as client:
        asyncio.run(device.send_command("setVolume", "zone", zone="main", **kwargs))
    if "volume_level" in kwargs:
        assert client.request.await_args_list[0].args[0] == Zone.set_volume("main", 30, 1)
    assert device.get_media_player_attributes(device.identifier).VOLUME == int(target / 60 * 100)
    assert device.sensors["volume"].value == target
    device.push_update.assert_called_once()


@pytest.mark.parametrize(
    "actual,mode,expected",
    [
        ({"mode": "db", "value": -40.5}, "relative", -40),
        ({"mode": "db", "value": -40.5}, "absolute", 49),
        ({"mode": "numeric", "value": 40}, "absolute", 49),
        ({"mode": "numeric", "value": 40}, "relative", -40),
        ({"mode": "db", "value": 0}, "absolute", 49),
    ],
)
def test_receiver_display_modes_and_slider_mapping(device, actual, mode, expected):
    device.device_config.volume_mode = mode
    device._update_volume_from_status({"volume": 80, "max_volume": 60, "actual_volume": actual})
    assert device.get_display_volume() == expected
    # Slider input remains normalized regardless of the chosen display scale.
    assert device.max_volume == 161
    assert device._calculate_volume({"volume_level": 50}) == 80


@pytest.mark.parametrize("mode,expected", [("relative", -40), ("absolute", 49)])
def test_entity_starts_with_percentage_and_updates_use_selected_display_mode(device, mode, expected):
    device.device_config.volume_mode = mode
    device._update_volume_from_status({"volume": 80, "actual_volume": {"mode": "db", "value": -40.5}})
    entity = YamahaMediaPlayer(device.device_config, device)
    assert entity.attributes[media_player.Attributes.VOLUME] == 49
    entity.update = MagicMock()
    asyncio.run(entity.sync_state())
    assert entity.update.call_args.args[0].VOLUME == expected


@pytest.mark.parametrize(
    "command,params,raw,db",
    [
        (media_player.Commands.VOLUME_UP, None, 81, -40.0),
        (media_player.Commands.VOLUME_DOWN, None, 79, -41.0),
        (media_player.Commands.VOLUME, {"volume": 50}, 80, -40.5),
        (media_player.Commands.VOLUME, {"volume": 50.25}, 81, -40.0),
    ],
)
def test_volume_commands_keep_legacy_relative_feedback(device, command, params, raw, db):
    device.device_config.volume_mode = "relative"
    device.device_config.volume_step = "0.5"
    device._update_volume_from_status({"volume": 80, "actual_volume": {"mode": "db", "value": -40.5}})
    entity = YamahaMediaPlayer(device.device_config, device)
    readback = {"volume": raw, "actual_volume": {"mode": "db", "value": db}}
    with receiver_responses(device, {"response_code": 0}, readback) as client:
        result = asyncio.run(entity.media_player_cmd_handler(entity, command, params))
    assert result == StatusCodes.OK
    requested = client.request.await_args_list[0].args[0]
    if command == media_player.Commands.VOLUME:
        assert requested == Zone.set_volume("main", raw, 1)
    else:
        assert requested == Zone.set_volume("main", "up" if command == media_player.Commands.VOLUME_UP else "down", 1)
    assert device.get_media_player_attributes(device.identifier).VOLUME == int(db)
    device.push_update.assert_called_once()


@pytest.mark.parametrize("percentage,raw", [(0, 20), (12.5, 30), (25, 40), (50, 60), (100, 100)])
def test_slider_uses_receiver_minimum_maximum_and_step(device, percentage, raw):
    device._min_volume_level = 20
    device._max_volume_level = 100
    device._volume_step = 2
    assert device._calculate_volume({"volume_level": percentage}) == raw
    device._volume_level = raw
    assert device.volume_percent == int((raw - 20) / 80 * 100)


def test_poll_loads_receiver_volume_step(device):
    status = {"response_code": 0, "power": "on", "volume": 40}
    features = {
        "response_code": 0,
        "zone": [{"id": "main", "range_step": [{"id": "volume", "min": 20, "max": 100, "step": 2}]}],
    }
    with receiver_responses(device, status, features):
        asyncio.run(device._update_attributes())
    assert device._calculate_volume({"volume_level": 33}) == 46


@pytest.mark.parametrize("value", [None, True, "50", -1, 101, float("nan"), float("inf")])
def test_invalid_slider_commands_are_rejected_without_sending_a_volume(device, value):
    entity = YamahaMediaPlayer(device.device_config, device)
    with receiver_responses(device) as client:
        result = asyncio.run(entity.media_player_cmd_handler(entity, media_player.Commands.VOLUME, {"volume": value}))
    assert result == StatusCodes.BAD_REQUEST
    client.request.assert_not_awaited()


@pytest.mark.parametrize("mode", ["absolute", "relative"])
def test_percentage_feedback_does_not_lose_exact_integer_to_float_error(device, mode):
    device.device_config.volume_mode = mode
    device._update_volume_from_status({"volume": 58, "max_volume": 100})
    assert device.volume_percent == 58
    assert device.get_display_volume() == 58


@pytest.mark.parametrize("percentage,raw", [(0, 0), (25, 40), (50, 80), (100, 161)])
def test_absolute_slider_command_and_readback_share_receiver_range(device, percentage, raw):
    device.device_config.volume_mode = "absolute"
    device._update_volume_from_status({"volume": 80, "actual_volume": {"mode": "db", "value": -40.5}})
    entity = YamahaMediaPlayer(device.device_config, device)
    readback = {"volume": raw, "actual_volume": {"mode": "db", "value": raw / 2 - 80.5}}
    with receiver_responses(device, {"response_code": 0}, readback) as client:
        result = asyncio.run(
            entity.media_player_cmd_handler(entity, media_player.Commands.VOLUME, {"volume": percentage})
        )
    assert result == StatusCodes.OK
    assert client.request.await_args_list[0].args[0] == Zone.set_volume("main", raw, 1)
    assert device.get_display_volume() == raw * 100 // 161
    # Integer raw levels and percentage feedback introduce at most one percentage point of rounding.
    assert abs(device.get_display_volume() - percentage) <= 1
