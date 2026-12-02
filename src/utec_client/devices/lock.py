"""Abstraction layer for device interaction - Lock."""

from .device import BaseDevice
from .device_const import (
    LOCK_MODE_LABELS,
    DeviceCapability,
    DeviceCategory,
    DeviceCommand,
    DoorState,
    LockMode,
    LockState,
)


class Lock(BaseDevice):
    """Represents a Lock device in the U-Home API.

    Maps to Home Assistant's lock platform.
    """

    @property
    def category(self) -> DeviceCategory:
        """Get the device category."""
        return DeviceCategory.LOCK

    @property
    def lock_state(self) -> str:
        """Get the current lock state."""
        state = self._get_state_value(DeviceCapability.LOCK, "lockState")
        return state if state else "Unknown"

    @property
    def has_door_sensor(self) -> bool:
        """Check if the lock has a door sensor capability."""
        return (
            self.has_capability(DeviceCapability.DOOR_SENSOR)
            or self.has_capability("st.doorSensor")
            or self._state_has_capability(DeviceCapability.DOOR_SENSOR, "st.doorSensor")
        )

    @property
    def door_state(self) -> str | None:
        """Get the door state if door sensor is present."""
        if not self.has_door_sensor:
            return None
        # Prefer doorState across capability spellings, retaining legacy falsey fallback.
        return (
            self._get_state_value(DeviceCapability.DOOR_SENSOR, "doorState")
            or self._get_state_value("st.doorSensor", "doorState")
            or self._get_state_value(DeviceCapability.DOOR_SENSOR, "sensorState")
            or self._get_state_value("st.doorSensor", "sensorState")
        )

    @property
    def lock_mode(self) -> str | None:
        """Get the current lock mode."""
        state = self._get_state_value(DeviceCapability.LOCK, "lockMode")
        return LOCK_MODE_LABELS.get(state)

    @property
    def is_locked(self) -> bool:
        """Check if the lock is in locked state."""
        state = self._get_state_value(DeviceCapability.LOCK, "lockState")
        return state == LockState.LOCKED if state is not None else False

    @property
    def is_jammed(self) -> bool:
        """Check if the lock is jammed."""
        state = self._get_state_value(DeviceCapability.LOCK, "lockState")
        return state == LockState.JAMMED if state is not None else False

    @property
    def is_door_open(self) -> bool | None:
        """Check if the door is open."""
        if not self.has_door_sensor:
            return None
        return self.door_state == DoorState.OPEN

    @property
    def battery_status(self) -> str | None:
        """Get the current battery level as a string."""
        batt_level = self._get_state_value(DeviceCapability.BATTERY_LEVEL, "level")
        battery_states = {
            1: "Critically Low",
            2: "Low",
            3: "Medium",
            4: "High",
            5: "Full",
        }
        return battery_states.get(batt_level)

    @property
    def battery_level(self) -> int | None:
        """Get the current battery level as a percentage."""
        level = self._get_state_value(DeviceCapability.BATTERY_LEVEL, "level")
        if level is None:
            return None
        batt_map = {1: 10, 2: 30, 3: 50, 4: 70, 5: 100}
        return batt_map.get(level, 0)

    async def lock(self) -> None:
        """Lock the device."""
        command = DeviceCommand(capability=DeviceCapability.LOCK, name="lock")
        await self.send_command(command)

    async def unlock(self) -> None:
        """Unlock the device."""
        command = DeviceCommand(capability=DeviceCapability.LOCK, name="unlock")
        await self.send_command(command)

    async def set_mode(self, mode: LockMode) -> None:
        """Set the lock's working mode (Normal, Passage or Locked).

        Sends the OpenAPI st.lock command setMode with arguments {"mode": 0|1|2}.

        Raises:
            ValueError: If mode is not a LockMode member. Plain ints, bools
                and floats are rejected even when they equal a valid mode.
            DeviceError: If sending the command fails.

        """
        if not isinstance(mode, LockMode):
            raise ValueError(f"mode must be a LockMode member, got {mode!r}")
        command = DeviceCommand(
            capability=DeviceCapability.LOCK,
            name="setMode",
            arguments={"mode": int(mode)},
        )
        await self.send_command(command)
