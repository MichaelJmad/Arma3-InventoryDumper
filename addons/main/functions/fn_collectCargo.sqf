#include "..\script_component.hpp"

params ["_container"];

private _allWeapons = [];
private _allItems = [];
private _allMagazines = [];
private _allBackpacks = [];

// 1. Recursively collect from sub-containers (Vests, Uniforms, Backpacks)
// This works for both Boxes and Units (Man) because everyContainer finds worn containers on units.
private _subContainers = everyContainer _container;
{
    _x params ["_className", "_subObj"];
    private _subResults = [_subObj] call FUNC(collectCargo);
    
    _allWeapons append (_subResults select 0);
    _allMagazines append (_subResults select 1);
    _allItems append (_subResults select 2);
    _allBackpacks append (_subResults select 3);
} forEach _subContainers;

// 2. Prepare Source Lists based on Container Type
private _wepsItemsInput = [];
private _looseItems = [];
private _looseMags = [];
private _looseBackpacks = [];

if (_container isKindOf "Man") then {
    // --- MAN (Unit/Dead Body) ---
    _wepsItemsInput = weaponsItems _container;
    
    // Equipped Gear
    _looseItems append (assignedItems _container);
    {
        if (_x != "") then { _looseItems pushBack _x; };
    } forEach [headgear _container, goggles _container, uniform _container, vest _container];
    
    // Backpack
    if (backpack _container != "") then {
        _looseBackpacks pushBack (backpack _container);
    };

    // Magazines (Equipped/in pockets)
    // Note: 'magazines' returns all mags including those in sub-containers? 
    // Actually, 'magazines' on a unit returns mags in uniform/vest/backpack.
    // 'everyContainer' recursion above handles contents of uniform/vest/backpack.
    // If we add 'magazines _container' here, we might duplicate?
    // Let's check: 
    // If I iterate sub-containers (vest) and collectCargo on it -> that gets mags inside vest.
    // 'magazines player' gets mags inside vest.
    // DUPLICATION RISK!
    // Solution: For Man, rely on 'everyContainer' recursion for stored items.
    // Does 'everyContainer' cover everything? No.
    // It covers Uniform, Vest, Backpack.
    // Are there any mags *not* in those? (e.g. loaded in weapon?)
    // Loaded mags are in 'weaponsItems'.
    // So we should NOT add 'magazines _container' separately if we recurse, 
    // OR we don't recurse on Man and just dump everything flattened?
    // 'everyContainer' gives us access to the container object.
    // If we use 'magazines', we get a list of strings, but we don't know where they are.
    // The safest way for Man is:
    // 1. Recursion (already done above) covers contents of Uniform/Vest/Backpack.
    // 2. We just need to add the Uniform/Vest/Backpack *Item Itself* (handled above in looseItems).
    // 3. And weapons/attachments.
    
    // So, _looseMags stays empty for Man?
    // Wait, what if they have no containers but hold a mag? (Not possible in Arma 3 inventory system really).
    // What about mags loaded in the gun? 'weaponsItems' covers that (index 4, 5).
    
} else {
    // --- VEHICLE / BOX ---
    _wepsItemsInput = weaponsItemsCargo _container;
    _looseItems = itemCargo _container;
    _looseMags = magazineCargo _container;
    _looseBackpacks = backpackCargo _container;
};

// 3. Process Weapons and strip attachments
{
    // _x is [name, suppressor, pointer, optic, [primMag], [secMag], bipod]
    // Or [name, suppressor, pointer, optic, [primMag], [secMag]]
    
    private _weaponEntry = _x;
    private _wepName = _weaponEntry select 0;
    if (_wepName != "") then {
        // Force base weapon class to ensure attachments are stripped when spawned
        private _baseWep = [_wepName] call BIS_fnc_baseWeapon;
        _allWeapons pushBack _baseWep;
    };

    // Attachments (indices 1:muzzle, 2:pointer, 3:optic, 6:bipod)
    {
        private _att = _weaponEntry param [_x, ""];
        if (_att isEqualType "" && {_att != ""}) then {
            _allItems pushBack _att;
        };
    } forEach [1, 2, 3, 6];

    // Magazines in weapon (indices 4:primary, 5:secondary)
    {
        private _magArr = _weaponEntry param [_x, []];
        if (_magArr isEqualType [] && {count _magArr > 0}) then {
            _allMagazines pushBack (_magArr select 0);
        };
    } forEach [4, 5];

} forEach _wepsItemsInput;

// 4. Append Loose Items
_allItems append _looseItems;
_allMagazines append _looseMags;
_allBackpacks append _looseBackpacks;

[_allWeapons, _allMagazines, _allItems, _allBackpacks]