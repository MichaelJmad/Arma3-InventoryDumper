#include "..\script_component.hpp"

/*
    Author: MichaelJMAD
    Name: ivn_dumper_fnc_getSourceAmmo
    Description:
        Gathers available repackable small-arms ammunition from player personal inventory
        (Uniform, Vest, Backpack) AND any unlocked supply crate or vehicle within 2.0m radius.
        Excludes AT rockets, missiles, hand grenades, smokes, UGL shells, mines, and vehicle belts.
    Returns:
        ARRAY of Source Entries:
        [
            0: STRING - Magazine Classname
            1: NUMBER - Current ammo count
            2: STRING - Display name
            3: BOOL   - Is from nearby container (true) or personal inventory (false)
            4: OBJECT - Source object (player or container)
        ]
*/

private _player = player;
if (isNull _player || {!alive _player}) exitWith { [] };

private _sourceList = [];

// 1. Player Personal Magazines (Repackable small-arms only)
private _playerMags = magazinesAmmo _player;
{
    _x params ["_class", "_count"];
    if (_count > 0 && {[_class] call FUNC(isRepackableMag)}) then {
        private _dispName = getText (configFile >> "CfgMagazines" >> _class >> "displayName");
        _sourceList pushBack [_class, _count, _dispName, false, _player];
    };
} forEach _playerMags;

// 2. Proximity Container Magazines (within 2.0m, Repackable small-arms only)
private _nearbyContainers = nearestObjects [_player, ["LandVehicle", "Air", "Ship", "ReammoBox_F"], 2.0];
private _ignoreLocked = missionNamespace getVariable [QGVAR(ignoreLocked), true];

{
    private _box = _x;
    if (!_ignoreLocked || {!([_box] call FUNC(isLocked))}) then {
        private _boxName = getText (configFile >> "CfgVehicles" >> typeOf _box >> "displayName");
        if (_boxName == "") then { _boxName = "Nearby Container"; };

        private _boxMags = magazinesAmmoCargo _box;
        {
            _x params ["_class", "_count"];
            if (_count > 0 && {[_class] call FUNC(isRepackableMag)}) then {
                private _dispName = format ["[%1] %2", _boxName, getText (configFile >> "CfgMagazines" >> _class >> "displayName")];
                _sourceList pushBack [_class, _count, _dispName, true, _box];
            };
        } forEach _boxMags;
    };
} forEach _nearbyContainers;

_sourceList
