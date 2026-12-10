#include "..\script_component.hpp"

/*
    Author: MichaelJMAD
    Name: ivn_dumper_fnc_progressBar
    Description:
        Universal progress bar dispatcher with movement/fire/damage/stance interruption handling.
        Dispatches to ACE3 progress bar if available, otherwise executes a smooth CBA PFH fallback
        with high-contrast styled HUD telemetry.
    Params:
        0: STRING - Localized title text
        1: NUMBER - Duration in seconds
        2: CODE   - Condition evaluated each step (must return bool)
        3: CODE   - Code block executed on successful completion
        4: CODE   - Code block executed on failure/interruption
        5: ARRAY  - Arguments passed to code blocks
        6: ARRAY  - (Optional) Audio profile: [_cfgSoundClass, _cbaSettingVar, _volume]
        7: ARRAY  - (Optional) HUD UI profile: [_iconPath, _accentRGBA, _subtitleMarkup]
    Returns:
        BOOL - True if initiated, false otherwise
*/

params [
    ["_title", "Working..."],
    ["_duration", 3.0],
    ["_condition", { true }],
    ["_onSuccess", {}],
    ["_onFailure", {}],
    ["_args", []],
    ["_soundConfig", []],
    ["_uiConfig", []]
];

// Instant execution if duration is zero or negative
if (_duration <= 0) exitWith {
    _args call _onSuccess;
    true
};

private _interruptEnabled = missionNamespace getVariable [QGVAR(interruptOnAction), true];
private _isInside = (vehicle player != player);
private _startPos = getPosASL (vehicle player);
private _startDmg = damage player;
private _startStance = stance player;
private _startTime = diag_tickTime;

// Multi-Modal Interruption Watchdog (Mouse Click, Movement, Key, Stance)
player setVariable [QGVAR(progressInterrupted), false];
player setVariable [QGVAR(progressEscape), false];
player setVariable [QGVAR(progressStartTime), _startTime];

private _mouseHandler = -1;
private _keyHandler = -1;

if (!isNull (findDisplay 46)) then {
    _mouseHandler = (findDisplay 46) displayAddEventHandler ["MouseButtonDown", {
        params ["_disp", "_button"];
        private _initT = player getVariable ["ivn_dumper_progressStartTime", 0];
        if (diag_tickTime - _initT > 0.2) then {
            player setVariable ["ivn_dumper_progressInterrupted", true];
        };
        false
    }];

    _keyHandler = (findDisplay 46) displayAddEventHandler ["KeyDown", {
        params ["_disp", "_key", "_shift", "_ctrl", "_alt"];
        private _initT = player getVariable ["ivn_dumper_progressStartTime", 0];
        if (_key == 1) exitWith {
            player setVariable ["ivn_dumper_progressInterrupted", true];
            player setVariable ["ivn_dumper_progressEscape", true];
            true
        };
        if (diag_tickTime - _initT > 0.2) then {
            player setVariable ["ivn_dumper_progressInterrupted", true];
        };
        false
    }];
};

// --- ACTION AUDIO ENGINE (Seamless Looping + Immediate Stop on Complete/Cancel) ---
missionNamespace setVariable ["ivn_dumper_activeSoundRunning", false];
private _prevSndPFH = missionNamespace getVariable ["ivn_dumper_activeSoundPFH", -1];
if (_prevSndPFH != -1) then {
    [_prevSndPFH] call CBA_fnc_removePerFrameHandler;
    missionNamespace setVariable ["ivn_dumper_activeSoundPFH", -1];
};
private _prevSndID = missionNamespace getVariable ["ivn_dumper_activeSoundID", -1];
if (_prevSndID >= 0) then {
    stopSound _prevSndID;
    missionNamespace setVariable ["ivn_dumper_activeSoundID", -1];
};

if (count _soundConfig >= 1) then {
    _soundConfig params [["_sndClass", ""], ["_sndSetting", ""], ["_sndVol", 1.0]];
    private _sndEnabled = if (_sndSetting != "") then {
        missionNamespace getVariable [_sndSetting, true]
    } else {
        true
    };

    if (_sndEnabled && {_sndClass != ""} && {isClass (configFile >> "CfgSounds" >> _sndClass)}) then {
        private _sndID = playSoundUI [_sndClass, _sndVol, 1.0, true];
        missionNamespace setVariable ["ivn_dumper_activeSoundID", _sndID];
        missionNamespace setVariable ["ivn_dumper_activeSoundRunning", true];

        private _sndPFH = [
            {
                params ["_sndArgs", "_handle"];
                _sndArgs params ["_cls", "_vol", "_initT", "_dur", "_lastPlayT"];

                private _running = missionNamespace getVariable ["ivn_dumper_activeSoundRunning", false];
                if (!_running || {!alive player} || {(diag_tickTime - _initT) > (_dur + 0.5)}) exitWith {
                    [_handle] call CBA_fnc_removePerFrameHandler;
                    missionNamespace setVariable ["ivn_dumper_activeSoundPFH", -1];
                    missionNamespace setVariable ["ivn_dumper_activeSoundRunning", false];
                    private _curID = missionNamespace getVariable ["ivn_dumper_activeSoundID", -1];
                    if (_curID >= 0) then {
                        stopSound _curID;
                        missionNamespace setVariable ["ivn_dumper_activeSoundID", -1];
                    };
                };

                private _curID = missionNamespace getVariable ["ivn_dumper_activeSoundID", -1];
                if ((diag_tickTime - _lastPlayT) > 0.5 && {(_dur - (diag_tickTime - _initT)) > 0.3} && {_curID < 0 || {count (soundParams _curID) == 0}}) then {
                    private _newID = playSoundUI [_cls, _vol, 1.0, true];
                    missionNamespace setVariable ["ivn_dumper_activeSoundID", _newID];
                    _sndArgs set [4, diag_tickTime];
                };
            },
            0.15,
            [_sndClass, _sndVol, _startTime, _duration, diag_tickTime]
        ] call CBA_fnc_addPerFrameHandler;
        missionNamespace setVariable ["ivn_dumper_activeSoundPFH", _sndPFH];
    };
};

private _fnc_cleanupHandlers = {
    params [["_mH", -1], ["_kH", -1]];
    // 1. Immediately terminate active action audio and loop watchdog
    missionNamespace setVariable ["ivn_dumper_activeSoundRunning", false];
    private _sndPFH = missionNamespace getVariable ["ivn_dumper_activeSoundPFH", -1];
    if (_sndPFH != -1) then {
        [_sndPFH] call CBA_fnc_removePerFrameHandler;
        missionNamespace setVariable ["ivn_dumper_activeSoundPFH", -1];
    };
    private _sndID = missionNamespace getVariable ["ivn_dumper_activeSoundID", -1];
    if (_sndID >= 0) then {
        stopSound _sndID;
        missionNamespace setVariable ["ivn_dumper_activeSoundID", -1];
    };

    // 2. Clean up Custom Tactical Progress Bar HUD layer
    ("ivn_dumper_progressHUD" call BIS_fnc_rscLayer) cutText ["", "PLAIN", 0.08];
    uiNamespace setVariable ["ivn_dumper_progressDisplay", displayNull];
    missionNamespace setVariable ["ivn_dumper_activeProgressPFH", -1];

    // 3. Clean up input interruption handlers
    if (!isNull (findDisplay 46)) then {
        if (_mH != -1) then { (findDisplay 46) displayRemoveEventHandler ["MouseButtonDown", _mH]; };
        if (_kH != -1) then { (findDisplay 46) displayRemoveEventHandler ["KeyDown", _kH]; };
    };
    player setVariable ["ivn_dumper_progressInterrupted", nil];
    player setVariable ["ivn_dumper_progressEscape", nil];
    player setVariable ["ivn_dumper_progressStartTime", nil];
};

// Clear any stale custom progress bar PFH before spawning a new one
private _prevProgPFH = missionNamespace getVariable ["ivn_dumper_activeProgressPFH", -1];
if (_prevProgPFH != -1) then {
    [_prevProgPFH] call CBA_fnc_removePerFrameHandler;
    missionNamespace setVariable ["ivn_dumper_activeProgressPFH", -1];
};

private _useCustomHUD = missionNamespace getVariable [QGVAR(useCustomProgressBar), true];

// --- PATH 1: ACE3 DEFAULT PROGRESS BAR (Optional when Custom HUD is disabled) ---
if (isClass (configFile >> "CfgPatches" >> "ace_common") && {!_useCustomHUD}) exitWith {
    private _aceCondition = {
        // In ACE3, _condition is passed _args directly as _this
        private _actualArgs = if ((_this select 0) isEqualType []) then { _this select 0 } else { _this };
        _actualArgs params [
            ["_userCondition", { true }],
            ["_startPos", [0, 0, 0]],
            ["_startDmg", 0],
            ["_interruptEnabled", true],
            ["_isInsideVehicle", false],
            "",
            "",
            ["_origArgs", []],
            ["_initTime", 0],
            ["_savedStance", ""],
            ["_mH", -1],
            ["_kH", -1],
            ["_cleanFn", {}]
        ];

        if (!alive player) exitWith { false };

        private _shouldInterrupt = (_interruptEnabled isEqualTo true || {_interruptEnabled isEqualTo 1});
        private _inside = (_isInsideVehicle isEqualTo true || {_isInsideVehicle isEqualTo 1});
        private _failed = false;

        if (_shouldInterrupt) then {
            // 1. Explicit display input cancel (Mouse click, Escape, Key)
            if (player getVariable ["ivn_dumper_progressInterrupted", false]) exitWith { _failed = true; };

            // 2. Stance change cancellation (changing between stand, crouch, prone)
            if (!_inside && {stance player != _savedStance}) exitWith { _failed = true; };

            // 3. Movement displacement and speed check
            if (!_inside) then {
                if ((getPosASL player) distance _startPos > 0.20 || {speed player > 0.15}) exitWith { _failed = true; };
            } else {
                if (vehicle player == player) exitWith { _failed = true; };
                if ((getPosASL (vehicle player)) distance _startPos > 1.0 || {speed (vehicle player) > 0.5}) exitWith { _failed = true; };
            };

            // 4. Combat Damage
            if (damage player > _startDmg + 0.01) exitWith { _failed = true; };

            // 5. Direct inputAction checks (mouse fire / WASD movement)
            if ((diag_tickTime - _initTime) > 0.2) then {
                if (inputAction "DefaultAction" > 0 || {inputAction "Fire" > 0} || 
                    {inputAction "MoveForward" > 0} || {inputAction "MoveBack" > 0} || 
                    {inputAction "TurnLeft" > 0} || {inputAction "TurnRight" > 0} || 
                    {inputAction "MoveLeft" > 0} || {inputAction "MoveRight" > 0}) exitWith { _failed = true; };
            };
        };

        if (_failed) exitWith { false };

        (_origArgs call _userCondition)
    };

    private _aceArgs = [
        _condition,
        _startPos,
        _startDmg,
        _interruptEnabled,
        _isInside,
        _onSuccess,
        _onFailure,
        _args,
        _startTime,
        _startStance,
        _mouseHandler,
        _keyHandler,
        _fnc_cleanupHandlers
    ];

    private _aceOnFinish = {
        private _actualArgs = if ((_this select 0) isEqualType []) then { _this select 0 } else { _this };
        _actualArgs params ["", "", "", "", "", ["_onSuccess", {}], "", ["_origArgs", []], "", "", ["_mH", -1], ["_kH", -1], ["_cleanFn", {}]];
        [_mH, _kH] call _cleanFn;
        _origArgs call _onSuccess;
    };

    private _aceOnFail = {
        private _actualArgs = if ((_this select 0) isEqualType []) then { _this select 0 } else { _this };
        _actualArgs params ["", "", "", "", "", "", ["_onFailure", {}], ["_origArgs", []], "", "", ["_mH", -1], ["_kH", -1], ["_cleanFn", {}]];
        [_mH, _kH] call _cleanFn;
        titleText [format ["<t color='#E74C3C' size='1.1'>%1</t>", localize "STR_ivn_dumper_Msg_Interrupted"], "PLAIN DOWN", 0.3, true, true];
        _origArgs call _onFailure;
    };

    private _flags = ["isNotInside", "isNotSwimming"];

    [
        _duration,
        _aceArgs,
        _aceOnFinish,
        _aceOnFail,
        _title,
        _aceCondition,
        _flags
    ] call ace_common_fnc_progressBar;

    true
};

// --- PATH 2: CUSTOM TACTICAL GLASSMORPHIC PROGRESS BAR HUD (RscTitleIvnProgressBar) ---
_uiConfig params [
    ["_iconSpec", "\main\ui\icon_inventory_dumper_ca.paa"],
    ["_accentColor", [1.0, 0.75, 0.0, 1.0]],
    ["_subtitleMarkup", "<t color='#FFBF00'>CARGO LOGISTICS</t>"]
];

private _isAnimIcon = (_iconSpec isEqualType [] && {count _iconSpec > 0});
private _initFrameIdx = if (_isAnimIcon) then { floor (diag_tickTime * 6) % (count _iconSpec) } else { -1 };
private _initIconPath = if (_isAnimIcon) then {
    _iconSpec select _initFrameIdx
} else {
    if (_iconSpec isEqualType "") then { _iconSpec } else { "\main\ui\icon_inventory_dumper_ca.paa" }
};

("ivn_dumper_progressHUD" call BIS_fnc_rscLayer) cutRsc ["RscTitleIvnProgressBar", "PLAIN", 0.05, false];

private _hudDisp = uiNamespace getVariable ["ivn_dumper_progressDisplay", displayNull];
if (!isNull _hudDisp) then {
    private _ctrlStripe   = _hudDisp displayCtrl 78602;
    private _ctrlIcon     = _hudDisp displayCtrl 78604;
    private _ctrlTitle    = _hudDisp displayCtrl 78605;
    private _ctrlPct      = _hudDisp displayCtrl 78606;
    private _ctrlFill     = _hudDisp displayCtrl 78608;
    private _ctrlPip      = _hudDisp displayCtrl 78609;
    private _ctrlSubtitle = _hudDisp displayCtrl 78610;

    _ctrlStripe ctrlSetBackgroundColor _accentColor;
    _ctrlIcon ctrlSetText _initIconPath;
    _ctrlIcon ctrlSetTextColor _accentColor;
    _ctrlTitle ctrlSetText (toUpper _title);
    _ctrlPct ctrlSetTextColor _accentColor;
    _ctrlPct ctrlSetText format ["0%%  %1s", (ceil (_duration * 10)) / 10];
    _ctrlFill ctrlSetBackgroundColor [_accentColor select 0, _accentColor select 1, _accentColor select 2, 0.94];
    _ctrlFill ctrlSetPosition [0.398 * safezoneW + safezoneX, 0.181 * safezoneH + safezoneY, 0, 0.015 * safezoneH];
    _ctrlFill ctrlCommit 0;
    _ctrlPip ctrlSetPosition [0.398 * safezoneW + safezoneX, 0.181 * safezoneH + safezoneY, 0.0022 * safezoneW, 0.015 * safezoneH];
    _ctrlPip ctrlCommit 0;

    private _cancelHint = if (_interruptEnabled isEqualTo true || {_interruptEnabled isEqualTo 1}) then {
        "Move / Shoot / ESC to cancel"
    } else {
        "ESC to cancel"
    };
    _ctrlSubtitle ctrlSetStructuredText parseText format [
        "%1  <t color='#788898'>|  %2</t>",
        _subtitleMarkup,
        _cancelHint
    ];
};

private _accentHex = _accentColor call BIS_fnc_colorRGBAtoHTML;

private _pfhData = [
    _startTime,
    _duration,
    _title,
    _condition,
    _onSuccess,
    _onFailure,
    _args,
    _startPos,
    _startDmg,
    _interruptEnabled,
    _isInside,
    _startStance,
    _mouseHandler,
    _keyHandler,
    _fnc_cleanupHandlers,
    _iconSpec,
    _initFrameIdx,
    _accentHex
];

private _progPFH = [
    {
        params ["_argsArr", "_handle"];
        _argsArr params [
            "_startTime",
            "_duration",
            "_title",
            "_condition",
            "_onSuccess",
            "_onFailure",
            "_passArgs",
            "_startPos",
            "_startDmg",
            "_interruptEnabled",
            "_isInsideVehicle",
            "_savedStance",
            "_mH",
            "_kH",
            "_cleanFn",
            "_iconSpec",
            "_lastFrameIdx",
            "_accentHex"
        ];

        private _elapsed = diag_tickTime - _startTime;
        private _progress = (_elapsed / _duration) min 1.0;

        // Failure Checks
        private _interrupted = false;

        if (!alive player) then { _interrupted = true; };
        if (player getVariable ["ivn_dumper_progressEscape", false]) then { _interrupted = true; };

        private _shouldInterrupt = (_interruptEnabled isEqualTo true || {_interruptEnabled isEqualTo 1});
        private _inside = (_isInsideVehicle isEqualTo true || {_isInsideVehicle isEqualTo 1});

        if (!_interrupted && {_shouldInterrupt}) then {
            // 1. Explicit display input cancel (Mouse click, Escape, Key)
            if (player getVariable ["ivn_dumper_progressInterrupted", false]) exitWith { _interrupted = true; };

            // 2. Stance change cancellation (changing between stand, crouch, prone)
            if (!_inside && {stance player != _savedStance}) exitWith { _interrupted = true; };

            // 3. Movement displacement and speed check
            if (!_inside) then {
                if ((getPosASL player) distance _startPos > 0.20 || {speed player > 0.15}) exitWith { _interrupted = true; };
            } else {
                if (vehicle player == player) exitWith { _interrupted = true; };
                if ((getPosASL (vehicle player)) distance _startPos > 1.0 || {speed (vehicle player) > 0.5}) exitWith { _interrupted = true; };
            };

            // 4. Combat Damage
            if (damage player > _startDmg + 0.01) exitWith { _interrupted = true; };

            // 5. Direct inputAction checks (mouse fire / WASD movement)
            if (_elapsed > 0.2) then {
                if (inputAction "DefaultAction" > 0 || {inputAction "Fire" > 0} || 
                    {inputAction "MoveForward" > 0} || {inputAction "MoveBack" > 0} || 
                    {inputAction "TurnLeft" > 0} || {inputAction "TurnRight" > 0} || 
                    {inputAction "MoveLeft" > 0} || {inputAction "MoveRight" > 0}) exitWith {
                    _interrupted = true;
                };
            };
        };

        if (!_interrupted && {!(_passArgs call _condition)}) then {
            _interrupted = true;
        };

        if (_interrupted) exitWith {
            [_handle] call CBA_fnc_removePerFrameHandler;
            [_mH, _kH] call _cleanFn;
            titleText [format ["<t color='#E74C3C' size='1.1'>%1</t>", localize "STR_ivn_dumper_Msg_Interrupted"], "PLAIN DOWN", 0.3, true, true];
            _passArgs call _onFailure;
        };

        // Update Custom Tactical Progress Bar HUD
        private _percent = round (_progress * 100);
        private _remSec = ((_duration - _elapsed) max 0);
        private _remDisplay = (round (_remSec * 10)) / 10;

        private _disp = uiNamespace getVariable ["ivn_dumper_progressDisplay", displayNull];
        if (!isNull _disp) then {
            // Animate multi-frame icon sequences at 6 FPS (only swaps texture on frame index change)
            if (_iconSpec isEqualType [] && {count _iconSpec > 0}) then {
                private _frameIdx = floor (diag_tickTime * 6) % (count _iconSpec);
                if (_frameIdx != _lastFrameIdx) then {
                    _argsArr set [16, _frameIdx];
                    (_disp displayCtrl 78604) ctrlSetText (_iconSpec select _frameIdx);
                };
            };

            private _ctrlPct  = _disp displayCtrl 78606;
            private _ctrlFill = _disp displayCtrl 78608;
            private _ctrlPip  = _disp displayCtrl 78609;

            private _trackX = 0.398 * safezoneW + safezoneX;
            private _trackY = 0.181 * safezoneH + safezoneY;
            private _trackW = 0.254 * safezoneW;
            private _trackH = 0.015 * safezoneH;
            private _fillW  = _trackW * _progress;

            _ctrlPct ctrlSetText format ["%1%%  %2s", _percent, _remDisplay];
            _ctrlFill ctrlSetPosition [_trackX, _trackY, _fillW, _trackH];
            _ctrlFill ctrlCommit 0;
            _ctrlPip ctrlSetPosition [(_trackX + _fillW - (0.0011 * safezoneW)) max _trackX, _trackY, 0.0022 * safezoneW, _trackH];
            _ctrlPip ctrlCommit 0;
        } else {
            // Safe text fallback if display handle unavailable
            private _fallbackIcon = "";
            if (_iconSpec isEqualType [] && {count _iconSpec > 0}) then {
                _fallbackIcon = _iconSpec select (floor (diag_tickTime * 6) % (count _iconSpec));
            } else {
                if (_iconSpec isEqualType "") then { _fallbackIcon = _iconSpec; };
            };
            private _iconTag = if (_fallbackIcon != "") then { format ["<img image='%1' size='1.35' color='%2'/> ", _fallbackIcon, _accentHex] } else { "" };

            private _barChars = round (_progress * 24);
            private _filled = "████████████████████████" select [0, _barChars];
            private _empty = "────────────────────────" select [_barChars, 24 - _barChars];
            private _hudText = format [
                "%1<t font='PuristaMedium' size='1.15' color='%2'>%3</t><br/><t font='LucidaConsoleB' size='0.9' color='%2'>%4</t><t font='LucidaConsoleB' size='0.9' color='#555555'>%5</t> <t font='PuristaBold' size='1.0' color='#FFFFFF'>%6%%</t>",
                _iconTag,
                _accentHex,
                _title,
                _filled,
                _empty,
                _percent
            ];
            titleText [_hudText, "PLAIN DOWN", 0.06, true, true];
        };

        // Completion Check
        if (_progress >= 1.0) exitWith {
            [_handle] call CBA_fnc_removePerFrameHandler;
            [_mH, _kH] call _cleanFn;
            _passArgs call _onSuccess;
        };
    },
    0,
    _pfhData
] call CBA_fnc_addPerFrameHandler;

missionNamespace setVariable ["ivn_dumper_activeProgressPFH", _progPFH];

true
