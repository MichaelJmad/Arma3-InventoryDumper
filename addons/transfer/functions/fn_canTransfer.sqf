#include "..\script_component.hpp"

/*
    Author: MichaelJMAD
    Name: ivn_dumper_fnc_canTransfer
    Description:
        Evaluates whether a target container/vehicle can participate in cargo transfers.
        Validates container class, distance, master toggle, and lock status.
    Params:
        0: OBJECT - Player unit
        1: OBJECT - Target container or vehicle
    Returns:
        BOOL - True if valid, false otherwise
*/

params [["_arg1", objNull], ["_arg2", objNull]];

// Master Module Toggles (either Walk or Radius must be active)
private _walkEnabled = missionNamespace getVariable [QGVAR(enableTransferWalk), true];
private _radiusEnabled = missionNamespace getVariable [QGVAR(enableTransferRadius), true];
if (!_walkEnabled && {!_radiusEnabled}) exitWith { false };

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

// Casualties and ground weapon holders are not valid transfer container anchors
if (_target isKindOf "Man" || {_target isKindOf "GroundWeaponHolder"} || {_target isKindOf "WeaponHolderSimulated"}) exitWith { false };

private _isInside = (vehicle _player == _target);
if (!_isInside && {_player distance _target > 12}) exitWith { false };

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
