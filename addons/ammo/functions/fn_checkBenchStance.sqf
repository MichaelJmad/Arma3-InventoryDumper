#include "..\script_component.hpp"

/*
    Author: MichaelJMAD
    Name: ivn_dumper_fnc_checkBenchStance
    Description:
        Determines whether the player qualifies for Bench Repack Mode
        (100% round retention / zero fumble chance).
        Qualifies if player is Crouching, Prone, or within 2.5m of a friendly container/vehicle.
    Returns:
        BOOL - True if in Bench Mode, false if in Combat Mode
*/

private _tacticalModes = missionNamespace getVariable [QGVAR(enableTacticalModes), true];
if (!_tacticalModes) exitWith { true }; // If disabled, always 100% bench mode

private _player = player;
if (isNull _player || {!alive _player}) exitWith { false };

// 1. Stance Check (Crouching or Prone)
private _stance = stance _player;
if (_stance in ["CROUCH", "PRONE"]) exitWith { true };

// 2. Proximity Check (Standing within 2.5m of a container or vehicle)
private _nearbyContainers = nearestObjects [_player, ["LandVehicle", "Air", "Ship", "ReammoBox_F"], 2.5];
if (count _nearbyContainers > 0) exitWith { true };

false
