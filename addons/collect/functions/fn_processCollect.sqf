#include "..\script_component.hpp"

/*
    Author: MichaelJMAD
    Name: ivn_dumper_fnc_processCollect
    Description:
        Sweeps surrounding area for loose weapon holders, dead casualties (allDeadMen),
        and optional nearby containers/vehicles, transferring cargo into the destination
        while accurately synchronizing engine loadAbs/maxLoad capacity limits.
        Uses best-fit packing (heavy items that don't fit never block smaller items)
        and zero-loss remainder handling for partial dead-body looting.
    Params:
        0: OBJECT - Destination container or vehicle
    Returns:
        ARRAY - [_itemsCollected, _skippedCount, _validSourcesCount]
*/

params ["_dest"];

if (isNull _dest) exitWith { [0, 0, 0] };

private _radius = missionNamespace getVariable [QGVAR(collectRadius), 15];
private _sweepGround = missionNamespace getVariable [QGVAR(collectGround), true];
private _sweepBodies = missionNamespace getVariable [QGVAR(collectBodies), true];
private _sweepVehicles = missionNamespace getVariable [QGVAR(collectVehicles), false];
private _ignoreLocked = missionNamespace getVariable [QGVAR(ignoreLocked), true];

// 1. Gather candidate source entities in radius
private _sources = [];

// Dead casualties: nearEntities excludes dead units in Arma 3, so query allDeadMen directly
if (_sweepBodies) then {
    private _deadBodies = allDeadMen select {
        isNull objectParent _x && {(_x distance _dest) <= _radius}
    };
    _sources append _deadBodies;
};

// Loose ground weapon holders & supply crates
if (_sweepGround) then {
    private _holders = nearestObjects [_dest, ["GroundWeaponHolder", "WeaponHolderSimulated"], _radius];
    _sources append _holders;
};

// Nearby vehicles and supply crates (only when Collect Other Vehicles / Crates is enabled)
if (_sweepVehicles) then {
    private _nearbyContainers = nearestObjects [_dest, ["LandVehicle", "Air", "Ship", "ReammoBox_F"], _radius];
    _sources append _nearbyContainers;
};

// Deduplicate and exclude destination itself
_sources = _sources arrayIntersect _sources;
_sources = _sources - [_dest];

// 2. Universal Capacity Engine (Synchronizes setMaxLoad with Capacity Multiplier & reads live loadAbs)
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

private _itemsCollected = 0;
private _skippedCount = 0;
private _validSourcesCount = 0;

{
    private _source = _x;
    if (isNull _source) then { continue; };

    // Filter checks per source entity
    private _canProcess = false;

    if (_source isKindOf "Man") then {
        if (_sweepBodies && {!alive _source} && {isNull objectParent _source}) then { _canProcess = true; };
    } else {
        if (_source isKindOf "GroundWeaponHolder" || {_source isKindOf "WeaponHolderSimulated"}) then {
            if (_sweepGround) then { _canProcess = true; };
        } else {
            if (_sweepVehicles && {_source isKindOf "LandVehicle" || _source isKindOf "Air" || _source isKindOf "Ship" || _source isKindOf "ReammoBox_F"}) then {
                if (!_ignoreLocked || {!([_source] call FUNC(isLocked))}) then {
                    _canProcess = true;
                };
            };
        };
    };

    if (!_canProcess) then { continue; };

    // Fast exit once destination has < 1 mass remaining (preserves untouched bodies for next vehicle)
    if ((_effMax - _curLoad) < 1) then {
        private _hasRemainingGear = if (_source isKindOf "Man") then {
            (uniform _source != "") || {vest _source != ""} || {backpack _source != ""} ||
            {headgear _source != ""} || {goggles _source != ""} ||
            {count (weapons _source) > 0} || {count (assignedItems _source) > 0} || {count (magazines _source) > 0}
        } else {
            ((count (weaponCargo _source)) + (count (magazineCargo _source)) + (count (itemCargo _source)) + (count (backpackCargo _source))) > 0
        };
        if (_hasRemainingGear) then {
            _validSourcesCount = _validSourcesCount + 1;
            _skippedCount = _skippedCount + 1;
        };
        continue;
    };

    // Collect cargo arrays from source
    private _cargo = [_source] call FUNC(collectCargo);
    _cargo params ["_weapons", "_magazines", "_items", "_backpacks"];

    private _sourceTotalItems = (count _weapons) + (count _magazines) + (count _items) + (count _backpacks);
    if (_sourceTotalItems == 0) then {
        // Clean up already-empty weapon holders
        if (_source isKindOf "GroundWeaponHolder" || {_source isKindOf "WeaponHolderSimulated"}) then {
            deleteVehicle _source;
        };
        continue;
    };

    _validSourcesCount = _validSourcesCount + 1;
    private _collectedFromSource = 0;

    // Best-Fit Transfer: heavy items that cannot fit are skipped without blocking smaller mags/items

    // 1. Transfer Weapons
    private _remainingWeapons = [];
    {
        private _m = [_x, "weapon"] call FUNC(getItemMass);
        if ((_curLoad + _m) <= _effMax) then {
            _dest addWeaponCargoGlobal [_x, 1];
            [_m] call _fnc_syncLoadAfterAdd;
            _itemsCollected = _itemsCollected + 1;
            _collectedFromSource = _collectedFromSource + 1;
        } else {
            _remainingWeapons pushBack _x;
            _skippedCount = _skippedCount + 1;
        };
    } forEach _weapons;

    // 2. Transfer Magazines
    private _remainingMagazines = [];
    {
        private _m = [_x, "magazine"] call FUNC(getItemMass);
        if ((_curLoad + _m) <= _effMax) then {
            _dest addMagazineCargoGlobal [_x, 1];
            [_m] call _fnc_syncLoadAfterAdd;
            _itemsCollected = _itemsCollected + 1;
            _collectedFromSource = _collectedFromSource + 1;
        } else {
            _remainingMagazines pushBack _x;
            _skippedCount = _skippedCount + 1;
        };
    } forEach _magazines;

    // 3. Transfer Items
    private _remainingItems = [];
    {
        private _m = [_x, "item"] call FUNC(getItemMass);
        if ((_curLoad + _m) <= _effMax) then {
            _dest addItemCargoGlobal [_x, 1];
            [_m] call _fnc_syncLoadAfterAdd;
            _itemsCollected = _itemsCollected + 1;
            _collectedFromSource = _collectedFromSource + 1;
        } else {
            _remainingItems pushBack _x;
            _skippedCount = _skippedCount + 1;
        };
    } forEach _items;

    // 4. Transfer Backpacks (normalize to empty base backpack to prevent duplicating pre-filled config loadouts)
    private _remainingBackpacks = [];
    {
        private _cleanBp = [_x] call BIS_fnc_basicBackpack;
        if (_cleanBp == "") then { _cleanBp = _x; };
        private _m = [_cleanBp, "backpack"] call FUNC(getItemMass);
        if ((_curLoad + _m) <= _effMax) then {
            _dest addBackpackCargoGlobal [_cleanBp, 1];
            [_m] call _fnc_syncLoadAfterAdd;
            _itemsCollected = _itemsCollected + 1;
            _collectedFromSource = _collectedFromSource + 1;
        } else {
            _remainingBackpacks pushBack _cleanBp;
            _skippedCount = _skippedCount + 1;
        };
    } forEach _backpacks;

    // If nothing from this source could fit, leave source completely untouched
    if (_collectedFromSource == 0) then { continue; };

    private _remainingTotal = (count _remainingWeapons) + (count _remainingMagazines) + (count _remainingItems) + (count _remainingBackpacks);

    // Clear source container & safely preserve any uncollected remainder
    if (_source isKindOf "Man") then {
        [_source] call FUNC(stripUnit);

        // Man objects do NOT support *CargoGlobal: place uncollected remainder in a GroundWeaponHolder at the body
        if (_remainingTotal > 0) then {
            private _dropHolder = createVehicle ["GroundWeaponHolder", getPosATL _source, [], 0, "CAN_COLLIDE"];
            { _dropHolder addWeaponCargoGlobal [_x, 1]; } forEach _remainingWeapons;
            { _dropHolder addMagazineCargoGlobal [_x, 1]; } forEach _remainingMagazines;
            { _dropHolder addItemCargoGlobal [_x, 1]; } forEach _remainingItems;
            { _dropHolder addBackpackCargoGlobal [_x, 1]; } forEach _remainingBackpacks;
        };
    } else {
        clearWeaponCargoGlobal _source;
        clearItemCargoGlobal _source;
        clearMagazineCargoGlobal _source;
        clearBackpackCargoGlobal _source;

        if (_remainingTotal > 0) then {
            { _source addWeaponCargoGlobal [_x, 1]; } forEach _remainingWeapons;
            { _source addMagazineCargoGlobal [_x, 1]; } forEach _remainingMagazines;
            { _source addItemCargoGlobal [_x, 1]; } forEach _remainingItems;
            { _source addBackpackCargoGlobal [_x, 1]; } forEach _remainingBackpacks;
        } else {
            // Clean up now-empty ground weapon holders
            if (_source isKindOf "GroundWeaponHolder" || {_source isKindOf "WeaponHolderSimulated"}) then {
                deleteVehicle _source;
            };
        };
    };
} forEach _sources;

[_itemsCollected, _skippedCount, _validSourcesCount]
