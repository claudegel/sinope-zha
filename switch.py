"""Module to handle quirks of the Sinopé Technologies switches.

Supported devices, SP2600ZB, SP2610ZB, RM3250ZB, RM3500ZB,
VA4200WZ, VA4201WZ, VA4200ZB, VA4201ZB, VA4220ZB, VA4221ZB and MC3100ZB,
2nd gen VA4220ZB, VA4221ZB with flow meter FS4220, FS4221.
"""

from enum import Enum
from types import MappingProxyType
from typing import ClassVar, Final

import zigpy.profiles.zha as zha_p
import zigpy.types as t
from zhaquirks.sinope import (
    SINOPE,
    SINOPE_MANUFACTURER_CLUSTER_ID,
    CustomDeviceTemperatureCluster,
)
from zigpy.exceptions import DeliveryError, ZigbeeException
from zigpy.quirks import CustomCluster
from zigpy.quirks.v2 import (
    BinarySensorDeviceClass,
    EntityType,
    NumberDeviceClass,
    QuirkBuilder,
    ReportingConfig,
    SensorDeviceClass,
    SensorStateClass,
)
from zigpy.quirks.v2.homeassistant import (
    PERCENTAGE,
    UnitOfElectricPotential,
    UnitOfEnergy,
    UnitOfPower,
    UnitOfTemperature,
    UnitOfTime,
    UnitOfVolume,
    UnitOfVolumeFlowRate,
)
from zigpy.zcl import foundation
from zigpy.zcl.clusters.general import Basic, BinaryInput, PowerConfiguration
from zigpy.zcl.clusters.measurement import (
    RelativeHumidity,
    TemperatureMeasurement,
)
from zigpy.zcl.clusters.security import IasZone
from zigpy.zcl.clusters.smartenergy import Metering
from zigpy.zcl.foundation import (
    ZCL_CLUSTER_REVISION_ATTR,
    Array,
    BaseAttributeDefs,
    DataTypeId,
    ZCLAttributeDef,
)

STATUS_MAP = MappingProxyType(
    {
        0x00000000: "Ok",
        0x00000020: "Temp_cable_disconnected",
        0x00000040: "Leak_cable_disconnected",
        0x00000060: "Both_cables_disconnected",
    }
)

ZONE_MAP = MappingProxyType(
    {
        0x0030: "OK",
        0x0031: "Leak",
        0x0032: "Temperature",
        0x0038: "Low_battery",
        0x003A: "Connector_low_bat",
    }
)

BATTERY_MAP = MappingProxyType(
    {
        0x00000000: "Battery Ok",
        0x00000001: "Battery Low",
        0x00000003: "Battery Very_low",
        0x00000007: "Battery Critical",
        0x0000000F: "Battery Dead",
        0x0000000C: "Evaluating Battery",
        0x0000000E: "Evaluating Battery",
    }
)

VALVE_MAP = MappingProxyType(
    {
        0x00: "Closed",
        0x01: "Closed and armed",
        0x02: "Open",
    }
)


def cold_load_converter(value):
    """Convert cold_load_pickup_status value to name."""

    if value is None:
        return None
    return {0: "Active", 1: "Off"}.get(int(value), f"Unmapped({value})")


def dev_status_converter(value):
    """Convert dev_status value to name."""

    if value is None:
        return None
    return STATUS_MAP.get(int(value), f"Unmapped({value})")


def valve_status_converter(value):
    """Convert valve_status value to name."""

    if value is None:
        return None
    return VALVE_MAP.get(int(value), f"Unmapped({value})")


FLOW_METER_ATTR = 0x0240
WATER_TEMP_MIN_ATTR = 0x0076  # low water temperature protection: 0 = off, 45-55 °C
# Local-only (virtual) attributes presenting 0x0076 as an on/off switch + a remembered setpoint
PROTECTION_ON_ATTR = 0xFE00
PROTECTION_SETPOINT_ATTR = 0xFE01
VIRTUAL_ATTR_IDS = frozenset({PROTECTION_ON_ATTR, PROTECTION_SETPOINT_ATTR})
DEFAULT_PROTECTION_C = 45


def water_temp_converter(value):
    """Convert °C*100 to °C, avoiding float noise (5291 -> 52.91)."""

    if value is None or int(value) in (-32768, 32767):
        return None
    return round(int(value) / 100, 2)


def cold_load_remaining_converter(value):
    """65535 means no cold-load countdown running."""

    if value is None or int(value) == 0xFFFF:
        return None
    return int(value)


def zone_status_converter(value):
    """Convert zone_status value to name."""

    if value is None:
        return None
    return ZONE_MAP.get(int(value), f"Unmapped({value})")


def battery_alarm_converter(value):
    """Convert battery_alarm_state value to name."""

    if value is None:
        return None

    value = int(value)

    return BATTERY_MAP.get(value, f"Unmapped({value})")


class ManufacturerReportingMixin:
    """Mixin to configure attribute reporting in manufacturer cluster.

    Zigbee ConfigureReporting encodes min_interval and max_interval
    as uint16 values. Do not exceed 65535.
    """

    MANUFACTURER_REPORTING = MappingProxyType(
        {
            # attribut_id: (min_interval, max_interval, reportable_change)
            0x0010: (19, 300, 25),  # outdoor_temp
            0x0070: (60, 3678, 1),  # current_load
            0x0076: (0, 65535, 1),  # dr_config_water_temp_min
            0x0077: (0, 65535, 1),  # dr_config_water_temp_time
            0x007C: (19, 300, 25),  # min_measured_temp
            0x007D: (19, 300, 25),  # max_measured_temp
            0x0090: (59, 1799, 60),  # current_summation_delivered
            0x0200: (60, 43688, 1),  # dev_status
            0x0280: (19, 300, 25),  # max_measured_value
            0x0283: (0, 65535, 1),  # cold_load_pickup_status
            # ... add other attributes
        }
    )

    async def configure_reporting_all(self):
        """Configure reporting of all configured attributes."""

        for attr_id, (min_i, max_i, change) in self.MANUFACTURER_REPORTING.items():
            if min_i > 0xFFFF or max_i > 0xFFFF:
                self.warning(
                    "Invalid reporting configuration for attr %s: (%s, %s, %s)",
                    hex(attr_id),
                    min_i,
                    max_i,
                    change,
                )
                continue

            try:
                await self.configure_reporting(
                    attribute=attr_id,
                    min_interval=min_i,
                    max_interval=max_i,
                    reportable_change=change,
                )

                self.debug(
                    "Reporting configured for attr %s",
                    hex(attr_id),
                )

            except (
                ZigbeeException,
                TimeoutError,
                DeliveryError,
            ) as err:
                self.warning(
                    "Configure reporting failed on cluster %s: %s",
                    hex(attr_id),
                    err,
                )


class KeypadLock(t.enum8):
    """Keypad_lockout values."""

    Unlocked = 0x00
    Locked = 0x01
    Limited_onoff_only = 0x02


class FlowAlarm(t.enum8):
    """Abnormal flow alarm."""

    Off = 0x00
    On = 0x01


class AlarmAction(t.enum8):
    """Flow alarm action."""

    Nothing = 0x00
    Notify = 0x01
    Close = 0x02
    Close_notify = 0x03
    No_flow = 0x04


class PowerSource(t.uint32_t):
    """Valve power source types."""

    Battery = 0x00000000
    ACUPS_01 = 0x00000001
    DC_power = 0x0001D4C0


class PowerSourceEnum(t.enum32):
    """Convert PowerSource to enum."""

    Battery = PowerSource.Battery
    ACUPS_01 = PowerSource.ACUPS_01
    DC_power = PowerSource.DC_power


class EmergencyPower(t.uint32_t):
    """Valve emergency power source types."""

    Battery = 0x00000000
    ACUPS_01 = 0x00000001
    Battery_ACUPS_01 = 0x0000003C


class EmergencyPowerEnum(t.enum32):
    """Convert EmergencyPower to enum."""

    Battery = EmergencyPower.Battery
    ACUPS_01 = EmergencyPower.ACUPS_01
    Battery_ACUPS_01 = EmergencyPower.Battery_ACUPS_01


class AbnormalAction(t.bitmap16):
    """Action in case of abnormal flow detected."""

    Nothing = 0x0000
    Close_valve = 0x0001
    Notify_only = 0x0002
    Close_notify = 0x0003


class ColdStatus(t.enum8):
    """Cold_load_pickup_status values."""

    Active = 0x00
    Off = 0x01


class FlowDuration(t.uint32_t):
    """Abnormal flow duration."""

    M_15 = 0x00000384
    M_30 = 0x00000708
    M_45 = 0x00000A8C
    M_60 = 0x00000E10
    M_75 = 0x00001194
    M_90 = 0x00001518
    H_3 = 0x00002A30
    H_6 = 0x00005460
    H_12 = 0x0000A8C0
    H_24 = 0x00015180


class FlowDurationEnum(t.enum32):
    """Convert FlowDuration to enum."""

    Flow_15_min = FlowDuration.M_15
    Flow_30_min = FlowDuration.M_30
    Flow_45_min = FlowDuration.M_45
    Flow_60_min = FlowDuration.M_60
    Flow_75_min = FlowDuration.M_75
    Flow_90_min = FlowDuration.M_90
    Flow_3_hrs = FlowDuration.H_3
    Flow_6_hrs = FlowDuration.H_6
    Flow_12_hrs = FlowDuration.H_12
    Flow_24_hrs = FlowDuration.H_24


class InputDelay(t.uint16_t):
    """Delay for on/off input."""

    Off = 0x0000
    M_1 = 0x003C
    M_2 = 0x0078
    M_5 = 0x012C
    M_10 = 0x0258
    M_15 = 0x0384
    M_30 = 0x0708
    H_1 = 0x0E10
    H_2 = 0x1C20
    H_3 = 0x2A30


class InputDelayEnum(t.enum16):
    """Convert InputDelay to enum."""

    Off = InputDelay.Off
    Input_1_min = InputDelay.M_1
    Input_2_min = InputDelay.M_2
    Input_5_min = InputDelay.M_5
    Input_10_min = InputDelay.M_10
    Input_15_min = InputDelay.M_15
    Input_30_min = InputDelay.M_30
    Input_1_hrs = InputDelay.H_1
    Input_2_hrs = InputDelay.H_2
    Input_3_hrs = InputDelay.H_3


class EnergySource(t.enum8):
    """Basic.power_source values."""

    Unknown = 0x00
    DC_mains = 0x01
    Battery = 0x03
    DC_source = 0x04
    External_power_or_ACUPS_01 = 0x0081
    ACUPS_01 = 0x0082
    DC_12_24 = 0x0084


class ValveStatus(t.bitmap8):
    """Valve_status."""

    Closed = 0x00
    Closed_and_armed = 0x01
    Open = 0x02


class DeviceStatus(t.bitmap32):
    """Device general status."""

    Ok = 0x00000000
    Leak_cable_disconnected = 0x00000040
    Temp_cable_disconnected = 0x00000020
    Both_cables_disconnected = 0x00000060


class ZoneStatus(t.uint16_t):
    """IAS zone status."""

    Ok = 0x0030
    Leak = 0x0031
    Temperature = 0x0032
    Low_battery = 0x0038
    Connector_low_bat = 0x003A


class _Uint8ArrayPayload(t.LVList[t.uint8_t, t.uint16_t]):
    """Internal ZCL Array payload: uint16 length + uint8 items."""


class FlowMeter(Array):
    """Flow meter configuration values."""

    No_flow_meter: ClassVar[list[int]] = [0, 0, 0, 0, 0, 0, 0, 0, 1, 0, 0, 0]
    FS4220: ClassVar[list[int]] = [194, 17, 0, 0, 136, 119, 0, 0, 1, 0, 0, 0]
    FS4221: ClassVar[list[int]] = [159, 38, 0, 0, 76, 85, 1, 0, 1, 0, 0, 0]
    FS4222: ClassVar[list[int]] = [1, 0, 0, 0, 0, 0, 0, 0, 1, 0, 0, 0]

    def __init__(self, value: list[int] | Array | None = None, **kwargs) -> None:
        """Initialize the ZCL Array with uint8 (0x20) item type."""
        if isinstance(value, Array):
            raw_items = list(value.value)
        elif value is not None:
            raw_items = list(value)
        else:
            raw_items = []

        # Convert each Python int to t.uint8_t and wrap in _Uint8ArrayPayload
        payload = _Uint8ArrayPayload([t.uint8_t(x) for x in raw_items])
        super().__init__(type=DataTypeId.uint8, value=payload)


class FlowMeterEnum(Enum):
    """Create a list from FlowMeter."""

    No_flow_meter = FlowMeter(FlowMeter.No_flow_meter)
    FS4220 = FlowMeter(FlowMeter.FS4220)
    FS4221 = FlowMeter(FlowMeter.FS4221)
    FS4222 = FlowMeter(FlowMeter.FS4222)


class UnitOfMeasure(t.enum8):
    """Unit_of_measure."""

    KWh = 0x00
    Lh = 0x07


class BatteryStatus(t.bitmap32):
    """Battery status."""

    Ok = 0x00000000
    Low = 0x00000001
    Very_low = 0x00000003
    Critical = 0x00000007
    Evaluating_Status_12 = 0x0000000C
    Evaluating_Status_14 = 0x0000000E
    Dead = 0x0000000F


class SinopeManufacturerCluster(ManufacturerReportingMixin, CustomCluster):
    """SinopeManufacturerCluster manufacturer cluster."""

    KeypadLock: Final = KeypadLock
    FlowAlarm: Final = FlowAlarm
    AlarmAction: Final = AlarmAction
    PowerSource: Final = PowerSource
    EmergencyPower: Final = EmergencyPower
    AbnormalAction: Final = AbnormalAction
    ColdStatus: Final = ColdStatus
    FlowDuration: Final = FlowDuration
    FlowMeter: Final = FlowMeter
    InputDelay: Final = InputDelay
    DeviceStatus: Final = DeviceStatus

    cluster_id: Final[t.uint16_t] = SINOPE_MANUFACTURER_CLUSTER_ID
    name: Final = "SinopeManufacturerCluster"
    ep_attribute: Final = "sinope_manufacturer_specific"

    class AttributeDefs(BaseAttributeDefs):
        """Sinope Manufacturer Cluster Attributes."""

        unknown_attr_1: Final = ZCLAttributeDef(id=0x0001, type=t.Bool, access="rw", is_manufacturer_specific=True)
        keypad_lockout: Final = ZCLAttributeDef(id=0x0002, type=KeypadLock, access="rw", is_manufacturer_specific=True)
        firmware_number: Final = ZCLAttributeDef(id=0x0003, type=t.uint16_t, access="r", is_manufacturer_specific=True)
        firmware_version: Final = ZCLAttributeDef(
            id=0x0004,
            type=t.CharacterString,
            access="r",
            is_manufacturer_specific=True,
        )
        outdoor_temp: Final = ZCLAttributeDef(id=0x0010, type=t.int16s, access="rp", is_manufacturer_specific=True)
        unknown_attr_2: Final = ZCLAttributeDef(id=0x0013, type=t.enum8, access="rw", is_manufacturer_specific=True)
        unknown_attr_3: Final = ZCLAttributeDef(id=0x0030, type=t.uint8_t, access="rp", is_manufacturer_specific=True)
        unknown_attr_4: Final = ZCLAttributeDef(id=0x0035, type=t.uint16_t, access="rp", is_manufacturer_specific=True)
        unknown_attr_5: Final = ZCLAttributeDef(id=0x0037, type=t.uint16_t, access="rwp", is_manufacturer_specific=True)
        unknown_attr_6: Final = ZCLAttributeDef(id=0x0038, type=t.enum8, access="rp", is_manufacturer_specific=True)
        connected_load: Final = ZCLAttributeDef(id=0x0060, type=t.uint16_t, access="r", is_manufacturer_specific=True)
        current_load: Final = ZCLAttributeDef(id=0x0070, type=t.bitmap8, access="rp", is_manufacturer_specific=True)
        unknown_attr_7: Final = ZCLAttributeDef(id=0x0074, type=t.enum8, access="rwp", is_manufacturer_specific=True)
        dr_config_water_temp_min: Final = ZCLAttributeDef(
            id=0x0076, type=t.uint8_t, access="rwp", is_manufacturer_specific=True
        )
        dr_config_water_temp_time: Final = ZCLAttributeDef(
            id=0x0077, type=t.uint8_t, access="rwp", is_manufacturer_specific=True
        )
        dr_wt_time_on: Final = ZCLAttributeDef(id=0x0078, type=t.uint16_t, access="rwp", is_manufacturer_specific=True)
        unknown_attr_8: Final = ZCLAttributeDef(id=0x0079, type=t.bitmap8, access="rp", is_manufacturer_specific=True)
        unknown_attr_9: Final = ZCLAttributeDef(id=0x007A, type=t.uint16_t, access="rwp", is_manufacturer_specific=True)
        unknown_attr_10: Final = ZCLAttributeDef(
            id=0x007B, type=t.uint16_t, access="rwp", is_manufacturer_specific=True
        )
        min_measured_temp: Final = ZCLAttributeDef(id=0x007C, type=t.int16s, access="rp", is_manufacturer_specific=True)
        max_measured_temp: Final = ZCLAttributeDef(id=0x007D, type=t.int16s, access="rp", is_manufacturer_specific=True)
        water_temp_protection_type: Final = ZCLAttributeDef(
            id=0x007E, type=t.enum8, access="rwp", is_manufacturer_specific=True
        )
        unknown_attr_11: Final = ZCLAttributeDef(id=0x0080, type=t.uint32_t, access="r", is_manufacturer_specific=True)
        current_summation_delivered: Final = ZCLAttributeDef(
            id=0x0090, type=t.uint32_t, access="rp", is_manufacturer_specific=True
        )
        timer: Final = ZCLAttributeDef(id=0x00A0, type=t.uint32_t, access="rw", is_manufacturer_specific=True)
        timer_countdown: Final = ZCLAttributeDef(id=0x00A1, type=t.uint32_t, access="r", is_manufacturer_specific=True)
        unknown_attr_12: Final = ZCLAttributeDef(id=0x00B0, type=t.Bool, access="rp", is_manufacturer_specific=True)
        unknown_attr_13: Final = ZCLAttributeDef(
            id=0x0101,
            type=t.LVList,
            zcl_type=DataTypeId.array,
            access="rp",
            is_manufacturer_specific=True,
        )
        unknown_attr_14: Final = ZCLAttributeDef(id=0x012A, type=t.enum8, access="rwp", is_manufacturer_specific=True)
        unknown_attr_15: Final = ZCLAttributeDef(
            id=0x012C,
            type=t.LVList,
            zcl_type=DataTypeId.array,
            access="rp",
            is_manufacturer_specific=True,
        )
        dev_status: Final = ZCLAttributeDef(id=0x0200, type=DeviceStatus, access="rp", is_manufacturer_specific=True)
        unknown_attr_16: Final = ZCLAttributeDef(id=0x0202, type=t.enum8, access="rp", is_manufacturer_specific=True)
        unknown_attr_17: Final = ZCLAttributeDef(id=0x0203, type=t.enum8, access="rp", is_manufacturer_specific=True)
        unknown_attr_18: Final = ZCLAttributeDef(
            id=0x0220, type=t.bitmap16, access="rwp", is_manufacturer_specific=True
        )
        unknown_attr_19: Final = ZCLAttributeDef(id=0x0221, type=t.bitmap16, access="rp", is_manufacturer_specific=True)
        alarm_flow_threshold: Final = ZCLAttributeDef(
            id=0x0230, type=FlowAlarm, access="rw", is_manufacturer_specific=True
        )
        alarm_options: Final = ZCLAttributeDef(id=0x0231, type=AlarmAction, access="r", is_manufacturer_specific=True)
        flow_meter_config: Final = ZCLAttributeDef(
            id=0x0240, type=FlowMeter, access="rw", is_manufacturer_specific=True
        )
        alarm_disable_countdown: Final = ZCLAttributeDef(
            id=0x0241, type=t.uint32_t, access="rw", is_manufacturer_specific=True
        )
        power_source: Final = ZCLAttributeDef(id=0x0250, type=PowerSource, access="rw", is_manufacturer_specific=True)
        emergency_power_source: Final = ZCLAttributeDef(
            id=0x0251, type=EmergencyPower, access="rw", is_manufacturer_specific=True
        )
        abnormal_flow_duration: Final = ZCLAttributeDef(
            id=0x0252, type=FlowDuration, access="rw", is_manufacturer_specific=True
        )
        abnormal_flow_action: Final = ZCLAttributeDef(
            id=0x0253, type=AbnormalAction, access="rw", is_manufacturer_specific=True
        )
        max_measured_value: Final = ZCLAttributeDef(
            id=0x0280, type=t.int16s, access="rwp", is_manufacturer_specific=True
        )
        unknown_attr_20: Final = ZCLAttributeDef(
            id=0x0281, type=t.uint16_t, access="rwp", is_manufacturer_specific=True
        )
        unknown_attr_21: Final = ZCLAttributeDef(
            id=0x0282, type=t.uint16_t, access="rwp", is_manufacturer_specific=True
        )
        cold_load_pickup_status: Final = ZCLAttributeDef(
            id=0x0283, type=ColdStatus, access="r", is_manufacturer_specific=True
        )
        cold_load_pickup_remaining_time: Final = ZCLAttributeDef(
            id=0x0284, type=t.uint16_t, access="r", is_manufacturer_specific=True
        )
        input_on_delay: Final = ZCLAttributeDef(id=0x02A0, type=InputDelay, access="rwp", is_manufacturer_specific=True)
        input_off_delay: Final = ZCLAttributeDef(
            id=0x02A1, type=InputDelay, access="rwp", is_manufacturer_specific=True
        )
        # Virtual (not on the device): derived from / written through dr_config_water_temp_min
        low_temp_protection_on: Final = ZCLAttributeDef(
            id=PROTECTION_ON_ATTR, type=t.Bool, access="rw", is_manufacturer_specific=True
        )
        low_temp_protection_setpoint: Final = ZCLAttributeDef(
            id=PROTECTION_SETPOINT_ATTR, type=t.uint8_t, access="rw", is_manufacturer_specific=True
        )
        cluster_revision: Final = ZCL_CLUSTER_REVISION_ATTR

    def _attr_id(self, attr):
        if isinstance(attr, ZCLAttributeDef):
            return attr.id
        if isinstance(attr, str):
            return self.attributes_by_name[attr].id
        return int(attr)

    def get(self, key, default=None):
        """Virtual switch is always derived from the device value (0x0076); setpoint is remembered."""
        try:
            attr_id = self.find_attribute(key).id
        except (KeyError, ValueError):
            return super().get(key, default)
        if attr_id == PROTECTION_ON_ATTR:
            raw = super().get(WATER_TEMP_MIN_ATTR)
            return default if raw is None else t.Bool(int(raw) != 0)
        value = super().get(key, default)
        if attr_id == PROTECTION_SETPOINT_ATTR and (value is None or value is default):
            raw = super().get(WATER_TEMP_MIN_ATTR)
            if raw is not None:
                return int(raw) if int(raw) != 0 else DEFAULT_PROTECTION_C
        return value

    def _sync_protection(self, raw):
        """Derive the virtual switch/setpoint from the device's 0x0076 value."""
        raw = int(raw)
        super()._update_attribute(PROTECTION_ON_ATTR, t.Bool(raw != 0))
        if raw != 0:
            super()._update_attribute(PROTECTION_SETPOINT_ATTR, raw)
        elif self.get(PROTECTION_SETPOINT_ATTR) is None:
            super()._update_attribute(PROTECTION_SETPOINT_ATTR, DEFAULT_PROTECTION_C)

    def _update_attribute(self, attrid, value):
        super()._update_attribute(attrid, value)
        if value is not None and self._attr_id(attrid) == WATER_TEMP_MIN_ATTR:
            self._sync_protection(value)

    async def read_attributes(
        self, attributes, allow_cache=False, only_cache=False, manufacturer=foundation.UNDEFINED, **kwargs
    ):
        """Answer virtual attributes locally; read 0x0076 from the device to derive them."""
        ids = [self._attr_id(a) for a in attributes]
        if not VIRTUAL_ATTR_IDS & set(ids):
            return await super().read_attributes(attributes, allow_cache, only_cache, manufacturer, **kwargs)
        real = [a for a, i in zip(attributes, ids) if i not in VIRTUAL_ATTR_IDS]
        added = WATER_TEMP_MIN_ATTR not in ids
        if added:
            real.append(WATER_TEMP_MIN_ATTR)
        success, failure = {}, {}
        if real:
            success, failure = await super().read_attributes(real, allow_cache, only_cache, manufacturer, **kwargs)
            if added:
                success.pop(WATER_TEMP_MIN_ATTR, None)
                failure.pop(WATER_TEMP_MIN_ATTR, None)
        for attr, attr_id in zip(attributes, ids):
            if attr_id in VIRTUAL_ATTR_IDS:
                value = self.get(attr_id)
                if value is None:
                    failure[attr] = foundation.Status.UNSUPPORTED_ATTRIBUTE
                else:
                    success[attr] = value
        return success, failure

    async def write_attributes(self, attributes, *args, **kwargs):
        """Translate the virtual switch/setpoint into writes of 0x0076 (0 = off, 45-55 °C)."""
        fixed = {}

        for attr, value in attributes.items():
            attr_id = self._attr_id(attr)
            if attr_id == PROTECTION_ON_ATTR:
                setpoint = int(self.get(PROTECTION_SETPOINT_ATTR) or DEFAULT_PROTECTION_C)
                fixed[WATER_TEMP_MIN_ATTR] = setpoint if bool(value) else 0
            elif attr_id == PROTECTION_SETPOINT_ATTR:
                setpoint = max(45, min(55, round(float(value))))
                super()._update_attribute(PROTECTION_SETPOINT_ATTR, setpoint)
                if self.get(PROTECTION_ON_ATTR):
                    fixed[WATER_TEMP_MIN_ATTR] = setpoint
            elif attr_id == WATER_TEMP_MIN_ATTR and value is not None:
                value = round(float(value))
                fixed[attr] = 0 if value < 45 else min(value, 55)
            elif attr_id == FLOW_METER_ATTR:
                if isinstance(value, FlowMeterEnum):
                    fixed[attr] = FlowMeter(value.value)
                elif isinstance(value, FlowMeter):
                    fixed[attr] = value
                else:
                    fixed[attr] = FlowMeter(value)
            else:
                fixed[attr] = value
        if not fixed:
            return [[foundation.WriteAttributesStatusRecord(foundation.Status.SUCCESS)]]
        result = await super().write_attributes(fixed, *args, **kwargs)
        # zigpy updates its cache directly after a write (bypassing _update_attribute),
        # so re-sync the virtual switch/setpoint and emit their update events here.
        for attr, value in fixed.items():
            if (
                self._attr_id(attr) == WATER_TEMP_MIN_ATTR
                and value is not None
                and super().get(WATER_TEMP_MIN_ATTR) == value
            ):
                self._sync_protection(value)
        return result

    async def bind(self):
        """Bind the cluster and configure reporting."""
        result = await super().bind()

        await self.configure_reporting_all()

        return result


class SinopeTechnologiesBasicCluster(CustomCluster, Basic):
    """SinopetechnologiesBasicCluster custom cluster."""

    EnergySource: Final = EnergySource

    class AttributeDefs(Basic.AttributeDefs):
        """Sinope Manufacturer Basic Cluster Attributes."""

        power_source: Final = ZCLAttributeDef(id=0x0007, type=EnergySource, access="r", is_manufacturer_specific=True)


class SinopeTechnologiesIasZoneCluster(CustomCluster, IasZone):
    """SinopeTechnologiesIasZoneCluster custom cluster."""

    ZoneStatus: Final = ZoneStatus

    class AttributeDefs(IasZone.AttributeDefs):
        """Sinope Manufacturer ias Cluster Attributes."""

        zone_status: Final = ZCLAttributeDef(id=0x0002, type=ZoneStatus, access="p", is_manufacturer_specific=True)


class SinopeTechnologiesPowerConfigurationCluster(CustomCluster, PowerConfiguration):
    """SinopeTechnologiesPowerConfigurationCluster custom cluster."""

    def _update_attribute(self, attrid, value):
        if attrid == self.AttributeDefs.battery_voltage.id:
            value = value / 10
        super()._update_attribute(attrid, value)

    BatteryStatus: Final = BatteryStatus

    class AttributeDefs(PowerConfiguration.AttributeDefs):
        """Sinope Manufacturer ias Cluster Attributes."""

        battery_alarm_state: Final = ZCLAttributeDef(
            id=0x003E, type=BatteryStatus, access="rp", is_manufacturer_specific=True
        )


class SinopeTechnologiesMeteringCluster(CustomCluster, Metering):
    """SinopeTechnologiesMeteringCluster custom cluster."""

    ValveStatus: Final = ValveStatus
    UnitOfMeasure: Final = UnitOfMeasure

    DIVISOR = 0x0302
    _CONSTANT_ATTRIBUTES: ClassVar[dict[int, int]] = {DIVISOR: 1000}

    class AttributeDefs(Metering.AttributeDefs):
        """Sinope Manufacturer Metering Cluster Attributes."""

        status_mf: Final = ZCLAttributeDef(id=0x0200, type=ValveStatus, access="r", is_manufacturer_specific=True)
        unit_of_measure_mf: Final = ZCLAttributeDef(
            id=0x0300, type=UnitOfMeasure, access="r", is_manufacturer_specific=True
        )


(
    # <SimpleDescriptor(endpoint=1, profile=260,
    # device_type=81, device_version=0,
    # input_clusters=[0, 3, 6, 1794, 2820, 65281]
    # output_clusters=[25]>
    # <SimpleDescriptor(endpoint=1, profile=260,
    # device_type=81, device_version=0,
    # input_clusters=[0, 3, 6, 1794, 2820, 4096, 65281]
    # output_clusters=[25, 4096]>
    QuirkBuilder(SINOPE, "SP2600ZB")
    .applies_to(SINOPE, "SP2610ZB")
    .replaces(SinopeTechnologiesMeteringCluster)
    .replaces(SinopeManufacturerCluster)
    .prevent_default_entity_creation(
        endpoint_id=1,
        cluster_id=SinopeTechnologiesMeteringCluster.cluster_id,
        unique_id_suffix="current_summ_delivered",
    )
    .sensor(  # Current summ delivered
        attribute_name=SinopeTechnologiesMeteringCluster.AttributeDefs.current_summ_delivered.name,
        cluster_id=SinopeTechnologiesMeteringCluster.cluster_id,
        state_class=SensorStateClass.TOTAL_INCREASING,
        unit=UnitOfEnergy.WATT_HOUR,
        device_class=SensorDeviceClass.ENERGY,
        reporting_config=ReportingConfig(min_interval=59, max_interval=1799, reportable_change=60),
        translation_key="current_summ_delivered",
        fallback_name="Current summ delivered",
    )
    .add_to_registry()
)

(
    # <SimpleDescriptor(endpoint=1, profile=260,
    # device_type=2, device_version=0,
    # input_clusters=[0, 3, 4, 5, 6, 1794, 2820, 2821, 65281]
    # output_clusters=[3, 4, 25]>
    # <SimpleDescriptor(endpoint=1, profile=260,
    # device_type=2, device_version=0,
    # input_clusters=[0, 2, 3, 4, 5, 6, 1794, 2820, 2821, 65281]
    # output_clusters=[3, 4, 25]>
    QuirkBuilder(SINOPE, "RM3250ZB")
    .replaces(CustomDeviceTemperatureCluster)
    .replaces(SinopeManufacturerCluster)
    .enum(  # Keypad lock
        attribute_name=SinopeManufacturerCluster.AttributeDefs.keypad_lockout.name,
        cluster_id=SinopeManufacturerCluster.cluster_id,
        enum_class=KeypadLock,
        translation_key="keypad_lockout",
        fallback_name="Keypad lockout",
    )
    .number(  # Timer
        mode="box",
        attribute_name=SinopeManufacturerCluster.AttributeDefs.timer.name,
        cluster_id=SinopeManufacturerCluster.cluster_id,
        step=1,
        min_value=0,
        max_value=86400,
        unit=UnitOfTime.SECONDS,
        translation_key="timer",
        fallback_name="Timer",
    )
    .sensor(  # Timer countdown
        attribute_name=SinopeManufacturerCluster.AttributeDefs.timer_countdown.name,
        cluster_id=SinopeManufacturerCluster.cluster_id,
        state_class=SensorStateClass.MEASUREMENT,
        unit=UnitOfTime.SECONDS,
        translation_key="timer_countdown",
        fallback_name="Timer countdown",
    )
    .sensor(  # Device status
        attribute_name=SinopeManufacturerCluster.AttributeDefs.dev_status.name,
        cluster_id=SinopeManufacturerCluster.cluster_id,
        endpoint_id=1,
        entity_type=EntityType.DIAGNOSTIC,
        attribute_converter=dev_status_converter,
        translation_key="dev_status",
        fallback_name="Device status",
    )
    .add_to_registry()
)

(
    # <SimpleDescriptor(endpoint=1, profile=260,
    # device_type=3, device_version=0,
    # input_clusters=[0, 1, 3, 4, 5, 6, 8, 2821, 65281]
    # output_clusters=[3, 25]>
    QuirkBuilder(SINOPE, "VA4200WZ")
    .applies_to(SINOPE, "VA4201WZ")
    .applies_to(SINOPE, "VA4200ZB")
    .applies_to(SINOPE, "VA4201ZB")
    .replaces(SinopeTechnologiesBasicCluster)
    .replaces(SinopeTechnologiesPowerConfigurationCluster)
    .replaces(SinopeTechnologiesMeteringCluster)
    .replaces(SinopeManufacturerCluster)
    .enum(  # energy source
        attribute_name=SinopeTechnologiesBasicCluster.AttributeDefs.power_source.name,
        cluster_id=SinopeTechnologiesBasicCluster.cluster_id,
        enum_class=EnergySource,
        entity_type=EntityType.DIAGNOSTIC,
        translation_key="power_source",
        fallback_name="Power source",
    )
    .sensor(  # battery percentage
        attribute_name=SinopeTechnologiesPowerConfigurationCluster.AttributeDefs.battery_percentage_remaining.name,
        cluster_id=SinopeTechnologiesPowerConfigurationCluster.cluster_id,
        state_class=SensorStateClass.MEASUREMENT,
        unit=PERCENTAGE,
        device_class=SensorDeviceClass.BATTERY,
        reporting_config=ReportingConfig(min_interval=30, max_interval=43200, reportable_change=1),
        attribute_converter=lambda x: None if x is None else x / 2,
        translation_key="battery_percentage_remaining",
        fallback_name="Battery percentage remaining",
    )
    .sensor(  # battery voltage
        attribute_name=SinopeTechnologiesPowerConfigurationCluster.AttributeDefs.battery_voltage.name,
        cluster_id=SinopeTechnologiesPowerConfigurationCluster.cluster_id,
        state_class=SensorStateClass.MEASUREMENT,
        unit=UnitOfElectricPotential.VOLT,
        device_class=SensorDeviceClass.VOLTAGE,
        reporting_config=ReportingConfig(min_interval=30, max_interval=43200, reportable_change=1),
        translation_key="battery_voltage",
        fallback_name="Battery voltage",
    )
    .sensor(  # Battery alarm
        attribute_name=SinopeTechnologiesPowerConfigurationCluster.AttributeDefs.battery_alarm_state.name,
        cluster_id=SinopeTechnologiesPowerConfigurationCluster.cluster_id,
        endpoint_id=1,
        entity_type=EntityType.DIAGNOSTIC,
        attribute_converter=battery_alarm_converter,
        translation_key="battery_alarm_state",
        fallback_name="Battery alarm",
    )
    .add_to_registry()
)

(
    # <SimpleDescriptor(endpoint=1, profile=260,
    # device_type=3, device_version=0,
    # input_clusters=[0, 1, 3, 4, 5, 6, 8, 1026, 1280, 1794, 2821, 65281]
    # output_clusters=[3, 6, 25]>
    QuirkBuilder(SINOPE, "VA4220ZB")
    .applies_to(SINOPE, "VA4221ZB")
    .replaces(SinopeTechnologiesBasicCluster)
    .replaces(SinopeTechnologiesPowerConfigurationCluster)
    .replaces(SinopeTechnologiesIasZoneCluster)
    .replaces(SinopeTechnologiesMeteringCluster)
    .replaces(SinopeManufacturerCluster)
    .prevent_default_entity_creation(
        endpoint_id=1, cluster_id=Metering.cluster_id, unique_id_suffix="current_summ_delivered"
    )
    .prevent_default_entity_creation(
        endpoint_id=1, cluster_id=Metering.cluster_id, unique_id_suffix="instantaneous_demand"
    )
    .prevent_default_entity_creation(endpoint_id=1, cluster_id=Metering.cluster_id, unique_id_suffix="status")
    .prevent_default_entity_creation(
        endpoint_id=1, cluster_id=TemperatureMeasurement.cluster_id, unique_id_suffix="measured_value"
    )
    .enum(  # flow meter configuration
        attribute_name=SinopeManufacturerCluster.AttributeDefs.flow_meter_config.name,
        cluster_id=SinopeManufacturerCluster.cluster_id,
        enum_class=FlowMeterEnum,
        entity_type=EntityType.CONFIG,
        translation_key="flow_meter_model",
        fallback_name="Flow meter model",
    )
    .enum(  # energy source
        attribute_name=SinopeTechnologiesBasicCluster.AttributeDefs.power_source.name,
        cluster_id=SinopeTechnologiesBasicCluster.cluster_id,
        enum_class=EnergySource,
        entity_type=EntityType.DIAGNOSTIC,
        translation_key="energy_source",
        fallback_name="Energy source",
    )
    .enum(  # power source
        attribute_name=SinopeManufacturerCluster.AttributeDefs.power_source.name,
        cluster_id=SinopeManufacturerCluster.cluster_id,
        enum_class=PowerSourceEnum,
        translation_key="power_source",
        fallback_name="Power source",
    )
    .enum(  # Alarm action status
        attribute_name=SinopeManufacturerCluster.AttributeDefs.alarm_options.name,
        cluster_id=SinopeManufacturerCluster.cluster_id,
        enum_class=AlarmAction,
        translation_key="alarm_options",
        fallback_name="Alarm options",
    )
    .enum(  # Flow alarm
        attribute_name=SinopeManufacturerCluster.AttributeDefs.alarm_flow_threshold.name,
        cluster_id=SinopeManufacturerCluster.cluster_id,
        enum_class=FlowAlarm,
        translation_key="alarm_flow",
        fallback_name="Alarm flow",
    )
    .enum(  # Abnormal Flow action
        attribute_name=SinopeManufacturerCluster.AttributeDefs.abnormal_flow_action.name,
        cluster_id=SinopeManufacturerCluster.cluster_id,
        enum_class=AbnormalAction,
        entity_type=EntityType.CONFIG,
        translation_key="abnormal_flow_action",
        fallback_name="Abnormal flow action",
    )
    .enum(  # Emergency_power_source
        attribute_name=SinopeManufacturerCluster.AttributeDefs.emergency_power_source.name,
        cluster_id=SinopeManufacturerCluster.cluster_id,
        enum_class=EmergencyPowerEnum,
        translation_key="emergency_power_source",
        fallback_name="Emergency power source",
    )
    .enum(  # abnormal flow duration
        attribute_name=SinopeManufacturerCluster.AttributeDefs.abnormal_flow_duration.name,
        cluster_id=SinopeManufacturerCluster.cluster_id,
        enum_class=FlowDurationEnum,
        translation_key="abnormal_flow_duration",
        fallback_name="Abnormal flow duration",
    )
    .number(  # Valve closure countdown
        mode="box",
        attribute_name=SinopeManufacturerCluster.AttributeDefs.alarm_disable_countdown.name,
        cluster_id=SinopeManufacturerCluster.cluster_id,
        step=10,
        min_value=0,
        max_value=86400,
        unit=UnitOfTime.SECONDS,
        translation_key="alarm_disable_countdown",
        fallback_name="Alarm disable countdown",
    )
    .sensor(  # battery percentage
        attribute_name=SinopeTechnologiesPowerConfigurationCluster.AttributeDefs.battery_percentage_remaining.name,
        cluster_id=SinopeTechnologiesPowerConfigurationCluster.cluster_id,
        state_class=SensorStateClass.MEASUREMENT,
        unit=PERCENTAGE,
        device_class=SensorDeviceClass.BATTERY,
        reporting_config=ReportingConfig(min_interval=30, max_interval=43200, reportable_change=1),
        attribute_converter=lambda x: None if x is None else x / 2,
        translation_key="battery_percentage_remaining",
        fallback_name="Battery percentage remaining",
    )
    .sensor(  # battery voltage
        attribute_name=SinopeTechnologiesPowerConfigurationCluster.AttributeDefs.battery_voltage.name,
        cluster_id=SinopeTechnologiesPowerConfigurationCluster.cluster_id,
        state_class=SensorStateClass.MEASUREMENT,
        unit=UnitOfElectricPotential.VOLT,
        device_class=SensorDeviceClass.VOLTAGE,
        reporting_config=ReportingConfig(min_interval=30, max_interval=43200, reportable_change=1),
        translation_key="battery_voltage",
        fallback_name="Battery voltage",
    )
    .sensor(  # Zone status
        attribute_name=SinopeTechnologiesIasZoneCluster.AttributeDefs.zone_status.name,
        cluster_id=SinopeTechnologiesIasZoneCluster.cluster_id,
        endpoint_id=1,
        entity_type=EntityType.DIAGNOSTIC,
        attribute_converter=zone_status_converter,
        translation_key="zone_status",
        fallback_name="Zone status",
    )
    .sensor(  # Device status
        attribute_name=SinopeManufacturerCluster.AttributeDefs.dev_status.name,
        cluster_id=SinopeManufacturerCluster.cluster_id,
        endpoint_id=1,
        entity_type=EntityType.DIAGNOSTIC,
        attribute_converter=dev_status_converter,
        translation_key="dev_status",
        fallback_name="Device status",
    )
    .sensor(  # Valve status
        attribute_name=SinopeTechnologiesMeteringCluster.AttributeDefs.status_mf.name,
        cluster_id=SinopeTechnologiesMeteringCluster.cluster_id,
        endpoint_id=1,
        entity_type=EntityType.DIAGNOSTIC,
        attribute_converter=valve_status_converter,
        translation_key="valve_status",
        fallback_name="Valve status",
    )
    .sensor(  # Battery alarm
        attribute_name=SinopeTechnologiesPowerConfigurationCluster.AttributeDefs.battery_alarm_state.name,
        cluster_id=SinopeTechnologiesPowerConfigurationCluster.cluster_id,
        endpoint_id=1,
        entity_type=EntityType.DIAGNOSTIC,
        attribute_converter=battery_alarm_converter,
        translation_key="battery_alarm_state",
        fallback_name="Battery alarm",
    )
    .sensor(  # Water volume delivered
        attribute_name=SinopeTechnologiesMeteringCluster.AttributeDefs.current_summ_delivered.name,
        cluster_id=SinopeTechnologiesMeteringCluster.cluster_id,
        state_class=SensorStateClass.TOTAL_INCREASING,
        unit=UnitOfVolume.LITERS,
        device_class=SensorDeviceClass.WATER,
        reporting_config=ReportingConfig(min_interval=59, max_interval=1799, reportable_change=1),
        translation_key="current_summ_delivered",
        fallback_name="Water summation delivered",
    )
    .sensor(  # Instantaneous water flow
        attribute_name=SinopeTechnologiesMeteringCluster.AttributeDefs.instantaneous_demand.name,
        cluster_id=SinopeTechnologiesMeteringCluster.cluster_id,
        state_class=SensorStateClass.MEASUREMENT,
        unit=UnitOfVolumeFlowRate.LITERS_PER_HOUR,
        device_class=SensorDeviceClass.VOLUME_FLOW_RATE,
        reporting_config=ReportingConfig(min_interval=30, max_interval=600, reportable_change=1),
        translation_key="instantaneous_demand",
        fallback_name="Current water flow",
    )
    .sensor(  # room temperature
        attribute_name=TemperatureMeasurement.AttributeDefs.measured_value.name,
        cluster_id=TemperatureMeasurement.cluster_id,
        endpoint_id=1,
        state_class=SensorStateClass.MEASUREMENT,
        device_class=SensorDeviceClass.TEMPERATURE,
        unit=UnitOfTemperature.CELSIUS,
        attribute_converter=lambda value: value / 100 if value is not None else None,
        translation_key="room_temperature",
        fallback_name="Room temperature",
    )
    .add_to_registry()
)

(
    # <SimpleDescriptor(endpoint=1, profile=260,
    # device_type=2, device_version=0,
    # input_clusters=[0, 1, 3, 4, 5, 6, 15, 1026, 1029, 2821, 65281]
    # output_clusters=[25]>
    # <SimpleDescriptor(endpoint=2, profile=260,
    # device_type=2, device_version=0,
    # input_clusters=[4, 5, 6, 15, 1026, 65281]
    # output_clusters=[25]>
    QuirkBuilder(SINOPE, "MC3100ZB")
    .adds_endpoint(1, device_type=zha_p.DeviceType.ON_OFF_OUTPUT)
    .adds_endpoint(2, device_type=zha_p.DeviceType.ON_OFF_OUTPUT)
    .replaces(SinopeTechnologiesPowerConfigurationCluster, endpoint_id=1)
    .replaces(SinopeManufacturerCluster, endpoint_id=1)
    .replaces(SinopeManufacturerCluster, endpoint_id=2)
    .binary_sensor(  # Out of service status
        attribute_name=BinaryInput.AttributeDefs.out_of_service.name,
        cluster_id=BinaryInput.cluster_id,
        endpoint_id=1,
        device_class=BinarySensorDeviceClass.TAMPER,
        reporting_config=ReportingConfig(min_interval=0, max_interval=600, reportable_change=1),
        translation_key="out_of_service",
        fallback_name="Out of service",
    )
    .enum(  # Power source
        attribute_name=SinopeTechnologiesBasicCluster.AttributeDefs.power_source.name,
        cluster_id=SinopeTechnologiesBasicCluster.cluster_id,
        enum_class=EnergySource,
        entity_type=EntityType.DIAGNOSTIC,
        translation_key="power_source",
        fallback_name="Power source",
    )
    .enum(  # Input on delay
        attribute_name=SinopeManufacturerCluster.AttributeDefs.input_on_delay.name,
        cluster_id=SinopeManufacturerCluster.cluster_id,
        endpoint_id=1,
        enum_class=InputDelayEnum,
        translation_key="input_on_delay",
        fallback_name="Input on delay",
    )
    .enum(  # Input off delay
        attribute_name=SinopeManufacturerCluster.AttributeDefs.input_off_delay.name,
        cluster_id=SinopeManufacturerCluster.cluster_id,
        endpoint_id=1,
        enum_class=InputDelayEnum,
        translation_key="input_off_delay",
        fallback_name="Input off delay",
    )
    .enum(  # Input 2 on delay
        attribute_name=SinopeManufacturerCluster.AttributeDefs.input_on_delay.name,
        cluster_id=SinopeManufacturerCluster.cluster_id,
        endpoint_id=2,
        enum_class=InputDelayEnum,
        translation_key="input_2_on_delay",
        fallback_name="Input 2 on delay",
    )
    .enum(  # Input 2 off delay
        attribute_name=SinopeManufacturerCluster.AttributeDefs.input_off_delay.name,
        cluster_id=SinopeManufacturerCluster.cluster_id,
        endpoint_id=2,
        enum_class=InputDelayEnum,
        translation_key="input_2_off_delay",
        fallback_name="Input 2 off delay",
    )
    .number(  # Timer 1
        mode="box",
        attribute_name=SinopeManufacturerCluster.AttributeDefs.timer.name,
        cluster_id=SinopeManufacturerCluster.cluster_id,
        endpoint_id=1,
        step=1,
        min_value=0,
        max_value=86400,
        unit=UnitOfTime.SECONDS,
        translation_key="timer",
        fallback_name="Timer",
    )
    .number(  # Timer 2
        mode="box",
        attribute_name=SinopeManufacturerCluster.AttributeDefs.timer.name,
        cluster_id=SinopeManufacturerCluster.cluster_id,
        endpoint_id=2,
        step=1,
        min_value=0,
        max_value=86400,
        unit=UnitOfTime.SECONDS,
        translation_key="timer_2",
        fallback_name="Timer 2",
    )
    .sensor(  # Timer countdown
        attribute_name=SinopeManufacturerCluster.AttributeDefs.timer_countdown.name,
        cluster_id=SinopeManufacturerCluster.cluster_id,
        endpoint_id=1,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        unit=UnitOfTime.SECONDS,
        translation_key="timer_countdown",
        fallback_name="Timer countdown",
    )
    .sensor(  # Timer2 countdown
        attribute_name=SinopeManufacturerCluster.AttributeDefs.timer_countdown.name,
        cluster_id=SinopeManufacturerCluster.cluster_id,
        endpoint_id=2,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        unit=UnitOfTime.SECONDS,
        translation_key="timer_countdown_2",
        fallback_name="Timer countdown 2",
    )
    .sensor(  # battery voltage
        attribute_name=SinopeTechnologiesPowerConfigurationCluster.AttributeDefs.battery_voltage.name,
        cluster_id=SinopeTechnologiesPowerConfigurationCluster.cluster_id,
        state_class=SensorStateClass.MEASUREMENT,
        unit=UnitOfElectricPotential.VOLT,
        device_class=SensorDeviceClass.VOLTAGE,
        reporting_config=ReportingConfig(min_interval=30, max_interval=43200, reportable_change=1),
        translation_key="battery_voltage",
        fallback_name="Battery voltage",
    )
    .sensor(  # Current load
        attribute_name=SinopeManufacturerCluster.AttributeDefs.current_load.name,
        cluster_id=SinopeManufacturerCluster.cluster_id,
        endpoint_id=1,
        state_class=SensorStateClass.MEASUREMENT,
        unit=UnitOfEnergy.WATT_HOUR,
        device_class=SensorDeviceClass.ENERGY,
        translation_key="current_load",
        fallback_name="Current load",
    )
    .sensor(  # Battery alarm
        attribute_name=SinopeTechnologiesPowerConfigurationCluster.AttributeDefs.battery_alarm_state.name,
        cluster_id=SinopeTechnologiesPowerConfigurationCluster.cluster_id,
        endpoint_id=1,
        entity_type=EntityType.DIAGNOSTIC,
        attribute_converter=battery_alarm_converter,
        translation_key="battery_alarm_state",
        fallback_name="Battery alarm",
    )
    .sensor(  # Device status
        attribute_name=SinopeManufacturerCluster.AttributeDefs.dev_status.name,
        cluster_id=SinopeManufacturerCluster.cluster_id,
        endpoint_id=1,
        entity_type=EntityType.DIAGNOSTIC,
        attribute_converter=dev_status_converter,
        translation_key="dev_status",
        fallback_name="Device status",
    )
    .sensor(  # indoor temperature
        attribute_name=TemperatureMeasurement.AttributeDefs.measured_value.name,
        cluster_id=TemperatureMeasurement.cluster_id,
        endpoint_id=1,
        state_class=SensorStateClass.MEASUREMENT,
        device_class=SensorDeviceClass.TEMPERATURE,
        unit=UnitOfTemperature.CELSIUS,
        attribute_converter=lambda value: value / 100 if value is not None else None,
        translation_key="indoor_temperature",
        fallback_name="Indoor temperature",
    )
    .sensor(  # external temperature
        attribute_name=TemperatureMeasurement.AttributeDefs.measured_value.name,
        cluster_id=TemperatureMeasurement.cluster_id,
        endpoint_id=2,
        state_class=SensorStateClass.MEASUREMENT,
        device_class=SensorDeviceClass.TEMPERATURE,
        unit=UnitOfTemperature.CELSIUS,
        attribute_converter=lambda value: value / 100 if value is not None else None,
        translation_key="external_temperature",
        fallback_name="External temperature",
    )
    .sensor(  # relative humidity
        attribute_name=RelativeHumidity.AttributeDefs.measured_value.name,
        cluster_id=RelativeHumidity.cluster_id,
        endpoint_id=1,
        state_class=SensorStateClass.MEASUREMENT,
        device_class=SensorDeviceClass.HUMIDITY,
        unit=PERCENTAGE,
        attribute_converter=lambda value: value / 100 if value is not None else None,
        translation_key="relative_humidity",
        fallback_name="Relative humidity",
    )
    .add_to_registry()
)

(
    # <SimpleDescriptor(endpoint=1, profile=260,
    # device_type=260, device_version=0,
    # input_clusters=[0, 2, 3, 4, 5, 6, 1026, 1280, 1794, 2820, 2821, 65281]
    # output_clusters=[10, 25]>
    # <SimpleDescriptor(endpoint=2, profile=260,
    # device_type=260, device_version=0,
    # input_clusters=[1026]
    # output_clusters=[]>
    QuirkBuilder(SINOPE, "RM3500ZB")
    .replaces_endpoint(1, device_type=zha_p.DeviceType.ON_OFF_OUTPUT)
    .replaces(CustomDeviceTemperatureCluster)
    .replaces(SinopeManufacturerCluster)
    .enum(  # Keypad lock
        attribute_name=SinopeManufacturerCluster.AttributeDefs.keypad_lockout.name,
        cluster_id=SinopeManufacturerCluster.cluster_id,
        enum_class=KeypadLock,
        translation_key="keypad_lockout",
        fallback_name="Keypad lockout",
    )
    .number(  # Low water temperature protection threshold (virtual), Neviweb: 45-55 °C
        mode="box",
        attribute_name=SinopeManufacturerCluster.AttributeDefs.low_temp_protection_setpoint.name,
        cluster_id=SinopeManufacturerCluster.cluster_id,
        step=1,
        min_value=45,
        max_value=55,
        unit=UnitOfTemperature.CELSIUS,
        device_class=NumberDeviceClass.TEMPERATURE,
        translation_key="low_water_temp_threshold",
        fallback_name="Low water temp protection temperature",
    )
    .number(  # Auto-off timer
        mode="box",
        attribute_name=SinopeManufacturerCluster.AttributeDefs.timer.name,
        cluster_id=SinopeManufacturerCluster.cluster_id,
        step=1,
        min_value=0,
        max_value=86400,
        unit=UnitOfTime.SECONDS,
        translation_key="timer",
        fallback_name="Auto-off timer (0 = off)",
    )
    .sensor(  # Timer countdown
        attribute_name=SinopeManufacturerCluster.AttributeDefs.timer_countdown.name,
        cluster_id=SinopeManufacturerCluster.cluster_id,
        endpoint_id=1,
        unit=UnitOfTime.SECONDS,
        device_class=SensorDeviceClass.DURATION,
        translation_key="timer_countdown",
        fallback_name="Timer remaining",
    )
    .sensor(  # Connected load, auto-detected by the device
        attribute_name=SinopeManufacturerCluster.AttributeDefs.connected_load.name,
        cluster_id=SinopeManufacturerCluster.cluster_id,
        endpoint_id=1,
        unit=UnitOfPower.WATT,
        device_class=SensorDeviceClass.POWER,
        translation_key="connected_load",
        fallback_name="Connected load",
    )
    .sensor(  # Recent low water temperature
        attribute_name=SinopeManufacturerCluster.AttributeDefs.min_measured_temp.name,
        cluster_id=SinopeManufacturerCluster.cluster_id,
        endpoint_id=1,
        unit=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        attribute_converter=water_temp_converter,
        translation_key="water_temp_low",
        fallback_name="Water temperature low",
    )
    .sensor(  # Recent high water temperature
        attribute_name=SinopeManufacturerCluster.AttributeDefs.max_measured_temp.name,
        cluster_id=SinopeManufacturerCluster.cluster_id,
        endpoint_id=1,
        unit=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        attribute_converter=water_temp_converter,
        translation_key="water_temp_high",
        fallback_name="Water temperature high",
    )
    .sensor(  # Cold load pickup remaining time
        attribute_name=SinopeManufacturerCluster.AttributeDefs.cold_load_pickup_remaining_time.name,
        cluster_id=SinopeManufacturerCluster.cluster_id,
        endpoint_id=1,
        entity_type=EntityType.DIAGNOSTIC,
        attribute_converter=cold_load_remaining_converter,
        translation_key="cold_load_pickup_remaining",
        fallback_name="Cold load pickup remaining",
    )
    .sensor(  # Cold load status
        attribute_name=SinopeManufacturerCluster.AttributeDefs.cold_load_pickup_status.name,
        cluster_id=SinopeManufacturerCluster.cluster_id,
        endpoint_id=1,
        attribute_converter=cold_load_converter,
        translation_key="cold_load_pickup_status",
        fallback_name="Cold load pickup status",
    )
    .sensor(  # Device status
        attribute_name=SinopeManufacturerCluster.AttributeDefs.dev_status.name,
        cluster_id=SinopeManufacturerCluster.cluster_id,
        endpoint_id=1,
        entity_type=EntityType.DIAGNOSTIC,
        attribute_converter=dev_status_converter,
        translation_key="dev_status",
        fallback_name="Device status",
    )
    .sensor(  # water temperature
        attribute_name=TemperatureMeasurement.AttributeDefs.measured_value.name,
        cluster_id=TemperatureMeasurement.cluster_id,
        endpoint_id=1,
        state_class=SensorStateClass.MEASUREMENT,
        device_class=SensorDeviceClass.TEMPERATURE,
        unit=UnitOfTemperature.CELSIUS,
        attribute_converter=lambda value: value / 100 if value is not None else None,
        translation_key="water_temperature",
        fallback_name="Water temperature",
    )
    .switch(  # Low water temperature protection on/off (virtual)
        attribute_name=SinopeManufacturerCluster.AttributeDefs.low_temp_protection_on.name,
        cluster_id=SinopeManufacturerCluster.cluster_id,
        translation_key="low_water_temp_protection",
        fallback_name="Low water temp protection",
    )
    .add_to_registry()
)
