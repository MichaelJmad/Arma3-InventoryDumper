#include "..\script_component.hpp"

/*
    Author: MichaelJMAD
    Name: ivn_dumper_fnc_getItemMass
    Description:
        Resolves the accurate Arma 3 engine config mass for a weapon, magazine, item, or backpack.
        Avoids inflated hardcoded fallbacks on legitimate 0-mass items (maps, watches, radios, compasses)
        so script load accounting stays aligned with engine loadAbs.
    Params:
        0: STRING - Classname
        1: STRING - Category ("weapon", "magazine", "item", "backpack")
    Returns:
        NUMBER - Exact config mass (>= 0)
*/

params [["_item", ""], ["_type", "item"]];

if (_item == "") exitWith { 0 };

private _mass = 0;
private _found = false;

switch (_type) do {
    case "weapon": {
        private _cfg = configFile >> "CfgWeapons" >> _item;
        if (isClass _cfg) then {
            if (isNumber (_cfg >> "WeaponSlotsInfo" >> "mass")) then {
                _mass = getNumber (_cfg >> "WeaponSlotsInfo" >> "mass");
                _found = true;
            } else {
                if (isNumber (_cfg >> "ItemInfo" >> "mass")) then {
                    _mass = getNumber (_cfg >> "ItemInfo" >> "mass");
                    _found = true;
                } else {
                    if (isNumber (_cfg >> "mass")) then {
                        _mass = getNumber (_cfg >> "mass");
                        _found = true;
                    };
                };
            };
        };
        if (!_found) then { _mass = 40; };
    };
    case "magazine": {
        private _cfg = configFile >> "CfgMagazines" >> _item;
        if (isClass _cfg && {isNumber (_cfg >> "mass")}) then {
            _mass = getNumber (_cfg >> "mass");
            _found = true;
        };
        if (!_found) then { _mass = 8; };
    };
    case "item": {
        private _cfgW = configFile >> "CfgWeapons" >> _item;
        private _cfgG = configFile >> "CfgGlasses" >> _item;
        private _cfgV = configFile >> "CfgVehicles" >> _item;
        if (isClass _cfgW) then {
            if (isNumber (_cfgW >> "ItemInfo" >> "mass")) then {
                _mass = getNumber (_cfgW >> "ItemInfo" >> "mass");
                _found = true;
            } else {
                if (isNumber (_cfgW >> "WeaponSlotsInfo" >> "mass")) then {
                    _mass = getNumber (_cfgW >> "WeaponSlotsInfo" >> "mass");
                    _found = true;
                } else {
                    if (isNumber (_cfgW >> "mass")) then {
                        _mass = getNumber (_cfgW >> "mass");
                        _found = true;
                    };
                };
            };
        } else {
            if (isClass _cfgG && {isNumber (_cfgG >> "mass")}) then {
                _mass = getNumber (_cfgG >> "mass");
                _found = true;
            } else {
                if (isClass _cfgV && {isNumber (_cfgV >> "mass")}) then {
                    _mass = getNumber (_cfgV >> "mass");
                    _found = true;
                };
            };
        };
        if (!_found) then { _mass = 2; };
    };
    case "backpack": {
        private _cfg = configFile >> "CfgVehicles" >> _item;
        if (isClass _cfg && {isNumber (_cfg >> "mass")}) then {
            _mass = getNumber (_cfg >> "mass");
            _found = true;
        };
        if (!_found) then { _mass = 30; };
    };
};

(_mass max 0)
