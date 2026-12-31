"""Connection failures and cancellation at the receiver HTTP boundary."""

import asyncio
from contextlib import contextmanager
from unittest.mock import AsyncMock, MagicMock, patch

import aiohttp
import pytest
from ucapi import media_player
from ucapi_framework import DeviceEvents

from avr import YamahaAVR
from const import YamahaConfig

STATUS = {"response_code": 0, "power": "standby", "input": "hdmi1", "volume": 40}
FEATURES = {
    "response_code": 0,
    "zone": [
        {
            "id": "main",
            "func_list": [],
            "range_step": [{"id": "volume", "min": 0, "max": 80, "step": 1}],
            "sound_program_list": ["stereo"],
        }
    ],
}


def response(payload):
    result = MagicMock()
    result.json = AsyncMock(return_value=payload)
    return result


@contextmanager
def receiver(device):
    """Track every request-scoped session without opening real sockets."""
    sessions = []

    def session():
        result = MagicMock()
        result.__aenter__ = AsyncMock(return_value=result)
        result.__aexit__ = AsyncMock(return_value=False)
        sessions.append(result)
        return result

    client = MagicMock()
    client.request = AsyncMock()
    with patch.object(device, "_session", side_effect=session), patch("avr.AsyncDevice", return_value=client):
        yield client, sessions


def failure_response(kind):
    if kind == "transport":
        return OSError("Receiver lost during initialization")
    if kind == "http":
        result = response({"response_code": 0})
        result.raise_for_status.side_effect = aiohttp.ClientResponseError(MagicMock(), (), status=503)
        return result
    if kind == "json":
        result = response(None)
        result.json.side_effect = ValueError("Invalid JSON")
        return result
    return response({"response_code": 4} if kind == "yamaha" else {})


def assert_sessions_closed(sessions):
    assert sessions
    for session in sessions:
        session.__aenter__.assert_awaited_once()
        session.__aexit__.assert_awaited_once()


@pytest.mark.parametrize("stage", [0, 1, 2], ids=["probe", "status", "features"])
@pytest.mark.parametrize("kind", ["transport", "http", "json", "yamaha", "missing-code"])
def test_failed_initialization_reports_failure_closes_sessions_and_can_retry(stage, kind):
    async def exercise():
        device = YamahaAVR(YamahaConfig("test", "Receiver", "192.0.2.1"))
        device.push_update = MagicMock()
        connected = MagicMock()
        errors = MagicMock()
        device.events.on(DeviceEvents.CONNECTED, connected)
        device.events.on(DeviceEvents.ERROR, errors)

        with receiver(device) as (client, sessions):
            client.request.side_effect = [response(STATUS) for _ in range(stage)] + [failure_response(kind)]
            assert await device.connect() is False
            assert not device.is_connected
            assert device.state == media_player.States.UNKNOWN
            assert device.source == ""
            assert device._features == {}
            connected.assert_not_called()
            errors.assert_called_once()
            device.push_update.assert_not_called()
            assert client.request.await_count == stage + 1
            assert_sessions_closed(sessions)

            client.request.side_effect = [response(STATUS), response(STATUS), response(FEATURES)]
            assert await device.connect() is True
            assert device.is_connected
            assert device.state == media_player.States.STANDBY
            assert device.source == "hdmi1"
            assert device.sound_mode_list == ["stereo"]
            assert device.max_volume == 80
            connected.assert_called_once_with(device.identifier)
            device.push_update.assert_called_once()
            assert_sessions_closed(sessions)
            await device.shutdown()

    asyncio.run(exercise())


@pytest.mark.parametrize("stage", [0, 1, 2], ids=["probe", "status", "features"])
def test_disconnect_during_http_startup_propagates_cancellation_and_allows_reconnect(stage):
    async def exercise():
        device = YamahaAVR(YamahaConfig("test", "Receiver", "192.0.2.1"))
        device.push_update = MagicMock()
        connected = MagicMock()
        device.events.on(DeviceEvents.CONNECTED, connected)
        started = asyncio.Event()
        requests = 0

        async def request(_uri):
            nonlocal requests
            current = requests
            requests += 1
            if current == stage:
                started.set()
                await asyncio.Future()
            return response(STATUS)

        with receiver(device) as (client, sessions):
            client.request.side_effect = request
            connection = asyncio.create_task(device.connect())
            await asyncio.wait_for(started.wait(), timeout=1)
            await device.disconnect()
            with pytest.raises(asyncio.CancelledError):
                await connection
            assert not device.is_connected
            assert device.state == media_player.States.UNKNOWN
            connected.assert_not_called()
            device.push_update.assert_not_called()
            assert_sessions_closed(sessions)
            assert sessions[-1].__aexit__.await_args.args[0] is asyncio.CancelledError

            client.request.side_effect = [response(STATUS), response(STATUS), response(FEATURES)]
            assert await device.connect() is True
            connected.assert_called_once()
            assert_sessions_closed(sessions)
            await device.shutdown()

    asyncio.run(exercise())
