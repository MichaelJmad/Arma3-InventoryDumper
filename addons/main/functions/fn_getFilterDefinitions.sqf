#include "..\script_component.hpp"

/*
    Author: MichaelJMAD
    Name: ivn_dumper_fnc_getFilterDefinitions
    Description:
        Returns the decoupled filter registry dictionary for selective cargo sweeps.
        Allows easy addition, removal, and customization of filter categories.
    Returns:
        ARRAY of Filter Definitions:
        [
            0: STRING - Filter ID
            1: STRING - Localized Display Name
            2: CODE   - Condition evaluation closure: params ["_itemClass"]; returns BOOL
        ]
*/

[
    [
        "all",
        localize "STR_ivn_dumper_Filter_All",
        { true }
    ],
    [
        "ammo",
        localize "STR_ivn_dumper_Filter_Ammo",
        {
            params ["_itemClass"];
            (_itemClass isKindOf ["CA_Magazine", configFile >> "CfgMagazines"]) ||
            {_itemClass isKindOf ["Default", configFile >> "CfgAmmo"]} ||
            {_itemClass isKindOf ["Default", configFile >> "CfgMagazines"]}
        }
    ],
    [
        "medical",
        localize "STR_ivn_dumper_Filter_Medical",
        {
            params ["_itemClass"];
            private _lower = toLower _itemClass;
            (_lower in ["firstaidkit", "medikit"]) ||
            {_lower find "ace_" == 0 && {_lower find "bandage" >= 0 || _lower find "morphine" >= 0 || _lower find "epinephrine" >= 0 || _lower find "blood" >= 0 || _lower find "tourniquet" >= 0 || _lower find "splint" >= 0 || _lower find "saline" >= 0 || _lower find "plasma" >= 0}}
        }
    ],
    [
        "weapons",
        localize "STR_ivn_dumper_Filter_Weapons",
        {
            params ["_itemClass"];
            (_itemClass isKindOf ["Rifle", configFile >> "CfgWeapons"]) ||
            {_itemClass isKindOf ["Pistol", configFile >> "CfgWeapons"]} ||
            {_itemClass isKindOf ["Launcher", configFile >> "CfgWeapons"]} ||
            {_itemClass isKindOf ["ItemCore", configFile >> "CfgWeapons"]}
        }
    ],
    [
        "equipment",
        localize "STR_ivn_dumper_Filter_Equipment",
        {
            params ["_itemClass"];
            (_itemClass isKindOf ["Vest_Camo_Base", configFile >> "CfgWeapons"]) ||
            {_itemClass isKindOf ["Uniform_Base", configFile >> "CfgWeapons"]} ||
            {_itemClass isKindOf ["H_HelmetB", configFile >> "CfgWeapons"]} ||
            {_itemClass isKindOf ["Bag_Base", configFile >> "CfgVehicles"]}
        }
    ]
]
