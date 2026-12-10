#include "..\script_component.hpp"

/*
    Author: MichaelJMAD
    Name: ivn_dumper_fnc_processDump
    Description:
        Core dump routine. Recursively extracts cargo, clears source container/corpse,
        and spawns items cleanly beside or behind the target inside a GroundWeaponHolder.
    Params:
        0: OBJECT - Target container, vehicle, or casualty
    Returns:
        NUMBER - Total count of items/weapons dumped
*/

params ["_target"];

if (isNull _target) exitWith { 0 };

private _pos = getPosATL _target;
private _dropPos = _pos;

// 1. Calculate Ground Drop Placement
if (_target isKindOf "Man") then {
    _dropPos = _target modelToWorld [1, 0, 0];
    _dropPos set [2, 0];
} else {
    if (_target isKindOf "Car" || {_target isKindOf "Tank"} || {_target isKindOf "Air"} || {_target isKindOf "Ship"}) then {
        private _bbr = boundingBoxReal _target;
        private _pMin = _bbr select 0;
        private _minY = _pMin select 1;
        _dropPos = _target modelToWorld [0, _minY + 0.5, 0];
        _dropPos set [2, 0];
    } else {
        private _bbr = boundingBoxReal _target;
        private _pMax = _bbr select 1;
        private _maxX = _pMax select 0;
        _dropPos = _target modelToWorld [_maxX + 0.5, 0, 0];
        _dropPos set [2, 0];
    };
};

// 2. Recursively Collect all Cargo & Weapon Components
private _cargo = [_target] call FUNC(collectCargo);
_cargo params ["_weapons", "_magazines", "_items", "_backpacks"];

private _totalItems = (count _weapons) + (count _magazines) + (count _items) + (count _backpacks);
if (_totalItems == 0) exitWith { 0 };

// 3. Clear Target Container
if (_target isKindOf "Man") then {
    [_target] call FUNC(stripUnit);
} else {
    clearWeaponCargoGlobal _target;
    clearItemCargoGlobal _target;
    clearMagazineCargoGlobal _target;
    clearBackpackCargoGlobal _target;
};

// 4. Spawn Items on Ground Holder
private _holder = createVehicle ["GroundWeaponHolder", _dropPos, [], 0, "CAN_COLLIDE"];
_holder setPosATL _dropPos;

[_holder, _weapons, _magazines, _items, _backpacks] call FUNC(spawnItems);

_totalItems
