#include "..\script_component.hpp"

/*
    Author: MichaelJMAD
    Name: ivn_dumper_fnc_isLocked
    Description:
        Universal lock state evaluator across Vanilla Arma 3, ACE3 Vehicle Lock, 
        and Antistasi / Community mission variables.
    Params:
        0: OBJECT - Target container, vehicle, or object
    Returns:
        BOOL - True if target is locked, false if open/accessible
*/

params [["_target", objNull]];

if (!(_target isEqualType objNull) || {isNull _target}) exitWith { true };

// 1. Vanilla Vehicle Lock (2 = Locked, 3 = Locked for player)
if (locked _target in [2, 3]) exitWith { true };

// 2. Vanilla Engine Inventory Lock
if (lockedInventory _target) exitWith { true };

// 3. ACE Vehicle Lock Module Check
if (_target getVariable ["ace_vehiclelock_isLocked", false]) exitWith { true };
if ((_target getVariable ["ace_vehiclelock_lockState", 0]) > 0) exitWith { true };

// 4. Antistasi / Anastasi / Mission-level locks
if (_target getVariable ["isLocked", false]) exitWith { true };
if (_target getVariable ["A3A_locked", false]) exitWith { true };
if (_target getVariable ["A3A_isLocked", false]) exitWith { true };
if (_target getVariable ["locked", false]) exitWith { true };

false
