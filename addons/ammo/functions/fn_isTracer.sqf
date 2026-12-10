#include "..\script_component.hpp"

/*
    Author: MichaelJMAD
    Name: ivn_dumper_fnc_isTracer
    Description:
        Determines whether a magazine is a dedicated full-tracer magazine based on engine configs.
        Standard ball magazines with reload-warning tracers (tracersEvery = 0, lastRoundsTracer > 0)
        and standard mixed combat belts/drums (tracersEvery > 1, e.g. 100Rnd MX at 3 or 200Rnd Belt at 4)
        are classified as standard (non-tracer) magazines.
    Params:
        0: STRING - Magazine Classname
    Returns:
        BOOL - True if dedicated full-tracer magazine, false otherwise
*/

params [["_magClass", ""]];
if (_magClass == "") exitWith { false };

private _cfg = configFile >> "CfgMagazines" >> _magClass;
if (!isClass _cfg) exitWith { false };

// 1. Authoritative Engine CfgMagazines Attributes
private _tracersEvery = getNumber (_cfg >> "tracersEvery");
private _lastRounds   = getNumber (_cfg >> "lastRoundsTracer");
private _magCount     = getNumber (_cfg >> "count");

// Full tracer magazine: every round fired is a tracer
if (_tracersEvery == 1) exitWith { true };

// Full tracer magazine where lastRoundsTracer spans the entire magazine capacity
if (_magCount > 0 && {_lastRounds >= _magCount}) exitWith { true };

// Mixed periodic tracer belts/drums (e.g. 100Rnd MX tracersEvery=3, 200Rnd Belt tracersEvery=4, 4:1 M249 tracersEvery=5)
// These are standard ball/mixed combat magazines, NOT dedicated full-tracer magazines.
if (_tracersEvery > 1) exitWith { false };

// Standard ball magazines with reload-warning tracers only (e.g. 30Rnd STANAG tracersEvery=0, lastRoundsTracer=4)
if (_lastRounds > 0 && {_magCount > 0} && {_lastRounds < _magCount}) exitWith { false };

// 2. Fallback Semantic Parsing (only when tracersEvery == 0 and lastRoundsTracer == 0)
// Deliberately avoids ammo classname inspection (ball mags frequently share tracer-named ammo classes)
// and avoids color tokens like "_green"/"_yellow" (used by camo/faction ball mags like 30Rnd_65x39_caseless_green).
private _cls       = toLower _magClass;
private _disp      = toLower (getText (_cfg >> "displayName"));
private _dispShort = toLower (getText (_cfg >> "displayNameShort"));

if (_disp find "reload tracer" >= 0 || {_disp find "mixed" >= 0} || {_cls find "mixed" >= 0}) exitWith { false };

if (_dispShort in ["tracer", "tracers", "ir-dim", "tracer red", "tracer green", "tracer yellow"]) exitWith { true };

(_cls find "_tracer" >= 0 || {_cls find "tracer_" >= 0} || {_disp find "tracer" >= 0})
