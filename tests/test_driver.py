"""Driver startup uses framework shutdown without opening the integration server."""

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from ucapi_framework import BaseIntegrationDriver

import driver
from avr import YamahaAVR


def test_cancelling_main_awaits_device_cleanup():
    async def exercise():
        integration = BaseIntegrationDriver(YamahaAVR, [], loop=asyncio.get_running_loop())
        initialized = asyncio.Event()
        cleaned = asyncio.Event()
        device = MagicMock()

        async def cleanup():
            await asyncio.sleep(0)
            cleaned.set()

        device.shutdown = AsyncMock(side_effect=cleanup)
        integration._device_instances["receiver"] = device

        async def initialize(*_args):
            initialized.set()

        with (
            patch.object(driver, "BaseIntegrationDriver", return_value=integration),
            patch.object(driver, "BaseConfigManager"),
            patch.object(driver, "get_config_path", return_value="/unused/config.json"),
            patch.object(integration, "register_all_device_instances", new=AsyncMock()),
            patch.object(integration.api, "init", new=AsyncMock(side_effect=initialize)),
        ):
            task = asyncio.create_task(driver.main())
            await asyncio.wait_for(initialized.wait(), timeout=1)
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
            assert cleaned.is_set()
            device.shutdown.assert_awaited_once()

    asyncio.run(exercise())


@pytest.mark.parametrize("error", [RuntimeError("Initialization failed"), asyncio.CancelledError()])
def test_startup_failure_cleans_up_devices_and_propagates(error):
    async def exercise():
        integration = BaseIntegrationDriver(YamahaAVR, [], loop=asyncio.get_running_loop())
        device = MagicMock()
        device.shutdown = AsyncMock()
        integration._device_instances["receiver"] = device
        with (
            patch.object(driver, "BaseIntegrationDriver", return_value=integration),
            patch.object(driver, "BaseConfigManager"),
            patch.object(driver, "get_config_path", return_value="/unused/config.json"),
            patch.object(integration, "register_all_device_instances", new=AsyncMock(side_effect=error)),
        ):
            with pytest.raises(type(error)):
                await driver.main()
            device.shutdown.assert_awaited_once()

    asyncio.run(exercise())
