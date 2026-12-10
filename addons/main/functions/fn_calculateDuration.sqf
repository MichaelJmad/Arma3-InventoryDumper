#include "..\script_component.hpp"

/*
    Author: MichaelJMAD
    Name: ivn_dumper_fnc_calculateDuration
    Description:
        Calculates dynamic, scaled duration for dumping, collecting, and transferring operations.
        Respects scaling toggles, per-target time multipliers, and maximum duration caps.
    Params:
        0: STRING - Action type ("dump", "collect", "transfer")
        1: OBJECT - Target destination container or entity
        2: ARRAY  - Array of source objects (used in collect or radius calculations)
    Returns:
        NUMBER - Calculated duration in seconds
*/

params [["_actionType", "dump"], ["_target", objNull], ["_sources", []]];

private _maxCap = missionNamespace getVariable [QGVAR(maxDuration), 30.0];

if (_actionType == "dump") exitWith {
    private _scalingEnabled = missionNamespace getVariable [QGVAR(enableDumpScaling), true];
    if (!_scalingEnabled) exitWith {
        private _fixed = missionNamespace getVariable [QGVAR(dumpDuration), 3.0];
        (_fixed min _maxCap max 0.0)
    };

    private _calc = 3.0;
    if (!isNull _target) then {
        if (_target isKindOf "Man") then {
            _calc = missionNamespace getVariable [QGVAR(timeBody), 1.5];
        } else {
            _calc = missionNamespace getVariable [QGVAR(timeVehicle), 3.0];
        };
    };

    (_calc min _maxCap max 0.5)
};

if (_actionType == "collect" || {_actionType == "vacuum"}) exitWith {
    private _scalingEnabled = missionNamespace getVariable [QGVAR(enableCollectScaling), true];
    if (!_scalingEnabled) exitWith {
        (3.0 min _maxCap max 0.0)
    };

    if (count _sources == 0) exitWith { 2.0 };

    private _tGround = missionNamespace getVariable [QGVAR(timeGround), 0.5];
    private _tBody = missionNamespace getVariable [QGVAR(timeBody), 1.5];
    private _tVeh = missionNamespace getVariable [QGVAR(timeVehicle), 3.0];

    private _cntGround = { _x isKindOf "GroundWeaponHolder" || _x isKindOf "WeaponHolderSimulated" } count _sources;
    private _cntBody = { _x isKindOf "Man" } count _sources;
    private _cntVeh = (count _sources) - _cntGround - _cntBody;

    private _total = (_cntGround * _tGround) + (_cntBody * _tBody) + (_cntVeh * _tVeh);
    (_total min _maxCap max 1.0)
};

if (_actionType == "transfer") exitWith {
    private _calc = 3.0;
    if (!isNull _target) then {
        private _cargoCount = count (itemCargo _target) + count (magazineCargo _target) + count (weaponCargo _target);
        _calc = 2.0 + (_cargoCount * 0.1);
    };
    (_calc min _maxCap max 1.0)
};

3.0
