#include "..\script_component.hpp"

/*
    Author: MichaelJMAD
    Name: ivn_dumper_fnc_setupPlayerActions
    Description:
        Registers context-sensitive vanilla scroll-wheel actions on the player unit.
        Separates on-foot cursor targeting from in-vehicle actions to eliminate 
        Arma 3 vehicle action menu target/caller variable collision.
        Applies tactical amber/orange high-contrast palette and dynamic tokenized titles.
        Fortified with isNil checks for multi-PBO modular resilience.
    Params:
        0: OBJECT - Player unit
    Returns:
        VOID
*/

params [["_unit", player]];

if (!(_unit isEqualType objNull) || {isNull _unit}) exitWith {};

// Remove existing action IDs if already attached
{
    private _oldID = _unit getVariable [_x, -1];
    if (_oldID != -1) then {
        _unit removeAction _oldID;
    };
} forEach [
    QGVAR(dumpActionID),
    QGVAR(collectActionID),
    QGVAR(dumpVehActionID),
    QGVAR(collectVehActionID),
    QGVAR(transferTagActionID),
    QGVAR(transferDepositActionID),
    QGVAR(transferCancelActionID),
    QGVAR(ammoRepackActionID),
    QGVAR(ammoConsolidateActionID)
];

// Color definitions (Tactical Amber / Signal Orange / Safety Tangerine / Tactical Emerald Green)
private _colDump = "#FFBF00";
private _colCollect = "#FF8C00";
private _colTransfer = "#FF6600";
private _colAmmo = "#2ECC71";
private _colCancel = "#A0A0A0";

// Static Monochrome Action Icons (per-module PBO paths with safe main fallback)
private _icoFallback = "\main\ui\icon_inventory_dumper_ca.paa";
private _icoDump     = if (isClass (configFile >> "CfgPatches" >> QGVAR(dump))) then { "\dump\ui\icon_inventory_dumper_ca.paa" } else { _icoFallback };
private _icoCollect  = if (isClass (configFile >> "CfgPatches" >> QGVAR(collect))) then { "\collect\ui\icon_collect_ca.paa" } else { _icoFallback };
private _icoTransfer = if (isClass (configFile >> "CfgPatches" >> QGVAR(transfer))) then { "\transfer\ui\icon_transfer_ca.paa" } else { _icoFallback };
private _icoAmmo     = if (isClass (configFile >> "CfgPatches" >> QGVAR(ammo))) then { "\ammo\ui\icon_mag_reload_ca.paa" } else { _icoFallback };

// ============================================================================
// 1. ON-FOOT SCROLL ACTIONS (Cursor Target)
// ============================================================================

// --- DUMP ACTION ---
private _dumpTitle = format [
    "<img image='%1' size='1.0' color='%2'/> <t color='%2'>%3</t>",
    _icoDump,
    _colDump,
    localize "STR_ivn_dumper_Action_Dump"
];
private _dumpCondition = "alive _this && {vehicle _this == _this} && {missionNamespace getVariable ['ivn_dumper_enableDump', true]} && {!isNil 'ivn_dumper_fnc_canDump'} && {[_this] call ivn_dumper_fnc_isScrollVisible} && {!isNull cursorObject && {[_this, cursorObject] call ivn_dumper_fnc_canDump}}";

private _dumpActionID = _unit addAction [
    _dumpTitle,
    { if (!isNil 'ivn_dumper_fnc_dump') then { [cursorObject] call FUNC(dump); }; },
    nil,
    1.5,
    false,
    true,
    "",
    _dumpCondition,
    12
];
_unit setVariable [QGVAR(dumpActionID), _dumpActionID];

// --- COLLECT ACTION (Rebranded from Vacuum) ---
private _collectTitle = format [
    "<img image='%1' size='1.0' color='%2'/> <t color='%2'>%3</t>",
    _icoCollect,
    _colCollect,
    localize "STR_ivn_dumper_Action_Collect"
];
private _collectCondition = "alive _this && {vehicle _this == _this} && {missionNamespace getVariable ['ivn_dumper_enableCollect', true]} && {!isNil 'ivn_dumper_fnc_canCollect'} && {[_this] call ivn_dumper_fnc_isScrollVisible} && {!isNull cursorObject && {[_this, cursorObject] call ivn_dumper_fnc_canCollect}}";

private _collectActionID = _unit addAction [
    _collectTitle,
    { if (!isNil 'ivn_dumper_fnc_collect') then { [cursorObject] call FUNC(collect); }; },
    nil,
    1.4,
    false,
    true,
    "",
    _collectCondition,
    12
];
_unit setVariable [QGVAR(collectActionID), _collectActionID];

// ============================================================================
// 2. IN-VEHICLE SCROLL ACTIONS (Seated in Vehicle)
// ============================================================================
private _dumpVehTitle = format [
    "<img image='%1' size='1.0' color='%2'/> <t color='%2'>%3</t>",
    _icoDump,
    _colDump,
    localize "STR_ivn_dumper_Action_DumpVehicle"
];
private _dumpVehCondition = "alive _this && {vehicle _this != _this} && {missionNamespace getVariable ['ivn_dumper_enableDump', true]} && {!isNil 'ivn_dumper_fnc_canDump'} && {[_this] call ivn_dumper_fnc_isScrollVisible} && {[_this, vehicle _this] call ivn_dumper_fnc_canDump}";

private _dumpVehActionID = _unit addAction [
    _dumpVehTitle,
    { if (!isNil 'ivn_dumper_fnc_dump') then { [vehicle player] call FUNC(dump); }; },
    nil,
    1.5,
    false,
    true,
    "",
    _dumpVehCondition,
    15
];
_unit setVariable [QGVAR(dumpVehActionID), _dumpVehActionID];

private _collectVehTitle = format [
    "<img image='%1' size='1.0' color='%2'/> <t color='%2'>%3</t>",
    _icoCollect,
    _colCollect,
    localize "STR_ivn_dumper_Action_CollectVehicle"
];
private _collectVehCondition = "alive _this && {vehicle _this != _this} && {missionNamespace getVariable ['ivn_dumper_enableCollect', true]} && {!isNil 'ivn_dumper_fnc_canCollect'} && {[_this] call ivn_dumper_fnc_isScrollVisible} && {[_this, vehicle _this] call ivn_dumper_fnc_canCollect}";

private _collectVehActionID = _unit addAction [
    _collectVehTitle,
    { if (!isNil 'ivn_dumper_fnc_collect') then { [vehicle player] call FUNC(collect); }; },
    nil,
    1.4,
    false,
    true,
    "",
    _collectVehCondition,
    15
];
_unit setVariable [QGVAR(collectVehActionID), _collectVehActionID];

// ============================================================================
// 3. CONTAINER TRANSFER ACTIONS (System A: Walk-to-Deposit)
// ============================================================================

// Tag Source Action
private _tagTitle = format ["<img image='%1' size='1.0' color='%2'/> <t color='%2'>%3</t>", _icoTransfer, _colTransfer, localize "STR_ivn_dumper_Action_TagSource"];
private _tagCondition = "alive _this && {vehicle _this == _this} && {missionNamespace getVariable ['ivn_dumper_enableTransferWalk', true]} && {!isNil 'ivn_dumper_fnc_canTransfer'} && {[_this] call ivn_dumper_fnc_isScrollVisible} && {isNull (_this getVariable ['ivn_dumper_transferTicket', [objNull]] select 0)} && {!isNull cursorObject && {[_this, cursorObject] call ivn_dumper_fnc_canTransfer}}";

private _tagActionID = _unit addAction [
    _tagTitle,
    { if (!isNil 'ivn_dumper_fnc_transferWalk') then { [cursorObject, "tag"] call FUNC(transferWalk); }; },
    nil,
    1.3,
    false,
    true,
    "",
    _tagCondition,
    12
];
_unit setVariable [QGVAR(transferTagActionID), _tagActionID];

// Deposit to Destination Action
private _depositTitle = format ["<img image='%1' size='1.0' color='%2'/> <t color='%2'>%3</t>", _icoTransfer, _colTransfer, localize "STR_ivn_dumper_Action_TransferTo"];
private _depositCondition = "alive _this && {vehicle _this == _this} && {missionNamespace getVariable ['ivn_dumper_enableTransferWalk', true]} && {!isNil 'ivn_dumper_fnc_canTransfer'} && {[_this] call ivn_dumper_fnc_isScrollVisible} && {!isNull (_this getVariable ['ivn_dumper_transferTicket', [objNull]] select 0)} && {!isNull cursorObject && {cursorObject != (_this getVariable ['ivn_dumper_transferTicket', [objNull]] select 0)} && {[_this, cursorObject] call ivn_dumper_fnc_canTransfer}}";

private _depositActionID = _unit addAction [
    _depositTitle,
    { if (!isNil 'ivn_dumper_fnc_transferWalk') then { [cursorObject, "deposit"] call FUNC(transferWalk); }; },
    nil,
    1.35,
    false,
    true,
    "",
    _depositCondition,
    12
];
_unit setVariable [QGVAR(transferDepositActionID), _depositActionID];

// Cancel Transfer Tag Action
private _cancelTitle = format ["<t color='%1'>%2</t>", _colCancel, localize "STR_ivn_dumper_Action_CancelTag"];
private _cancelCondition = "alive _this && {!isNull (_this getVariable ['ivn_dumper_transferTicket', [objNull]] select 0)}";

private _cancelActionID = _unit addAction [
    _cancelTitle,
    { if (!isNil 'ivn_dumper_fnc_transferWalk') then { [objNull, "cancel"] call FUNC(transferWalk); }; },
    nil,
    1.2,
    false,
    true,
    "",
    _cancelCondition,
    0
];
_unit setVariable [QGVAR(transferCancelActionID), _cancelActionID];

// ============================================================================
// 4. AMMO & MAGAZINE LOGISTICS ACTIONS
// ============================================================================
private _ammoTitle = format ["<img image='%1' size='1.0' color='%2'/> <t color='%2'>%3</t>", _icoAmmo, _colAmmo, localize "STR_ivn_ammo_Action_RepackGUI"];
private _ammoCondition = "alive _this && {missionNamespace getVariable ['ivn_dumper_enableAmmoModule', true]} && {!isNil 'ivn_dumper_fnc_openAmmoRepackGUI'} && {[_this] call ivn_dumper_fnc_isScrollVisible}";

private _ammoActionID = _unit addAction [
    _ammoTitle,
    { if (!isNil 'ivn_dumper_fnc_openAmmoRepackGUI') then { call FUNC(openAmmoRepackGUI); }; },
    nil,
    1.1,
    false,
    true,
    "",
    _ammoCondition,
    0
];
_unit setVariable [QGVAR(ammoRepackActionID), _ammoActionID];

private _consTitle = format ["<img image='%1' size='1.0' color='%2'/> <t color='%2'>%3</t>", _icoAmmo, _colAmmo, localize "STR_ivn_ammo_Action_Consolidate"];
private _consCondition = "alive _this && {missionNamespace getVariable ['ivn_dumper_enableAmmoModule', true]} && {!isNil 'ivn_dumper_fnc_consolidateMagazines'} && {[_this] call ivn_dumper_fnc_isScrollVisible}";

private _consActionID = _unit addAction [
    _consTitle,
    { if (!isNil 'ivn_dumper_fnc_consolidateMagazines') then { call FUNC(consolidateMagazines); }; },
    nil,
    1.05,
    false,
    true,
    "",
    _consCondition,
    0
];
_unit setVariable [QGVAR(ammoConsolidateActionID), _consActionID];
