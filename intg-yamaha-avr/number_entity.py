"""Numeric audio controls with receiver-advertised bounds and steps."""

from __future__ import annotations

import asyncio
import logging
import math
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from ucapi import EntityTypes, StatusCodes, number
from ucapi_framework import create_entity_id
from ucapi_framework.entities import NumberEntity

from const import NumberConfig, YamahaConfig

if TYPE_CHECKING:
    from avr import YamahaAVR

_LOG = logging.getLogger(__name__)


def numeric_value(value: Any) -> float:
    """Accept only finite JSON numbers, excluding booleans."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("Expected a finite number")
    try:
        result = float(value)
    except OverflowError as err:
        raise ValueError("Expected a finite number") from err
    if not math.isfinite(result):
        raise ValueError("Expected a finite number")
    return result


def validate_value(value: Any, config: NumberConfig) -> float:
    """Validate bounds and exact step alignment without floating point drift."""
    result = numeric_value(value)
    if not config.minimum <= result <= config.maximum:
        raise ValueError("Value outside receiver range")
    offset = Decimal(str(result)) - Decimal(str(config.minimum))
    if offset % Decimal(str(config.step)):
        raise ValueError("Value does not match receiver step")
    return result


def number_options(config: NumberConfig) -> dict[str, Any]:
    """Build the static entity definition from discovered capabilities."""
    options: dict[str, Any] = {
        number.Options.MIN: config.minimum,
        number.Options.MAX: config.maximum,
        number.Options.STEP: config.step,
    }
    if config.control.unit:
        options[number.Options.UNIT] = config.control.unit
    return options


class YamahaNumber(NumberEntity):
    """A writable view of the same state used by the corresponding sensor."""

    def __init__(self, config_device: YamahaConfig, device: YamahaAVR, config: NumberConfig) -> None:
        """Initialize only after the receiver has provided a valid range."""
        self._device = device
        self._number_id = config.control.identifier
        self._command_lock = asyncio.Lock()
        super().__init__(
            create_entity_id(EntityTypes.NUMBER, config_device.identifier, self._number_id),
            config.control.name,
            features=[number.Features.VALUE],
            attributes=device.get_number_attributes(device.identifier, self._number_id),
            device_class=number.DeviceClasses.AUDIO_LEVEL if config.control.unit == "dB" else None,
            options=number_options(config),
            cmd_handler=self.number_cmd_handler,
        )
        self.subscribe_to_device(device)

    async def sync_state(self) -> None:
        """Publish the receiver's last reported value, including unknown values."""
        self.update(self._device.get_number_attributes(self._device.identifier, self._number_id))

    async def number_cmd_handler(
        self, _entity: Any, cmd_id: str, params: dict[str, Any] | None, _websocket: Any = None
    ) -> StatusCodes:
        """Set or step a numeric value; reject invalid values before network I/O."""
        if cmd_id not in (number.Commands.SET_VALUE, number.Commands.INCREMENT, number.Commands.DECREMENT):
            return StatusCodes.NOT_IMPLEMENTED
        async with self._command_lock:
            config = self._device.numbers.get(self._number_id)
            if config is None or not self._device.number_available(self._number_id):
                return StatusCodes.SERVICE_UNAVAILABLE
            try:
                if params and params.get("duration", 0) != 0:
                    return StatusCodes.BAD_REQUEST
                if cmd_id == number.Commands.SET_VALUE:
                    value = validate_value((params or {}).get("value"), config)
                else:
                    step = numeric_value((params or {}).get("step", config.step))
                    if step <= 0 or Decimal(str(step)) % Decimal(str(config.step)):
                        return StatusCodes.BAD_REQUEST
                    current = numeric_value(self._device.sensors[self._number_id].value)
                    delta = Decimal(str(step)) * (1 if cmd_id == number.Commands.INCREMENT else -1)
                    value = float(Decimal(str(current)) + delta)
                    value = validate_value(max(config.minimum, min(config.maximum, value)), config)
                await self._device.set_number_value(self._number_id, value)
                return StatusCodes.OK
            except (ValueError, TypeError):
                return StatusCodes.BAD_REQUEST
            except Exception:
                _LOG.exception("[%s] Failed to adjust numeric control", self._number_id)
                return StatusCodes.SERVER_ERROR
