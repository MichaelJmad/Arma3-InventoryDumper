#include "..\script_component.hpp"

/*
    Author: MichaelJMAD
    Name: ivn_dumper_fnc_areCalibersCompatible
    Description:
        Canonical Caliber Compatibility Engine.
        Maps source and target magazines to canonical caliber identities across classnames,
        projectile classes in CfgAmmo, descriptionShort, displayName, and CfgMagazineWells.
        Guards against CfgAmmo base-class inheritance leaks (BulletBase, RocketBase, MissileBase)
        and ambiguous substring collisions.
    Params:
        0: STRING - Source magazine classname
        1: STRING - Target magazine classname
    Returns:
        BOOL - True if calibers match, false otherwise
*/

params ["_srcMag", "_tgtMag"];

if (_srcMag == "" || {_tgtMag == ""}) exitWith { false };
if (_srcMag == _tgtMag) exitWith { true };

// 1. Direct Projectile Match in CfgAmmo (strictly excluding generic engine base classes)
private _srcAmmo = getText (configFile >> "CfgMagazines" >> _srcMag >> "ammo");
private _tgtAmmo = getText (configFile >> "CfgMagazines" >> _tgtMag >> "ammo");

private _genericBases = [
    "default", "bulletcore", "bulletbase", "shotguncore", "shotgunbase",
    "submunitioncore", "submunitionbase", "submunitionbullet",
    "rocketcore", "rocketbase", "missilecore", "missilebase",
    "grenadecore", "grenadebase", "shellcore", "shellbase"
];

if (_srcAmmo != "" && {_tgtAmmo != ""} && {
    (_srcAmmo == _tgtAmmo) ||
    {!((toLower _tgtAmmo) in _genericBases) && {_srcAmmo isKindOf [_tgtAmmo, configFile >> "CfgAmmo"]}} ||
    {!((toLower _srcAmmo) in _genericBases) && {_tgtAmmo isKindOf [_srcAmmo, configFile >> "CfgAmmo"]}}
}) exitWith { true };

// 2. CBA / Engine MagazineWell Intersection
private _srcWells = getArray (configFile >> "CfgMagazines" >> _srcMag >> "magazineWell");
private _tgtWells = getArray (configFile >> "CfgMagazines" >> _tgtMag >> "magazineWell");
if (count _srcWells > 0 && {count _tgtWells > 0} && {count (_srcWells arrayIntersect _tgtWells) > 0}) exitWith { true };

// 3. Canonical Caliber Classification
private _fnc_getCaliberID = {
    params ["_magClass", "_ammoClass"];
    private _desc = getText (configFile >> "CfgMagazines" >> _magClass >> "descriptionShort");
    private _disp = getText (configFile >> "CfgMagazines" >> _magClass >> "displayName");
    private _raw = toLower format ["%1 %2 %3 %4", _magClass, _ammoClass, _desc, _disp];

    // 5.45x39mm Soviet (Checked early to avoid false 45 substring collisions)
    if (_raw find "545x39" >= 0 || {_raw find "5.45x39" >= 0} || {_raw find "5.45 mm" >= 0} || {_raw find "5.45mm" >= 0} || {_raw find "5.45" >= 0} || {_raw find "545_" >= 0} || {_raw find "ak74" >= 0} || {_raw find "rpk74" >= 0}) exitWith { "CAL_545x39" };

    // .45 ACP
    if ((_raw find "5.45" < 0 && {_raw find "545" < 0}) && {
        _raw find "45acp" >= 0 || {_raw find "45_acp" >= 0} || {_raw find "45 acp" >= 0} ||
        {_raw find ".45" >= 0} || {_raw find "45auto" >= 0} || {_raw find "45 auto" >= 0} ||
        {_raw find "4-five" >= 0} || {_raw find "45rnd" >= 0} || {_raw find "vermin" >= 0} ||
        {_raw find "45cal" >= 0} || {_raw find "45 cal" >= 0} || {_raw find "45_" >= 0} ||
        {_raw find "_45" >= 0} || {_raw find "1911" >= 0} || {_raw find "usp" >= 0} ||
        {_raw find "fnx" >= 0} || {_raw find "vector" >= 0} || {_raw find "ump45" >= 0} ||
        {_raw find "m1911" >= 0}
    }) exitWith { "CAL_45ACP" };

    // 6.5mm Grendel / Caseless / Cased
    if (_raw find "6.5" >= 0 || {_raw find "65x39" >= 0} || {_raw find "6.5x39" >= 0} || {_raw find "6.5 mm" >= 0} || {_raw find "6.5mm" >= 0} || {_raw find "6_5x39" >= 0} || {_raw find "650x39" >= 0} || {_raw find "65_" >= 0} || {_raw find "caseless_mag" >= 0} || {_raw find "caseless_green" >= 0} || {_raw find "katiba" >= 0} || {_raw find "mx_" >= 0} || {_raw find "type115" >= 0}) exitWith { "CAL_65MM" };

    // 5.56x45mm NATO
    if (_raw find "556x45" >= 0 || {_raw find "5.56x45" >= 0} || {_raw find "5.56 mm" >= 0} || {_raw find "5.56mm" >= 0} || {_raw find "556_" >= 0} || {_raw find "stanag" >= 0} || {_raw find "g36" >= 0} || {_raw find "minimi" >= 0} || {_raw find "m249" >= 0}) exitWith { "CAL_556MM" };

    // 7.62x51mm NATO / .308
    if (_raw find "762x51" >= 0 || {_raw find "7.62x51" >= 0} || {_raw find "7.62 mm nato" >= 0} || {_raw find "7.62 nato" >= 0} || {_raw find "762_51" >= 0} || {_raw find ".308" >= 0} || {_raw find "308win" >= 0} || {_raw find "_fal" >= 0} || {_raw find "fal_" >= 0} || {_raw find "fn fal" >= 0} || {_raw find "m14" >= 0} || {_raw find "m240" >= 0}) exitWith { "CAL_762x51" };

    // 7.62x39mm Soviet
    if (_raw find "762x39" >= 0 || {_raw find "7.62x39" >= 0} || {_raw find "762_39" >= 0} || {_raw find "ak47" >= 0} || {_raw find "akm" >= 0} || {_raw find "ak12" >= 0} || {_raw find "rpk" >= 0}) exitWith { "CAL_762x39" };

    // 7.62x54mmR Russian
    if (_raw find "762x54" >= 0 || {_raw find "7.62x54" >= 0} || {_raw find "762_54" >= 0} || {_raw find "svd" >= 0} || {_raw find "pkp" >= 0} || {_raw find "pkm" >= 0} || {_raw find "762x54r" >= 0}) exitWith { "CAL_762x54R" };

    // 9x19mm / 9x21mm Parabellum
    if (_raw find "9x19" >= 0 || {_raw find "9x21" >= 0} || {_raw find "9 mm" >= 0} || {_raw find "9mm" >= 0} || {_raw find "parabellum" >= 0} || {_raw find "mp5" >= 0} || {_raw find "_evo" >= 0} || {_raw find "evo_" >= 0} || {_raw find "scorpion" >= 0}) exitWith { "CAL_9MM" };

    // .300 Blackout
    if (_raw find "300blk" >= 0 || {_raw find "300 blk" >= 0} || {_raw find "300_blk" >= 0} || {_raw find "blackout" >= 0}) exitWith { "CAL_300BLK" };

    // .338 Lapua / Norma
    if (_raw find "338" >= 0 || {_raw find "lapua" >= 0} || {_raw find "mar10" >= 0} || {_raw find "mar-10" >= 0}) exitWith { "CAL_338" };

    // 9.3x64mm Brenneke (Navid / Cyrus)
    if (_raw find "93x64" >= 0 || {_raw find "9.3x64" >= 0} || {_raw find "9.3 mm" >= 0} || {_raw find "9.3mm" >= 0}) exitWith { "CAL_93x64" };

    // 12.7mm / .50 BMG
    if (_raw find "12.7x" >= 0 || {_raw find "12.7 mm" >= 0} || {_raw find "12.7mm" >= 0} || {_raw find "127x" >= 0} || {_raw find "12_7" >= 0} || {_raw find ".50 bmg" >= 0} || {_raw find "50bmg" >= 0} || {_raw find "50 bmg" >= 0} || {_raw find ".50cal" >= 0} || {_raw find ".50 cal" >= 0}) exitWith { "CAL_127MM" };

    // 12 Gauge Shotgun
    if (_raw find "12gauge" >= 0 || {_raw find "12 gauge" >= 0} || {_raw find "12ga" >= 0} || {_raw find "slug" >= 0} || {_raw find "pellet" >= 0}) exitWith { "CAL_12GA" };

    // 5.7x28mm (P90)
    if (_raw find "5.7x28" >= 0 || {_raw find "57x28" >= 0} || {_raw find "p90" >= 0}) exitWith { "CAL_57x28" };

    // 4.6x30mm (MP7)
    if (_raw find "4.6x30" >= 0 || {_raw find "46x30" >= 0} || {_raw find "mp7" >= 0}) exitWith { "CAL_46x30" };

    ""
};

private _srcCaliber = [_srcMag, _srcAmmo] call _fnc_getCaliberID;
private _tgtCaliber = [_tgtMag, _tgtAmmo] call _fnc_getCaliberID;

if (_srcCaliber != "" && {_tgtCaliber != ""}) exitWith {
    (_srcCaliber == _tgtCaliber)
};

false
