#include "script_component.hpp"

/*
    Author: MichaelJMAD
    Name: XEH_postInit.sqf
    Description:
        Post-initialization script for Inventory Dumper: Logistics Edition.
        Initializes ACE actions, attaches scroll menu event handlers to the player,
        and starts the periodic watchdog loop.
*/

if (hasInterface) then {
    // 1. Initialize ACE Actions across classes
    call FUNC(setupAceActions);

    // 2. Standard CBA Unit event for player spawn, respawn, and team switches
    [
        "unit",
        {
            params ["_newUnit", "_oldUnit"];
            if (isNull _newUnit) exitWith {};

            [_newUnit] call FUNC(setupPlayerActions);
        },
        true
    ] call CBA_fnc_addPlayerEventHandler;

    // 3. Periodic Watchdog Loop (Every 5 seconds)
    // Ensures scroll menu actions remain bound even if removed by external scripts
    [
        {
            private _unit = player;
            if (isNull _unit || {!alive _unit}) exitWith {};

            if (!([_unit] call FUNC(isScrollVisible))) exitWith {};

            private _dumpID = _unit getVariable [QGVAR(dumpActionID), -1];
            private _collectID = _unit getVariable [QGVAR(collectActionID), -1];
            private _actions = actionIDs _unit;

            if (_dumpID == -1 || {!(_dumpID in _actions)} || 
                {_collectID == -1} || {!(_collectID in _actions)}) then {
                [_unit] call FUNC(setupPlayerActions);
            };
        },
        5,
        []
    ] call CBA_fnc_addPerFrameHandler;
};
