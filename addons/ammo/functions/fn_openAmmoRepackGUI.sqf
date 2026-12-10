#include "..\script_component.hpp"

/*
    Author: MichaelJMAD
    Name: ivn_dumper_fnc_openAmmoRepackGUI
    Description:
        Initializes and populates the Ammunition Repack & Belting Dialog.
        Wires UI events for source selection, source-driven target caliber filtering & sorting,
        strict tracer target hiding, infantry-only override registry (zero AT missiles or vehicle belts),
        quantity stepping, real-time budget telemetry, bench mode disclaimers, partial magazine creation,
        and one-click consolidation.
*/

if (dialog) then { closeDialog 0; };
createDialog "RscDisplayAmmoRepack";

private _display = findDisplay 78500;
if (isNull _display) exitWith {};

// UI Variables
GVAR(ammo_ui_sources) = [] call FUNC(getSourceAmmo);
GVAR(ammo_ui_carriedTargets) = [] call FUNC(getCarriedMagazines);
GVAR(ammo_ui_packCount) = 1;
GVAR(ammo_ui_selectedSource) = -1;
GVAR(ammo_ui_selectedTarget) = -1;

private _ctrlBanner = _display displayCtrl 78501;
private _ctrlListSource = _display displayCtrl 78502;
private _ctrlListTarget = _display displayCtrl 78503;
private _ctrlTxtQty = _display displayCtrl 78504;
private _ctrlBtnMinus = _display displayCtrl 78505;
private _ctrlBtnPlus = _display displayCtrl 78506;
private _ctrlTxtBudget = _display displayCtrl 78507;
private _ctrlBtnPack = _display displayCtrl 78508;
private _ctrlBtnClose = _display displayCtrl 78509;
private _ctrlBtnConsolidate = _display displayCtrl 78510;
private _ctrlBtnMax = _display displayCtrl 78511;
private _ctrlChkPool = _display displayCtrl 78512;
private _ctrlChkOverride = _display displayCtrl 78514;
private _ctrlEditSearch = _display displayCtrl 78516;

// 1. Update Mode Banner & Disclaimer
private _isBench = [] call FUNC(checkBenchStance);
if (_isBench) then {
    _ctrlBanner ctrlSetStructuredText parseText format [
        "<t color='#2ECC71' size='1.05' font='PuristaBold' align='center'>%1</t>",
        localize "STR_ivn_ammo_BenchMode_Active"
    ];
} else {
    _ctrlBanner ctrlSetStructuredText parseText format [
        "<t color='#F39C12' size='0.95' font='PuristaMedium' align='center'>%1</t>",
        localize "STR_ivn_ammo_BenchMode_Disclaimer"
    ];
};

// 2. Populate Source List
lbClear _ctrlListSource;
{
    _x params ["_class", "_count", "_name", "_isBox"];
    private _idx = _ctrlListSource lbAdd format ["%1 (%2 rnds)", _name, _count];
    _ctrlListSource lbSetData [_idx, str _forEachIndex];
    if (_count >= 100) then {
        _ctrlListSource lbSetColor [_idx, [1, 0.7, 0.2, 1]]; // Gold for high-capacity belts
    };
} forEach GVAR(ammo_ui_sources);

// 3. Update Budget Display Function
private _fnc_updateBudget = {
    params ["_disp"];
    private _txtBudget = _disp displayCtrl 78507;
    private _btnPack = _disp displayCtrl 78508;
    private _ctrlChk = _disp displayCtrl 78512;
    private _ctrlChkOvr = _disp displayCtrl 78514;
    private _isPooling = cbChecked _ctrlChk;
    private _isOverride = cbChecked _ctrlChkOvr;

    private _srcIdx = GVAR(ammo_ui_selectedSource);
    private _tgtIdx = GVAR(ammo_ui_selectedTarget);
    private _qty = GVAR(ammo_ui_packCount);

    if (_srcIdx < 0) exitWith {
        if (count GVAR(ammo_ui_sources) == 0) then {
            _txtBudget ctrlSetStructuredText parseText "<t color='#AAAAAA' align='center'>No repackable small-arms ammunition in inventory or within 2m.</t>";
        } else {
            _txtBudget ctrlSetStructuredText parseText "<t color='#AAAAAA' align='center'>Select a source belt/mag and target magazine.</t>";
        };
        _btnPack ctrlEnable false;
    };

    if (_tgtIdx < 0) exitWith {
        if (!_isOverride) then {
            _txtBudget ctrlSetStructuredText parseText "<t color='#FFBF00' align='center'>No carried weapon targets match this source caliber.</t><br/><t color='#AAAAAA' align='center' size='0.9'>Check 'Show All Magazines for Carried Ammo Caliber' above to pack other compatible magazines.</t>";
        } else {
            _txtBudget ctrlSetStructuredText parseText "<t color='#AAAAAA' align='center'>No compatible target magazines match the current filter.</t>";
        };
        _btnPack ctrlEnable false;
    };

    private _srcEntry = GVAR(ammo_ui_sources) select _srcIdx;
    _srcEntry params ["_srcClass", "_srcRounds", "_srcName"];

    private _tgtListCtrl = _disp displayCtrl 78503;
    private _tgtClass = _tgtListCtrl lbData _tgtIdx;
    private _tgtCap = _tgtListCtrl lbValue _tgtIdx;

    private _isCompat = [_srcClass, _tgtClass] call FUNC(areCalibersCompatible);

    if (!_isCompat) exitWith {
        _txtBudget ctrlSetStructuredText parseText "<t color='#E74C3C' font='PuristaBold' align='center'>INCOMPATIBLE CALIBER! Source and target do not match.</t>";
        _btnPack ctrlEnable false;
    };

    // Strict Tracer Verification & Available Rounds Calculation (Single vs Pooled Sources)
    private _strictTracer = missionNamespace getVariable [QGVAR(strictTracerCheck), true];
    private _tgtIsTracer = [_tgtClass] call FUNC(isTracer);
    private _srcIsTracer = [_srcClass] call FUNC(isTracer);

    if (!_isPooling && {_strictTracer && {_tgtIsTracer && {!_srcIsTracer}}}) exitWith {
        _txtBudget ctrlSetStructuredText parseText format [
            "<t color='#E74C3C' font='PuristaBold' align='center'>%1</t><br/><t color='#AAAAAA' align='center'>Source is Ball ammo. Target requires Tracer.</t>",
            localize "STR_ivn_ammo_Msg_TracerMismatch"
        ];
        _btnPack ctrlEnable false;
    };

    private _availRounds = _srcRounds;
    private _poolCount = 1;

    if (_isPooling) then {
        _availRounds = 0;
        _poolCount = 0;
        {
            _x params ["_eCls", "_eRnds"];
            private _calMatch = ([_eCls, _tgtClass] call FUNC(areCalibersCompatible)) || {([_eCls, _srcClass] call FUNC(areCalibersCompatible))};
            private _tracerOk = if (_strictTracer && {_tgtIsTracer}) then { [_eCls] call FUNC(isTracer) } else { true };
            if (_calMatch && {_tracerOk} && {_eRnds > 0}) then {
                _availRounds = _availRounds + _eRnds;
                _poolCount = _poolCount + 1;
            };
        } forEach GVAR(ammo_ui_sources);
    };

    if (_availRounds <= 0) exitWith {
        if (_strictTracer && {_tgtIsTracer}) then {
            _txtBudget ctrlSetStructuredText parseText format [
                "<t color='#E74C3C' font='PuristaBold' align='center'>%1</t><br/><t color='#AAAAAA' align='center'>No compatible Tracer ammunition found in source pool.</t>",
                localize "STR_ivn_ammo_Msg_TracerMismatch"
            ];
        } else {
            _txtBudget ctrlSetStructuredText parseText "<t color='#E74C3C' align='center'>Source pool has 0 rounds available.</t>";
        };
        _btnPack ctrlEnable false;
    };

    private _reqRounds = _qty * _tgtCap;
    private _remRounds = _availRounds - _reqRounds;
    private _sourceLabel = if (_isPooling) then { format ["Pooled Source: %1 rnds (%2 items)", _availRounds, _poolCount] } else { format ["Source Pool: %1 rnds", _availRounds] };

    if (_remRounds >= 0) then {
        // Sufficient rounds for all requested full magazines
        private _estTime = (_reqRounds * 0.12) min 30.0;
        _txtBudget ctrlSetStructuredText parseText format [
            "<t color='#2ECC71' font='PuristaMedium'>%1</t><br/><t color='#FFFFFF'>Will Create: %2x Full %3 [%4 rnds]</t><br/><t color='#FFBF00'>Remaining: %5 rnds | Est. Time: %6s</t>",
            _sourceLabel,
            _qty,
            getText (configFile >> "CfgMagazines" >> _tgtClass >> "displayName"),
            _reqRounds,
            _remRounds,
            _estTime
        ];
    } else {
        // Source has fewer rounds than requested full magazines: allow partial packing!
        private _fullPossible = floor (_availRounds / _tgtCap);
        private _partialRounds = _availRounds % _tgtCap;
        private _estTime = (_availRounds * 0.12) min 30.0;

        if (_fullPossible == 0) then {
            _txtBudget ctrlSetStructuredText parseText format [
                "<t color='#2ECC71' font='PuristaMedium'>%1</t><br/><t color='#F39C12'>Will Create: 1x Partial %2 [%3/%4 rnds]</t><br/><t color='#AAAAAA'>Source will be fully consumed | Est. Time: %5s</t>",
                _sourceLabel,
                getText (configFile >> "CfgMagazines" >> _tgtClass >> "displayName"),
                _availRounds,
                _tgtCap,
                _estTime
            ];
        } else {
            _txtBudget ctrlSetStructuredText parseText format [
                "<t color='#2ECC71' font='PuristaMedium'>%1</t><br/><t color='#FFFFFF'>Will Create: %2x Full + 1x Partial [%3/%4 rnds]</t><br/><t color='#AAAAAA'>Source will be fully consumed | Est. Time: %5s</t>",
                _sourceLabel,
                _fullPossible,
                _partialRounds,
                _tgtCap,
                _estTime
            ];
        };
    };

    _btnPack ctrlEnable true;
};

uiNamespace setVariable [QGVAR(fnc_updateBudget), _fnc_updateBudget];

// 4. Dynamic Source-Driven Target List Population, Filtering & Priority Sorting
private _fnc_rebuildTargetList = {
    params ["_disp"];
    private _ctrlListTarget = _disp displayCtrl 78503;
    private _ctrlChkPool = _disp displayCtrl 78512;
    private _ctrlChkOverride = _disp displayCtrl 78514;
    private _ctrlEditSearch = _disp displayCtrl 78516;

    private _isPooling = cbChecked _ctrlChkPool;
    private _isOverride = cbChecked _ctrlChkOverride;
    private _filterText = toLower (ctrlText _ctrlEditSearch);
    private _strictTracer = missionNamespace getVariable [QGVAR(strictTracerCheck), true];

    // Determine currently selected source magazine
    private _srcIdx = GVAR(ammo_ui_selectedSource);
    private _selectedSrcClass = "";
    if (_srcIdx >= 0 && {_srcIdx < count GVAR(ammo_ui_sources)}) then {
        _selectedSrcClass = (GVAR(ammo_ui_sources) select _srcIdx) select 0;
    };

    // Determine whether a compatible tracer source is available for the selected source / pool
    private _hasTracerForSelected = false;
    if (_selectedSrcClass != "") then {
        if (!_isPooling) then {
            _hasTracerForSelected = [_selectedSrcClass] call FUNC(isTracer);
        } else {
            {
                _x params ["_eCls", "_eRnds"];
                if (_eRnds > 0 && {[_eCls, _selectedSrcClass] call FUNC(areCalibersCompatible)} && {[_eCls] call FUNC(isTracer)}) exitWith {
                    _hasTracerForSelected = true;
                };
            } forEach GVAR(ammo_ui_sources);
        };
    };

    // Build candidate target pool (Carried native mags vs Cached Infantry Firearm Registry)
    private _candidateClasses = [];
    if (_isOverride) then {
        private _infantryMagCache = missionNamespace getVariable [QGVAR(ammo_infantryMagCache), nil];
        if (isNil "_infantryMagCache") then {
            // Cached once per mission: union of compatibleMagazines across infantry firearms ONLY (type 1=Primary, 2=Handgun)
            // Excludes launchers (type 4), vehicle turrets/miniguns (type 65536 / VehicleMagazine), and grenades/rockets
            private _magSet = createHashMap;
            private _infantryWeapons = "getNumber (_x >> 'scope') == 2 && {getNumber (_x >> 'type') in [1, 2]}" configClasses (configFile >> "CfgWeapons");
            {
                private _wepMags = compatibleMagazines (configName _x);
                {
                    if (!(_x in _magSet) && {[_x] call FUNC(isRepackableMag)}) then {
                        _magSet set [_x, true];
                    };
                } forEach _wepMags;
            } forEach _infantryWeapons;

            // Also include carried targets in case of custom scope=1 chambered mags
            {
                if (!(_x in _magSet) && {[_x] call FUNC(isRepackableMag)}) then {
                    _magSet set [_x, true];
                };
            } forEach GVAR(ammo_ui_carriedTargets);

            _infantryMagCache = keys _magSet;
            missionNamespace setVariable [QGVAR(ammo_infantryMagCache), _infantryMagCache];
        };
        _candidateClasses = _infantryMagCache;
    } else {
        _candidateClasses = GVAR(ammo_ui_carriedTargets);
    };

    // Filter targets by:
    //  (a) Selected source caliber (hides non-matching calibers)
    //  (b) Strict tracer availability (hides full-tracer targets when no compatible tracer ammo is available)
    //  (c) Live search field substring
    // And split into carried-weapon priority bucket (top) vs override-expanded bucket (below)
    private _carriedMatches = [];
    private _overrideMatches = [];

    {
        private _tgtClass = _x;

        // Caliber match against selected source (hide non-matching calibers)
        if (_selectedSrcClass != "" && {!([_selectedSrcClass, _tgtClass] call FUNC(areCalibersCompatible))}) then {
            continue;
        };

        // Hide full-tracer targets when strict tracer enforcement is ON and player has no matching tracer ammo
        if (_strictTracer && {_selectedSrcClass != ""} && {!_hasTracerForSelected} && {[_tgtClass] call FUNC(isTracer)}) then {
            continue;
        };

        private _tgtName = getText (configFile >> "CfgMagazines" >> _tgtClass >> "displayName");
        if (_tgtName == "") then { _tgtName = _tgtClass; };

        if (_filterText != "") then {
            private _tgtDesc = getText (configFile >> "CfgMagazines" >> _tgtClass >> "descriptionShort");
            private _combined = toLower format ["%1 %2 %3", _tgtClass, _tgtName, _tgtDesc];
            if (_combined find _filterText < 0) then { continue; };
        };

        private _tgtCap = getNumber (configFile >> "CfgMagazines" >> _tgtClass >> "count");
        if (_tgtCap <= 0) then { _tgtCap = 30; };

        private _entry = [toLower _tgtName, _tgtClass, _tgtName, _tgtCap];
        if (_tgtClass in GVAR(ammo_ui_carriedTargets)) then {
            _carriedMatches pushBack _entry;
        } else {
            _overrideMatches pushBack _entry;
        };
    } forEach _candidateClasses;

    // Sort each bucket alphabetically by displayName; carried-weapon targets always appear first
    _carriedMatches sort true;
    _overrideMatches sort true;

    // Populate Target ListBox
    lbClear _ctrlListTarget;
    {
        _x params ["", "_tgtClass", "_tgtName", "_tgtCap"];
        private _idx = _ctrlListTarget lbAdd format ["%1 [%2 rnds]", _tgtName, _tgtCap];
        _ctrlListTarget lbSetData [_idx, _tgtClass];
        _ctrlListTarget lbSetValue [_idx, _tgtCap];
        _ctrlListTarget lbSetColor [_idx, [1, 1, 1, 1]];
    } forEach _carriedMatches;

    {
        _x params ["", "_tgtClass", "_tgtName", "_tgtCap"];
        private _idx = _ctrlListTarget lbAdd format ["%1 [%2 rnds]", _tgtName, _tgtCap];
        _ctrlListTarget lbSetData [_idx, _tgtClass];
        _ctrlListTarget lbSetValue [_idx, _tgtCap];
        _ctrlListTarget lbSetColor [_idx, [0.75, 0.90, 1.0, 1]];
    } forEach _overrideMatches;

    if (lbSize _ctrlListTarget > 0) then {
        _ctrlListTarget lbSetCurSel 0;
        GVAR(ammo_ui_selectedTarget) = 0;
    } else {
        GVAR(ammo_ui_selectedTarget) = -1;
    };

    [_disp] call (uiNamespace getVariable [QGVAR(fnc_updateBudget), {}]);
};

uiNamespace setVariable [QGVAR(fnc_rebuildTargetList), _fnc_rebuildTargetList];

// 5. Connect Event Handlers
_ctrlListSource ctrlAddEventHandler ["LBSelChanged", {
    params ["_control", "_selectedIndex"];
    GVAR(ammo_ui_selectedSource) = _selectedIndex;
    [ctrlParent _control] call (uiNamespace getVariable [QGVAR(fnc_rebuildTargetList), {}]);
}];

_ctrlListTarget ctrlAddEventHandler ["LBSelChanged", {
    params ["_control", "_selectedIndex"];
    GVAR(ammo_ui_selectedTarget) = _selectedIndex;
    [ctrlParent _control] call (uiNamespace getVariable [QGVAR(fnc_updateBudget), {}]);
}];

_ctrlChkPool ctrlAddEventHandler ["CheckedChanged", {
    params ["_control", "_checked"];
    [ctrlParent _control] call (uiNamespace getVariable [QGVAR(fnc_rebuildTargetList), {}]);
}];

_ctrlBtnMinus ctrlAddEventHandler ["ButtonClick", {
    params ["_control"];
    private _disp = ctrlParent _control;
    if (GVAR(ammo_ui_packCount) > 1) then {
        GVAR(ammo_ui_packCount) = GVAR(ammo_ui_packCount) - 1;
        private _txtQty = _disp displayCtrl 78504;
        _txtQty ctrlSetText format ["Pack: %1 Mag%2", GVAR(ammo_ui_packCount), ["", "s"] select (GVAR(ammo_ui_packCount) > 1)];
        [_disp] call (uiNamespace getVariable [QGVAR(fnc_updateBudget), {}]);
    };
}];

_ctrlBtnPlus ctrlAddEventHandler ["ButtonClick", {
    params ["_control"];
    private _disp = ctrlParent _control;
    if (GVAR(ammo_ui_packCount) < 20) then {
        GVAR(ammo_ui_packCount) = GVAR(ammo_ui_packCount) + 1;
        private _txtQty = _disp displayCtrl 78504;
        _txtQty ctrlSetText format ["Pack: %1 Mag%2", GVAR(ammo_ui_packCount), ["", "s"] select (GVAR(ammo_ui_packCount) > 1)];
        [_disp] call (uiNamespace getVariable [QGVAR(fnc_updateBudget), {}]);
    };
}];

_ctrlBtnMax ctrlAddEventHandler ["ButtonClick", {
    params ["_control"];
    private _disp = ctrlParent _control;
    private _srcIdx = GVAR(ammo_ui_selectedSource);
    private _tgtIdx = GVAR(ammo_ui_selectedTarget);
    if (_srcIdx < 0 || {_tgtIdx < 0}) exitWith {};

    private _tgtListCtrl = _disp displayCtrl 78503;
    private _tgtClass = _tgtListCtrl lbData _tgtIdx;
    private _tgtCap = _tgtListCtrl lbValue _tgtIdx;
    if (_tgtCap <= 0) exitWith {};

    private _ctrlChk = _disp displayCtrl 78512;
    private _isPooling = cbChecked _ctrlChk;
    private _srcEntry = GVAR(ammo_ui_sources) select _srcIdx;
    _srcEntry params ["_srcClass", "_srcRounds"];

    private _availRounds = _srcRounds;
    if (_isPooling) then {
        _availRounds = 0;
        private _strictTracer = missionNamespace getVariable [QGVAR(strictTracerCheck), true];
        private _tgtIsTracer = [_tgtClass] call FUNC(isTracer);
        {
            _x params ["_eCls", "_eRnds"];
            private _calMatch = ([_eCls, _tgtClass] call FUNC(areCalibersCompatible)) || {([_eCls, _srcClass] call FUNC(areCalibersCompatible))};
            private _tracerOk = if (_strictTracer && {_tgtIsTracer}) then { [_eCls] call FUNC(isTracer) } else { true };
            if (_calMatch && {_tracerOk} && {_eRnds > 0}) then {
                _availRounds = _availRounds + _eRnds;
            };
        } forEach GVAR(ammo_ui_sources);
    };

    if (_availRounds > 0) then {
        private _maxCount = (ceil (_availRounds / _tgtCap)) max 1 min 20;
        GVAR(ammo_ui_packCount) = _maxCount;
        private _txtQty = _disp displayCtrl 78504;
        _txtQty ctrlSetText format ["Pack: %1 Mag%2", GVAR(ammo_ui_packCount), ["", "s"] select (GVAR(ammo_ui_packCount) > 1)];
        [_disp] call (uiNamespace getVariable [QGVAR(fnc_updateBudget), {}]);
    };
}];

_ctrlChkOverride ctrlAddEventHandler ["CheckedChanged", {
    params ["_control", "_checked"];
    [ctrlParent _control] call (uiNamespace getVariable [QGVAR(fnc_rebuildTargetList), {}]);
}];

_ctrlEditSearch ctrlAddEventHandler ["KeyUp", {
    params ["_control"];
    [ctrlParent _control] call (uiNamespace getVariable [QGVAR(fnc_rebuildTargetList), {}]);
}];

_ctrlEditSearch ctrlAddEventHandler ["KillFocus", {
    params ["_control"];
    [ctrlParent _control] call (uiNamespace getVariable [QGVAR(fnc_rebuildTargetList), {}]);
}];

// Pack Button Action
_ctrlBtnPack ctrlAddEventHandler ["ButtonClick", {
    params ["_control"];
    private _disp = ctrlParent _control;
    private _srcIdx = GVAR(ammo_ui_selectedSource);
    private _tgtIdx = GVAR(ammo_ui_selectedTarget);
    private _qty = GVAR(ammo_ui_packCount);

    if (_srcIdx < 0 || {_tgtIdx < 0}) exitWith {};

    private _srcEntry = GVAR(ammo_ui_sources) select _srcIdx;
    private _tgtListCtrl = _disp displayCtrl 78503;
    private _tgtClass = _tgtListCtrl lbData _tgtIdx;
    private _tgtCap = _tgtListCtrl lbValue _tgtIdx;

    private _ctrlChk = _disp displayCtrl 78512;
    private _isPooling = cbChecked _ctrlChk;
    private _payload = [];

    if (_isPooling) then {
        _srcEntry params ["_srcClass"];
        private _strictTracer = missionNamespace getVariable [QGVAR(strictTracerCheck), true];
        private _tgtIsTracer = [_tgtClass] call FUNC(isTracer);
        {
            _x params ["_eCls", "_eRnds"];
            private _calMatch = ([_eCls, _tgtClass] call FUNC(areCalibersCompatible)) || {([_eCls, _srcClass] call FUNC(areCalibersCompatible))};
            private _tracerOk = if (_strictTracer && {_tgtIsTracer}) then { [_eCls] call FUNC(isTracer) } else { true };
            if (_calMatch && {_tracerOk} && {_eRnds > 0}) then {
                _payload pushBack _x;
            };
        } forEach GVAR(ammo_ui_sources);
    } else {
        _payload = [_srcEntry];
    };

    closeDialog 0;
    [_payload, _tgtClass, _tgtCap, _qty] call FUNC(repackMagazines);
}];

// Consolidation Button Action
_ctrlBtnConsolidate ctrlAddEventHandler ["ButtonClick", {
    closeDialog 0;
    call FUNC(consolidateMagazines);
}];

_ctrlBtnClose ctrlAddEventHandler ["ButtonClick", {
    closeDialog 0;
}];

// Initial selection and target list initialization
if (lbSize _ctrlListSource > 0) then {
    GVAR(ammo_ui_selectedSource) = 0;
    _ctrlListSource lbSetCurSel 0;
};
[_display] call _fnc_rebuildTargetList;
