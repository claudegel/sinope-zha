"""Module to handle quirks of the Sinopé Technologies thermostats.

Manufacturer specific cluster implements attributes to control displaying
of outdoor temperature, setting occupancy on/off and setting device time.
"""

from types import MappingProxyType
from typing import Final

import zigpy.profiles.zha as zha_p
import zigpy.types as t
from zhaquirks.sinope import SINOPE, SINOPE_MANUFACTURER_CLUSTER_ID
from zigpy.exceptions import DeliveryError, ZigbeeException
from zigpy.quirks import CustomCluster
from zigpy.quirks.v2 import (
    EntityType,
    NumberDeviceClass,
    QuirkBuilder,
    SensorDeviceClass,
    SensorStateClass,
)
from zigpy.quirks.v2.homeassistant import PERCENTAGE, UnitOfPower, UnitOfTemperature, UnitOfTime
from zigpy.zcl.clusters.homeautomation import ElectricalMeasurement
from zigpy.zcl.clusters.hvac import Thermostat, UserInterface
from zigpy.zcl.foundation import (
    ZCL_CLUSTER_REVISION_ATTR,
    BaseAttributeDefs,
    DataTypeId,
    ZCLAttributeDef,
)

STATUS_MAP = MappingProxyType(
    {
        0x00000000: "Ok",
        0x00000020: "Floor_sensor",
        0x00000040: "Temp_sensor",
        0x00000060: "Both_sensor",
    }
)

FLOOR_MAP = MappingProxyType(
    {
        0x00: "Ok",
        0x01: "Low_reached",
        0x02: "Max_reached",
        0x03: "Max_air_reached",
    }
)

GFCI_MAP = MappingProxyType(
    {
        0x00: "Ok",
        0x01: "Error",
    }
)


LIMIT_OFF_RAW = -32768  # device value meaning "limit disabled"
LIMIT_ATTR_IDS = frozenset({0x0108, 0x0109, 0x010A})  # air_max_limit, floor_min_setpoint, floor_max_setpoint


def device_status_converter(value):
    """Convert sensor_status value to name."""

    if value is None:
        return None
    return STATUS_MAP.get(int(value), f"Unmapped({value})")


def floor_temperature_converter(value):
    """Convert floor temperature (C*100); None when no floor probe is connected."""

    if value is None or int(value) >= 32000 or int(value) <= -32000:
        return None
    return round(int(value) / 100, 2)


def floor_status_converter(value):
    """Convert sensor_status value to name."""

    if value is None:
        return None
    return FLOOR_MAP.get(int(value), f"Unmapped({value})")


def gfci_status_converter(value):
    """Convert gfci status value to name."""

    if value is None:
        return None
    return GFCI_MAP.get(int(value), f"Unmapped({value})")


class ManufacturerReportingMixin:
    """Mixin to configure attribute reporting in manufacturer cluster.

    Zigbee ConfigureReporting encodes min_interval and max_interval
    as uint16 values. Do not exceed 65535.
    """

    MANUFACTURER_REPORTING = MappingProxyType(
        {
            # attribut_id: (min_interval, max_interval, reportable_change)
            0x0002: (10, 300, 1),  # keypad_lockout
            0x0070: (10, 43268, 1),  # current_load
            0x010C: (10, 3600, 1),  # floor_limit_status
            0x0115: (10, 3600, 1),  # gfci_status
            0x012B: (10, 300, 25),  # current_setpoint
            0x012D: (19, 300, 25),  # report_local_temperature
            0x0200: (10, 0, 1),  # status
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
    """Keypad lockout values."""

    Unlocked = 0x00
    Locked = 0x01
    Limited_setpoint_only = 0x02


class Display(t.enum8):
    """Config 2nd display values."""

    Auto = 0x00
    Setpoint = 0x01
    Outside_temperature = 0x02
    Room_temperature = 0x04


class FloorMode(t.enum8):
    """Air floor mode values."""

    Ambient = 0x01
    Floor = 0x02


class AuxMode(t.enum8):
    """Aux output mode values."""

    Off = 0x00
    On_15min = 0x01
    On_15sec = 0x02
    Expan_module = 0x03


class DeviceStatus(t.bitmap32):
    """Device general status."""

    Ok = 0x00000000
    Floor_sensor = 0x00000020
    Temp_sensor = 0x00000040
    Both_sensor = 0x00000060


class PumpStatus(t.uint8_t):
    """Pump protection status."""

    Off = 0x00
    On = 0x01


class LimitStatus(t.uint8_t):
    """Floor limit status values."""

    Ok = 0x00
    Low_reached = 0x01
    Max_reached = 0x02
    Max_air_reached = 0x03


class SensorType(t.enum8):
    """Temp sensor type values."""

    Sensor_10k = 0x00
    Sensor_12k = 0x01


class TimeFormat(t.enum8):
    """Time format values."""

    Format_24h = 0x00
    Format_12h = 0x01


class WeatherIcon(t.enum8):
    """weather icons values."""

    Cloud = 0x05
    Cloud2 = 0x08
    Cloud3 = 0x09
    Cloudfog = 0x11
    Cloudlightning = 0x0B
    Cloudlightning2 = 0x0C
    Cloudmoon = 0x13
    Cloudmoon2 = 0x14
    Cloudmoon3 = 0x15
    Cloudrain = 0x0A
    Cloudrain2 = 0x1C
    Cloudrain3 = 0x1D
    Cloudrainmoon = 0x17
    Cloudrainmoon2 = 0x18
    Cloudrainmoon3 = 0x19
    Cloudrainmoon4 = 0x1F
    Cloudrainmoon5 = 0x21
    Cloudrainsun = 0x06
    Cloudrainsun2 = 0x07
    Cloudrainsun3 = 0x1E
    Cloudrainsun4 = 0x20
    Cloudsnow = 0x0D
    Cloudsnow2 = 0x0E
    Cloudsnow3 = 0x0F
    Cloudsnow4 = 0x10
    Cloudsnow5 = 0x16
    Cloudsnow6 = 0x1A
    Cloudsun = 0x03
    Cloudsun2 = 0x04
    Hide = 0x00
    Moonstar = 0x12
    Sun = 0x01
    Sun2 = 0x02


class GfciStatus(t.enum8):
    """Gfci status values."""

    Ok = 0x00
    Error = 0x01


class SystemMode(t.enum8):
    """System mode values."""

    Off = 0x00
    Auto = 0x01
    Cool = 0x03
    Heat = 0x04


class PumpDuration(t.enum8):
    """Pump protection duration period values."""

    Min_5 = 0x05
    Min_10 = 0x0A
    Min_15 = 0x0F
    Min_20 = 0x14
    Min_30 = 0x1E
    Min_60 = 0x3C


class CycleLength(t.uint16_t):
    """Cycle length, 15 sec (15) or 15 min (900 sec)."""

    Sec_15 = 0x000F
    Min_15 = 0x0384


class CycleLengthEnum(t.enum16):
    """Convert CycleLength to enum."""

    Short_15_sec = CycleLength.Sec_15
    Long_15_min = CycleLength.Min_15


class Occupancy(t.enum8):
    """Set occupancy values."""

    Home = 0x00
    Away = 0x01


class Backlight(t.enum8):
    """Backlight auto dim param values for G2 devices."""

    On_request = 0x00
    Always_on = 0x01
    Bedroom = 0x02


class Simplebacklight(t.enum8):
    """Backlight auto dim param values for first gen devices."""

    On_request = 0x00
    Always_on = 0x01


class CycleOutput(t.uint16_t):
    """Main and aux cycle period values."""

    Sec_15 = 0x000F
    Min_5 = 0x012C
    Min_10 = 0x0258
    Min_15 = 0x0384
    Min_20 = 0x04B0
    Min_25 = 0x05DC
    Min_30 = 0x0708
    Off = 0xFFFF


class CycleOutputEnum(t.enum16):
    """Convert CycleOutput to enum."""

    Cycle_15_Sec = CycleOutput.Sec_15
    Cycle_5_Min = CycleOutput.Min_5
    Cycle_10_Min = CycleOutput.Min_10
    Cycle_15_Min = CycleOutput.Min_15
    Cycle_20_Min = CycleOutput.Min_20
    Cycle_25_Min = CycleOutput.Min_25
    Cycle_30_Min = CycleOutput.Min_30
    Cycle_Off = CycleOutput.Off


class MainCycleOutputEnum(t.enum16):
    """Main output cycle period values (no Off option)."""

    Cycle_15_Sec = CycleOutput.Sec_15
    Cycle_5_Min = CycleOutput.Min_5
    Cycle_10_Min = CycleOutput.Min_10
    Cycle_15_Min = CycleOutput.Min_15
    Cycle_20_Min = CycleOutput.Min_20
    Cycle_25_Min = CycleOutput.Min_25
    Cycle_30_Min = CycleOutput.Min_30


class Language(t.enum8):
    """Display language values."""

    English = 0x00
    French = 0x01


class TempFormat(t.enum8):
    """Change temperature display format."""

    Celsius = 0x00
    Fahrenheit = 0x01


class SinopeTechnologiesManufacturerCluster(ManufacturerReportingMixin, CustomCluster):
    """SinopeTechnologiesManufacturerCluster manufacturer cluster."""

    KeypadLock: Final = KeypadLock
    Display: Final = Display
    FloorMode: Final = FloorMode
    AuxMode: Final = AuxMode
    PumpStatus: Final = PumpStatus
    Language: Final = Language
    LimitStatus: Final = LimitStatus
    SensorType: Final = SensorType
    TimeFormat: Final = TimeFormat
    WeatherIcon: Final = WeatherIcon
    GfciStatus: Final = GfciStatus
    SystemMode: Final = SystemMode
    PumpDuration: Final = PumpDuration
    CycleLength: Final = CycleLength
    DeviceStatus: Final = DeviceStatus

    cluster_id: Final[t.uint16_t] = SINOPE_MANUFACTURER_CLUSTER_ID
    name: Final = "SinopeTechnologiesManufacturerCluster"
    ep_attribute: Final = "sinope_manufacturer_specific"

    class AttributeDefs(BaseAttributeDefs):
        """Sinope Manufacturer Cluster Attributes."""

        unknown_attr_1: Final = ZCLAttributeDef(id=0x0001, type=t.Bool, access="rwp", is_manufacturer_specific=True)
        keypad_lockout: Final = ZCLAttributeDef(id=0x0002, type=KeypadLock, access="rwp", is_manufacturer_specific=True)
        firmware_number: Final = ZCLAttributeDef(id=0x0003, type=t.uint16_t, access="rp", is_manufacturer_specific=True)
        firmware_version: Final = ZCLAttributeDef(
            id=0x0004,
            type=t.CharacterString,
            access="rp",
            is_manufacturer_specific=True,
        )
        display_language: Final = ZCLAttributeDef(id=0x0005, type=Language, access="rwp", is_manufacturer_specific=True)
        outdoor_temp: Final = ZCLAttributeDef(id=0x0010, type=t.int16s, access="rwp", is_manufacturer_specific=True)
        outdoor_temp_timeout: Final = ZCLAttributeDef(
            id=0x0011, type=t.uint16_t, access="rwp", is_manufacturer_specific=True
        )
        config_2nd_display: Final = ZCLAttributeDef(
            id=0x0012, type=Display, access="rwp", is_manufacturer_specific=True
        )
        weather_icons: Final = ZCLAttributeDef(id=0x0013, type=WeatherIcon, access="rwp", is_manufacturer_specific=True)
        secs_since_2k: Final = ZCLAttributeDef(id=0x0020, type=t.uint32_t, access="rwp", is_manufacturer_specific=True)
        current_load: Final = ZCLAttributeDef(id=0x0070, type=t.bitmap8, access="rp", is_manufacturer_specific=True)
        eco_delta_setpoint: Final = ZCLAttributeDef(
            id=0x0071, type=t.int8s, access="rwp", is_manufacturer_specific=True
        )
        eco_max_pi_heating_demand: Final = ZCLAttributeDef(
            id=0x0072, type=t.uint8_t, access="rwp", is_manufacturer_specific=True
        )
        eco_safety_temperature_delta: Final = ZCLAttributeDef(
            id=0x0073, type=t.uint8_t, access="rwp", is_manufacturer_specific=True
        )
        unknown_attr_2: Final = ZCLAttributeDef(id=0x0075, type=t.bitmap32, access="rwp", is_manufacturer_specific=True)
        unknown_attr_3: Final = ZCLAttributeDef(id=0x0080, type=t.uint32_t, access="rp", is_manufacturer_specific=True)
        unknown_attr_4: Final = ZCLAttributeDef(id=0x0100, type=t.uint8_t, access="rp", is_manufacturer_specific=True)
        unknown_attr_5: Final = ZCLAttributeDef(
            id=0x0101,
            type=t.LVList,
            zcl_type=DataTypeId.array,
            access="rp",
            is_manufacturer_specific=True,
        )
        unknown_attr_6: Final = ZCLAttributeDef(id=0x0102, type=t.uint8_t, access="r", is_manufacturer_specific=True)
        unknown_attr_7: Final = ZCLAttributeDef(
            id=0x0103,
            type=t.LVList,
            zcl_type=DataTypeId.array,
            access="r",
            is_manufacturer_specific=True,
        )
        setpoint: Final = ZCLAttributeDef(id=0x0104, type=t.int16s, access="rw", is_manufacturer_specific=True)
        air_floor_mode: Final = ZCLAttributeDef(id=0x0105, type=FloorMode, access="rw", is_manufacturer_specific=True)
        aux_output_mode: Final = ZCLAttributeDef(id=0x0106, type=AuxMode, access="rw", is_manufacturer_specific=True)
        floor_temperature: Final = ZCLAttributeDef(id=0x0107, type=t.int16s, access="r", is_manufacturer_specific=True)
        air_max_limit: Final = ZCLAttributeDef(id=0x0108, type=t.int16s, access="rw", is_manufacturer_specific=True)
        floor_min_setpoint: Final = ZCLAttributeDef(
            id=0x0109, type=t.int16s, access="rw", is_manufacturer_specific=True
        )
        floor_max_setpoint: Final = ZCLAttributeDef(
            id=0x010A, type=t.int16s, access="rw", is_manufacturer_specific=True
        )
        floor_sensor_type_param: Final = ZCLAttributeDef(
            id=0x010B, type=SensorType, access="rw", is_manufacturer_specific=True
        )
        floor_limit_status: Final = ZCLAttributeDef(
            id=0x010C, type=LimitStatus, access="rp", is_manufacturer_specific=True
        )
        room_temperature: Final = ZCLAttributeDef(id=0x010D, type=t.int16s, access="r", is_manufacturer_specific=True)
        time_format: Final = ZCLAttributeDef(id=0x0114, type=TimeFormat, access="rwp", is_manufacturer_specific=True)
        gfci_status: Final = ZCLAttributeDef(id=0x0115, type=GfciStatus, access="rp", is_manufacturer_specific=True)
        hvac_mode: Final = ZCLAttributeDef(id=0x0116, type=SystemMode, access="r", is_manufacturer_specific=True)
        unknown_attr_8: Final = ZCLAttributeDef(
            id=0x0117,
            type=t.LVList,
            zcl_type=DataTypeId.array,
            access="r",
            is_manufacturer_specific=True,
        )
        aux_connected_load: Final = ZCLAttributeDef(
            id=0x0118, type=t.uint16_t, access="rw", is_manufacturer_specific=True
        )
        connected_load: Final = ZCLAttributeDef(id=0x0119, type=t.uint16_t, access="rw", is_manufacturer_specific=True)
        pump_protection_status: Final = ZCLAttributeDef(
            id=0x0128, type=PumpStatus, access="rw", is_manufacturer_specific=True
        )
        pump_protection_duration: Final = ZCLAttributeDef(
            id=0x012A, type=PumpDuration, access="rwp", is_manufacturer_specific=True
        )
        current_setpoint: Final = ZCLAttributeDef(id=0x012B, type=t.int16s, access="rwp", is_manufacturer_specific=True)
        unknown_attr_9: Final = ZCLAttributeDef(
            id=0x012C,
            type=t.LVList,
            zcl_type=DataTypeId.array,
            access="r",
            is_manufacturer_specific=True,
        )
        report_local_temperature: Final = ZCLAttributeDef(
            id=0x012D, type=t.int16s, access="rp", is_manufacturer_specific=True
        )
        unknown_attr_17: Final = ZCLAttributeDef(id=0x0130, type=t.bitmap8, access="rwp", is_manufacturer_specific=True)
        balance_point: Final = ZCLAttributeDef(id=0x0134, type=t.int16s, access="rwp", is_manufacturer_specific=True)
        unknown_attr_19: Final = ZCLAttributeDef(id=0x0135, type=t.int16s, access="rwp", is_manufacturer_specific=True)
        weather_icons_timeout: Final = ZCLAttributeDef(
            id=0x0136, type=t.uint16_t, access="rwp", is_manufacturer_specific=True
        )
        abs_min_heat_setpoint_limit: Final = ZCLAttributeDef(
            id=0x0137, type=t.int16s, access="rwp", is_manufacturer_specific=True
        )
        unknown_attr_20: Final = ZCLAttributeDef(
            id=0x0138, type=t.bitmap16, access="rwp", is_manufacturer_specific=True
        )
        heat_lockout_temperature: Final = ZCLAttributeDef(
            id=0x0139, type=t.int16s, access="rwp", is_manufacturer_specific=True
        )
        cool_lockout_temperature: Final = ZCLAttributeDef(
            id=0x013A, type=t.int16s, access="rwp", is_manufacturer_specific=True
        )
        unknown_attr_11: Final = ZCLAttributeDef(id=0x013B, type=t.bitmap8, access="rp", is_manufacturer_specific=True)
        status: Final = ZCLAttributeDef(id=0x0200, type=DeviceStatus, access="rp", is_manufacturer_specific=True)
        unknown_attr_12: Final = ZCLAttributeDef(id=0x0202, type=t.enum8, access="r", is_manufacturer_specific=True)
        unknown_attr_22: Final = ZCLAttributeDef(
            id=0x0260, type=t.bitmap16, access="rwp", is_manufacturer_specific=True
        )
        unknown_attr_21: Final = ZCLAttributeDef(
            id=0x0261, type=t.bitmap16, access="rwp", is_manufacturer_specific=True
        )
        unknown_attr_24: Final = ZCLAttributeDef(id=0x0262, type=t.enum8, access="rwp", is_manufacturer_specific=True)
        unknown_attr_25: Final = ZCLAttributeDef(id=0x0263, type=t.enum8, access="rwp", is_manufacturer_specific=True)
        unknown_attr_26: Final = ZCLAttributeDef(id=0x0264, type=t.enum8, access="rwp", is_manufacturer_specific=True)
        unknown_attr_27: Final = ZCLAttributeDef(id=0x0265, type=t.enum8, access="rwp", is_manufacturer_specific=True)
        unknown_attr_28: Final = ZCLAttributeDef(id=0x0266, type=t.enum8, access="rwp", is_manufacturer_specific=True)
        hc_model_mac_addr: Final = ZCLAttributeDef(id=0x0267, type=t.EUI64, access="rwp", is_manufacturer_specific=True)
        unknown_attr_29: Final = ZCLAttributeDef(id=0x0268, type=t.bitmap8, access="rwp", is_manufacturer_specific=True)
        unknown_attr_42: Final = ZCLAttributeDef(id=0x0269, type=t.bitmap8, access="rwp", is_manufacturer_specific=True)
        unknown_attr_31: Final = ZCLAttributeDef(id=0x026A, type=t.bitmap8, access="rwp", is_manufacturer_specific=True)
        min_heat_setpoint_limit: Final = ZCLAttributeDef(
            id=0x026B, type=t.int16s, access="rwp", is_manufacturer_specific=True
        )
        max_heat_setpoint_limit: Final = ZCLAttributeDef(
            id=0x026C, type=t.int16s, access="rwp", is_manufacturer_specific=True
        )
        min_cool_setpoint_limit: Final = ZCLAttributeDef(
            id=0x026D, type=t.int16s, access="rwp", is_manufacturer_specific=True
        )
        max_cool_setpoint_limit: Final = ZCLAttributeDef(
            id=0x026E, type=t.int16s, access="rwp", is_manufacturer_specific=True
        )
        unknown_attr_10: Final = ZCLAttributeDef(id=0x0280, type=t.int16s, access="rwp", is_manufacturer_specific=True)
        cycle_length: Final = ZCLAttributeDef(id=0x0281, type=CycleLength, access="rwp", is_manufacturer_specific=True)
        cool_cycle_length: Final = ZCLAttributeDef(
            id=0x0282, type=CycleLength, access="rwp", is_manufacturer_specific=True
        )
        unknown_attr_13: Final = ZCLAttributeDef(id=0x0283, type=t.enum8, access="rp", is_manufacturer_specific=True)
        unknown_attr_14: Final = ZCLAttributeDef(
            id=0x0284, type=t.uint16_t, access="rwp", is_manufacturer_specific=True
        )
        unknown_attr_15: Final = ZCLAttributeDef(id=0x0285, type=t.uint8_t, access="rwp", is_manufacturer_specific=True)
        unknown_attr_16: Final = ZCLAttributeDef(id=0x0286, type=t.uint8_t, access="rwp", is_manufacturer_specific=True)
        unknown_attr_32: Final = ZCLAttributeDef(id=0xFF04, type=t.LVBytes, access="rp", is_manufacturer_specific=True)
        unknown_attr_33: Final = ZCLAttributeDef(id=0xFF05, type=t.LVBytes, access="rp", is_manufacturer_specific=True)
        unknown_attr_34: Final = ZCLAttributeDef(id=0xFF06, type=t.LVBytes, access="rp", is_manufacturer_specific=True)
        unknown_attr_35: Final = ZCLAttributeDef(id=0xFF07, type=t.LVBytes, access="rp", is_manufacturer_specific=True)
        unknown_attr_36: Final = ZCLAttributeDef(id=0xFF08, type=t.LVBytes, access="rp", is_manufacturer_specific=True)
        unknown_attr_37: Final = ZCLAttributeDef(id=0xFF09, type=t.LVBytes, access="rp", is_manufacturer_specific=True)
        unknown_attr_38: Final = ZCLAttributeDef(id=0xFF0A, type=t.LVBytes, access="rp", is_manufacturer_specific=True)
        unknown_attr_39: Final = ZCLAttributeDef(id=0xFF0B, type=t.LVBytes, access="rp", is_manufacturer_specific=True)
        unknown_attr_40: Final = ZCLAttributeDef(id=0xFF0C, type=t.LVBytes, access="rp", is_manufacturer_specific=True)
        unknown_attr_41: Final = ZCLAttributeDef(id=0xFF0D, type=t.LVBytes, access="rp", is_manufacturer_specific=True)
        cluster_revision: Final = ZCL_CLUSTER_REVISION_ATTR

    def _limit_attr_id(self, attr):
        if isinstance(attr, ZCLAttributeDef):
            return attr.id
        if isinstance(attr, str):
            return self.attributes_by_name[attr].id
        return int(attr)

    def _update_attribute(self, attrid, value):
        """Show disabled floor/ambient limits (-32768) as 0."""
        if value is not None and self._limit_attr_id(attrid) in LIMIT_ATTR_IDS and int(value) == LIMIT_OFF_RAW:
            value = 0
        super()._update_attribute(attrid, value)

    def get(self, key, default=None):
        """Same translation for values zigpy cached directly after a write."""
        value = super().get(key, default)
        if isinstance(value, int) and not isinstance(value, bool) and int(value) == LIMIT_OFF_RAW:
            try:
                if self.find_attribute(key).id in LIMIT_ATTR_IDS:
                    return 0
            except (KeyError, ValueError):
                pass
        return value

    async def write_attributes(self, attributes, *args, **kwargs):
        """Writing 0 to a floor/ambient limit disables it on the device."""
        fixed = {}
        for attr, value in attributes.items():
            if value is not None and self._limit_attr_id(attr) in LIMIT_ATTR_IDS and int(value) == 0:
                value = LIMIT_OFF_RAW
            fixed[attr] = value
        return await super().write_attributes(fixed, *args, **kwargs)

    async def bind(self):
        """Bind the cluster and configure reporting."""
        result = await super().bind()

        await self.configure_reporting_all()

        return result


class SinopeTechnologiesThermostatCluster(CustomCluster, Thermostat):
    """SinopeTechnologiesThermostatCluster custom cluster."""

    Occupancy: Final = Occupancy
    Backlight: Final = Backlight
    CycleOutput: Final = CycleOutput

    class AttributeDefs(Thermostat.AttributeDefs):
        """Sinope Manufacturer Thermostat Cluster Attributes."""

        set_occupancy: Final = ZCLAttributeDef(id=0x0400, type=Occupancy, access="rw", is_manufacturer_specific=True)
        main_cycle_output: Final = ZCLAttributeDef(
            id=0x0401, type=CycleOutput, access="rw", is_manufacturer_specific=True
        )
        backlight_auto_dim_param: Final = ZCLAttributeDef(
            id=0x0402, type=Backlight, access="rw", is_manufacturer_specific=True
        )
        aux_cycle_output: Final = ZCLAttributeDef(
            id=0x0404, type=CycleOutput, access="rw", is_manufacturer_specific=True
        )
        unknown_attr_1: Final = ZCLAttributeDef(id=0x0421, type=t.uint16_t, access="rw", is_manufacturer_specific=True)
        unknown_attr_2: Final = ZCLAttributeDef(id=0x0422, type=t.uint16_t, access="rw", is_manufacturer_specific=True)
        unknown_attr_3: Final = ZCLAttributeDef(id=0x0423, type=t.int16s, access="rw", is_manufacturer_specific=True)
        unknown_attr_4: Final = ZCLAttributeDef(id=0x0424, type=t.int16s, access="rw", is_manufacturer_specific=True)
        unknown_attr_5: Final = ZCLAttributeDef(id=0x0425, type=t.int16s, access="rw", is_manufacturer_specific=True)
        unknown_attr_6: Final = ZCLAttributeDef(id=0x0426, type=t.int16s, access="rw", is_manufacturer_specific=True)
        unknown_attr_7: Final = ZCLAttributeDef(id=0x0427, type=t.uint16_t, access="rw", is_manufacturer_specific=True)
        unknown_attr_8: Final = ZCLAttributeDef(id=0x0428, type=t.uint16_t, access="rw", is_manufacturer_specific=True)
        unknown_attr_9: Final = ZCLAttributeDef(id=0x0429, type=t.int16s, access="rw", is_manufacturer_specific=True)
        unknown_attr_10: Final = ZCLAttributeDef(id=0x0430, type=t.int16s, access="rw", is_manufacturer_specific=True)
        unknown_attr_11: Final = ZCLAttributeDef(id=0x0431, type=t.int16s, access="rw", is_manufacturer_specific=True)
        unknown_attr_12: Final = ZCLAttributeDef(id=0x0432, type=t.int16s, access="rw", is_manufacturer_specific=True)
        unknown_attr_13: Final = ZCLAttributeDef(id=0x0433, type=t.uint16_t, access="rw", is_manufacturer_specific=True)
        unknown_attr_14: Final = ZCLAttributeDef(id=0x0434, type=t.uint16_t, access="rw", is_manufacturer_specific=True)
        unknown_attr_15: Final = ZCLAttributeDef(id=0x0435, type=t.int16s, access="rw", is_manufacturer_specific=True)
        unknown_attr_16: Final = ZCLAttributeDef(id=0x0436, type=t.uint16_t, access="rw", is_manufacturer_specific=True)
        unknown_attr_18: Final = ZCLAttributeDef(
            id=0x0437, type=t.uint16_t, access="rwp", is_manufacturer_specific=True
        )
        unknown_attr_17: Final = ZCLAttributeDef(id=0x0439, type=t.uint16_t, access="rw", is_manufacturer_specific=True)


class SinopeTechnologiesElectricalMeasurementCluster(CustomCluster, ElectricalMeasurement):
    """SinopeTechnologiesElectricalMeasurementCluster custom cluster."""

    class AttributeDefs(ElectricalMeasurement.AttributeDefs):
        """Sinope Manufacturer ElectricalMeasurement Cluster Attributes."""

        current_summation_delivered: Final = ZCLAttributeDef(
            id=0x0551, type=t.uint32_t, access="rwp", is_manufacturer_specific=True
        )
        aux_setpoint_min: Final = ZCLAttributeDef(
            id=0x0552, type=t.uint32_t, access="rw", is_manufacturer_specific=True
        )
        aux_setpoint_max: Final = ZCLAttributeDef(
            id=0x0553, type=t.uint32_t, access="rw", is_manufacturer_specific=True
        )


sinope_base_quirk = (
    QuirkBuilder()
    .replaces(SinopeTechnologiesThermostatCluster)
    .replaces(SinopeTechnologiesManufacturerCluster)
    # ZHA's generic keypad lockout (User Interface cluster) duplicates the Sinope keypad
    # setting below (manufacturer cluster), which is the one Neviweb uses.
    .prevent_default_entity_creation(
        endpoint_id=1, cluster_id=UserInterface.cluster_id, unique_id_suffix="keypad_lockout"
    )
    .enum(  # Keypad lock
        attribute_name=SinopeTechnologiesManufacturerCluster.AttributeDefs.keypad_lockout.name,
        cluster_id=SinopeTechnologiesManufacturerCluster.cluster_id,
        enum_class=KeypadLock,
        translation_key="keypad_lockout",
        fallback_name="Keypad lockout",
    )
    .enum(  # Config second display
        attribute_name=SinopeTechnologiesManufacturerCluster.AttributeDefs.config_2nd_display.name,
        cluster_id=SinopeTechnologiesManufacturerCluster.cluster_id,
        enum_class=Display,
        translation_key="config_2nd_display",
        fallback_name="Config 2nd display",
    )
    .enum(  # Temperature format
        attribute_name=UserInterface.AttributeDefs.temperature_display_mode.name,
        cluster_id=UserInterface.cluster_id,
        enum_class=TempFormat,
        translation_key="temperature_display_mode",
        fallback_name="Temperature display mode",
    )
    .enum(  # Time format
        attribute_name=SinopeTechnologiesManufacturerCluster.AttributeDefs.time_format.name,
        cluster_id=SinopeTechnologiesManufacturerCluster.cluster_id,
        enum_class=TimeFormat,
        translation_key="time_format",
        fallback_name="Time format",
    )
    .number(  # eco delta setpoint
        mode="box",
        attribute_name=SinopeTechnologiesManufacturerCluster.AttributeDefs.eco_delta_setpoint.name,
        cluster_id=SinopeTechnologiesManufacturerCluster.cluster_id,
        step=1,
        min_value=-128,
        max_value=100,
        unit=UnitOfTemperature.CELSIUS,
        device_class=NumberDeviceClass.TEMPERATURE,
        translation_key="eco_delta_setpoint",
        fallback_name="Eco delta setpoint",
    )
    .number(  # eco max pi heating demand
        mode="box",
        attribute_name=SinopeTechnologiesManufacturerCluster.AttributeDefs.eco_max_pi_heating_demand.name,
        cluster_id=SinopeTechnologiesManufacturerCluster.cluster_id,
        step=1,
        min_value=0,
        max_value=255,
        unit=PERCENTAGE,
        translation_key="eco_max_pi_heating_demand",
        fallback_name="Eco max pi heating demand",
    )
    .number(  # eco safety temperature delta
        mode="box",
        attribute_name=SinopeTechnologiesManufacturerCluster.AttributeDefs.eco_safety_temperature_delta.name,
        cluster_id=SinopeTechnologiesManufacturerCluster.cluster_id,
        step=1,
        min_value=0,
        max_value=255,
        unit=PERCENTAGE,
        translation_key="eco_safety_temperature_delta",
        fallback_name="Eco safety temperature delta",
    )
    .number(  # outdoor temperature
        mode="box",
        attribute_name=SinopeTechnologiesManufacturerCluster.AttributeDefs.outdoor_temp.name,
        cluster_id=SinopeTechnologiesManufacturerCluster.cluster_id,
        step=0.01,
        min_value=-327.68,
        max_value=40.0,
        multiplier=0.01,
        unit=UnitOfTemperature.CELSIUS,
        device_class=NumberDeviceClass.TEMPERATURE,
        translation_key="outdoor_temp",
        fallback_name="Outdoor temperature",
    )
    .number(  # outdoor_temp_timeout
        mode="box",
        attribute_name=SinopeTechnologiesManufacturerCluster.AttributeDefs.outdoor_temp_timeout.name,
        cluster_id=SinopeTechnologiesManufacturerCluster.cluster_id,
        step=10,
        min_value=3600,
        max_value=18000,
        unit=UnitOfTime.SECONDS,
        translation_key="outdoor_temp_timeout",
        fallback_name="Outdoor temp timeout",
    )
    .number(  # Away (unoccupied) heating setpoint, used by the away preset
        attribute_name=SinopeTechnologiesThermostatCluster.AttributeDefs.unoccupied_heating_setpoint.name,
        cluster_id=SinopeTechnologiesThermostatCluster.cluster_id,
        endpoint_id=1,
        step=0.5,
        min_value=5,
        max_value=36,
        multiplier=0.01,
        unit=UnitOfTemperature.CELSIUS,
        device_class=NumberDeviceClass.TEMPERATURE,
        translation_key="away_setpoint",
        fallback_name="Away setpoint",
    )
    .sensor(  # Device status
        attribute_name=SinopeTechnologiesManufacturerCluster.AttributeDefs.status.name,
        cluster_id=SinopeTechnologiesManufacturerCluster.cluster_id,
        endpoint_id=1,
        entity_type=EntityType.DIAGNOSTIC,
        attribute_converter=device_status_converter,
        translation_key="dev_status",
        fallback_name="Device status",
    )
)

(
    # <SimpleDescriptor endpoint=1 profile=260 device_type=769 device_version=0
    # input_clusters=[0, 3, 4, 5, 513, 516, 1026, 2820, 2821, 65281]
    # output_clusters=[65281, 25]>
    # <SimpleDescriptor endpoint=196 profile=49757 device_type=769 device_version=0
    # input_clusters=[1] output_clusters=[]>
    # <SimpleDescriptor endpoint=1 profile=260 device_type=769 device_version=1
    # input_clusters=[0, 3, 4, 5, 513, 516, 1026, 1794, 2820, 2821, 65281]
    # output_clusters=[10, 25, 65281]>
    sinope_base_quirk.clone()
    .applies_to(SINOPE, "TH1123ZB")
    .applies_to(SINOPE, "TH1124ZB")
    .applies_to(SINOPE, "TH1500ZB")
    .applies_to(SINOPE, "OTH3600-GA-ZB")
    .replaces(SinopeTechnologiesElectricalMeasurementCluster)
    .enum(  # Config backlight auto dim
        attribute_name=SinopeTechnologiesThermostatCluster.AttributeDefs.backlight_auto_dim_param.name,
        cluster_id=SinopeTechnologiesThermostatCluster.cluster_id,
        enum_class=Simplebacklight,
        translation_key="backlight_auto_dim",
        fallback_name="Backlight auto dim",
    )
    .enum(  # main cycle length
        attribute_name=SinopeTechnologiesThermostatCluster.AttributeDefs.main_cycle_output.name,
        cluster_id=SinopeTechnologiesThermostatCluster.cluster_id,
        enum_class=CycleLengthEnum,
        translation_key="cycle_length",
        fallback_name="Cycle length",
    )
    .add_to_registry()
)

(
    # <SimpleDescriptor endpoint=1 profile=260 device_type=769 device_version=1
    # input_clusters=[0, 3, 4, 5, 513, 516, 1026, 1794, 2821, 65281]
    # output_clusters=[10, 65281, 25]>
    sinope_base_quirk.clone()
    .applies_to(SINOPE, "TH1400ZB")
    .enum(  # Config air floor mode
        attribute_name=SinopeTechnologiesManufacturerCluster.AttributeDefs.air_floor_mode.name,
        cluster_id=SinopeTechnologiesManufacturerCluster.cluster_id,
        enum_class=FloorMode,
        translation_key="air_floor_mode",
        fallback_name="Air floor mode",
    )
    .enum(  # Pump protection duration
        attribute_name=SinopeTechnologiesManufacturerCluster.AttributeDefs.pump_protection_duration.name,
        cluster_id=SinopeTechnologiesManufacturerCluster.cluster_id,
        enum_class=PumpDuration,
        translation_key="pump_protection_duration",
        fallback_name="Pump protection duration",
    )
    .enum(  # Config backlight auto dim
        attribute_name=SinopeTechnologiesThermostatCluster.AttributeDefs.backlight_auto_dim_param.name,
        cluster_id=SinopeTechnologiesThermostatCluster.cluster_id,
        enum_class=Simplebacklight,
        translation_key="backlight_auto_dim",
        fallback_name="Backlight auto dim",
    )
    .enum(  # Aux mode
        attribute_name=SinopeTechnologiesManufacturerCluster.AttributeDefs.aux_output_mode.name,
        cluster_id=SinopeTechnologiesManufacturerCluster.cluster_id,
        enum_class=AuxMode,
        translation_key="aux_output_mode",
        fallback_name="Aux output mode",
    )
    .enum(  # Main cycle length
        attribute_name=SinopeTechnologiesThermostatCluster.AttributeDefs.main_cycle_output.name,
        cluster_id=SinopeTechnologiesThermostatCluster.cluster_id,
        enum_class=MainCycleOutputEnum,
        translation_key="cycle_length",
        fallback_name="Cycle length",
    )
    .enum(  # Floor sensor type
        attribute_name=SinopeTechnologiesManufacturerCluster.AttributeDefs.floor_sensor_type_param.name,
        cluster_id=SinopeTechnologiesManufacturerCluster.cluster_id,
        enum_class=SensorType,
        translation_key="floor_sensor_type",
        fallback_name="Floor sensor type",
    )
    .enum(  # Aux (H2) output cycle length
        attribute_name=SinopeTechnologiesThermostatCluster.AttributeDefs.aux_cycle_output.name,
        cluster_id=SinopeTechnologiesThermostatCluster.cluster_id,
        enum_class=CycleOutputEnum,
        translation_key="aux_cycle_length",
        fallback_name="Aux cycle length",
    )
    .number(  # Connected load, used by the device for its energy (summation) estimate
        attribute_name=SinopeTechnologiesManufacturerCluster.AttributeDefs.connected_load.name,
        cluster_id=SinopeTechnologiesManufacturerCluster.cluster_id,
        step=1,
        min_value=0,
        max_value=65000,
        unit=UnitOfPower.WATT,
        device_class=NumberDeviceClass.POWER,
        translation_key="connected_load",
        fallback_name="Connected load",
    )
    .number(  # Aux (H2) connected load
        attribute_name=SinopeTechnologiesManufacturerCluster.AttributeDefs.aux_connected_load.name,
        cluster_id=SinopeTechnologiesManufacturerCluster.cluster_id,
        step=1,
        min_value=0,
        max_value=65000,
        unit=UnitOfPower.WATT,
        device_class=NumberDeviceClass.POWER,
        translation_key="aux_connected_load",
        fallback_name="Aux connected load",
    )
    .number(  # Floor maximum limit (0 = off)
        attribute_name=SinopeTechnologiesManufacturerCluster.AttributeDefs.floor_max_setpoint.name,
        cluster_id=SinopeTechnologiesManufacturerCluster.cluster_id,
        step=0.5,
        min_value=0,
        max_value=36,
        multiplier=0.01,
        unit=UnitOfTemperature.CELSIUS,
        device_class=NumberDeviceClass.TEMPERATURE,
        translation_key="floor_max_limit",
        fallback_name="Floor maximum limit (0 = off)",
    )
    .number(  # Floor minimum limit (0 = off)
        attribute_name=SinopeTechnologiesManufacturerCluster.AttributeDefs.floor_min_setpoint.name,
        cluster_id=SinopeTechnologiesManufacturerCluster.cluster_id,
        step=0.5,
        min_value=0,
        max_value=36,
        multiplier=0.01,
        unit=UnitOfTemperature.CELSIUS,
        device_class=NumberDeviceClass.TEMPERATURE,
        translation_key="floor_min_limit",
        fallback_name="Floor minimum limit (0 = off)",
    )
    .number(  # Ambient limit (0 = off)
        attribute_name=SinopeTechnologiesManufacturerCluster.AttributeDefs.air_max_limit.name,
        cluster_id=SinopeTechnologiesManufacturerCluster.cluster_id,
        step=0.5,
        min_value=0,
        max_value=36,
        multiplier=0.01,
        unit=UnitOfTemperature.CELSIUS,
        device_class=NumberDeviceClass.TEMPERATURE,
        translation_key="ambient_limit",
        fallback_name="Ambient limit (0 = off)",
    )
    .sensor(  # Floor temperature (only with a floor probe)
        attribute_name=SinopeTechnologiesManufacturerCluster.AttributeDefs.floor_temperature.name,
        cluster_id=SinopeTechnologiesManufacturerCluster.cluster_id,
        endpoint_id=1,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        unit=UnitOfTemperature.CELSIUS,
        attribute_converter=floor_temperature_converter,
        translation_key="floor_temperature",
        fallback_name="Floor temperature",
    )
    .sensor(  # floor_limit_status
        attribute_name=SinopeTechnologiesManufacturerCluster.AttributeDefs.floor_limit_status.name,
        cluster_id=SinopeTechnologiesManufacturerCluster.cluster_id,
        endpoint_id=1,
        entity_type=EntityType.DIAGNOSTIC,
        attribute_converter=floor_status_converter,
        translation_key="floor_limit_status",
        fallback_name="Floor limit status",
    )
    .switch(  # Pump protection status
        attribute_name=SinopeTechnologiesManufacturerCluster.AttributeDefs.pump_protection_status.name,
        cluster_id=SinopeTechnologiesManufacturerCluster.cluster_id,
        translation_key="pump_protection_status",
        fallback_name="Pump protection status",
    )
    .add_to_registry()
)

(
    # <SimpleDescriptor endpoint=1 profile=260 device_type=769 device_version=1
    # input_clusters=[0, 3, 4, 5, 513, 516, 1026, 1794, 2820, 2821, 65281]
    # output_clusters=[10, 25, 65281]>
    sinope_base_quirk.clone()
    .applies_to(SINOPE, "TH1300ZB")
    .replaces(SinopeTechnologiesElectricalMeasurementCluster)
    .enum(  # Config air floor mode
        attribute_name=SinopeTechnologiesManufacturerCluster.AttributeDefs.air_floor_mode.name,
        cluster_id=SinopeTechnologiesManufacturerCluster.cluster_id,
        enum_class=FloorMode,
        translation_key="air_floor_mode",
        fallback_name="Air floor mode",
    )
    .enum(  # Pump protection duration
        attribute_name=SinopeTechnologiesManufacturerCluster.AttributeDefs.pump_protection_duration.name,
        cluster_id=SinopeTechnologiesManufacturerCluster.cluster_id,
        enum_class=PumpDuration,
        translation_key="pump_protection_duration",
        fallback_name="Pump protection duration",
    )
    .enum(  # Config backlight auto dim
        attribute_name=SinopeTechnologiesThermostatCluster.AttributeDefs.backlight_auto_dim_param.name,
        cluster_id=SinopeTechnologiesThermostatCluster.cluster_id,
        enum_class=Simplebacklight,
        translation_key="backlight_auto_dim",
        fallback_name="Backlight auto dim",
    )
    .enum(  # Aux mode
        attribute_name=SinopeTechnologiesManufacturerCluster.AttributeDefs.aux_output_mode.name,
        cluster_id=SinopeTechnologiesManufacturerCluster.cluster_id,
        enum_class=AuxMode,
        translation_key="aux_output_mode",
        fallback_name="Aux output mode",
    )
    .enum(  # Floor sensor type
        attribute_name=SinopeTechnologiesManufacturerCluster.AttributeDefs.floor_sensor_type_param.name,
        cluster_id=SinopeTechnologiesManufacturerCluster.cluster_id,
        enum_class=SensorType,
        translation_key="floor_sensor_type",
        fallback_name="Floor sensor type",
    )
    .enum(  # Main cycle length
        attribute_name=SinopeTechnologiesThermostatCluster.AttributeDefs.main_cycle_output.name,
        cluster_id=SinopeTechnologiesThermostatCluster.cluster_id,
        enum_class=MainCycleOutputEnum,
        translation_key="cycle_length",
        fallback_name="Cycle length",
    )
    .sensor(  # floor_limit_status
        attribute_name=SinopeTechnologiesManufacturerCluster.AttributeDefs.floor_limit_status.name,
        cluster_id=SinopeTechnologiesManufacturerCluster.cluster_id,
        endpoint_id=1,
        entity_type=EntityType.DIAGNOSTIC,
        attribute_converter=floor_status_converter,
        translation_key="floor_limit_status",
        fallback_name="Floor limit status",
    )
    .sensor(  # Gfci status
        attribute_name=SinopeTechnologiesManufacturerCluster.AttributeDefs.gfci_status.name,
        cluster_id=SinopeTechnologiesManufacturerCluster.cluster_id,
        entity_type=EntityType.DIAGNOSTIC,
        attribute_converter=gfci_status_converter,
        translation_key="gfci_status",
        fallback_name="GFCI status",
    )
    .sensor(  # room temperature
        attribute_name=SinopeTechnologiesManufacturerCluster.AttributeDefs.room_temperature.name,
        cluster_id=SinopeTechnologiesManufacturerCluster.cluster_id,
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
    # <SimpleDescriptor endpoint=1 profile=260 device_type=769 device_version=1
    # input_clusters=[0, 3, 4, 5, 513, 516, 1026, 1794, 2820, 2821, 65281]
    # output_clusters=[3, 10, 25]>
    sinope_base_quirk.clone()
    .applies_to(SINOPE, "TH1123ZB-G2")
    .applies_to(SINOPE, "TH1124ZB-G2")
    .replaces(SinopeTechnologiesElectricalMeasurementCluster)
    .enum(  # Config backlight auto dim
        attribute_name=SinopeTechnologiesThermostatCluster.AttributeDefs.backlight_auto_dim_param.name,
        cluster_id=SinopeTechnologiesThermostatCluster.cluster_id,
        enum_class=Backlight,
        translation_key="backlight_auto_dim",
        fallback_name="Backlight auto dim",
    )
    .enum(  # main cycle length
        attribute_name=SinopeTechnologiesThermostatCluster.AttributeDefs.main_cycle_output.name,
        cluster_id=SinopeTechnologiesThermostatCluster.cluster_id,
        enum_class=CycleLengthEnum,
        translation_key="cycle_length",
        fallback_name="Cycle length",
    )
    .add_to_registry()
)

(
    # <SimpleDescriptor endpoint=1 profile=260 device_type=775 device_version=1
    # input_clusters=[0, 3, 4, 5, 8, 513, 514, 516, 1026, 2821, 65281]
    # output_clusters=[25]>
    # <SimpleDescriptor endpoint=2 profile=260 device_type=775 device_version=1
    # input_clusters=[0, 3, 4, 5, 8, 513, 514, 516, 1026, 2821, 65281]
    # output_clusters=[25]>
    QuirkBuilder(SINOPE, "HP6000ZB-GE")
    .applies_to(SINOPE, "HP6000ZB-HS")
    .applies_to(SINOPE, "HP6000ZB-MA")
    .adds_endpoint(1, device_type=zha_p.DeviceType.MINI_SPLIT_AC)
    .adds_endpoint(2, device_type=zha_p.DeviceType.MINI_SPLIT_AC)
    .replaces(SinopeTechnologiesThermostatCluster, endpoint_id=1)
    .replaces(SinopeTechnologiesManufacturerCluster, endpoint_id=1)
    .replaces(SinopeTechnologiesThermostatCluster, endpoint_id=2)
    .replaces(SinopeTechnologiesManufacturerCluster, endpoint_id=2)
    .enum(  # Keypad lock
        attribute_name=SinopeTechnologiesManufacturerCluster.AttributeDefs.keypad_lockout.name,
        cluster_id=SinopeTechnologiesManufacturerCluster.cluster_id,
        enum_class=KeypadLock,
        translation_key="keypad_lockout",
        fallback_name="Keypad lockout",
    )
    .enum(  # Config second display
        attribute_name=SinopeTechnologiesManufacturerCluster.AttributeDefs.config_2nd_display.name,
        cluster_id=SinopeTechnologiesManufacturerCluster.cluster_id,
        enum_class=Display,
        translation_key="config_2nd_display",
        fallback_name="Config 2nd display",
    )
    .number(  # eco delta setpoint
        mode="box",
        attribute_name=SinopeTechnologiesManufacturerCluster.AttributeDefs.eco_delta_setpoint.name,
        cluster_id=SinopeTechnologiesManufacturerCluster.cluster_id,
        step=1,
        min_value=-128,
        max_value=100,
        unit=UnitOfTemperature.CELSIUS,
        device_class=NumberDeviceClass.TEMPERATURE,
        translation_key="eco_delta_setpoint",
        fallback_name="Eco delta setpoint",
    )
    .number(  # eco max pi heating demand
        mode="box",
        attribute_name=SinopeTechnologiesManufacturerCluster.AttributeDefs.eco_max_pi_heating_demand.name,
        cluster_id=SinopeTechnologiesManufacturerCluster.cluster_id,
        step=1,
        min_value=0,
        max_value=255,
        unit=PERCENTAGE,
        translation_key="eco_max_pi_heating_demand",
        fallback_name="Eco max pi heating demand",
    )
    .number(  # eco safety temperature delta
        mode="box",
        attribute_name=SinopeTechnologiesManufacturerCluster.AttributeDefs.eco_safety_temperature_delta.name,
        cluster_id=SinopeTechnologiesManufacturerCluster.cluster_id,
        step=1,
        min_value=0,
        max_value=255,
        unit=PERCENTAGE,
        translation_key="eco_safety_temperature_delta",
        fallback_name="Eco safety temperature delta",
    )
    .number(  # Away (unoccupied) heating setpoint, used by the away preset
        attribute_name=SinopeTechnologiesThermostatCluster.AttributeDefs.unoccupied_heating_setpoint.name,
        cluster_id=SinopeTechnologiesThermostatCluster.cluster_id,
        endpoint_id=1,
        step=0.5,
        min_value=5,
        max_value=36,
        multiplier=0.01,
        unit=UnitOfTemperature.CELSIUS,
        device_class=NumberDeviceClass.TEMPERATURE,
        translation_key="away_setpoint",
        fallback_name="Away setpoint",
    )
    .number(  # Away (unoccupied) cooling setpoint, used by the away preset
        attribute_name=SinopeTechnologiesThermostatCluster.AttributeDefs.unoccupied_cooling_setpoint.name,
        cluster_id=SinopeTechnologiesThermostatCluster.cluster_id,
        endpoint_id=1,
        step=0.5,
        min_value=16,
        max_value=31,
        multiplier=0.01,
        unit=UnitOfTemperature.CELSIUS,
        device_class=NumberDeviceClass.TEMPERATURE,
        translation_key="away_cooling_setpoint",
        fallback_name="Away cooling setpoint",
    )
    .sensor(  # Device status
        attribute_name=SinopeTechnologiesManufacturerCluster.AttributeDefs.status.name,
        cluster_id=SinopeTechnologiesManufacturerCluster.cluster_id,
        entity_type=EntityType.DIAGNOSTIC,
        attribute_converter=device_status_converter,
        translation_key="dev_status",
        fallback_name="Device status",
    )
    .add_to_registry()
)

(
    # <SimpleDescriptor endpoint=1 profile=260 device_type=769 device_version=1
    # input_clusters=[0, 3, 4, 5, 513, 514, 516, 1026, 1794, 2820, 2821, 65281]
    # output_clusters=[3, 10, 25]>
    sinope_base_quirk.clone()
    .applies_to(SINOPE, "TH1134ZB-HC")
    .replaces(SinopeTechnologiesElectricalMeasurementCluster)
    .enum(  # Display language
        attribute_name=SinopeTechnologiesManufacturerCluster.AttributeDefs.display_language.name,
        cluster_id=SinopeTechnologiesManufacturerCluster.cluster_id,
        enum_class=Language,
        translation_key="display_language",
        fallback_name="Display language",
    )
    .enum(  # Weather icons
        attribute_name=SinopeTechnologiesManufacturerCluster.AttributeDefs.weather_icons.name,
        cluster_id=SinopeTechnologiesManufacturerCluster.cluster_id,
        enum_class=WeatherIcon,
        translation_key="weather_icons",
        fallback_name="Weather icons",
    )
    .enum(  # Config backlight auto dim
        attribute_name=SinopeTechnologiesThermostatCluster.AttributeDefs.backlight_auto_dim_param.name,
        cluster_id=SinopeTechnologiesThermostatCluster.cluster_id,
        enum_class=Backlight,
        translation_key="backlight_auto_dim",
        fallback_name="Backlight auto dim",
    )
    .enum(  # Aux mode
        attribute_name=SinopeTechnologiesManufacturerCluster.AttributeDefs.aux_output_mode.name,
        cluster_id=SinopeTechnologiesManufacturerCluster.cluster_id,
        enum_class=AuxMode,
        translation_key="aux_output_mode",
        fallback_name="Aux output mode",
    )
    .enum(  # main cycle length
        attribute_name=SinopeTechnologiesManufacturerCluster.AttributeDefs.cycle_length.name,
        cluster_id=SinopeTechnologiesManufacturerCluster.cluster_id,
        enum_class=CycleLengthEnum,
        translation_key="cycle_length",
        fallback_name="Cycle length",
    )
    .number(  # weather icons timeout
        mode="box",
        attribute_name=SinopeTechnologiesManufacturerCluster.AttributeDefs.weather_icons_timeout.name,
        cluster_id=SinopeTechnologiesManufacturerCluster.cluster_id,
        step=10,
        min_value=3600,
        max_value=18000,
        unit=UnitOfTime.SECONDS,
        translation_key="icons_timeout",
        fallback_name="Icons timeout",
    )
    .number(  # Away (unoccupied) cooling setpoint, used by the away preset
        attribute_name=SinopeTechnologiesThermostatCluster.AttributeDefs.unoccupied_cooling_setpoint.name,
        cluster_id=SinopeTechnologiesThermostatCluster.cluster_id,
        endpoint_id=1,
        step=0.5,
        min_value=16,
        max_value=31,
        multiplier=0.01,
        unit=UnitOfTemperature.CELSIUS,
        device_class=NumberDeviceClass.TEMPERATURE,
        translation_key="away_cooling_setpoint",
        fallback_name="Away cooling setpoint",
    )
    .add_to_registry()
)
