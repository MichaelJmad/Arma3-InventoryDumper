#include "..\script_component.hpp"

/*
    Author: MichaelJMAD
    Name: ivn_dumper_fnc_processTransfer
    Description:
        Transfers items from source container to destination container atomically.
        Uses unified live capacity synchronization (loadAbs / setMaxLoad) and best-fit packing
        so oversized items never block smaller magazines/items from transferring.
    Params:
        0: OBJECT - Source container
        1: OBJECT - Destination container
    Returns:
        NUMBER - Count of items successfully transferred
*/

params ["_source", "_dest"];

if (isNull _source || {isNull _dest}) exitWith { 0 };

// Universal Capacity Engine (Synchronizes setMaxLoad with Capacity Multiplier & reads live loadAbs)
private _capInfo = [_dest] call FUNC(getContainerCapacity);
_capInfo params ["_curLoad", "_effMax"];
private _lastLiveLoad = loadAbs _dest;

private _fnc_syncLoadAfterAdd = {
    params ["_addedMass"];
    private _liveNow = loadAbs _dest;
    if (_liveNow >= 0 && {_liveNow != _lastLiveLoad}) then {
        _curLoad = _liveNow;
        _lastLiveLoad = _liveNow;
    } else {
        _curLoad = _curLoad + _addedMass;
    };
};

// Collect cargo from source
private _cargo = [_source] call FUNC(collectCargo);
_cargo params ["_weapons", "_magazines", "_items", "_backpacks"];

private _transferredCount = 0;

// 1. Weapons (Best-Fit)
private _remainingWeapons = [];
{
    private _m = [_x, "weapon"] call FUNC(getItemMass);
    if ((_curLoad + _m) <= _effMax) then {
        _dest addWeaponCargoGlobal [_x, 1];
        [_m] call _fnc_syncLoadAfterAdd;
        _transferredCount = _transferredCount + 1;
    } else {
        _remainingWeapons pushBack _x;
    };
} forEach _weapons;

// 2. Magazines (Best-Fit)
private _remainingMagazines = [];
{
    private _m = [_x, "magazine"] call FUNC(getItemMass);
    if ((_curLoad + _m) <= _effMax) then {
        _dest addMagazineCargoGlobal [_x, 1];
        [_m] call _fnc_syncLoadAfterAdd;
        _transferredCount = _transferredCount + 1;
    } else {
        _remainingMagazines pushBack _x;
    };
} forEach _magazines;

// 3. Items (Best-Fit)
private _remainingItems = [];
{
    private _m = [_x, "item"] call FUNC(getItemMass);
    if ((_curLoad + _m) <= _effMax) then {
        _dest addItemCargoGlobal [_x, 1];
        [_m] call _fnc_syncLoadAfterAdd;
        _transferredCount = _transferredCount + 1;
    } else {
        _remainingItems pushBack _x;
    };
} forEach _items;

// 4. Backpacks (Best-Fit, normalized via BIS_fnc_basicBackpack)
private _remainingBackpacks = [];
{
    private _cleanBp = [_x] call BIS_fnc_basicBackpack;
    if (_cleanBp == "") then { _cleanBp = _x; };
    private _m = [_cleanBp, "backpack"] call FUNC(getItemMass);
    if ((_curLoad + _m) <= _effMax) then {
        _dest addBackpackCargoGlobal [_cleanBp, 1];
        [_m] call _fnc_syncLoadAfterAdd;
        _transferredCount = _transferredCount + 1;
    } else {
        _remainingBackpacks pushBack _cleanBp;
    };
} forEach _backpacks;

// Leave source untouched if nothing could transfer
if (_transferredCount == 0) exitWith { 0 };

// Clear source container
clearWeaponCargoGlobal _source;
clearItemCargoGlobal _source;
clearMagazineCargoGlobal _source;
clearBackpackCargoGlobal _source;

// Refund any un-transferred cargo back into source
if ((count _remainingWeapons + count _remainingMagazines + count _remainingItems + count _remainingBackpacks) > 0) then {
    { _source addWeaponCargoGlobal [_x, 1]; } forEach _remainingWeapons;
    { _source addMagazineCargoGlobal [_x, 1]; } forEach _remainingMagazines;
    { _source addItemCargoGlobal [_x, 1]; } forEach _remainingItems;
    { _source addBackpackCargoGlobal [_x, 1]; } forEach _remainingBackpacks;
};

_transferredCount
