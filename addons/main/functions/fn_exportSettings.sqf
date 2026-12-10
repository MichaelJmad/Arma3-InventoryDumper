#include "..\script_component.hpp"

/*
    Author: MichaelJMAD
    Name: ivn_dumper_fnc_exportSettings
    Description:
        Snapshots all 24 global server/mission settings and 3 client default preferences
        into a declarative INVD_SETTINGS_EXPORT_V1 SQF 2-tuple.
        Opens a self-contained copyable dialog (RscDisplayInvdSettingsExport, IDD 78550),
        auto-copies to clipboard in Singleplayer/3DEN, instructs Ctrl+A / Ctrl+C in MP
        (where copyToClipboard is disabled by the engine), and logs a delimited backup to .rpt.
    Params:
        None
    Returns:
        STRING - Formatted INVD_SETTINGS_EXPORT_V1 declarative SQF payload
*/

private _version = "2.1.0";

private _globalSchema = [
    ["ivn_dumper_interactionType", 0, "INT"],
    ["ivn_dumper_ignoreLocked", true, "BOOL"],
    ["ivn_dumper_interruptOnAction", true, "BOOL"],
    ["ivn_dumper_dumpDuration", 3, "NUM"],
    ["ivn_dumper_enableDumpScaling", true, "BOOL"],
    ["ivn_dumper_enableCollectScaling", true, "BOOL"],
    ["ivn_dumper_timeGround", 0.5, "NUM"],
    ["ivn_dumper_timeBody", 1.5, "NUM"],
    ["ivn_dumper_timeVehicle", 3.0, "NUM"],
    ["ivn_dumper_maxDuration", 30.0, "NUM"],
    ["ivn_dumper_enableDump", true, "BOOL"],
    ["ivn_dumper_enableCollect", true, "BOOL"],
    ["ivn_dumper_collectRadius", 15, "INT"],
    ["ivn_dumper_collectGround", true, "BOOL"],
    ["ivn_dumper_collectBodies", true, "BOOL"],
    ["ivn_dumper_collectVehicles", false, "BOOL"],
    ["ivn_dumper_enableTransferWalk", true, "BOOL"],
    ["ivn_dumper_enableTransferRadius", true, "BOOL"],
    ["ivn_dumper_transferRadius", 25, "NUM"],
    ["ivn_dumper_enableCapacityOverride", true, "BOOL"],
    ["ivn_dumper_capacityMultiplier", 2.0, "NUM"],
    ["ivn_dumper_enableAmmoModule", true, "BOOL"],
    ["ivn_dumper_enableTacticalModes", true, "BOOL"],
    ["ivn_dumper_strictTracerCheck", true, "BOOL"]
];

private _clientSchema = [
    ["ivn_dumper_useCustomProgressBar", true, "BOOL"],
    ["ivn_dumper_enableTransferSound", true, "BOOL"],
    ["ivn_dumper_enableAmmoSound", true, "BOOL"]
];

private _fnc_formatLiteral = {
    params ["_val", "_default", "_type"];
    switch (_type) do {
        case "BOOL": {
            private _b = if (_val isEqualType true) then {
                _val
            } else {
                if (_val isEqualType 0) then { _val != 0 } else { _default }
            };
            ["false", "true"] select _b
        };
        case "INT": {
            private _n = if (_val isEqualType 0) then { _val } else { _default };
            str (round _n)
        };
        default {
            private _n = if (_val isEqualType 0) then { _val } else { _default };
            str ((round (_n * 100)) / 100)
        };
    }
};

private _lines = [
    "// INVD_SETTINGS_EXPORT_V1",
    format ["// INVD_VERSION: %1", _version],
    "// Inventory Dumper: Logistics Edition - Declarative Settings Snapshot",
    "// Paste into the Mission Patcher or save as invd\invd_settings.sqf",
    "[",
    "    ["
];

private _globalCount = count _globalSchema;
{
    _x params ["_key", "_default", "_type"];
    private _cur = missionNamespace getVariable [_key, _default];
    private _lit = [_cur, _default, _type] call _fnc_formatLiteral;
    private _comma = if (_forEachIndex < (_globalCount - 1)) then { "," } else { "" };
    _lines pushBack format ["        [""%1"", %2]%3", _key, _lit, _comma];
} forEach _globalSchema;

_lines pushBack "    ],";
_lines pushBack "    [";

private _clientCount = count _clientSchema;
{
    _x params ["_key", "_default", "_type"];
    private _cur = missionNamespace getVariable [_key, _default];
    private _lit = [_cur, _default, _type] call _fnc_formatLiteral;
    private _comma = if (_forEachIndex < (_clientCount - 1)) then { "," } else { "" };
    _lines pushBack format ["        [""%1"", %2]%3", _key, _lit, _comma];
} forEach _clientSchema;

_lines pushBack "    ]";
_lines pushBack "]";

private _nl = toString [10];
private _text = _lines joinString _nl;

// Always write a delimited line-by-line backup copy to the .rpt log (avoids diag_log line truncation)
diag_log "=== INVD_SETTINGS_EXPORT_START ===";
{
    diag_log _x;
} forEach _lines;
diag_log "=== INVD_SETTINGS_EXPORT_END ===";

if (!hasInterface) exitWith { _text };

if (dialog) then { closeDialog 0; };
createDialog "RscDisplayInvdSettingsExport";

private _display = findDisplay 78550;
if (isNull _display) exitWith {
    if (!isMultiplayer) then {
        copyToClipboard _text;
        systemChat "[Inventory Dumper] Settings copied to clipboard and written to .rpt log.";
    } else {
        systemChat "[Inventory Dumper] Settings written to .rpt log (dialog unavailable).";
    };
    _text
};

private _ctrlStatus = _display displayCtrl 78551;
private _ctrlEdit   = _display displayCtrl 78552;
private _ctrlClose  = _display displayCtrl 78553;
private _ctrlAction = _display displayCtrl 78554;

_ctrlEdit ctrlSetText _text;

if (!isMultiplayer) then {
    copyToClipboard _text;
    _ctrlStatus ctrlSetText "Copied to clipboard automatically (SP/3DEN)! Backup also written to .rpt log.";
    _ctrlStatus ctrlSetTextColor [0.18, 0.80, 0.44, 1.0];
    _ctrlAction ctrlSetText "COPY AGAIN";
    _ctrlAction ctrlAddEventHandler ["ButtonClick", {
        params ["_ctrl"];
        private _disp = ctrlParent _ctrl;
        private _ed = _disp displayCtrl 78552;
        private _st = _disp displayCtrl 78551;
        copyToClipboard (ctrlText _ed);
        _st ctrlSetText "Copied to clipboard! Paste into Mission Patcher or save as invd\invd_settings.sqf.";
        _st ctrlSetTextColor [0.18, 0.80, 0.44, 1.0];
    }];
    systemChat "[Inventory Dumper] Settings exported and copied to clipboard (backup logged to .rpt).";
} else {
    _ctrlStatus ctrlSetText "Multiplayer: Click the text box below, press Ctrl+A then Ctrl+C to copy. Backup logged to .rpt.";
    _ctrlStatus ctrlSetTextColor [1.0, 0.78, 0.20, 1.0];
    _ctrlAction ctrlSetText "FOCUS BOX";
    _ctrlAction ctrlAddEventHandler ["ButtonClick", {
        params ["_ctrl"];
        private _disp = ctrlParent _ctrl;
        private _ed = _disp displayCtrl 78552;
        private _st = _disp displayCtrl 78551;
        ctrlSetFocus _ed;
        _st ctrlSetText "Text box focused! Now press Ctrl+A then Ctrl+C to copy your settings.";
        _st ctrlSetTextColor [0.35, 0.82, 1.0, 1.0];
    }];
    systemChat "[Inventory Dumper] Settings export opened. Press Ctrl+A then Ctrl+C to copy (backup logged to .rpt).";
};

_ctrlClose ctrlAddEventHandler ["ButtonClick", {
    closeDialog 0;
}];

ctrlSetFocus _ctrlEdit;

_text
