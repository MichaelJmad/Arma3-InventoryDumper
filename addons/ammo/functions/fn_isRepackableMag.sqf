#include "..\script_component.hpp"

/*
    Author: MichaelJMAD
    Name: ivn_dumper_fnc_isRepackableMag
    Description:
        Strict infantry small-arms magazine validator.
        Allows multi-round infantry ballistic magazines and belts (rifles, SMGs, pistols, LMGs, shotguns)
        while rejecting single-shot ordnance (AT rockets, missiles, hand grenades, smokes, UGL 40mm, mines,
        flares, chemlights, laser batteries) and vehicle turret / minigun / pylon magazines (VehicleMagazine).
    Params:
        0: STRING - Magazine classname in CfgMagazines
    Returns:
        BOOL - True if valid repackable infantry ammunition magazine
*/

params [["_magClass", ""]];

if (_magClass == "") exitWith { false };

private _cfg = configFile >> "CfgMagazines" >> _magClass;
if (!isClass _cfg) exitWith { false };

// 1. Must be a public, multi-round magazine (excludes single-shot AT rockets, missiles, grenades, mines, charges)
if (getNumber (_cfg >> "scope") < 2) exitWith { false };
if (getNumber (_cfg >> "count") <= 1) exitWith { false };

// 2. Reject vehicle turret, coaxial, minigun, and aircraft pylon magazines
if (_magClass isKindOf ["VehicleMagazine", configFile >> "CfgMagazines"]) exitWith { false };

// 3. Must occupy infantry inventory weight & infantry slot type (type >= 256)
if (getNumber (_cfg >> "mass") <= 0) exitWith { false };
if (getNumber (_cfg >> "type") < 256) exitWith { false };

// 4. Projectile class must be infantry small-arms ballistic (BulletCore / Shotgun / SubmunitionBullet)
private _ammoClass = getText (_cfg >> "ammo");
if (_ammoClass == "") exitWith { false };

private _ammoRoot = configFile >> "CfgAmmo";
if (
    _ammoClass isKindOf ["RocketCore", _ammoRoot] ||
    {_ammoClass isKindOf ["MissileCore", _ammoRoot]} ||
    {_ammoClass isKindOf ["GrenadeCore", _ammoRoot]} ||
    {_ammoClass isKindOf ["ShellCore", _ammoRoot]} ||
    {_ammoClass isKindOf ["BombCore", _ammoRoot]} ||
    {_ammoClass isKindOf ["MineCore", _ammoRoot]} ||
    {_ammoClass isKindOf ["FlareCore", _ammoRoot]} ||
    {_ammoClass isKindOf ["SmokeShell", _ammoRoot]} ||
    {_ammoClass isKindOf ["Chemlight_base", _ammoRoot]} ||
    {_ammoClass isKindOf ["Laserbeam", _ammoRoot]}
) exitWith { false };

(
    _ammoClass isKindOf ["BulletCore", _ammoRoot] ||
    {_ammoClass isKindOf ["SubmunitionBullet", _ammoRoot]} ||
    {_ammoClass isKindOf ["ShotgunCore", _ammoRoot]}
)
