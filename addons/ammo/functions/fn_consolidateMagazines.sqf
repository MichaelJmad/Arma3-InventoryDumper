#include "..\script_component.hpp"

/*
    Author: MichaelJMAD
    Name: ivn_dumper_fnc_consolidateMagazines
    Description:
        One-click like-for-like combat magazine consolidation (no GUI required).
        Scans player Uniform, Vest, and Backpack for partially depleted magazines of identical classes,
        combining loose rounds into full magazines and freeing up inventory space.
    Returns:
        BOOL - True if consolidation initiated
*/

private _player = player;
if (isNull _player || {!alive _player}) exitWith { false };

if (!(missionNamespace getVariable [QGVAR(enableAmmoModule), true])) exitWith { false };

private _allMags = magazinesAmmo _player;
if (count _allMags == 0) exitWith { false };

// Group magazines by classname
private _magMap = createHashMap;

{
    _x params ["_cls", "_count"];
    private _cap = getNumber (configFile >> "CfgMagazines" >> _cls >> "count");
    if (_cap > 1 && {_count < _cap}) then {
        private _existing = _magMap getOrDefault [_cls, []];
        _existing pushBack _count;
        _magMap set [_cls, _existing];
    };
} forEach _allMags;

// Filter only classes that have at least 2 partial magazines
private _consolidatable = [];
{
    private _cls = _x;
    private _counts = _y;
    if (count _counts >= 2) then {
        _consolidatable pushBack [_cls, _counts];
    };
} forEach _magMap;

if (count _consolidatable == 0) exitWith {
    systemChat "[Inventory Dumper] No partial magazines found to consolidate.";
    false
};

private _totalRoundsToMove = 0;
{
    _x params ["", "_counts"];
    _totalRoundsToMove = _totalRoundsToMove + (count _counts * 5);
} forEach _consolidatable;

private _duration = (1.5 + (_totalRoundsToMove * 0.1)) min 25.0;

[
    localize "STR_ivn_ammo_Progress_Consolidating",
    _duration,
    {
        params ["_p"];
        alive _p
    },
    {
        params ["_p", "_targets"];
        private _consolidatedMagsCount = 0;

        {
            _x params ["_cls", "_counts"];
            private _cap = getNumber (configFile >> "CfgMagazines" >> _cls >> "count");
            if (_cap <= 0) then { _cap = 30; };

            private _totalRounds = 0;
            { _totalRounds = _totalRounds + _x; } forEach _counts;

            // Remove all partial magazines of this class
            for "_i" from 1 to (count _counts) do {
                _p removeMagazine _cls;
            };

            // Calculate full and remainder magazines
            private _fullMags = floor (_totalRounds / _cap);
            private _remainder = _totalRounds % _cap;

            for "_i" from 1 to _fullMags do {
                _p addMagazine [_cls, _cap];
                _consolidatedMagsCount = _consolidatedMagsCount + 1;
            };

            if (_remainder > 0) then {
                _p addMagazine [_cls, _remainder];
            };
        } forEach _targets;

        systemChat format ["[Inventory Dumper] " + (localize "STR_ivn_ammo_Msg_ConsolidateSuccess"), _consolidatedMagsCount];
        playSoundUI ["3DEN_notificationDefault", 0.5, 1];
    },
    {
        params ["_p"];
        titleText [format ["<t color='#E74C3C'>%1</t>", localize "STR_ivn_dumper_Msg_Interrupted"], "PLAIN DOWN", 0.3, true, true];
        playSoundUI ["3DEN_notificationWarning", 0.5, 1];
    },
    [_player, _consolidatable],
    ["ivn_ammo_magReload", QGVAR(enableAmmoSound), 1.0],
    [
        missionNamespace getVariable [QGVAR(animIcons_ammo), [
            "\ammo\ui\icon_mag_reload_anim_01_ca.paa",
            "\ammo\ui\icon_mag_reload_anim_02_ca.paa",
            "\ammo\ui\icon_mag_reload_anim_03_ca.paa",
            "\ammo\ui\icon_mag_reload_anim_04_ca.paa"
        ]],
        [0.18, 0.80, 0.44, 1.0],
        "<t color='#2ECC71'>MAGAZINE CONSOLIDATION</t>"
    ]
] call FUNC(progressBar);

true
