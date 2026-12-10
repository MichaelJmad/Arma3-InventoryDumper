#include "..\script_component.hpp"

/*
    Author: MichaelJMAD
    Name: ivn_dumper_fnc_isAceVisible
    Description:
        Determines if ACE interaction menu items should be displayed based on 
        the active ivn_dumper_interactionType setting.
    Params:
        0: OBJECT - Unit (defaults to player)
    Returns:
        BOOL - True if ACE action should show, false otherwise
*/

params [["_unit", player]];

private _mode = missionNamespace getVariable [QGVAR(interactionType), 0];

switch (_mode) do {
    case 0: { true };     // Auto
    case 1: { false };    // Scroll Only
    case 2: { true };     // ACE Only
    case 3: { true };     // Both
    case 4: { false };    // Hotkeys Only (Both Menus Disabled)
    case 5: { false };    // Disabled
    default { true };
};
