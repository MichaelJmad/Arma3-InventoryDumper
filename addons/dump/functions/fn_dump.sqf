#include "..\script_component.hpp"

/*
    Author: MichaelJMAD
    Name: ivn_dumper_fnc_dump
    Description:
        High-level orchestrator for the Dump Cargo action.
        Validates target, calculates dynamic duration, and runs progress bar.
    Params:
        0: OBJECT (Optional) - Specific target container/vehicle/casualty
    Returns:
        BOOL - True if initiated, false otherwise
*/

params [["_target", objNull]];
if (_this isEqualType objNull) then { _target = _this; };

private _player = player;
if (isNull _player || {!alive _player}) exitWith { false };

if (isNull _target) then {
    if (vehicle _player != _player) then {
        _target = vehicle _player;
    } else {
        _target = cursorObject;
    };
};

if (isNull _target) exitWith {
    systemChat format ["[Inventory Dumper] %1", localize "STR_ivn_dumper_Msg_NoTarget"];
    false
};

if (!([_player, _target] call FUNC(canDump))) exitWith {
    if ([_target] call FUNC(isLocked)) then {
        titleText [localize "STR_ivn_dumper_Msg_Locked", "PLAIN DOWN", 0.4];
    } else {
        systemChat format ["[Inventory Dumper] %1", localize "STR_ivn_dumper_Msg_NoTarget"];
    };
    false
};

private _duration = ["dump", _target] call FUNC(calculateDuration);

[
    localize "STR_ivn_dumper_Progress_Dumping",
    _duration,
    {
        params ["_p", "_t"];
        [_p, _t] call FUNC(canDump)
    },
    {
        params ["_p", "_t"];
        private _count = [_t] call FUNC(processDump);
        systemChat format ["[Inventory Dumper] " + (localize "STR_ivn_dumper_Msg_DumpSuccess"), _count];
    },
    {
        params ["_p", "_t"];
    },
    [_player, _target],
    [],
    [
        missionNamespace getVariable [QGVAR(animIcons_dump), [
            "\dump\ui\icon_dumper_anim_01_ca.paa",
            "\dump\ui\icon_dumper_anim_02_ca.paa",
            "\dump\ui\icon_dumper_anim_03_ca.paa",
            "\dump\ui\icon_dumper_anim_04_ca.paa"
        ]],
        [1.0, 0.75, 0.0, 1.0],
        "<t color='#FFBF00'>GROUND DUMP</t>"
    ]
] call FUNC(progressBar);

true
