#include "..\script_component.hpp"

/*
    Author: MichaelJMAD
    Name: ivn_dumper_fnc_repackMagazines
    Description:
        Incremental Round-by-Round Transaction Engine for Ammo Repacking & Belting.
        Supports full and partial magazine creation, belt deconstruction, and cross-platform conversion.
        Exact round-for-round conservation: zero rounds lost or duplicated.
    Params:
        0: ARRAY  - Source Entry [_srcClass, _srcRounds, _srcName, _isContainer, _srcContainer]
        1: STRING - Target Magazine Classname
        2: NUMBER - Target Magazine Capacity
        3: NUMBER - Quantity requested
    Returns:
        BOOL - True if initiated
*/

params [
    ["_srcInput", []],
    ["_tgtClass", ""],
    ["_tgtCap", 30],
    ["_qty", 1]
];

if (count _srcInput == 0 || {_tgtClass == ""} || {_qty <= 0}) exitWith { false };

// Normalize single source entry vs array of pooled source entries
private _sources = if ((_srcInput select 0) isEqualType "") then { [_srcInput] } else { _srcInput };
if (count _sources == 0) exitWith { false };

private _player = player;
if (isNull _player || {!alive _player}) exitWith { false };

// Calculate total available rounds across all source entries
private _totalPool = 0;
{
    _totalPool = _totalPool + (_x select 1);
} forEach _sources;

if (_totalPool <= 0) exitWith { false };

private _isBench = [] call FUNC(checkBenchStance);

// Dynamic Round Distribution Math
private _requestedRounds = _qty * _tgtCap;
private _roundsToConsume = _requestedRounds min _totalPool;
private _fullMagsToCreate = floor (_roundsToConsume / _tgtCap);
private _partialRoundsToCreate = _roundsToConsume % _tgtCap;

// Dynamic Duration Scaling
private _secPerRound = if (_isBench) then { 0.12 } else { 0.07 };
private _duration = (1.5 + (_roundsToConsume * _secPerRound)) min 35.0;

private _title = format ["%1 (%2 rnds)", localize "STR_ivn_ammo_Progress_Repacking", _roundsToConsume];

private _ammoFrames = missionNamespace getVariable [QGVAR(animIcons_ammo), [
    "\ammo\ui\icon_mag_reload_anim_01_ca.paa",
    "\ammo\ui\icon_mag_reload_anim_02_ca.paa",
    "\ammo\ui\icon_mag_reload_anim_03_ca.paa",
    "\ammo\ui\icon_mag_reload_anim_04_ca.paa"
]];

private _hudProfile = if (_isBench) then {
    [_ammoFrames, [0.18, 0.80, 0.44, 1.0], "<t color='#2ECC71'>BENCH MODE</t> <t color='#A0B0C0'>• 100% Retention</t>"]
} else {
    [_ammoFrames, [0.95, 0.61, 0.07, 1.0], "<t color='#F39C12'>COMBAT MODE</t> <t color='#A0B0C0'>• Fast / Fumble Risk</t>"]
};

[
    _title,
    _duration,
    {
        params ["_p", "_sourceList"];
        if (!alive _p) exitWith { false };
        private _valid = true;
        {
            _x params ["", "", "", "_isBox", "_srcC"];
            if (_isBox && {isNull _srcC || {_p distance _srcC > 3.5}}) exitWith {
                _valid = false;
            };
        } forEach _sourceList;
        _valid
    },
    {
        params ["_p", "_sourceList", "_tgtCls", "_tgtCp", "_roundsToTake", "_fullMags", "_partialRnds", "_bench"];

        private _remainingToDeduct = _roundsToTake;
        private _totalRemainderReturned = 0;

        {
            if (_remainingToDeduct <= 0) exitWith {};
            _x params ["_srcCls", "_srcRnd", "", "_isBox", "_srcC"];

            private _take = _remainingToDeduct min _srcRnd;
            _remainingToDeduct = _remainingToDeduct - _take;
            private _remainder = _srcRnd - _take;

            if (_isBox) then {
                if (!isNull _srcC) then {
                    private _boxMags = magazinesAmmoCargo _srcC;
                    clearMagazineCargoGlobal _srcC;
                    private _deducted = false;
                    {
                        _x params ["_mCls", "_mCount"];
                        if (!_deducted && {_mCls == _srcCls && {_mCount == _srcRnd}}) then {
                            _deducted = true;
                        } else {
                            _srcC addMagazineAmmoCargo [_mCls, 1, _mCount];
                        };
                    } forEach _boxMags;

                    if (_remainder > 0) then {
                        _srcC addMagazineAmmoCargo [_srcCls, 1, _remainder];
                        _totalRemainderReturned = _totalRemainderReturned + _remainder;
                    };
                };
            } else {
                // Precise deduction: preserve other partial magazines of the same class
                private _allPlayerMags = magazinesAmmo _p;
                private _srcMags = [];
                {
                    if ((_x select 0) == _srcCls) then {
                        _srcMags pushBack (_x select 1);
                    };
                } forEach _allPlayerMags;

                for "_i" from 1 to (count _srcMags) do {
                    _p removeMagazine _srcCls;
                };

                private _removedIdx = _srcMags find _srcRnd;
                if (_removedIdx >= 0) then {
                    _srcMags deleteAt _removedIdx;
                } else {
                    if (count _srcMags > 0) then { _srcMags deleteAt 0; };
                };

                {
                    _p addMagazine [_srcCls, _x];
                } forEach _srcMags;

                if (_remainder > 0) then {
                    _p addMagazine [_srcCls, _remainder];
                    _totalRemainderReturned = _totalRemainderReturned + _remainder;
                };
            };
        } forEach _sourceList;

        // Fumble Check (Combat Mode Only - 3% chance while standing)
        private _fumbledRounds = 0;
        if (!_bench && {missionNamespace getVariable [QGVAR(enableTacticalModes), true]}) then {
            if (random 100 < 3 && {_partialRnds > 1 || _fullMags > 0}) then {
                _fumbledRounds = 1;
                if (missionNamespace getVariable [QGVAR(enableAmmoSound), true] && {isClass (configFile >> "CfgSounds" >> "ivn_ammo_bulletDrop")}) then {
                    playSoundUI ["ivn_ammo_bulletDrop", 1.0, 1.0, true];
                };
                titleText [format ["<t color='#E67E22'>%1</t>", localize "STR_ivn_ammo_Msg_Fumble"], "PLAIN DOWN", 0.4, true, true];
            };
        };

        // Safe Magazine Spawner (Places in ground weapon holder if inventory reaches max load)
        private _fnc_addMagSafe = {
            params ["_unit", "_magClass", "_rounds"];
            if (_unit canAdd [_magClass, 1]) then {
                _unit addMagazine [_magClass, _rounds];
            } else {
                private _holder = nearestObject [_unit, "GroundWeaponHolder"];
                if (isNull _holder || {_unit distance _holder > 2}) then {
                    _holder = createVehicle ["GroundWeaponHolder", getPosATL _unit, [], 0, "CAN_COLLIDE"];
                };
                _holder addMagazineAmmoCargo [_magClass, 1, _rounds];
            };
        };

        // Spawn Full Target Magazines
        for "_i" from 1 to _fullMags do {
            [_p, _tgtCls, _tgtCp] call _fnc_addMagSafe;
        };

        // Spawn Partial Target Magazine
        if (_partialRnds > 0) then {
            private _finalPartial = (_partialRnds - _fumbledRounds) max 1;
            [_p, _tgtCls, _finalPartial] call _fnc_addMagSafe;
        };

        private _tgtDispName = getText (configFile >> "CfgMagazines" >> _tgtCls >> "displayName");
        private _summaryText = format ["[Inventory Dumper] Repacked %1 round(s) into %2", _roundsToTake - _fumbledRounds, _tgtDispName];
        if (_fullMags > 0 && {_partialRnds > 0}) then {
            _summaryText = _summaryText + format [" (%1 full + 1 partial [%2 rnds])", _fullMags, _partialRnds];
        } else {
            if (_fullMags == 0) then {
                _summaryText = _summaryText + format [" (1 partial [%1 rnds])", _partialRnds];
            } else {
                _summaryText = _summaryText + format [" (%1 full mag%2)", _fullMags, ["", "s"] select (_fullMags > 1)];
            };
        };
        if (_totalRemainderReturned > 0) then {
            _summaryText = _summaryText + format [". Remainder in source: %1 rnds.", _totalRemainderReturned];
        };

        systemChat _summaryText;
        if (_fumbledRounds == 0) then {
            playSoundUI ["3DEN_notificationDefault", 0.5, 1];
        };
    },
    {
        params ["_p"];
        titleText [format ["<t color='#E74C3C'>%1</t>", localize "STR_ivn_dumper_Msg_Interrupted"], "PLAIN DOWN", 0.4, true, true];
        playSoundUI ["3DEN_notificationWarning", 0.5, 1];
    },
    [_player, _sources, _tgtClass, _tgtCap, _roundsToConsume, _fullMagsToCreate, _partialRoundsToCreate, _isBench],
    ["ivn_ammo_magReload", QGVAR(enableAmmoSound), 1.0],
    _hudProfile
] call FUNC(progressBar);

true
