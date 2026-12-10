#include "..\script_component.hpp"

/*
    Author: MichaelJMAD
    Name: ivn_dumper_fnc_stripUnit
    Description:
        Multiplayer-safe casualty gear stripper.
        Executes locally on the unit's owning machine (handling Dedicated Server / Headless Client
        owned AI bodies where AL commands like removeUniform/removeAllWeapons otherwise fail).
    Params:
        0: OBJECT - Dead unit (Man) to strip
    Returns:
        BOOL - True if executed or dispatched
*/

params [["_unit", objNull]];

if (isNull _unit || {!(_unit isKindOf "Man")}) exitWith { false };

if (!local _unit) exitWith {
    [_unit] remoteExecCall [QFUNC(stripUnit), _unit];
    true
};

removeAllWeapons _unit;
removeAllItems _unit;
removeAllAssignedItems _unit;
removeUniform _unit;
removeVest _unit;
removeBackpackGlobal _unit;
removeHeadgear _unit;
removeGoggles _unit;

true
