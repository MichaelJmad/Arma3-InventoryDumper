#include "..\script_component.hpp"

/*
    Author: MichaelJMAD
    Name: ivn_dumper_fnc_canDump
    Description:
        Evaluates whether a target object is valid for ground dumping.
        Strictly enforces dead status for Man entities.
        Checks master toggle ivn_dumper_enableDump and container lock status.
    Params:
        0: OBJECT - Player unit
        1: OBJECT - Target container or casualty
    Returns:
        BOOL - True if permissible, false otherwise
*/

params [["_arg1", objNull], ["_arg2", objNull]];

// Master Module Toggle
if (!(missionNamespace getVariable [QGVAR(enableDump), true])) exitWith { false };

private _player = player;
private _target = objNull;

if (_arg1 isEqualType []) then {
    _arg1 params [["_p", player], ["_t", objNull]];
    _player = _p;
    _target = _t;
} else {
    if (!isNull _arg2) then {
        _player = _arg1;
        _target = _arg2;
    } else {
        _player = player;
        _target = _arg1;
    };
};

if (!(_player isEqualType objNull) || {!(_target isEqualType objNull)}) exitWith { false };
if (isNull _player || {isNull _target}) exitWith { false };

private _interactionMode = missionNamespace getVariable [QGVAR(interactionType), 0];
if (_interactionMode == 5) exitWith { false };

if (_target isKindOf "GroundWeaponHolder" || {_target isKindOf "WeaponHolderSimulated"}) exitWith { false };

private _isInside = (vehicle _player == _target);
if (!_isInside && {_player distance _target > 12}) exitWith { false };

if (_target isKindOf "Man") exitWith {
    !alive _target
};

private _isValidContainer = (
    _target isKindOf "LandVehicle" || 
    _target isKindOf "Car" || 
    _target isKindOf "Tank" || 
    _target isKindOf "Air" || 
    _target isKindOf "Ship" || 
    _target isKindOf "ReammoBox_F" || 
    _target isKindOf "Container_Base_F" || 
    _target isKindOf "Supply_Box_F" || 
    _target isKindOf "Slingload_base_F"
);

if (!_isValidContainer) exitWith { false };

private _ignoreLocked = missionNamespace getVariable [QGVAR(ignoreLocked), true];
if (_ignoreLocked && {[_target] call FUNC(isLocked)}) exitWith { false };

true
