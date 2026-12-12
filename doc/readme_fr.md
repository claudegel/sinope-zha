## sinope-zha
[🇫🇷 English version](../README.md)
> 💛 **Vous aimez cette integration?**  
> Si vous voulez supporter son développement, vous pouvez contribuer ici:
> [![Support via PayPal](https://cdn.rawgit.com/twolfson/paypal-github-button/1.0.0/dist/button.svg)](https://www.paypal.me/phytoressources/)  ou
> [![Faire un don via Interac](https://img.shields.io/badge/Interac-Don-orange?style=for-the-badge)](Donations.md)

Il s'agit de « quirks » (adaptations spécifiques) personnalisés pour les appareils Zigbee de marque Sinope, destinés à être testés avant leur 
intégration dans `zha-device-handlers`. Ce document explique également comment configurer ces adaptations dans Home Assistant afin de les 
utiliser et de les tester avant qu'elles ne soient fusionnées dans `zha-device-handlers`. Vous pouvez les utiliser comme un `custom_component` 
(composant personnalisé) classique, conjointement avec ZHA. Au démarrage de Home Assistant, ZHA chargera ses propres adaptations, puis chargera 
celles de Sinope, qui viendront remplacer les versions originales.

Signaler un problème ou proposer une amélioration : [Créer une issue](https://github.com/claudegel/sinope-zha/issues/new/choose)

## Table of contents

- [Annonce](#annonce)
- [Configuration HA](#home-assistant-configuration)
- [ZHA V2](#zha-v2)
- [Modification des quirks](#modification-des-quirks)
- [Description des attributs](#description-des-attributs-de-cluster)
- [Thermostats](#thermostats)
- [Éclairages et variateurs](#éclairages-et-variateurs)
- [Interrupteur](#interrupteur)
- [Contrôleur de charge](#contrôleur-de-charge)
- [Calypso](#calypso)
- [Contrôleur multi fonctions](#contrôleur-multi-fonctions)
- [Valves](#valves)
- [Valves G2](#valves-g2)
- [Capteurs de fuite](#capteurs-de-fuite)
- [Capteurs de fuite (nouveau)](#capteurs-de-fuite-nouveau)
- [Surveillance niveau de réservoir](#surveillance-niveau-de-réservoir)
- [Rapport des appareils](#rapport-des-appareils)
- [Configuration du débitmètre](#configuration-du-débitmètre)
- [Lumières appuis double ou long](#lumières-appuis-double-ou-long)
- [Rapport de niveau LM4110ZB](#rapport-de-niveau-lm4110zb)
- [Exemples d’automatisation](#exemples-dautomatisation)
- [Réinitialisation matérielle de l’appareil](#réinitialisation-matérielle-de-lappareil)

## Annonce:

### Le jumelage de nouveaux appareils fonctionne désormais.
Depuis la version v0.8.0, les nouveaux appareils sont correctement ajoutés à ZHA.

### Plateforme Valve
La plateforme « valve » a récemment été ajoutée à ZHA. Les valves, actuellement gérées dans `switch.py`, seront bientôt transférées vers `valve.py`. 
Je dois vérifier s'il est nécessaire de définir au préalable des « quirks » pour les valves dans `zha-device-handlers`, 
ou s'il suffit d'en ajouter dans les « quirks » propres à Sinope-ZHA.

# Home assistant configuration:
- Dans le répertoire /config, créez un nouveau répertoire nommé zhaquirks -> /config/zhaquirks
- Dans configuration.yaml, ajoutez ce qui suit :
```
zha:
  database_path: zigbee.db
  custom_quirks_path: /config/zhaquirks/
```
# Copiez les quirks
Dans /config/zhaquirks copier les quatres fichiers, light.py, switch.py, thermostat.py et sensor.py puis redémarrer Home Assistant. Les quatres fichiers
vont écraser les quirks Sinopé V1 de `zha-device-handlers`.

# Enregistrement
Dans configuration.yaml, vous pouvez ajouter ceci pour obtenir des informations de journalisation concernant les « quirks » :
```
logger:
  default: warning
  logs:
    zhaquirks: debug
```
Vous devriez voir ce qui suit:
```
...[zhaquirks] Loading quirks module zhaquirks.aduro
...
...[zhaquirks] Loading custom quirks from /config/zhaquirks
...[zhaquirks] Loading custom quirks module light
...[zhaquirks] Loading custom quirks module switch
...[zhaquirks] Loading custom quirks module thermostat
...[zhaquirks] Loading custom quirks module sensor
```

# Modification des quirks:

Vous pouvez modifier les fichiers à votre guise et redémarrer HA pour tester vos changements. Si cela fonctionne, n'hésitez pas à contribuer 
en soumettant une « pull request » (PR).

## ZHA-V2:

Sinope-zha déploie actuellement la version V2 pour ZHA. Cela implique plusieurs changements :
- Il n'est plus nécessaire d'utiliser l'adresse IEEE dans vos automatisations. Les attributs les plus importants sont désormais implémentés
  sous forme d'entités de type `sensor`, `number`, `select`, `binary_sensor` et `button`. Vous pouvez y envoyer des données directement ou
  suivre des valeurs d'attributs.
- La température dans vos automatisations peut être exprimée en degrés Celsius (°C) classiques ; il n'est plus nécessaire de la multiplier
  par 100. La conversion s'effectue automatiquement dans les deux sens.
- Vous pouvez configurer vos appareils directement depuis la page dédiée à l'appareil dans ZHA.
- La détection des nouveaux appareils appairés fonctionne différemment dans ZHA-V2 par rapport à la V1. L'appairage des appareils est
  désormais correctement géré dans la V2.

### Description des attributs de cluster:

Je décris ici tous les attributs de cluster, avec des explications sur la manière de les utiliser dans vos automatisations.
### Thermostats: 
    (TH1123ZB, TH1123ZB-G2, TH1124ZB,TH1124ZB-G2, TH1300ZB, TH1400ZB, TH1500ZB, TH1134ZB-HC, 
    HP6000ZB-MA, HP6000ZB-HS, HP6000ZB-GE, OTH3600-GA-ZB)

|Cluster|Attributs|Attribut decimal|Type de data|Fonction |Valeur|Accès|
| --- | --- | --- | --- | --- | --- | ---|
|0xff01|0x0001|1|t.Bool|unknown|0, 1|lecture/écriture/rapport|
|0xff01|0x0002|2|t.enum8|keypad_lockout|0 = unlocked, 1 = locked, 2 = prevent disconnect|lecture/écriture/rapport|
|0xff01|0x0003|3|t.uint16_t|firmware_number| |lecture/rapport|
|0xff01|0x0004|4|t.CharacterString|firmware_version| |lecture/rapport|
|0xff01|0x0005|5|t.enum8|display_language|0=en, 1=fr|lecture/écriture/rapport|
|0xff01|0x0010|16|t.int16s|outdoor_temp|celsius * 100, -32768=off|lecture/écriture/rapport|
|0xff01|0x0011|17|t.uint16_t|outdoor_temp_timeout| Delay in seconds before reverting to setpoint display if no more outdoor temp is received|lecture/écriture/rapport|
|0xff01|0x0012|18|t.enum8|config_2nd_display| 0 = auto, 1 = setpoint, 2 = outside temperature., 4=room temp|lecture/écriture/rapport|
|0xff01|0x0013|19|t.enum8|weather_icons|0=no weather icon, 1 to 33=weather icon|lecture/écriture/rapport|
|0xff01|0x0020|32|t.uint32_t|secs_since_2k| second since year 2000|lecture/écriture/rapport|
|0xff01|0x0070|112|t.bitmap8|current_load| watt/hr|lecture/rapport|
|0xff01|0x0071|113|t.int8s|eco_delta_setpoint| off:-128, tenths of °C (-10 = -1.0 °C, +10 = +1.0 °C; verified on a TH1400ZB via current_setpoint 0x012B), amount of setpoint reduction/increase for peak and pre-heating|lecture/écriture/rapport|
|0xff01|0x0072|114|t.uint8_t|eco_max_pi_heating_demand| 255:off, range: 0-99 Set pi_heating_demand percentage limit 0% to 99% (255 = 100%); 0 stops heating entirely|lecture/écriture/rapport|
|0xff01|0x0073|115|t.uint8_t|eco_safety_temperature_delta| off:255, range: 0-100, restarts heating during eco if the room drops too far below setpoint (unit unknown) |lecture/écriture/rapport|
|0xff01|0x0075|117|t.bitmap32|unknown testing|0,1,2,3|lecture/écriture/rapport|
|0xff01|0x0080|128|t.uint32_t|unknown|0, 17563653, 17563654, 17563656|lecture/rapport|
|0xff01|0x0100|256|t.uint8_t|unknown testing|0, 3|lecture/rapport
|0xff01|0x0101|257|Array|unknown|Array(type=AnonymousLVList, value=[6, 0, 1, 5])|lecture|
|0xff01|0x0102|258|t.uint8_t|unknown|0|lecture|
|0xff01|0x0103|259|Array|unknown|Array(type=AnonymousLVList, value=[1, 0, 0, 0])|lecture|
|0xff01|0x0104|260|t.int16s|setpoint|celsius * 100|lecture/écriture|
|0xff01|0x0105|261|t.enum8|air_floor_mode|Air: 1, floor: 2|lecture/écriture|
|0xff01|0x0106|262|t.enum8|aux_output_mode|0=off,1=15 minutes, 2=15 seconds 3=expantion module|lecture/écriture|
|0xff01|0x0107|263|t.int16s|floor_temperature|celsius*100|lecture|
|0xff01|0x0108|264|t.int16s|air_max_limit|temp: celsius*100, valid only if floor mode is selected|lecture/écriture|
|0xff01|0x0109|265|t.int16s|floor_min_setpoint| off: -32768, temp: celsius*100|lecture/écriture|
|0xff01|0x010A|266|t.int16s|floor_max_setpoint| off: -32768, temp: celsius*100|lecture/écriture|
|0xff01|0x010B|267|t.enum8|floor_sensor_type_param| 0=10k, 1=12k|lecture/écriture|
|0xff01|0x010C|268|t.uint8_t|floor_limit_status|0=ok, 1=floorLimitLowReached, 2=floorLimitMaxReached, 3=floorAirLimitMaxReached|lecture/rapport|
|0xff01|0x010D|269|t.int16s|room_temperature|celsius*100|lecture|
|0xff01|0x0114|276|t.enum8|time_format|0=24h, 1=12h|lecture/écriture/rapport|
|0xff01|0x0115|277|t.enum8|gfci_status|0=ok, 1=error|lecture/rapport|
|0xff01|0x0116|278|t.enum8|hvac_mode|0=off, 1=auto, 3=cool, 4=heat|lecture|
|0xff01|0x0117|279|Array|unknown|Array(type=AnonymousLVList, value=[165, 82, 20, 0, 0, 0, 22, 0, 2, 15, 11, 23])|lecture|
|0xff01|0x0118|280|t.uint16_t|aux_connected_load|watt/hr, 0xffff=off (65535)|lecture/écriture|
|0xff01|0x0119|281|t.uint16_t|connected_load|watt; used for the device's energy estimate: summation (0x0702) only advances once this is set|lecture/écriture|
|0xff01|0x0128|296|t.uint8_t|pump_protection_status| Off: 0x00, On: 0x01|lecture/écriture|
|0xff01|0x012A|298|t.enum8|pump_protection_duration|default:60, 5,10,15,20,30,60|lecture/écriture/rapport|
|0xff01|0x012B|299|t.int16s|current_setpoint|Celsius*100|lecture/écriture/rapport|
|0xff01|0x012C|300|Array|unknown|Array(type=AnonymousLVList, value=[16, 0, 0, 0, 0, 0, 176, 240, 230, 44]) |lecture|
|0xff01|0x012D|301|t.int16s|report_local_temperature|Celsius*100|lecture/rapport|
|0xff01|0x0130|304|t.bitmap8|unknown|2|lecture/écriture/rapport|
|0xff01|0x0134|308|t.int16s|balance_point|-32768=off, default=-1000 (celsius*100)|report/read/write|
|0xff01|0x0135|309|t.int16s|unknown|300|lecture/écriture/rapport|
|0xff01|0x0136|310|t.uint16_t|weather_icons_timeout|10800 sec (3hrs)|lecture/écriture/rapport|
|0xff01|0x0137|311|t.int16s|abs_min_heat_setpoint_limit|500, celsius*100|lecture/écriture/rapport|
|0xff01|0x0138|312|t.bitmap16|unknown|235, 195|lecture/écriture/rapport|
|0xff01|0x0139|313|t.int16s|heat_lockout_temperature|-32768=off, celsius*100|report/read/write|
|0xff01|0x013A|314|t.int16s|cool_lockout_temperature|-32768=off, celsius*100|lecture/écriture/rapport|
|0xff01|0x013B|315|t.bitmab8|unknown|0,4|lecture/rapport|
|0xff01|0x0200|512|t.bitmap32|dev_status| 0x00000000|lecture/rapport|
|0xff01|0x0202|514|t.enum8|unknown|0,1,2,6|lecture|
|0xff01|0x0260|608|t.bitmap16|unknown|0, 7967|lecture/écriture/rapport|
|0xff01|0x0261|609|t.bitmap16|unknown|0|lecture/écriture/rapport|
|0xff01|0x0262|610|t.enum8|unknown|0,1|lecture/écriture/rapport|
|0xff01|0x0263|611|t.enum8|unknown|0|lecture/écriture/rapport|
|0xff01|0x0264|612|t.enum8|unknown|0,1|lecture/écriture/rapport|
|0xff01|0x0265|613|t.enum8|unknown|0,1|lecture/écriture/rapport|
|0xff01|0x0266|614|t.enum8|unknown|0|lecture/écriture/rapport|
|0xff01|0x0267|615|t.EUI64|hc_model_mac_addr|None = [255,255,255,255,255,255,255,255], heat/cool model Mac address|lecture/écriture/rapport|
|0xff01|0x0268|616|t.bitmap8|unknown|0, 2|lecture/écriture/rapport|
|0xff01|0x0269|617|t.bitmap8|unknown|0, 3|lecture/écriture/rapport|
|0xff01|0x026A|618|t.bitmap8|unknown|0, 15|lecture/écriture/rapport|
|0xff01|0x026B|619|t.int16s|min_heat_setpoint_limit|1600|lecture/écriture/rapport|
|0xff01|0x026C|620|t.int16s|max_heat_setpoint_limit|3000|lecture/écriture/rapport|
|0xff01|0x026D|621|t.int16s|min_cool_setpoint_limit|1600|lecture/écriture/rapport|
|0xff01|0x026E|622|t.int16s|max_cool_setpoint_limit|3000|lecture/écriture/rapport|
|0xff01|0x0280|640|t.int16s|unknown|10000|lecture/écriture/rapport|
|0xff01|0x0281|641|t.uint16_t|cycle_length|15 sec or 15 min (900 sec)|lecture/écriture/rapport|
|0xff01|0x0282|642|t.uint16_t|cool_cycle_length|15 sec or 15 min (900 sec)|report/read/write|
|0xff01|0x0283|643|t.enum8|unknown|1|lecture/rapport|
|0xff01|0x0284|644|t.uint16_t|unknown|0, 65535=off|lecture/écriture/rapport|
|0xff01|0x0285|645|t.uint8_t|unknown|65|lecture/écriture/rapport|
|0xff01|0x0286|646|t.uint8_t|unknown|100|lecture/écriture/rapport|
|0xff01|0xFF04|65284|t.LVBytes|unknown|"\u0017"|lecture/rapport|
|0xff01|0xFF05|65285|t.LVBytes|unknown|"\u0018"|lecture/rapport|
|0xff01|0xFF06|65286|t.LVBytes|unknown|""|lecture/rapport|
|0xff01|0xFF07|65287|t.LVBytes|unknown|""|lecture/rapport|
|0xff01|0xFF08|65288|t.LVBytes|unknown|"3"|lecture/rapport|
|0xff01|0xFF09|65289|t.LVBytes|unknown|""|lecture/rapport|
|0xff01|0xFF0A|65290|t.LVBytes|unknown|""|lecture/rapport|
|0xff01|0xFF0B|65291|t.LVBytes|unknown|""|lecture/rapport|
|0xff01|0xFF0C|65292|t.LVBytes|unknown|""|lecture/rapport|
|0xff01|0xFF0D|65293|t.LVBytes|unknown|""|report/read|
|0xff01|0xFFFD|65533|t.uint16_t|cluster_revision|0|lecture|
| --- | --- | --- | --- | --- | --- | ---|
|0x0201|0x0000|0|t.int16s|LocalTemperature|celsius*100|lecture/rapport|
|0x0201|0x0001|1|t.int16s|outdoor_temperature|celsius*100|lecture/rapport|
|0x0201|0x0002|2|t.bitmap8|occupancy|1=occupied, 0=unoccupied|lecture|
|0x0201|0x0003|3|t.int16s|abs_min_heat_setpoint_limit|celsius*100|lecture/rapport|
|0x0201|0x0004|4|t.int16s|abs_max_heat_setpoint_limit|celsius*100|lecture/rapport|
|0x0201|0x0008|8|t.uint8_t|PIHeatingDemand|0 -- 100%|lecture/rapport|
|0x0201|0x0010|16|t.int8s|local_temperature_calibration|-25 to +25 (+- 2.5oC)|lecture/écriture/rapport|
|0x0201|0x0011|17|t.int16s|occupied_cooling_setpoint|celsius*100|lecture/écriture/rapport|
|0x0201|0x0012|18|t.int16s|occupied_heating_setpoint|celsius*100|lecture/écriture/rapport|
|0x0201|0x0013|19|t.int16s|unoccupied_cooling_setpoint|celsius*100|lecture/écriture|
|0x0201|0x0014|20|t.int16s|unoccupied_heating_setpoint|celsius*100|lecture/écriture|
|0x0201|0x0015|21|t.int16s|MinHeating Setpoint|celsius*100|lecture/écriture|
|0x0201|0x0016|22|t.int16s|MaxHeating Setpoint|celsius*100|lecture/écriture|
|0x0201|0x0017|23|t.int16s|min_cool_setpoint_limit|celsius*100|lecture/écriture/rapport|
|0x0201|0x0018|24|t.int16s|max_cool_setpoint_limit|celsius*100|lecture/écriture/rapport|
|0x0201|0x001B|27|t.enum8|ctrl_sequence_of_oper|2, 4|lecture/écriture/rapport|
|0x0201|0x001C|28|t.enum8|SystemMode|0=off, 1=auto, 3=cool, 4=heat, 7=fan only, 8=dry|lecture/écriture|
|0x0201|0x001E|30|t.enum8|running_mode|0=off, 3=cool, 4=heat|lecture/rapport|
|0x0201|0x0400|1024|t.enum8|SetOccupancy| Home: 0, away:1|lecture/écriture|
|0x0201|0x0401|1025|t.uint16_t|main_cycle_output| Number of second, 15: '15_sec', 300: '5_min', 600: '10_min', 900: '15_min', 1200: '20_min', 1800: '30_min', 65535: 'off'|lecture/écriture|
|0x0201|0x0402|1026|t.enum8|backlight_auto_dim_param| On_demand: 0, Always_on: 1, Bedroom: 2|lecture/écriture|
|0x0201|0x0404|1028|t.uint16_t|aux_cycle_output| Number of second, 15: '15_sec', 300: '5_min', 600: '10_min', 900: '15_min', 1200: '20_min', 1800: '30_min', 65535: 'off'|lecture/écriture|
|0x0201|0x0437|1079|t.uint16_t|unknown|100|lecture/écriture/rapport|
| --- | --- | --- | --- | --- | --- | ---|
|0x0202|0x0000|0|t.enum8|fan_mode|0=off,1=low,2=medium,3=high,4=on,5=auto,6=smart (auto),6|lecture/écriture/rapport|
|0x0202|0x0001|1|t.enum8|fan_mode_sequence|0=(Low_Med_High),1=Low_High),2 (Low_Med_High_Auto),3=(Low_High_Auto),4=(On_Auto)|lecture/écriture/rapport|
| --- | --- | --- | --- | --- | --- | ---|
|0x0b04|0x050b|1291|t.uint16_t|Active_Power|watt/hr|lecture/écriture/rapport|
|0x0b04|0x050d|1293|t.uint16_t|active_power_max|watt/hr|lecture|
|0x0b04|0x050f|1295|t.uint16_t|Apparent_Power|watt/hr|lecture/rapport|
| --- | --- | --- | --- | --- | --- | ---|
|0x0204|0x0000|0|t.enum8|TemperatureDisplayMode|0=celsius, 1=fahrenheit|lecture/écriture|
|0x0204|0x0001|1|t.enum8|keypadLockout|0=no lock, 1=lock|lecture/écriture|
| --- | --- | --- | --- | --- | --- | ---|
|0x0402|0x0000|0|t.int16s|measured_value|celsius*100|lecture/écriture/rapport|
| --- | --- | --- | --- | --- | --- | ---|
|0x0702|0x0000|0|t.uint48_t|CurrentSummationDelivered|watt/hr	|lecture/rapport|
|0x0702|0x0200|512|t.bitmap8|status|0=ok|lecture/rapport|

### Éclairages et variateurs:
    (SW2500ZB, SW2500ZB-G2, DM2500ZB, DM2500ZB-G2, DM2550ZB, DM2550ZB-G2)

|Cluster|Attributs|Attribut decimal|Type de data|Fonction |Valeur|Accès|
| --- | --- | --- | --- | --- | --- | ---|
|0xff01|0x0001|1|t.bool|Unknown|0, 1|lecture/écriture|
|0xff01|0x0002|2|t.enum8|KeypadLock| Locked: 1, Unlocked: 0|lecture/écriture|
|0xff01|0x0003|3|t.uint16_t|firmware_number| |lecture|
|0xff01|0x0004|4|t.CharacterString|firmware_version| |lecture|
|0xff01|0x0010|16|t.int16s|on_intensity|minIntensity - 3000|lecture/écriture|
|0xff01|0x0012|18|t.enum8|Unknown|0, 1|lecture/écriture|
|0xff01|0x0013|19|t.enum8|unknown|0, 1, 2|lecture/écriture|
|0xff01|0x0050|80|t.uint24_t|onLedColor| 0x0affdc - Lim, 0x000a4b - Amber, 0x0100a5 - Fushia, 0x64ffff - Perle, 0xffff00 - Blue|lecture/écriture|
|0xff01|0x0051|81|t.uint24_t|offLedColor| 0x0affdc - Lim, 0x000a4b - Amber, 0x0100a5 - Fushia, 0x64ffff - Perle, 0xffff00 - Blue|lecture/écriture|
|0xff01|0x0052|82|t.uint8_t|onLedIntensity| Percent|lecture/écriture|
|0xff01|0x0053|83|t.uint8_t|offLedIntensity| Percent|lecture/écriture|
|0xff01|0x0054|84|t.enum8|actionReport| singleTapUp: 2, doubleTapUp: 4, singleTapDown: 18, doubleTapDown: 20|lecture/rapport|
|0xff01|0x0055|85|t.uint16_t|minIntensity| 0 to 3000|lecture/écriture|
|0xff01|0x0056|86|t.enum8|phase_control|0=forward, 1=reverse|lecture/écriture|
|0xff01|0x0058|88|t.enum8|double_up_full|0=off, 1=on|lecture/écriture|
|0xff01|0x0080|128|t.uint32_t|Unknown|16908288|lecture|
|0xff01|0x0090|144|t.uint32_t|currentSummationDelivered|watt/hr|lecture/rapport|
|0xff01|0x00A0|160|t.uint32_t|Timer|Time, 1 to 10800 seconds|lecture/écriture|
|0xff01|0x00A1|161|t.uint32_t|Timer_countdown|Seconds remaining on timer|lecture|
|0xff01|0x0119|281|t.uint16_t|ConnectedLoad| None: 0, watt|lecture/écriture|
|0xff01|0x0200|512|t.bitmap32|dev_status| 0x00000000| report/read|
|0xff01|0xFFFD|65533|t.uint16_t|cluster_revision|1|lecture|
| --- | --- | --- | --- | --- | --- | ---|
|0x0702|0x0000|0|t.uint48_t|CurrentSummationDelivered| Sum of delivered watt/hr|lecture/rapport|
| --- | --- | --- | --- | --- | --- | ---|
|0x0006|0x0000|0|t.Bool|OnOff| 1=on, 0=off|report/read/write|
| --- | --- | --- | --- | --- | --- | ---|
|0x0008|0x0000|0|t.uint8_t|CurrentLevel| 0=0%, 254=100%|lecture/rapport|
|0x0008|0x0011|17|t.uint8_t|OnLevel| 0=0%, 254=100%|lecture/écriture|

### Interrupteur: 
    (SP2600ZB, SP2610ZB)

|Cluster|Attributs|Attribut decimal|Type de data|Fonction |Valeur|Accès|
| --- | --- | --- | --- | --- | --- | ---|
|0xff01|0x0004|4|t.CharacterString|firmware_version| |lecture|
|0xff01|0x0220|544|t.bitmap16|Unknown|0|report/read/write|
|0xff01|0x0221|545|t.bitmap16|Unknown|1|report/read|
|0xff01|0xFFFD|65533|t.uint16_t|cluster_revision| |lecture/rapport|
| --- | --- | --- | --- | --- | --- | ---|
|0x0702|0x0000|0|t.uint48_t|CurrentSummationDelivered|watt/hr|lecture/rapport|
| --- | --- | --- | --- | --- | --- | ---|
|0x0b04|0x050B|1291|t.uint16_t|Active_Power|watt/hr|lecture/rapport|
|0x0b04|0x0604|1540|t.uint16_t|ACPowerMultiplier|1|lecture|
|0x0b04|0x0605|1541|t.uint16_t|ACPowerDivisor|10|lecture|
| --- | --- | --- | --- | --- | --- | ---|
|0x0006|0x0000|0|t.Bool|OnOff| 0=off, 1=on|report/read|

### Contrôleur de charge: 
    (RM3250ZB)

|Cluster|Attributs|Attribut decimal|Type de data|Fonction |Valeur|Accès|
| --- | --- | --- | --- | --- | --- | ---|
|0xff01|0x0001|1|t.bool|unknown|0, 1|lecture/écriture|
|0xff01|0x0002|2|t.enum8|keypadLockout|0 = unlocked, 1 = locked|lecture/écriture|
|0xff01|0x0003|3|t.uint16_t|firmware_number|378|lecture|
|0xff01|0x0004|4|t.CharacterString|firmware_version|378|lecture|
|0xff01|0x0060|96|t.uint16_t|ConnectedLoad|	watt/hr|lecture|
|0xff01|0x0070|112|t.bitmap8|CurrentLoad|watt/hr|lecture/rapport|
|0xff01|0x0074|116|t.enum8|Unknown|0, 1,255=undefined|lecture/écriture|
|0xff01|0x0080|128|t.uint32_t|Unknown| |lecture|
|0xff01|0x0090|144|t.uint32_t|currentSummationDelivered|watt/hr|lecture/rapport|
|0xff01|0x00A0|160|t.uint32_t|Timer| Time, 1 to 86400 seconds|lecture/écriture|
|0xff01|0x00A1|161|t.uint32_t|Timer_countDown| Seconds remaining on timer|lecture|
|0xff01|0x0200|512|t.bitmap32|dev_status| 0x00000000 |lecture/rapport|
|0xff01|0xFFFD|65533|t.uint16_t|cluster_revision| |lecture/rapport|
| --- | --- | --- | --- | --- | --- | ---|
|0x0006|0x0000|0|t.Bool|OnOff|	1=on, 0=off|lecture/rapport|
| --- | --- | --- | --- | --- | --- | ---|
|0x0b04|0x050B|1291|t.uint16_t|Active_Power|watt/hr|lecture/rapport|
|0x0b04|0x0505|1285|t.uint16_t|rms_voltage|volt|lecture/rapport|
|0x0b04|0x0605|1541|t.uint16_t|AC_Power_Divisor|1|lecture|
|0x0b04|0x0604|1540|t.uint16_t|AC_Power_Multiplier|1|lecture|
|0x0b04|0x0605|1541|t.uint16_t|AC_Power_Divisor|1|lecture|
| --- | --- | --- | --- | --- | --- | ---|
|0x0702|0x0000|0|t.uint48_t|CurrentSummationDelivered|watt/hr|lecture/rapport|

### Calypso: 
    (RM3500ZB)  water tank controller

|Cluster|Attributs|Attribut decimal|Type de data|Fonction |Valeur|Accès|
| --- | --- | --- | --- | --- | --- | ---|
|0xff01|0x0001|1|t.Bool|Unknown|0, 1|lecture/écriture/rapport|
|0xff01|0x0002|2|t.enum8|keypadLockout|0 = unlocked, 1 = locked|lecture/écriture/rapport|
|0xff01|0x0003|3|t.uint16_t|firmware_number|378|lecture/rapport|
|0xff01|0x0004|4|t.CharacterString|firmware_version|378|lecture/rapport|
|0xff01|0x0010|16|t.int16s|unknown|400| |
|0xff01|0x0013|19|t.enum8|unknown|1,2,3,4,16,21|lecture/écriture|
|0xff01|0x0035|53|t.uint16_t|unknown|0,22,100|lecture/rapport|
|0xff01|0x0037|55|t.uint16_t|unknown|744, 1000|lecture/écriture/rapport|
|0xff01|0x0038|56|t.enum8|unknown|0, 2|lecture/rapport|
|0xff01|0x0060|96|t.uint16_t|ConnectedLoad|watt/hr|lecture|
|0xff01|0x0070|112|t.bitmap8|CurrentLoad|watt/hr|lecture/rapport|
|0xff01|0x0074|116|t.enum8|unknown|0,1,255|lecture/écriture/rapport|
|0xff01|0x0076|118|t.uint8_t|drConfigWaterTempMin|0=off, 45 to 55 celsius|lecture/écriture/rapport|
|0xff01|0x0077|119|t.uint8_t|drConfigWaterTempTime|2|lecture/écriture/rapport|
|0xff01|0x0078|120|t.uint16_t|drWTTimeOn|240|lecture/écriture/rapport|
|0xff01|0x0079|121|t.bitmap8|unknown| 0|report/read|
|0xff01|0x007A|122|t.uint16_t|unknown|0|lecture/écriture/rapport|
|0xff01|0x007B|123|t.uint16_t|unknown|288|lecture/écriture/rapport|
|0xff01|0x007C|124|t.int16s|min_measured_temp|water temp celsius*100|lecture/rapport|
|0xff01|0x007D|125|t.int16s|max_measured_temp|water temp celsius*100|lecture/rapport|
|0xff01|0x007E|126|t.enum8|water_temp_protection_type|0,1|lecture/écriture/rapport|
|0xff01|0c0080|128|t.uint32_t|unknown|0|lecture/rapport|
|0xff01|0x0090|144|t.uint32_t|CurrentSummationDelivered|kwh|lecture/rapport|
|0xff01|0x00A0|160|t.uint32_t|Timer| Time, 1 to 86400 seconds|lecture/écriture/rapport|
|0xff01|0x00A1|161|t.uint32_t|Timer_countDown| Seconds remaining on timer|lecture/rapport|
|0xff01|0x00B0|176|t.Bool|unknown|0,1|lecture/rapport|
|0xff01|0x0101|257|Array|unknown|Array(type=AnonymousLVList, |lecture/rapport|
|0xff01|0x012A|298|t.enum8|unknown|60|lecture/écriture/rapport|
|0xff01|0x012C|300|t.Array|unknown|Array(type=AnonymousLVList, |lecture/rapport|
|0xff01|0x0200|512|t.bitmap32|dev_status| ok=0x00000000, leak cable disconnected=0x00000040, temperature sensor disconnected=0x00000020|lecture/rapport|
|0xff01|0x0202|514|t.enum8|unknown|1|lecture/rapport|
|0xff01|0x0203|515|t.enum8|unknown|12|lecture/rapport|
|0xff01|0x0280|640|t.int16s|max_measured_value|5300, 10000|lecture/écriture/rapport|
|0xff01|0x0281|641|t.uint16_t|unknown|0|lecture/écriture/rapport|
|0xff01|0x0282|642|t.uint16_t|unknown|0|lecture/écriture/rapport|
|0xff01|0x0283|643|t.uint8_t|ColdLoadPickupStatus| 1, 2|lecture/rapport|
|0xff01|0x0284|644|t.uint16_t|coldLoadPickupRemainingTime|65535=off countdown| |
|0xff01|0xFFFD|65533|t.uint16_t|cluster_revision| |lecture|
| --- | --- | --- | --- | --- | --- | ---|
|0x0500|0x0002|2|t.uint16_t|ZoneStatus|48=no leak, 49=temp sensor disconnected, 50=leak sensor disconnected, 56=both sensor disconnected|lecture|
| --- | --- | --- | --- | --- | --- | ---|
|0x0006|0x0000|0|t.Bool|OnOff|1=on, 0=off|lecture/rapport|
| --- | --- | --- | --- | --- | --- | ---|
|0x0b04|0x050B|1291|t.uint16_t|Active_Power|watt/hr|lecture/rapport|
|0x0b04|0x0505|1285|t.uint16_t|rms_voltage|volt|lecture/rapport|
|0x0b04|0x0605|1541|t.uint16_t|AC_Power_Divisor|1|lecture|
|0x0b04|0x0604|1540|t.uint16_t|AC_Power_Multiplier|1|lecture|
| --- | --- | --- | --- | --- | --- | ---|
|0x0b05|0x011d|285|t.int8s|Rssi| value -45||lecture/rapport|
| --- | --- | --- | --- | --- | --- | ---|
|0x0402|0x0000|0|t.int16s|WaterTemperature| temp oC||lecture/rapport|
| --- | --- | --- | --- | --- | --- | ---|
|0x0702|0x0000|0|t.uint48_t|CurrentSummationDelivered|Watt/hr|lecture/rapport|

### Contrôleur multi-fonctions: 
    (MC3100ZB) 

|Endpoint|Cluster|Attributs|Attribut decimal|Type de data|Fonction |Valeur|Accès|
| --- | --- | --- | --- | --- | --- | --- | ---|
|1|0x0001|0x0020|32|t.uint8_t|Battery_Voltage| Volt*10|lecture/rapport|
|1|0x0001|0x003e|62|t.bitmap32|BatteryAlarmState| 0=no alarm, 1=alarm|lecture/rapport|
| --- | --- | --- | --- | --- | --- | --- | ---|
|1|0xff01|0x0070|112|t.bitmap8|current_load|0-24 Wh|lecture/rapport|
|1|0xff01|0x0074|116|t.enum8|Unknown|0,1,255=undefined|lecture/écriture/rapport|
|1|0xff01|0x00A0|160|t.uint32_t|Timer|Time, 1 to 10800 seconds|lecture/écriture|
|2|0xff01|0x00A0|160|t.uint32_t|Timer2|Time, 1 to 10800 seconds|lecture/écriture|
|1|0xff01|0x0200|512|t.bitmap32|dev_status|0|lecture/rapport|
|1|0xff01|0x02A0|672|t.uint32_t|input_on_delay|seconds, 0=off, 0 to 10800|lecture/écriture|
|1|0xff01|0x02A1|673|t.uint32_t|input_off_delay|seconds, 0=off, 0 to 10800|lecture/écriture|
|2|0xff01|0x02A0|672|t.uint32_t|input_on_delay|seconds, 0=off, 0 to 10800|lecture/écriture|
|2|0xff01|0x02A1|673|t.uint32_t|input_off_delay|seconds, 0=off, 0 to 10800|lecture/écriture|
|1|0xff01|0x00B0|175|t,Bool|Unknown|0,1|lecture/rapport|
|1|0xff01|0xFFFD|65533|t.uint16_t|cluster_revision| |report/read|
| --- | --- | --- | --- | --- | --- | --- | ---|
|1|0x0006|0x0000|0|t.Bool|OnOff|1=on, 0=off|lecture/rapport|
|2|0x0006|0x0000|0|t.Bool|OnOff2|1=on, 0=off|lecture/rapport|
| --- | --- | --- | --- | --- | --- | --- | ---|
|1|0x0402|0x0000|0|t.int16s|Measured value, indoor temperature|celsius*100|lecture/rapport|
|2|0x0402|0x0000|0|t.int16s|Measured value, outside temperature|celsius*100|lecture/rapport|
| --- | --- | --- | --- | --- | --- | --- | ---|
|1|0x0405|0x0000|0|t.uint16_t|measured value, relative humidity|%|lecture/rapport|
| --- | --- | --- | --- | --- | --- | --- | ---|
|1|0x0B05|0x011D|285|t.int8s|rssi|-45|lecture/rapport|
| --- | --- | --- | --- | --- | --- | --- | ---|
|1|0x000F|0x0055|85|t.Bool|present_value|true=1, false=0|lecture/écriture/rapport|
|2|0x000F|0x0055|85|t.Bool|present_value|true=1, false=0|lecture/écriture/rapport|
|1|0x000F|0x006F|111|t.bitmap8|status-flag|0x00=false, 0x01=true|lecture/rapport|
|2|0x000F|0x006F|111|t.bitmap8|status-flag|0x00=false, 0x01=true|lecture/rapport|

### Valves: 
    (VA4200WZ, VA4201WZ, VA4200ZB VA4201ZB, VA4220ZB, VA4221ZB)

|Cluster|Attributs|Attribut decimal|Type de data|Fonction |Valeur|Accès|
| --- | --- | --- | --- | --- | --- | ---|
|0x0001|0x0020|32|t.uint8_t|Battery_Voltage|Volt*10|lecture/rapport|
|0x0001|0x0021|33|t.uint8_t|Battery_percentage_remaining|%|lecture/rapport|
|0x0001|0x003e|62|t.bitmap32|BatteryAlarmState| 0=no alarm, 1=alarm, 15=no battery|lecture/rapport|
| --- | --- | --- | --- | --- | --- | ---|
|0xff01|0x0200|512|t.bitmap32|dev_status/alarm| 0x00000000|lecture/rapport|
| --- | --- | --- | --- | --- | --- | ---|
|0x0006|0x0000|0|t.Bool|OnOff|1=on, 0=off|lecture/rapport|
| --- | --- | --- | --- | --- | --- | ---|
|0x0402|0x0000|0|t.uint16_t|MeasuredValue, Temperature|celsius*100|lecture/rapport|
| --- | --- | --- | --- | --- | --- | ---|
|0x0702|0x0000|0|t.uint48_t|CurrentSummationDelivered|	L/h (see below)|lecture/rapport|
|0x0702|0x0200|512|t.bitmap8|status|0=off, 1=off/armed, 2=on|lecture|
|0x0702|0x0300|768|t.enum8|unit_of_measure| 7=L/h|lecture|
|0x0702|0x0306|774|t.bitmap8|metering_device_type|2  = Water Metering|lecture|

### Valves G2: 
    (VA4220ZB G2, VA4221ZB G2) with flow meter

|Cluster|Attributs|Attribut decimal|Type de data|Fonction |Valeur|Accès|
| --- | --- | --- | --- | --- | --- | ---|
|0x0000|0x0007|7|t.enum8|power_source|129,130=mains, 3=battery, 4=dc|lecture|
| --- | --- | --- | --- | --- | --- | ---|
|0x0001|0x0020|32|t.uint8_t|Battery_Voltage|Volt*10|lecture/rapport|
|0x0001|0x0021|33|t.uint8_t|Battery_percentage_remaining|%|lecture/rapport|
|0x0001|0x003e|62|t.bitmap32|BatteryAlarmState| 0=no alarm, 1=alarm, 15=no battery|lecture/rapport|
| --- | --- | --- | --- | --- | --- | ---|
|0x0008|0x0000|0|t.uint8_t|Current_level|From 0 to 254|lecture/rapport|
|0x0008|0x0011|17|t.uint8_t|On_level|0=off, 1 to 255 valve opening value limit|lecture/écriture|
| --- | --- | --- | --- | --- | --- | ---|
|0xff01|0x0101|257|Array|unknown|Array(type=AnonymousLVList, value=[0, 3, 3, 2])|lecture|
|0xff01|0x0200|512|t.bitmap32|dev_status| 0x00000000|lecture/rapport|
|0xff01|0x0230|560|t.enum8|alarm_flow_threshold|0=off,1=on|lecture/écriture|
|0xff01|0x0231|561|t.enum8|alarm_options|0=nothing,1=alarm,2=close,3=close and alarm,4=no flowmeter|lecture|
|0xff01|0x0240|576|Array|flow_meter_config|12 elements (uint8)|lecture/écriture|
| | | | | |no flow meter = Array(type=AnonymousLVList, value=[0, 0, 0, 0, 0, 0, 0, 0, 1, 0, 0, 0]) | |
| | | | | |FS4220 = Array(type=AnonymousLVList, value=[194, 17, 0, 0, 136, 119, 0, 0, 1, 0, 0, 0]) | |
| | | | | |FS4221 = Array(type=AnonymousLVList, value=[159, 38, 0, 0, 76, 85, 1, 0, 1, 0, 0, 0]) | |
| | | | | |FS4222 = Array(type=AnonymousLVList, value=[1, 0, 0, 0, 0, 0, 0, 0, 1, 0, 0, 0]) | |
|0xff01|0x0241|577|t.uint32_t|alarm_disable_countdown|0 = off, 1 to 86400 seconds (up to 24 hrs)|lecture/écriture|
|0xff01|0x0250|592|t.uint32_t|power_source|0x0001d4c0 (120000)= DC power, 0x00000001 (1)=ACUPS, 0x00000000 (0)=Battery|lecture/écriture|
|0xff01|0x0251|593|t.uint32_t|emergency_power_source|0x0000003c (60)=battery + ACUPS, 0x00000001=ACUPS, 0x00000000=battery|lecture/écriture|
|0xff01|0x0252|594|t.uint32_t|abnormal_flow_duration|seconds ,900 (15 min) to 86400 (24hr)|lecture/écriture|
|0xff01|0x0253|595|t.bitmap16|abnormal_flow_action|0x0000= do nothing, 0x0001=send alert, 0x0003= close and send alert|lecture/écriture|
| --- | --- | --- | --- | --- | --- | ---|
|0x0006|0x0000|0|t.Bool|OnOff|1=on, 0=off|lecture/rapport|
| --- | --- | --- | --- | --- | --- | ---|
|0x0402|0x0000|0|t.uint16_t|MeasuredValue, Temperature|celsius|lecture/rapport|
| --- | --- | --- | --- | --- | --- | ---|
|0x0404|0x0000|0|t.uint16_t|MeasuredValue, flowrate|L/hr|lecture/rapport|
|0x0404|0x0001|1|t.uint16_t|min_measured_value|0|lecture|
|0x0404|0x0002|2|t.uint16_t|max_measured_value|?|lecture|
|0x0404|0x0003|3|t.uint16_t|tolerance|?|lecture|
| --- | --- | --- | --- | --- | --- | ---|
|0x0500|0x0000|0|t.enum8|zone_state|1=enrolled, 0=not enrolled|lecture|
|0x0500|0x0002|2|t.bitmap16|zone_status|48=ok, 50=flow meter disconnected, 56=low battery, 58=flow and low batt|lecture|
| --- | --- | --- | --- | --- | --- | ---|
|0x0702|0x0000|0|t.uint48_t|flowVolumeDelivered|L/h|report/read|
|0x0702|0x0200|512|t.bitmap8|status|0=off, 1=off/armed, 2=on|lecture|
|0x0702|0x0300|768|t.enum8|unit_of_measure|7=L/h|lecture|
|0x0702|0x0301|769|t.uint24_t|multiplier|1|lecture|
|0x0702|0x0302|770|t.uint24_t|divisor|1000|lecture|
|0x0702|0x0306|774|t.bitmap8|metering_device_type|2 = Water Metering|lecture|
|0x0702|0x0400|1024|t.int24s|instantaneous_demand|0|report/read|

### Capteurs de fuite: 
    (WL4200, WL4200S, WL4200C)

|Cluster|Attributs|Attribut decimal|Type de data|Fonction |Valeur|Accès|
| --- | --- | --- | --- | --- | --- | ---|
|0xff01|0x0003|3|t.uint16_t|firmware_number| |lecture|
|0xff01|0x0004|4|t.CharacterString|firmware_version| |lecture|
|0xff01|0x0030|48|t.uint8_t|unknown|0|lecture/écriture|
|0xff01|0x0031|49|t.uint16_t|unknown|696, 774, 1000|lecture/écriture|
|0xff01|0x0032|50|t.int16s|min_temperature_limit|300, celsius*100|lecture/écriture|
|0xff01|0x0033|51|t.int16s|max_temperature_limit|5000, celsius*100|lecture/écriture|
|0xff01|0x0034|52|t.bitmap8|device_status|0|lecture/rapport|
|0xff01|0x0035|53|t.uint16_t|sensor_status|24-29=unknown, 31-35 = probe disconnected, 71-78= ok, 79=min temp alert, 81=max temp alert,133=unknown alert|lecture|
|0xff01|0x0036|54|t.uint16_t|battery_type|7|lecture/écriture/rapport|
|0xff01|0x0080|128|t.uint32_t|unknown|16973824|lecture/rapport|
|0xff01|0xfffd|65533|t.uint16_t|cluster_revision|1|lecture|
| --- | --- | --- | --- | --- | --- | ---|
|0x0001|0x0020|32|t.uint8_t|Battery_voltage|voltage * 10|lecture/rapport|
| --- | --- | --- | --- | --- | --- | ---|
|0x0402|0x0000|0|t.uint16_t|MeasuredValue, Temperature|celsius * 100|lecture/rapport|
| --- | --- | --- | --- | --- | --- | ---|
|0x0500|0x0002|2|t.bitmap16|zone_status|48=ok, 49=Leak_detected, 50=Probe_disconected, 51=leak_and_probe, 56=Low_battery, 58=Connector_low_bat|lecture/rapport|
|0x0500|0x0030|48|t.uint16_t|leak_alarm| 0=no leak, 1=leak|lecture|

### Capteurs de fuite (nouveau): 
    (WL4210)

|Cluster|Attributs|Attribut decimal|Type de data|Fonction |Valeur|Accès|
| --- | --- | --- | --- | --- | --- | ---|
|0xff01|0x0003|3|t.uint16_t|firmware_number| |lecture/rapport|
|0xff01|0x0004|4|t.CharacterString|firmware_version| |lecture/rapport|
|0xff01|0x0030|48|t.uint8_t|unknown|0|lecture/écriture/rapport|
|0xff01|0x0031|49|t.uint16_t|unknown|696, 774, 1000|lecture/écriture/rapport|
|0xff01|0x0032|50|t.int16s|min_temperature_limit|300, celsius*100|lecture/écriture|
|0xff01|0x0033|51|t.int16s|max_temperature_limit|5000, celsius*100|lecture/écriture|
|0xff01|0x0034|52|t.bitmap8|device_status|0|lecture/rapport|
|0xff01|0x0035|53|t.uint16_t|sensor_status|14= No_sensor, 24-29=unknown, 31-35 = probe disconnected, 71-78= ok, 79=min temp alert, 81=max temp alert,133=unknown alert|lecture/rapport|
|0xff01|0x0036|54|t.uint16_t|battery_type|7=lithium|lecture/écriture/rapport|
|0xff01|0x0037|55|t.uint16_t|unknown|1000|lecture/écriture/rapport|
|0xff01|0x0038|56|t.enum8|probe_connected|0=disconnected, 1=connected|lecture/rapport|
|0xff01|0x0039|57|t.enum8|probe_type|0=internal, 1=external_probe, 2=cable_probe|lecture/écriture/rapport|
|0xff01|0x0080|128|t.uint32_t|unknown|16973824|lecture/rapport|
|0xff01|0x0200|512|t.bitmap32|dev_status|0x00000000=ok|lecture/rapport|
|0xff01|0x020A|522|t.uint32_t|unknown|0|lecture/rapport|
|0xff01|0xfffd|65533|t.uint16_t|cluster_revision|1|lecture|
| --- | --- | --- | --- | --- | --- | ---|
|0x0001|0x0020|32|t.uint8_t|Battery_voltage|voltage * 10|lecture/rapport|
| --- | --- | --- | --- | --- | --- | ---|
|0x0402|0x0000|0|t.uint16_t|MeasuredValue, Temperature|celsius * 100|lecture/rapport|
|0x0402|0x0001|1|int16s|min_measured_value|celsius * 100|lecture/rapport|
|0x0402|0x0002|2|int16s|max_measured_value|celsius * 100|lecture/rapport|
| --- | --- | --- | --- | --- | --- | ---|
|0x0500|0x0002|2|t.bitmap16|zone_status|48=ok, 49=Leak_detected, 50=Probe_disconected, 51=leak_and_probe, 56=Low_battery, 58=Connector_low_bat|lecture/rapport|
|0x0500|0x0030|48|t.uint16_t|leak_alarm| 0=no leak, 1=leak|lecture|

### Surveillance niveau de réservoir: 
    (LM4110-ZB) 

|Cluster|Attributs|Attribut decimal|Type de data|Fonction |Valeur|Accès|
| --- | --- | --- | --- | --- | --- | ---|
|0x0001|0x0020|32|t.uint8_t|battery voltage|54, volt*10|lecture/rapport|
|0x0001|0x0021|33|t.uint8_t|remaining battery percentage|%|lecture/rapport|
|0x0001|0x003e|62|t.bitmap32|battery_alarm_state|0=ok, 1=weak battery|lecture/rapport|
| --- | --- | --- | --- | --- | --- | ---|
|0x0402|0x0000|0|t.int16s|MeasuredValue, device Temperature|celsius * 100|lecture/rapport|
| --- | --- | --- | --- | --- | --- | ---|
|0x000c|0x0055|85|t.uint16_t|Present value, angle| angle of the gauge needle in degree|lecture/rapport|
| --- | --- | --- | --- | --- | --- | ---|
|0xff01|0x0003|3|t.uint16_t|firmware_number| |lecture|
|0xff01|0x0004|4|t.CharacterString|firmware_version| |lecture|
|0xff01|0x0030|48|t.uint8_t|Unknown|60|report/read/write|
|0xff01|0x0080|128|t.uint32_t|Unknown|0|lecture/rapport|
|0xff01|0x0200|512|t.bitmap32|dev_status| 0x00000000| lecture/rapport|
|0xff01|0xfffd|65533|t.uint16_t|cluster_revision| |report/read|

Le niveau de propane est indiqué par l'angle de l'aiguille de la jauge (cluster 0x000c, attribut 0x0055). Il n'existe pas de valeur 
exprimée en pourcentage. Dans NeviWeb, cette valeur est calculée en fonction du type de jauge (5-95 ou 10-80). Si vous souhaitez configurer 
une alarme à 20 % de la capacité du réservoir, la valeur cible pour l'angle est 182, que la jauge soit de type 5-95 ou 10-80. Pour une 
valeur de 30 %, l'angle est de 221 pour une jauge 5-95, et de 216 pour une jauge 10-80. 

### Rapport des appareils:

Le mécanisme de « reporting » (rapport d'état) permet à un appareil de signaler tout changement survenant au niveau de certains attributs 
de cluster. Cette opération est effectuée automatiquement par ZHA-V2. Si elle ne fonctionne pas — c'est-à-dire si aucun rapport n'est transmis —, 
il est possible que la liaison (« binding ») entre votre appareil et votre passerelle Zigbee ait échoué. Dans ce cas, vous devrez intervenir 
manuellement. Pour ce faire, installez ZHA Toolkit (https://github.com/mdeweerd/zha-toolkit) en version **v0.8.31** ou supérieure, 
puis suivez l'exemple ci-dessous :

Voici les groupes/attributs définis pour la génération de rapports dans Neviweb. Ne dépassez jamais la valeur 65535 pour les durées minimale et 
maximale (« min time » et « max time ») ; le protocole ZHA utilise un entier 16 bits non signé (uint16) pour les stocker limitant la valeur 
maximale à 65535.

- Thermostat:

|Data|Cluster|Attribut|format|Délais minimum|délais maximum|changement minimale|
| --- | --- | --- | --- | --- |---| --- |
|Occupancy|0x0003|0x0400|0x10|1|65000|1| 
|local temperature|0x0201|0x0000|0x29|19|300|25| 
|heating demand|0x0201|0x0008|0x0020|11|301|10| 
|occupied heating setpoint|0x0201|0x0012|0x0029|8|302|40| 
|report gfci status|0xFF01|0x0115|0x30|10|3600|1|
|floor limit status|0xFF01|0x010C|0x30|10|3600|1| 

- Éclairage et variateur:

|Data|Cluster|Attribut|format|Délais minimum|délais maximum|changement minimale|
| --- | --- | --- | --- | --- | --- | --- |
|onOff|0x0006|0x0000|0x10|0|599|null|
|CurrentLevel|0x0008|0x0000|0x20|3|602|0x01|
|double click|0xff01|0x0054|0x10|0|0|1|

- contrôleur de charge RM3250ZB:

|Data|Cluster|Attribut|format|Délais minimum|délais maximum|changement minimale|
| --- | --- | --- | --- | --- | --- | --- |
|onOff|0x0006|0x0000|0x10|0|600|null|
|ActivePower|0x0B04|0x050B|0x29|60|599|0x64|
|Energy reading |0x0702|0x0000|0x29|59|1799|int|

- Valve:

|Data|Cluster|Attribut|format|Délais minimum|délais maximum|changement minimale|
| --- | --- | --- | --- | --- | --- | --- |
|Battery %|(0x0001|0x0020|0x20|60|3600|1|
|on/off|0x0006|0x0000|0x10|0|600|null|
|Flowrate|0x0404|0x0000|T.uint16_t|30|600|flow change|
|water volume|0x0702|0x0000|t.uint48_t|59|1799|volume change|

- Capteurs de fuite:

|Data|Cluster|Attribut|format|Délais minimum|délais maximum|changement minimale|
| --- | --- | --- | --- | --- | --- | --- |
|battery percentage|0x0001|0x0021|0x20|30|43200|1| 
|temperature min|0x0402|0x0000|0x29|30|3600|300|  
|battery Alarm State|0x0001|0x003E|0x1b|30|3600|1|

- Surveillance de réservoir LM4110-ZB:

|Data|Cluster|Attribut|format|Délais minimum|délais maximum|changement minimale|Note|
| --- | --- | --- | --- | --- | --- | --- | ---|
|status|0x0001|0x003e|0x1b|60|43688|1| 
|remaining battery percentage|0x0001|0x0021|0x20|0|65535|1|
|battery voltage|0x0001|0x0020|0x20|60|43646|1|
|battery alarm|0x003E|0x1B|60|43688|1|
|present value, angle|0x000c|0x0055|0x39|5|3666|1|Value of -2 = probe disconnected
|device temperature|0x0402|0x0000|0x29|60|3678|1|(only if temperature goes below 5oC)

- Calypso RM3500ZB:

|Data|Cluster|Attribut|format|Délais minimum|délais maximum|changement minimale|Note|
| --- | --- | --- | --- | --- | --- | --- | ---|
|water temperature|0x0402|0x0000|0x29|30|580|100|
|Water leak sensor state|0x0500|0x0002|0x19|0|
|Heater On/off|0x0006|0x0000|0x10|0|600|null|
|ActivePower|0x0B04|0x050B|0x29|30|600|0x64|
|Energy reading|0x0702|0x0000|0x29|299|1799|int|
|Safety water temp reporting|0xFF01|0x0076|DataType.UINT8|0|86400|null|

- TH1134ZB-HC

|Data|Cluster|Attribut|format|Délais minimum|délais maximum|changement minimale|Note|
| --- | --- | --- | --- | --- | --- | --- | ---|
|OccupiedHeatingSetpoint|0x0201|0x0012| |10|21726| |null|
|OccupiedCoolingSetpoint|0x0201|0x0011| |10|22035| |null|
|PiHeatingDemand|0x0201|0x0008| |10|3976| |null|
|SystemMode|0x0201|0x001C| |5|1800| |null|
|LocalTemperature|0x0201|0x0000| |0|65535| |null|
|fan mode|0x0202|0x0000| |5|0| |null|
|ReportLocalTemperature|0xff01|0x012D| |10|4055| |null|
| |0xff01|0x0262| |5|0| |null|
| |0xff01|0x0263| |5|0| |null|
|current_load|0xff01|0x0070| |10|43268| |null|
|status|0xff01|0x0200| |10|0| |null|
|hc_model_mac_addr|0xff01|0x0267| |5|64800| |null|
| |0xff01|0x013B| |0|65535| |null|

### Configuration du débitmètre:

# Configuration du modèle de débitmètre pour votre valve VA422xZB de 2e génération:

La configuration du débitmètre s'effectue désormais directement sur la page de l'appareil, via un menu de sélection. Il vous suffit d'indiquer 
quel débitmètre est raccordé à votre vanne pour qu'il soit configuré automatiquement.

Modèles disponibles:
- FS4220, débitmètre 3/4 pouce
- FS4221, débitmètre 1 pouce
- FS4222, nouveau modèle à venir prochainement
- Pas de débitmètre

### Lumières appuis double ou long: 

Les interrupteurs (SW2500ZB) et variateurs (DM2500ZB et DM2550ZB) de Sinopé prennent en charge les clics simples, doubles et longs ; toutefois, 
pour que l'action soit déclenchée dans ZHA, il est nécessaire d'activer le rapport d'état (« device reporting ») sur l'attribut 0x0054 du 
cluster 0xff01. Cette opération est effectuée automatiquement par ZHA-V2 :

L'action effectuée sur l'interrupteur d'éclairage et le variateur est définie dans le cluster :
|Description|Attribut|Valeur reçue|
| --- | --- | --- |
|Appui simple vers le haut|0x0054|2|
|Appui simple vers le bas|0x0054|18|
|Appui double vers le haut|0x0054|4|
|Appui double vers le bas|0x0054|20|
|Appui long vers le haut|0x0054|3|
|Appui long vers le bas|0x0054|19|

### Exemple d’automatisation : (sera mis à jour avec les capteurs d’attributs ZHA-V2)
```
alias: Allumer la lampe de bureau par une double pression sur l'interrupteur
description: ""
triggers:
  - trigger: event
    event_type: zha_event
    event_data:
      device_ieee: 50:0b:91:40:00:03:db:c2
      cluster_id: 65281
      args:
        attribute_id: 84
        attribute_name: action_report
        value: 4
condition: []
actions:
  action:
    - type: toggle
      device_id: 8b11765575b04f899d9867165fa16069
      entity_id: light.interrupteur_lumiere_bureau_light_2
      domain: light
mode: single
```
Pour les automatisations, vous aurez accès à ces événements dans l’interface utilisateur, dans le cadre des déclencheurs liés aux appareils.:
- "Turn on" pressed
- "Turn off" pressed
- "Turn on" double clicked
- "Turn off" double clicked
- "Turn on" continuously pressed
- "Turn off" continuously pressed

### Rapport de niveau LM4110ZB:

Ce capteur est un appareil qui fonctionne en mode « sommeil ». Cela signifie qu'il reste en veille et ne se réveille qu'à des intervalles 
précis pour transmettre son état. Lorsqu'il est en veille, il est impossible de le joindre ; aucune commande ne peut lui être envoyée 
tant qu'il n'est pas réveillé. La configuration des rapports de l'appareil s'effectue via ZHA-V2. Si cette opération échoue, vous devrez 
installer le composant ZHA-TOOLKIT, qui vous permettra d'effectuer toutes les manipulations nécessaires à la configuration de l'appareil.

Les étapes pour configurer votre capteur LM4110-ZB sont les suivantes :

### configurer le reporting:

```
service: zha_toolkit.execute
data:
  ieee: «your LM4110 ieee »
  command: conf_report
  endpoint: 1
  cluster: 0x000c
  attribute: 0x0055
  min_interval: 5
  max_interval: 3757
  reportable_change: 1
  tries: 100
  event_done: zha_done
```

Consultez votre journal jusqu’à ce que vous obteniez :

'success': True, 'result_conf': [[ConfigureReportingResponseRecord(status=0)]]

zha-toolkit soumettra la commande jusqu’à atteindre 100 tentatives ou jusqu’à la survenue de l’événement zha_done.

### Lier les rapport :

Une fois cette étape correctement effectuée, vous devez associer votre LM410ZB à votre passerelle Zigbee afin que le rapport soit 
transmis au bon endroit :

```
service: zha_toolkit.bind_ieee
data:
  ieee: «your LM4110 ieee »
  command_data: «your zigbee gateway ieee »
  cluster: 0x000c
  endpoint: 1
  dst_endpoint: 1
  tries: 100
  event_done: zha_done
```

Le service `zha_toolkit.execute` peut être remplacé par `zha_toolkit.conf_report`. Dans ce cas, supprimez la ligne 
« command: conf_report ». L'essentiel est de réessayer à plusieurs reprises afin de saisir le moment où le LM4110 est actif (réveillé).

### Mettre en place une automatisation pour capturer les rapports sur les angles:

Pour obtenir la valeur de l’angle, vous pouvez essayer cette méthode :

```
- platform: sql
  db_url: sqlite:////config/zigbee.db
  scan_interval: 10
  queries:
    - name: current_angle
      query: "SELECT value FROM attributes_cache_v7 where ieee = 'your LM4110 ieee' and cluster = 12 and attrid = 85"
      column: "value"
```

ou bien vous pouvez utiliser cette méthode si vous ne souhaitez pas configurer la plateforme SQL :

```
service: zha_toolkit.execute
data:
  command: attr_read
  ieee: «your LM4110 ieee »
  cluster: 0x000c
  attribute: 0x0055
  state_id: sensor.current_angle
  allow_create: True
  tries: 100
```

Cette automatisation créera le capteur `sensor.current_angle`, ou tout autre nom de votre choix.

```
- id: '1692841759194'
  alias: Lecture niveau propane
  description: Lecture du niveau de réservoir à chaque heure
  triggers:
    - trigger: time_pattern
      hours: "/1"
  condition: []
  actions:
    action:
      - service: zha_toolkit.execute
        data:
          command: attr_read
          ieee: "«your LM4110 ieee »"
          cluster: 12
          attribute: 85
          state_id: sensor.current_angle
          allow_create: true
          tries: 100
  mode: single
```

### Effectuez le calcul pour convertir l'angle en pourcentage de réservoir.:
Il existe deux types d’indicateurs de réservoir : avec une échelle de 10 à 80 (R3D 10-80) ou avec une échelle de 5 à 95 (R3D 5-95). 
Le calcul diffère pour chacun d’eux.

- Commencez par définir le type de jauge et le décalage de valeur. Pour ce faire, vous devez créer des entités `input_number` et `input_text`
  afin de configurer ces valeurs dans le fichier **configuration.yaml**.
```
input_number:
  gauge_offset:
    name: "gauge offset"
    initial: 2
    min: 1
    max: 4
    step: 1
```

```
input_text:
  tank_gauge:
    name: "tank gauge"
    initial: "10-80" # or "5-95"
```
- Calcule le pourcentage de remplissage d’un réservoir de propane en fonction de la valeur renvoyée par un appareil Sinopé (pour une jauge
  R3D 10-80 ou une jauge R3D 5-95)
```
template:
  - triggers:
      - trigger: time_pattern
        hours: "/5"
  - sensor:
      - name: "Tank remaining level"
        unit_of_measurement: "%"
        unique_id: sensor.tank_remaining_level
        icon: mdi:propane-tank
        state_class: measurement
        state: >
          {% set gauge = states('input_text.tank_gauge') %} # must match the above input_text name
          {% set angle = states('sensor.current_angle') | float %}
          {% set offset = states('input_number.gauge_offset') | float %} # must match the above input_number name
          {% if (gauge == "10-80") %}
            {% set x_min = 110 | float %}
            {% set x_max = 406 | float %}
            {% set delta = 46 | float %}
            {% set low = 10 | float %}
            {% set high = 80 | float %}
          {% else %}
            {% set x_min = 120 | float %}
            {% set x_max = 415 | float %}
            {% set delta = 56 | float %} #could be 55 or 56, change value if % level is not accurate
            {% set low = 5 | float %}
            {% set high = 95 | float %}
          {% endif %}

          {% if ((delta <= angle) and (70 >= angle)) %}
            {{ (((delta-x_min)/(x_max-x_min)*(high-low))+low+offset) | round(0) }}
          {% elif ((0 <= angle) and (delta > angle)) %}
            {{ (((angle)+360-x_min)/(x_max-x_min)*(high-low)+low+offset) | round(0) }}
          {% else %}
            {{ (((angle)-x_min)/(x_max-x_min)*(high-low)+low+offset) | round(0) }}
          {% endif %}
```

### Exemples d’automatisation:

Dans ZHA-V2, les automatisations sont bien plus simples. Il n’est plus nécessaire de recourir à l’identifiant IEEE des appareils, 
ni aux clusters ou attributs. Cette section présente divers exemples d’automatisations accessibles via des « blueprints » (modèles) 
que vous pouvez utiliser dans HA.

Les modèles (blueprints) se trouvent dans le sous-répertoire `automation/blueprints`. Vous devez les copier dans le répertoire 
`config/blueprints/automation/sinope-zha` de votre installation HA. Si ce répertoire n'existe pas, créez-le simplement. Ensuite, 
tous les modèles d'automatisation seront accessibles via Paramètres > Automatisations et scènes > onglet « Modèles » (Blueprints). 
Suivez les instructions pour créer vos automatisations.

Les automatisations sont disponibles ici : (Elles seront prochainement révisées afin de fonctionner avec des entités dotées d’attributs)
![blueprints](automation/blueprints)

- envoyer_la_température_extérieure: ![send_outdor_temperature](automation/blueprints/outdoor_temperature/README.md)
  - Celsius: ![send temperature Celsius](automation/blueprints/outdoor_temperature/send_outdoor_temperature.yaml)
  - Fahrenheit: ![send temperature Fahrenheit](automation/blueprints/outdoor_temperature/send_outdoor_Fahrenheit_temperature.yaml)

Vous pouvez utiliser 0xff01 ou 65281 dans vos automatisations. Il est possible de transmettre la température à intervalles réguliers 
ou lors d'un changement de la température extérieure. Veillez à ne pas dépasser 60 minutes, faute de quoi l'affichage du thermostat 
reviendra à la valeur de consigne. Vous pouvez modifier ce délai via l'attribut outdoor_temp_timeout (0x0011).

  - Réglage du capteur de température extérieure:

Vous pouvez utiliser n’importe quelle source de température, locale ou distante.
```
  - platform: template
    sensor:
      - name: "local_temp"
        unit_of_measurement: '°C'
        device_class: temperature
        state_class: measurement
        state: "{{ state_attr('weather.openweathermap', 'temperature') }}"
```

- Envoi de l'heure à vos thermostats. Cette opération est désormais effectuée automatiquement par ZHA.
- Configurez le thermostat de manière à ce que la petite icône « Eco » clignote pendant les périodes de pointe. Pour arrêter le clignotement
  de cette icône, créez un autre automatisme avec la valeur -128 à la fin de la période de pointe. ![send_outdor_temperature](automation/blueprints/show_dr_logo/README.md)
  - ![show dr logo](automation/blueprints/show_dr_logo/show_dr_logo.yaml)
  - ![Hide dr logo](automation/blueprints/show_dr_logo/stop_dr_logo.yaml)
- Envoyez les codes d'icônes météo au thermostat TH1134ZB-HC en utilisant les codes de conditions d'OpenWeatherMap (voir ![icônes](www)).
  Vous pouvez également récupérer le numéro de l'icône depuis Neviweb130, qui le tire lui-même de Neviweb.
  - Dans ce cas, vous devez configurer deux automatisations, car les codes correspondant aux conditions météorologiques sont identiques
    pour la journée et la nuit, alors que les icônes affichées sur le thermostat sont différentes.
    - ![show day time icons](automation/blueprints/update_icon/update_icon_openweathermap_day.yaml)
    - ![show night time icons](automation/blueprints/update_icon/update_icon_openweathermap_night.yaml)
- Envoyez les codes des icônes météo au thermostat TH1134ZB-HC en utilisant les codes des conditions météorologiques d’Environnement Canada :
  - Dans ce cas, il ne vous faut qu’une seule automatisation :
    - ![show icons](automation/blueprints/update_icon/update_icon_env_canada.yaml)  

### Réinitialisation matérielle de l’appareil:
- Thermostats:

    - Augmentez la température jusqu'à ce que l'affichage change.
    - Appuyez sur les deux boutons jusqu'à ce que « CLR » apparaisse à l'écran.
    - Appuyez une fois sur le bouton supérieur pour faire apparaître « YES » à l'écran.
    - Appuyez simultanément sur les deux boutons, puis relâchez-les immédiatement. « DONE » devrait s'afficher à l'écran.
    - Le thermostat redémarrera avec ses paramètres d'usine.
