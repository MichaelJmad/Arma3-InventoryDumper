#include "..\script_component.hpp"

/*
    Author: MichaelJMAD
    Name: ivn_dumper_fnc_transferWalk
    Description:
        Point-to-Point container transfer engine (System A: Walk-to-Deposit).
        Handles source tagging, 3D world-space marker rendering, 3-stage color-shifting
        tether telemetry HUD, 60s auto-expiry leash, and destination deposit.
    Params:
        0: OBJECT - Container object (Source on tag, Destination on deposit)
        1: STRING (Optional) - Mode: "tag", "deposit", or "cancel"
    Returns:
        BOOL - True if action handled
*/

params [["_target", objNull], ["_mode", "tag"]];

private _player = player;
if (isNull _player || {!alive _player}) exitWith { false };

// --- MODE: CANCEL ---
if (_mode == "cancel") exitWith {
    private _ticket = _player getVariable [QGVAR(transferTicket), nil];
    _player setVariable [QGVAR(transferTicket), nil];

    private _drawHandler = missionNamespace getVariable [QGVAR(transferDrawHandler), -1];
    if (_drawHandler != -1) then {
        removeMissionEventHandler ["Draw3D", _drawHandler];
        missionNamespace setVariable [QGVAR(transferDrawHandler), -1];
    };

    private _pfhHandler = missionNamespace getVariable [QGVAR(transferPFH), -1];
    if (_pfhHandler != -1) then {
        [_pfhHandler] call CBA_fnc_removePerFrameHandler;
        missionNamespace setVariable [QGVAR(transferPFH), -1];
    };

    titleFadeOut 0.2;
    systemChat format ["[Inventory Dumper] %1", localize "STR_ivn_dumper_Msg_TagCancelled"];
    true
};

// --- MODE: TAG SOURCE ---
if (_mode == "tag") exitWith {
    if (isNull _target || {!([_player, _target] call FUNC(canTransfer))}) exitWith {
        systemChat format ["[Inventory Dumper] %1", localize "STR_ivn_dumper_Msg_NoTarget"];
        false
    };

    private _maxLeash = missionNamespace getVariable [QGVAR(transferRadius), 25];
    private _sourceName = getText (configFile >> "CfgVehicles" >> typeOf _target >> "displayName");
    if (_sourceName == "") then { _sourceName = "Container"; };

    _player setVariable [QGVAR(transferTicket), [_target, diag_tickTime, _maxLeash, _sourceName]];

    systemChat format ["[Inventory Dumper] " + (localize "STR_ivn_dumper_Msg_TagSuccess"), _sourceName];
    playSoundUI ["3DEN_notificationDefault", 0.5, 1];

    // Clean up any existing Draw3D / PFH
    private _oldDraw = missionNamespace getVariable [QGVAR(transferDrawHandler), -1];
    if (_oldDraw != -1) then { removeMissionEventHandler ["Draw3D", _oldDraw]; };
    private _oldPFH = missionNamespace getVariable [QGVAR(transferPFH), -1];
    if (_oldPFH != -1) then { [_oldPFH] call CBA_fnc_removePerFrameHandler; };

    // 1. Draw3D Mission Event Handler
    private _drawID = addMissionEventHandler ["Draw3D", {
        private _ticket = player getVariable ["ivn_dumper_transferTicket", nil];
        if (isNil "_ticket") exitWith {};
        _ticket params ["_srcObj", "_startTime", "_maxDist", "_srcName"];

        if (isNull _srcObj || {!alive _srcObj}) exitWith {};

        private _dist = player distance _srcObj;
        if (_dist > _maxDist) exitWith {};

        private _bbr = boundingBoxReal _srcObj;
        private _topZ = (_bbr select 1) select 2;
        private _pos = _srcObj modelToWorld [0, 0, _topZ + 0.6];

        private _alpha = (1.0 - (_dist / _maxDist)) max 0.2;
        private _color = [1, 0.55, 0, _alpha];
        private _text = format ["Source: %1 (%2m)", _srcName, round _dist];

        private _walkFrames = missionNamespace getVariable ["ivn_dumper_animIcons_transfer", []];
        private _iconPath = if (_walkFrames isEqualType [] && {count _walkFrames > 0}) then {
            _walkFrames select (floor (diag_tickTime * 6) % (count _walkFrames))
        } else {
            "\transfer\ui\icon_transfer_ca.paa"
        };

        drawIcon3D [
            _iconPath,
            _color,
            _pos,
            1.15,
            1.15,
            0,
            _text,
            2,
            0.038,
            "PuristaMedium"
        ];
    }];
    missionNamespace setVariable [QGVAR(transferDrawHandler), _drawID];

    // 2. Per-Frame Handler: Leash Watchdog & 3-Stage Tether Telemetry HUD
    private _pfhID = [
        {
            params ["_args", "_handle"];
            private _ticket = player getVariable ["ivn_dumper_transferTicket", nil];

            if (isNil "_ticket") exitWith {
                [_handle] call CBA_fnc_removePerFrameHandler;
                titleFadeOut 0.2;
            };

            _ticket params ["_srcObj", "_startTime", "_maxDist", "_srcName"];

            // Failure & Expiry Conditions
            private _elapsed = diag_tickTime - _startTime;
            private _dist = player distance _srcObj;
            private _expired = false;

            if (_elapsed > 60) then { _expired = true; };
            if (isNull _srcObj || {!alive _srcObj}) then { _expired = true; };
            if (_dist > _maxDist) then { _expired = true; };

            if (_expired) exitWith {
                [_handle] call CBA_fnc_removePerFrameHandler;
                player setVariable ["ivn_dumper_transferTicket", nil];

                private _drawH = missionNamespace getVariable ["ivn_dumper_transferDrawHandler", -1];
                if (_drawH != -1) then {
                    removeMissionEventHandler ["Draw3D", _drawH];
                    missionNamespace setVariable ["ivn_dumper_transferDrawHandler", -1];
                };

                playSoundUI ["3DEN_notificationWarning", 0.5, 1];
                titleText [format ["<t color='#E74C3C' size='1.1'>%1</t>", localize "STR_ivn_dumper_Msg_TagExpired"], "PLAIN DOWN", 0.4, true, true];
            };

            // 3-Stage Color-Coded Tether Telemetry HUD
            private _ratio = _dist / _maxDist;
            private _colorHex = "#2ECC71"; // Safe Zone (< 0.70)
            private _statusMsg = "Transfer Source Linked";

            if (_ratio >= 0.70 && {_ratio < 0.90}) then {
                _colorHex = "#F39C12"; // Caution Zone (0.70 - 0.89)
                _statusMsg = "WARNING: Approaching Leash Boundary!";
            };
            if (_ratio >= 0.90) then {
                _colorHex = "#E74C3C"; // Critical Zone (>= 0.90)
                _statusMsg = "CRITICAL: Exiting range will cancel transfer!";
            };

            private _walkFrames = missionNamespace getVariable ["ivn_dumper_animIcons_transfer", []];
            private _frameIcon = if (_walkFrames isEqualType [] && {count _walkFrames > 0}) then {
                _walkFrames select (floor (diag_tickTime * 6) % (count _walkFrames))
            } else {
                "\transfer\ui\icon_transfer_ca.paa"
            };

            private _hudText = format [
                "<img image='%1' size='1.35' color='%2'/> <t font='PuristaMedium' size='0.95' color='%2'>[%3] %4</t><br/><t font='LucidaConsoleB' size='0.9' color='#FFFFFF'>Tether: %5m / %6m</t>",
                _frameIcon,
                _colorHex,
                _srcName,
                _statusMsg,
                round _dist,
                round _maxDist
            ];
            titleText [_hudText, "PLAIN DOWN", 0.08, true, true];
        },
        0.1,
        []
    ] call CBA_fnc_addPerFrameHandler;
    missionNamespace setVariable [QGVAR(transferPFH), _pfhID];

    true
};

// --- MODE: DEPOSIT TO DESTINATION ---
if (_mode == "deposit") exitWith {
    private _ticket = _player getVariable [QGVAR(transferTicket), nil];
    if (isNil "_ticket") exitWith {
        systemChat format ["[Inventory Dumper] %1", localize "STR_ivn_dumper_Msg_NoTarget"];
        false
    };

    _ticket params ["_source", "", "_maxLeash", "_sourceName"];

    if (isNull _source || {isNull _target} || {_source == _target}) exitWith { false };
    if (!([_player, _target] call FUNC(canTransfer))) exitWith { false };

    // Duration calculation based on source cargo
    private _duration = ["transfer", _source] call FUNC(calculateDuration);

    [
        localize "STR_ivn_dumper_Progress_Transferring",
        _duration,
        {
            params ["_p", "_src", "_dst", "_maxDist"];
            alive _p && {!isNull _src} && {!isNull _dst} && {(_p distance _src) <= _maxDist} && {
                [_p, _src] call FUNC(canTransfer) && {[_p, _dst] call FUNC(canTransfer)}
            }
        },
        {
            params ["_p", "_src", "_dst", "", "_srcName"];
            private _count = [_src, _dst] call FUNC(processTransfer);

            // Clean up transfer ticket and HUD
            _p setVariable ["ivn_dumper_transferTicket", nil];
            private _drawH = missionNamespace getVariable ["ivn_dumper_transferDrawHandler", -1];
            if (_drawH != -1) then {
                removeMissionEventHandler ["Draw3D", _drawH];
                missionNamespace setVariable ["ivn_dumper_transferDrawHandler", -1];
            };
            private _pfhH = missionNamespace getVariable ["ivn_dumper_transferPFH", -1];
            if (_pfhH != -1) then {
                [_pfhH] call CBA_fnc_removePerFrameHandler;
                missionNamespace setVariable ["ivn_dumper_transferPFH", -1];
            };

            titleFadeOut 0.2;
            systemChat format ["[Inventory Dumper] " + (localize "STR_ivn_dumper_Msg_TransferSuccess"), _count, _srcName];
        },
        {
            params ["_p"];
            titleText [format ["<t color='#E74C3C' size='1.1'>%1</t>", localize "STR_ivn_dumper_Msg_Interrupted"], "PLAIN DOWN", 0.3, true, true];
        },
        [_player, _source, _target, _maxLeash, _sourceName],
        ["ivn_transfer_gravelWalk", QGVAR(enableTransferSound), 1.0],
        [
            missionNamespace getVariable [QGVAR(animIcons_transfer), [
                "\transfer\ui\icon_transfer_walk_01_ca.paa",
                "\transfer\ui\icon_transfer_walk_02_ca.paa",
                "\transfer\ui\icon_transfer_walk_03_ca.paa",
                "\transfer\ui\icon_transfer_walk_04_ca.paa"
            ]],
            [1.0, 0.40, 0.0, 1.0],
            "<t color='#FF6600'>CARGO TRANSFER</t>"
        ]
    ] call FUNC(progressBar);

    true
};

false
