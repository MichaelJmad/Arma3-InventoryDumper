#include "..\script_component.hpp"

/*
    Author: MichaelJMAD
    Name: ivn_dumper_fnc_getContainerCapacity
    Description:
        Universal capacity resolver and multiplier synchronizer for vehicles, containers, and crates.
        Preserves each container's original runtime base maxLoad (honoring mission/Antistasi setMaxLoad)
        so repeated operations never double-multiply capacity, and synchronizes setMaxLoad so Arma 3's
        inventory UI weight bar accurately reflects the active Capacity Multiplier setting.
    Params:
        0: OBJECT - Destination container or vehicle
    Returns:
        ARRAY - [_curLoad, _effMax, _origBaseMax]
*/

params [["_dest", objNull]];

if (isNull _dest) exitWith { [0, 0, 0] };

private _capacityOverride = missionNamespace getVariable [QGVAR(enableCapacityOverride), true];
private _capacityMultiplier = (missionNamespace getVariable [QGVAR(capacityMultiplier), 2.0]) max 1.0;

// Capture and persist the container's true un-multiplied base capacity once per object
private _origBase = _dest getVariable [QGVAR(origBaseMax), -1];
if (_origBase <= 0) then {
    // Query runtime maxLoad FIRST to honor mission/Antistasi/Zeus setMaxLoad adjustments
    _origBase = maxLoad _dest;
    if (_origBase <= 0) then {
        _origBase = getNumber (configFile >> "CfgVehicles" >> typeOf _dest >> "maximumLoad");
    };
    if (_origBase <= 0) then { _origBase = 2000; };
    _dest setVariable [QGVAR(origBaseMax), _origBase, true];
};

// Synchronize engine maxLoad with CBA Capacity Multiplier setting so inventory UI bar matches
private _effMax = _origBase;
if (_capacityOverride) then {
    _effMax = round (_origBase * _capacityMultiplier);
    if (abs ((maxLoad _dest) - _effMax) > 1) then {
        _dest setMaxLoad _effMax;
    };
} else {
    if ((maxLoad _dest) > (_origBase + 1)) then {
        _dest setMaxLoad _origBase;
    };
};

// Read authoritative engine current load
private _curLoad = loadAbs _dest;
if (_curLoad < 0) then {
    _curLoad = (load _dest) * _effMax;
};

[_curLoad, _effMax, _origBase]
