#include "script_component.hpp"

/*
    Author: MichaelJMAD
    Name: XEH_preInit.sqf
    Description:
        Pre-initialization script for Inventory Dumper: Logistics Edition.
        Registers all CBA Addon Settings and Keybinds across all modular sub-components.
*/

// ============================================================================
// 1. GENERAL & INTERACTION SETTINGS
// ============================================================================
[
    QGVAR(interactionType),
    "LIST",
    [localize "STR_ivn_dumper_InteractionType", localize "STR_ivn_dumper_InteractionType_Desc"],
    [localize "STR_ivn_dumper_Category", localize "STR_ivn_dumper_Category_General"],
    [
        [0, 1, 2, 3, 4, 5],
        [
            localize "STR_ivn_dumper_Interaction_Auto",
            localize "STR_ivn_dumper_Interaction_ScrollOnly",
            localize "STR_ivn_dumper_Interaction_AceOnly",
            localize "STR_ivn_dumper_Interaction_Both",
            localize "STR_ivn_dumper_Interaction_HotkeysOnly",
            localize "STR_ivn_dumper_Interaction_Disabled"
        ],
        0
    ],
    true
] call CBA_fnc_addSetting;

[
    QGVAR(ignoreLocked),
    "CHECKBOX",
    [localize "STR_ivn_dumper_IgnoreLocked", localize "STR_ivn_dumper_IgnoreLocked_Desc"],
    [localize "STR_ivn_dumper_Category", localize "STR_ivn_dumper_Category_General"],
    true,
    true
] call CBA_fnc_addSetting;

[
    QGVAR(interruptOnAction),
    "CHECKBOX",
    [localize "STR_ivn_dumper_InterruptOnAction", localize "STR_ivn_dumper_InterruptOnAction_Desc"],
    [localize "STR_ivn_dumper_Category", localize "STR_ivn_dumper_Category_General"],
    true,
    true
] call CBA_fnc_addSetting;

[
    QGVAR(useCustomProgressBar),
    "CHECKBOX",
    [localize "STR_ivn_dumper_UseCustomProgressBar", localize "STR_ivn_dumper_UseCustomProgressBar_Desc"],
    [localize "STR_ivn_dumper_Category", localize "STR_ivn_dumper_Category_General"],
    true,
    false
] call CBA_fnc_addSetting;

// ============================================================================
// 2. TIMING & INTERRUPTION SETTINGS
// ============================================================================
[
    QGVAR(dumpDuration),
    "SLIDER",
    [localize "STR_ivn_dumper_DumpDuration", localize "STR_ivn_dumper_DumpDuration_Desc"],
    [localize "STR_ivn_dumper_Category", localize "STR_ivn_dumper_Category_Timing"],
    [0, 30, 3, 1],
    true
] call CBA_fnc_addSetting;

[
    QGVAR(enableDumpScaling),
    "CHECKBOX",
    [localize "STR_ivn_dumper_EnableDumpScaling", localize "STR_ivn_dumper_EnableDumpScaling_Desc"],
    [localize "STR_ivn_dumper_Category", localize "STR_ivn_dumper_Category_Timing"],
    true,
    true
] call CBA_fnc_addSetting;

[
    QGVAR(enableCollectScaling),
    "CHECKBOX",
    [localize "STR_ivn_dumper_EnableCollectScaling", localize "STR_ivn_dumper_EnableCollectScaling_Desc"],
    [localize "STR_ivn_dumper_Category", localize "STR_ivn_dumper_Category_Timing"],
    true,
    true
] call CBA_fnc_addSetting;

[
    QGVAR(timeGround),
    "SLIDER",
    [localize "STR_ivn_dumper_TimeGround", localize "STR_ivn_dumper_TimeGround_Desc"],
    [localize "STR_ivn_dumper_Category", localize "STR_ivn_dumper_Category_Timing"],
    [0, 5, 0.5, 1],
    true
] call CBA_fnc_addSetting;

[
    QGVAR(timeBody),
    "SLIDER",
    [localize "STR_ivn_dumper_TimeBody", localize "STR_ivn_dumper_TimeBody_Desc"],
    [localize "STR_ivn_dumper_Category", localize "STR_ivn_dumper_Category_Timing"],
    [0, 10, 1.5, 1],
    true
] call CBA_fnc_addSetting;

[
    QGVAR(timeVehicle),
    "SLIDER",
    [localize "STR_ivn_dumper_TimeVehicle", localize "STR_ivn_dumper_TimeVehicle_Desc"],
    [localize "STR_ivn_dumper_Category", localize "STR_ivn_dumper_Category_Timing"],
    [0, 15, 3.0, 1],
    true
] call CBA_fnc_addSetting;

[
    QGVAR(maxDuration),
    "SLIDER",
    [localize "STR_ivn_dumper_MaxDuration", localize "STR_ivn_dumper_MaxDuration_Desc"],
    [localize "STR_ivn_dumper_Category", localize "STR_ivn_dumper_Category_Timing"],
    [1, 60, 30.0, 1],
    true
] call CBA_fnc_addSetting;

// ============================================================================
// 3. DUMP MODULE SETTINGS
// ============================================================================
[
    QGVAR(enableDump),
    "CHECKBOX",
    [localize "STR_ivn_dumper_EnableDump", localize "STR_ivn_dumper_EnableDump_Desc"],
    [localize "STR_ivn_dumper_Category", localize "STR_ivn_dumper_Category_Dump"],
    true,
    true
] call CBA_fnc_addSetting;

// ============================================================================
// 4. COLLECT MODULE SETTINGS
// ============================================================================
[
    QGVAR(enableCollect),
    "CHECKBOX",
    [localize "STR_ivn_dumper_EnableCollect", localize "STR_ivn_dumper_EnableCollect_Desc"],
    [localize "STR_ivn_dumper_Category", localize "STR_ivn_dumper_Category_Collect"],
    true,
    true
] call CBA_fnc_addSetting;

[
    QGVAR(collectRadius),
    "SLIDER",
    [localize "STR_ivn_dumper_CollectRadius", localize "STR_ivn_dumper_CollectRadius_Desc"],
    [localize "STR_ivn_dumper_Category", localize "STR_ivn_dumper_Category_Collect"],
    [1, 50, 15, 0],
    true
] call CBA_fnc_addSetting;

[
    QGVAR(collectGround),
    "CHECKBOX",
    [localize "STR_ivn_dumper_CollectGround", localize "STR_ivn_dumper_CollectGround_Desc"],
    [localize "STR_ivn_dumper_Category", localize "STR_ivn_dumper_Category_Collect"],
    true,
    true
] call CBA_fnc_addSetting;

[
    QGVAR(collectBodies),
    "CHECKBOX",
    [localize "STR_ivn_dumper_CollectBodies", localize "STR_ivn_dumper_CollectBodies_Desc"],
    [localize "STR_ivn_dumper_Category", localize "STR_ivn_dumper_Category_Collect"],
    true,
    true
] call CBA_fnc_addSetting;

[
    QGVAR(collectVehicles),
    "CHECKBOX",
    [localize "STR_ivn_dumper_CollectVehicles", localize "STR_ivn_dumper_CollectVehicles_Desc"],
    [localize "STR_ivn_dumper_Category", localize "STR_ivn_dumper_Category_Collect"],
    false,
    true
] call CBA_fnc_addSetting;

// ============================================================================
// 5. TRANSFER MODULE SETTINGS
// ============================================================================
[
    QGVAR(enableTransferWalk),
    "CHECKBOX",
    [localize "STR_ivn_dumper_EnableTransferWalk", localize "STR_ivn_dumper_EnableTransferWalk_Desc"],
    [localize "STR_ivn_dumper_Category", localize "STR_ivn_dumper_Category_Transfer"],
    true,
    true
] call CBA_fnc_addSetting;

[
    QGVAR(enableTransferRadius),
    "CHECKBOX",
    [localize "STR_ivn_dumper_EnableTransferRadius", localize "STR_ivn_dumper_EnableTransferRadius_Desc"],
    [localize "STR_ivn_dumper_Category", localize "STR_ivn_dumper_Category_Transfer"],
    true,
    true
] call CBA_fnc_addSetting;

[
    QGVAR(transferRadius),
    "SLIDER",
    [localize "STR_ivn_dumper_TransferRadius", localize "STR_ivn_dumper_TransferRadius_Desc"],
    [localize "STR_ivn_dumper_Category", localize "STR_ivn_dumper_Category_Transfer"],
    [5, 50, 25, 1],
    true
] call CBA_fnc_addSetting;

[
    QGVAR(enableTransferSound),
    "CHECKBOX",
    [localize "STR_ivn_dumper_EnableTransferSound", localize "STR_ivn_dumper_EnableTransferSound_Desc"],
    [localize "STR_ivn_dumper_Category", localize "STR_ivn_dumper_Category_Transfer"],
    true,
    false
] call CBA_fnc_addSetting;

// ============================================================================
// 6. CAPACITY / WEIGHT OVERRIDE SETTINGS
// ============================================================================
[
    QGVAR(enableCapacityOverride),
    "CHECKBOX",
    [localize "STR_ivn_dumper_EnableCapacityOverride", localize "STR_ivn_dumper_EnableCapacityOverride_Desc"],
    [localize "STR_ivn_dumper_Category", localize "STR_ivn_dumper_Category_Capacity"],
    true,
    true
] call CBA_fnc_addSetting;

[
    QGVAR(capacityMultiplier),
    "SLIDER",
    [localize "STR_ivn_dumper_CapacityMultiplier", localize "STR_ivn_dumper_CapacityMultiplier_Desc"],
    [localize "STR_ivn_dumper_Category", localize "STR_ivn_dumper_Category_Capacity"],
    [1.0, 10.0, 2.0, 1],
    true
] call CBA_fnc_addSetting;

// ============================================================================
// 7. AMMO & MAGAZINE LOGISTICS SETTINGS
// ============================================================================
[
    QGVAR(enableAmmoModule),
    "CHECKBOX",
    [localize "STR_ivn_ammo_EnableAmmoModule", localize "STR_ivn_ammo_EnableAmmoModule_Desc"],
    [localize "STR_ivn_dumper_Category", localize "STR_ivn_dumper_Category_Ammo"],
    true,
    true
] call CBA_fnc_addSetting;

[
    QGVAR(enableTacticalModes),
    "CHECKBOX",
    [localize "STR_ivn_ammo_EnableTacticalModes", localize "STR_ivn_ammo_EnableTacticalModes_Desc"],
    [localize "STR_ivn_dumper_Category", localize "STR_ivn_dumper_Category_Ammo"],
    true,
    true
] call CBA_fnc_addSetting;

[
    QGVAR(strictTracerCheck),
    "CHECKBOX",
    [localize "STR_ivn_ammo_StrictTracerCheck", localize "STR_ivn_ammo_StrictTracerCheck_Desc"],
    [localize "STR_ivn_dumper_Category", localize "STR_ivn_dumper_Category_Ammo"],
    true,
    true
] call CBA_fnc_addSetting;

[
    QGVAR(enableAmmoSound),
    "CHECKBOX",
    [localize "STR_ivn_ammo_EnableAmmoSound", localize "STR_ivn_ammo_EnableAmmoSound_Desc"],
    [localize "STR_ivn_dumper_Category", localize "STR_ivn_dumper_Category_Ammo"],
    true,
    false
] call CBA_fnc_addSetting;

// ============================================================================
// 8. CBA KEYBINDINGS (Default: Blank / Unassigned)
// ============================================================================
[
    localize "STR_ivn_dumper_Category",
    QGVAR(key_dump),
    localize "STR_ivn_dumper_Key_Dump",
    {
        if (missionNamespace getVariable [QGVAR(enableDump), true]) then { call FUNC(dump); };
        true
    },
    {},
    [nil, [false, false, false]]
] call CBA_fnc_addKeybind;

[
    localize "STR_ivn_dumper_Category",
    QGVAR(key_collect),
    localize "STR_ivn_dumper_Key_Collect",
    {
        if (missionNamespace getVariable [QGVAR(enableCollect), true]) then { call FUNC(collect); };
        true
    },
    {},
    [nil, [false, false, false]]
] call CBA_fnc_addKeybind;

[
    localize "STR_ivn_dumper_Category",
    QGVAR(key_transfer),
    localize "STR_ivn_dumper_Key_Transfer",
    {
        if (missionNamespace getVariable [QGVAR(enableTransferWalk), true]) then { [cursorObject] call FUNC(transferWalk); };
        true
    },
    {},
    [nil, [false, false, false]]
] call CBA_fnc_addKeybind;

[
    localize "STR_ivn_dumper_Category",
    QGVAR(key_ammoRepack),
    localize "STR_ivn_ammo_Key_Repack",
    {
        if (missionNamespace getVariable [QGVAR(enableAmmoModule), true]) then { call FUNC(openAmmoRepackGUI); };
        true
    },
    {},
    [nil, [false, false, false]]
] call CBA_fnc_addKeybind;

[
    localize "STR_ivn_dumper_Category",
    QGVAR(key_consolidate),
    localize "STR_ivn_ammo_Key_Consolidate",
    {
        if (missionNamespace getVariable [QGVAR(enableAmmoModule), true]) then { call FUNC(consolidateMagazines); };
        true
    },
    {},
    [nil, [false, false, false]]
] call CBA_fnc_addKeybind;

// ============================================================================
// 9. CENTRALIZED ANIMATED PROGRESS ICON FRAME REGISTRY (6 FPS, PER-MODULE)
// ============================================================================
private _fallbackIcon = "\main\ui\icon_inventory_dumper_ca.paa";

GVAR(animIcons_dump) = if (isClass (configFile >> "CfgPatches" >> QGVAR(dump))) then {
    [
        "\dump\ui\icon_dumper_anim_01_ca.paa",
        "\dump\ui\icon_dumper_anim_02_ca.paa",
        "\dump\ui\icon_dumper_anim_03_ca.paa",
        "\dump\ui\icon_dumper_anim_04_ca.paa"
    ]
} else {
    _fallbackIcon
};

GVAR(animIcons_collect) = if (isClass (configFile >> "CfgPatches" >> QGVAR(collect))) then {
    [
        "\collect\ui\icon_collect_anim_01_ca.paa",
        "\collect\ui\icon_collect_anim_02_ca.paa",
        "\collect\ui\icon_collect_anim_03_ca.paa",
        "\collect\ui\icon_collect_anim_04_ca.paa"
    ]
} else {
    _fallbackIcon
};

GVAR(animIcons_transfer) = if (isClass (configFile >> "CfgPatches" >> QGVAR(transfer))) then {
    [
        "\transfer\ui\icon_transfer_walk_01_ca.paa",
        "\transfer\ui\icon_transfer_walk_02_ca.paa",
        "\transfer\ui\icon_transfer_walk_03_ca.paa",
        "\transfer\ui\icon_transfer_walk_04_ca.paa"
    ]
} else {
    _fallbackIcon
};

GVAR(animIcons_ammo) = if (isClass (configFile >> "CfgPatches" >> QGVAR(ammo))) then {
    [
        "\ammo\ui\icon_mag_reload_anim_01_ca.paa",
        "\ammo\ui\icon_mag_reload_anim_02_ca.paa",
        "\ammo\ui\icon_mag_reload_anim_03_ca.paa",
        "\ammo\ui\icon_mag_reload_anim_04_ca.paa"
    ]
} else {
    _fallbackIcon
};
