#include "..\script_component.hpp"

/*
    Author: MichaelJMAD
    Name: ivn_dumper_fnc_spawnItems
    Description:
        Populates a container or GroundWeaponHolder with arrays of weapons, magazines, items, and backpacks.
    Params:
        0: OBJECT - Target container or GroundWeaponHolder
        1: ARRAY  - Weapons array
        2: ARRAY  - Magazines array
        3: ARRAY  - Items array
        4: ARRAY  - Backpacks array
    Returns:
        VOID
*/

params [
    ["_holder", objNull],
    ["_weapons", []],
    ["_magazines", []],
    ["_items", []],
    ["_backpacks", []]
];

if (isNull _holder) exitWith {};

{
    _holder addWeaponCargoGlobal [_x, 1];
} forEach _weapons;

{
    _holder addMagazineCargoGlobal [_x, 1];
} forEach _magazines;

{
    _holder addItemCargoGlobal [_x, 1];
} forEach _items;

{
    _holder addBackpackCargoGlobal [_x, 1];
} forEach _backpacks;
