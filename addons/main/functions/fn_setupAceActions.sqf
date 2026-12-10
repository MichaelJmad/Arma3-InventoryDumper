#include "..\script_component.hpp"

/*
    Author: MichaelJMAD
    Name: ivn_dumper_fnc_setupAceActions
    Description:
        Dynamically registers ACE3 interaction menu actions across dead casualties,
        containers, vehicles, and seated player equipment self-actions.
        Properly hooks into ["ACE_MainActions"] and ["ACE_SelfActions", "ACE_Equipment"].
    Params:
        None
    Returns:
        BOOL - True if ACE actions initialized, false if ACE absent
*/

if (!isClass (configFile >> "CfgPatches" >> "ace_interact_menu")) exitWith { false };
if (!isNil QGVAR(ace_actions_initialized)) exitWith { true };
GVAR(ace_actions_initialized) = true;

private _iconFallback = "\main\ui\icon_inventory_dumper_ca.paa";
private _iconDump     = if (isClass (configFile >> "CfgPatches" >> QGVAR(dump))) then { "\dump\ui\icon_inventory_dumper_ca.paa" } else { _iconFallback };
private _iconCollect  = if (isClass (configFile >> "CfgPatches" >> QGVAR(collect))) then { "\collect\ui\icon_collect_ca.paa" } else { _iconFallback };
private _iconTransfer = if (isClass (configFile >> "CfgPatches" >> QGVAR(transfer))) then { "\transfer\ui\icon_transfer_ca.paa" } else { _iconFallback };
private _iconAmmo     = if (isClass (configFile >> "CfgPatches" >> QGVAR(ammo))) then { "\ammo\ui\icon_mag_reload_ca.paa" } else { _iconFallback };

// ============================================================================
// 1. CASUALTIES (CAManBase - Dead Bodies)
// ============================================================================
private _aceDumpBodyAction = [
    QGVAR(ace_dump_body),
    localize "STR_ivn_dumper_Action_StripCasualty",
    _iconDump,
    {
        params ["_target", "_player"];
        if (!isNil 'ivn_dumper_fnc_dump') then { [_target] call FUNC(dump); };
    },
    {
        params ["_target", "_player"];
        (missionNamespace getVariable [QGVAR(enableDump), true]) && {
            !isNil 'ivn_dumper_fnc_canDump' && {
                [_player] call FUNC(isAceVisible) && {
                    [_player, _target] call FUNC(canDump)
                }
            }
        }
    }
] call ace_interact_menu_fnc_createAction;

[
    "CAManBase",
    0,
    ["ACE_MainActions"],
    _aceDumpBodyAction,
    true
] call ace_interact_menu_fnc_addActionToClass;

// ============================================================================
// 2. VEHICLES & CONTAINERS (World Interaction -> ACE_MainActions)
// ============================================================================
private _aceDumpContainerAction = [
    QGVAR(ace_dump_container),
    localize "STR_ivn_dumper_Action_Dump",
    _iconDump,
    {
        params ["_target", "_player"];
        if (!isNil 'ivn_dumper_fnc_dump') then { [_target] call FUNC(dump); };
    },
    {
        params ["_target", "_player"];
        (missionNamespace getVariable [QGVAR(enableDump), true]) && {
            !isNil 'ivn_dumper_fnc_canDump' && {
                [_player] call FUNC(isAceVisible) && {
                    [_player, _target] call FUNC(canDump)
                }
            }
        }
    }
] call ace_interact_menu_fnc_createAction;

private _aceCollectContainerAction = [
    QGVAR(ace_collect_container),
    localize "STR_ivn_dumper_Action_Collect",
    _iconCollect,
    {
        params ["_target", "_player"];
        if (!isNil 'ivn_dumper_fnc_collect') then { [_target] call FUNC(collect); };
    },
    {
        params ["_target", "_player"];
        (missionNamespace getVariable [QGVAR(enableCollect), true]) && {
            !isNil 'ivn_dumper_fnc_canCollect' && {
                [_player] call FUNC(isAceVisible) && {
                    [_player, _target] call FUNC(canCollect)
                }
            }
        }
    }
] call ace_interact_menu_fnc_createAction;

// Transfer: Tag Source
private _aceTransferTagAction = [
    QGVAR(ace_transfer_tag),
    localize "STR_ivn_dumper_Action_TagSource",
    _iconTransfer,
    {
        params ["_target", "_player"];
        if (!isNil 'ivn_dumper_fnc_transferWalk') then { [_target, "tag"] call FUNC(transferWalk); };
    },
    {
        params ["_target", "_player"];
        (missionNamespace getVariable [QGVAR(enableTransferWalk), true]) && {
            !isNil 'ivn_dumper_fnc_canTransfer' && {
                [_player] call FUNC(isAceVisible) && {
                    isNull (_player getVariable [QGVAR(transferTicket), [objNull]] select 0) && {
                        [_player, _target] call FUNC(canTransfer)
                    }
                }
            }
        }
    }
] call ace_interact_menu_fnc_createAction;

// Transfer: Deposit from Tagged Source
private _aceTransferDepositAction = [
    QGVAR(ace_transfer_deposit),
    localize "STR_ivn_dumper_Action_TransferTo",
    _iconTransfer,
    {
        params ["_target", "_player"];
        if (!isNil 'ivn_dumper_fnc_transferWalk') then { [_target, "deposit"] call FUNC(transferWalk); };
    },
    {
        params ["_target", "_player"];
        (missionNamespace getVariable [QGVAR(enableTransferWalk), true]) && {
            !isNil 'ivn_dumper_fnc_canTransfer' && {
                [_player] call FUNC(isAceVisible) && {
                    private _src = _player getVariable [QGVAR(transferTicket), [objNull]] select 0;
                    !isNull _src && {_src != _target && {
                        [_player, _target] call FUNC(canTransfer)
                    }}
                }
            }
        }
    }
] call ace_interact_menu_fnc_createAction;

// Register on root container classes
private _rootContainerClasses = [
    "LandVehicle",
    "Air",
    "Ship",
    "ReammoBox_F"
];

{
    [
        _x,
        0,
        ["ACE_MainActions"],
        _aceDumpContainerAction,
        true
    ] call ace_interact_menu_fnc_addActionToClass;

    [
        _x,
        0,
        ["ACE_MainActions"],
        _aceCollectContainerAction,
        true
    ] call ace_interact_menu_fnc_addActionToClass;

    [
        _x,
        0,
        ["ACE_MainActions"],
        _aceTransferTagAction,
        true
    ] call ace_interact_menu_fnc_addActionToClass;

    [
        _x,
        0,
        ["ACE_MainActions"],
        _aceTransferDepositAction,
        true
    ] call ace_interact_menu_fnc_addActionToClass;
} forEach _rootContainerClasses;

// ============================================================================
// 3. SEATED PLAYER SELF-INTERACTIONS (Inside Vehicle)
// ============================================================================
private _aceDumpSelfVehicleAction = [
    QGVAR(ace_dump_self_veh),
    localize "STR_ivn_dumper_Action_DumpVehicle",
    _iconDump,
    {
        if (!isNil 'ivn_dumper_fnc_dump') then { [vehicle player] call FUNC(dump); };
    },
    {
        params ["_target", "_player"];
        (missionNamespace getVariable [QGVAR(enableDump), true]) && {
            !isNil 'ivn_dumper_fnc_canDump' && {
                [_player] call FUNC(isAceVisible) && {
                    vehicle _player != _player && {
                        [_player, vehicle _player] call FUNC(canDump)
                    }
                }
            }
        }
    }
] call ace_interact_menu_fnc_createAction;

private _aceCollectSelfVehicleAction = [
    QGVAR(ace_collect_self_veh),
    localize "STR_ivn_dumper_Action_CollectVehicle",
    _iconCollect,
    {
        if (!isNil 'ivn_dumper_fnc_collect') then { [vehicle player] call FUNC(collect); };
    },
    {
        params ["_target", "_player"];
        (missionNamespace getVariable [QGVAR(enableCollect), true]) && {
            !isNil 'ivn_dumper_fnc_canCollect' && {
                [_player] call FUNC(isAceVisible) && {
                    vehicle _player != _player && {
                        [_player, vehicle _player] call FUNC(canCollect)
                    }
                }
            }
        }
    }
] call ace_interact_menu_fnc_createAction;

// Add to CAManBase self-actions under ACE_Equipment
[
    "CAManBase",
    1,
    ["ACE_SelfActions", "ACE_Equipment"],
    _aceDumpSelfVehicleAction,
    true
] call ace_interact_menu_fnc_addActionToClass;

[
    "CAManBase",
    1,
    ["ACE_SelfActions", "ACE_Equipment"],
    _aceCollectSelfVehicleAction,
    true
] call ace_interact_menu_fnc_addActionToClass;

// ============================================================================
// 4. AMMO & MAGAZINE LOGISTICS (Self Actions)
// ============================================================================
private _aceAmmoRepackAction = [
    QGVAR(ace_ammo_repack),
    localize "STR_ivn_ammo_Action_RepackGUI",
    _iconAmmo,
    {
        if (!isNil 'ivn_dumper_fnc_openAmmoRepackGUI') then { call FUNC(openAmmoRepackGUI); };
    },
    {
        params ["_target", "_player"];
        (missionNamespace getVariable [QGVAR(enableAmmoModule), true]) && {
            !isNil 'ivn_dumper_fnc_openAmmoRepackGUI' && {
                [_player] call FUNC(isAceVisible)
            }
        }
    }
] call ace_interact_menu_fnc_createAction;

private _aceAmmoConsolidateAction = [
    QGVAR(ace_ammo_consolidate),
    localize "STR_ivn_ammo_Action_Consolidate",
    _iconAmmo,
    {
        if (!isNil 'ivn_dumper_fnc_consolidateMagazines') then { call FUNC(consolidateMagazines); };
    },
    {
        params ["_target", "_player"];
        (missionNamespace getVariable [QGVAR(enableAmmoModule), true]) && {
            !isNil 'ivn_dumper_fnc_consolidateMagazines' && {
                [_player] call FUNC(isAceVisible)
            }
        }
    }
] call ace_interact_menu_fnc_createAction;

[
    "CAManBase",
    1,
    ["ACE_SelfActions", "ACE_Equipment"],
    _aceAmmoRepackAction,
    true
] call ace_interact_menu_fnc_addActionToClass;

[
    "CAManBase",
    1,
    ["ACE_SelfActions", "ACE_Equipment"],
    _aceAmmoConsolidateAction,
    true
] call ace_interact_menu_fnc_addActionToClass;

true
