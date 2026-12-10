#include "..\script_component.hpp"

/*
    Author: MichaelJMAD
    Name: ivn_dumper_fnc_isScrollVisible
    Description:
        Determines if vanilla scroll menu actions should be displayed based on 
        the active ivn_dumper_interactionType setting.
    Params:
        0: OBJECT - Unit (defaults to player)
    Returns:
        BOOL - True if scroll menu should show, false otherwise
*/

params [["_unit", player]];

private _mode = missionNamespace getVariable [QGVAR(interactionType), 0];
private _hasAce = isClass (configFile >> "CfgPatches" >> "ace_interact_menu");

switch (_mode) do {
    case 0: { !_hasAce }; // Auto: Scroll only if ACE is missing
    case 1: { true };     // Scroll Menu Only
    case 2: { false };    // ACE Only
    case 3: { true };     // Both
    case 4: { false };    // Hotkeys Only (Both Menus Disabled)
    case 5: { false };    // Disabled
    default { !_hasAce };
};
