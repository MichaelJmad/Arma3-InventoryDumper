#include "..\script_component.hpp"

/*
    Author: MichaelJMAD
    Name: ivn_dumper_fnc_getCarriedMagazines
    Description:
        Returns unique array of repackable small-arms magazine classes native to the player's
        currently carried firearms (Primary/Handgun equipped OR stored in backpack/vest/uniform)
        plus repackable magazines currently loaded or carried in personal inventory.
        Intentionally uses direct weapon magazines[] rather than full CfgMagazineWells expansion
        so non-override target lists stay clean and focused (CBA/cross-mod expansion is reserved
        for the Override toggle). Excludes launchers (type 4), binoculars (type 4096), grenades, and vehicle belts.
    Returns:
        ARRAY of STRING - Unique infantry magazine classnames
*/

private _player = player;
if (isNull _player || {!alive _player}) exitWith { [] };

// 1. Gather equipped and stored infantry firearms ONLY (type 1 = Primary, type 2 = Handgun)
private _allWeapons = [];
private _fnc_tryAddFirearm = {
    params ["_wep"];
    if (_wep == "" || {_wep in _allWeapons}) exitWith {};
    private _cfg = configFile >> "CfgWeapons" >> _wep;
    if (isClass _cfg && {getNumber (_cfg >> "type") in [1, 2]}) then {
        _allWeapons pushBack _wep;
    };
};

[primaryWeapon _player] call _fnc_tryAddFirearm;
[handgunWeapon _player] call _fnc_tryAddFirearm;

{
    [_x] call _fnc_tryAddFirearm;
} forEach (weapons _player);

private _invItems = (backpackItems _player) + (vestItems _player) + (uniformItems _player);
{
    [_x] call _fnc_tryAddFirearm;
} forEach _invItems;

// 2. Collect each carried firearm's direct native magazines[] (avoids 60-item CBA magazineWell flood)
private _compatibleMags = [];
{
    private _wepCfg = configFile >> "CfgWeapons" >> _x;
    private _foundForWeapon = 0;

    private _directMags = getArray (_wepCfg >> "magazines");
    {
        if ([_x] call FUNC(isRepackableMag)) then {
            _compatibleMags pushBackUnique _x;
            _foundForWeapon = _foundForWeapon + 1;
        };
    } forEach _directMags;

    // Also inspect primary non-UGL muzzle if weapon delegates mags to a sub-muzzle
    private _muzzles = getArray (_wepCfg >> "muzzles");
    if (count _muzzles > 0) then {
        private _firstMuzzle = _muzzles select 0;
        if (_firstMuzzle != "" && {_firstMuzzle != "this"}) then {
            private _muzzleMags = getArray (_wepCfg >> _firstMuzzle >> "magazines");
            {
                if ([_x] call FUNC(isRepackableMag)) then {
                    _compatibleMags pushBackUnique _x;
                    _foundForWeapon = _foundForWeapon + 1;
                };
            } forEach _muzzleMags;
        };
    };

    // Fallback for modded weapons that leave magazines[] empty and rely exclusively on CfgMagazineWells
    if (_foundForWeapon == 0) then {
        {
            if ([_x] call FUNC(isRepackableMag)) then {
                _compatibleMags pushBackUnique _x;
            };
        } forEach (compatibleMagazines _x);
    };
} forEach _allWeapons;

// 3. Include currently loaded firearm magazines (supports custom/modded chamberings)
{
    {
        if ([_x] call FUNC(isRepackableMag)) then {
            _compatibleMags pushBackUnique _x;
        };
    } forEach _x;
} forEach [primaryWeaponMagazine _player, handgunMagazine _player];

// 4. Include repackable magazine classes currently carried in player's personal inventory
{
    if ([_x] call FUNC(isRepackableMag)) then {
        _compatibleMags pushBackUnique _x;
    };
} forEach (magazines _player);

_compatibleMags
