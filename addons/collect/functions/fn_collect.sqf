#include "..\script_component.hpp"

/*
    Author: MichaelJMAD
    Name: ivn_dumper_fnc_collect
    Description:
        High-level orchestrator for the Collect Nearby Cargo action.
        Validates target, scans surrounding sources for accurate dynamic duration scaling,
        executes progress bar, and reports precise collection / capacity telemetry.
    Params:
        0: OBJECT (Optional) - Specific destination container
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

if (!([_player, _target] call FUNC(canCollect))) exitWith {
    if ([_target] call FUNC(isLocked)) then {
        titleText [localize "STR_ivn_dumper_Msg_Locked", "PLAIN DOWN", 0.4];
    } else {
        systemChat format ["[Inventory Dumper] %1", localize "STR_ivn_dumper_Msg_NoTarget"];
    };
    false
};

// Pre-scan surrounding sources so dynamic duration accurately reflects bodies/holders/containers
private _radius = missionNamespace getVariable [QGVAR(collectRadius), 15];
private _sweepGround = missionNamespace getVariable [QGVAR(collectGround), true];
private _sweepBodies = missionNamespace getVariable [QGVAR(collectBodies), true];
private _sweepVehicles = missionNamespace getVariable [QGVAR(collectVehicles), false];
private _ignoreLocked = missionNamespace getVariable [QGVAR(ignoreLocked), true];

private _scanSources = [];
if (_sweepBodies) then {
    _scanSources append (allDeadMen select { isNull objectParent _x && {(_x distance _target) <= _radius} });
};
if (_sweepGround) then {
    _scanSources append (nearestObjects [_target, ["GroundWeaponHolder", "WeaponHolderSimulated"], _radius]);
};
if (_sweepVehicles) then {
    private _boxes = nearestObjects [_target, ["LandVehicle", "Air", "Ship", "ReammoBox_F"], _radius];
    {
        if (!_ignoreLocked || {!([_x] call FUNC(isLocked))}) then { _scanSources pushBack _x; };
    } forEach _boxes;
};
_scanSources = (_scanSources arrayIntersect _scanSources) - [_target];

private _duration = ["collect", _target, _scanSources] call FUNC(calculateDuration);

[
    localize "STR_ivn_dumper_Progress_Collecting",
    _duration,
    {
        params ["_p", "_t"];
        [_p, _t] call FUNC(canCollect)
    },
    {
        params ["_p", "_t", "_rad"];
        private _res = [_t] call FUNC(processCollect);
        private _count = 0;
        private _skipped = 0;
        private _scanned = 0;
        if (_res isEqualType []) then {
            _res params [["_c", 0], ["_s", 0], ["_v", 0]];
            _count = _c;
            _skipped = _s;
            _scanned = _v;
        } else {
            _count = _res;
        };

        if (_count > 0) then {
            if (_skipped > 0) then {
                systemChat format ["[Inventory Dumper] " + (localize "STR_ivn_dumper_Msg_CollectPartial"), _count, _skipped];
            } else {
                systemChat format ["[Inventory Dumper] " + (localize "STR_ivn_dumper_Msg_CollectSuccess"), _count];
            };
        } else {
            if (_scanned == 0 && {_skipped == 0}) then {
                systemChat format ["[Inventory Dumper] " + (localize "STR_ivn_dumper_Msg_CollectEmpty"), round _rad];
            } else {
                systemChat format ["[Inventory Dumper] %1", localize "STR_ivn_dumper_Msg_CollectFull"];
            };
        };
    },
    {
        params ["_p", "_t"];
    },
    [_player, _target, _radius],
    [],
    [
        missionNamespace getVariable [QGVAR(animIcons_collect), [
            "\collect\ui\icon_collect_anim_01_ca.paa",
            "\collect\ui\icon_collect_anim_02_ca.paa",
            "\collect\ui\icon_collect_anim_03_ca.paa",
            "\collect\ui\icon_collect_anim_04_ca.paa"
        ]],
        [1.0, 0.55, 0.0, 1.0],
        "<t color='#FF8C00'>AREA COLLECTION</t>"
    ]
] call FUNC(progressBar);

true
