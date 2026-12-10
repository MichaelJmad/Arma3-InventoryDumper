#include "..\script_component.hpp"

/*
    Author: MichaelJMAD
    Name: ivn_dumper_fnc_transferRadius
    Description:
        Transfers cargo from source container directly into all valid, unlocked
        containers and vehicles within radius (System B: Proximity Radius Transfer).
    Params:
        0: OBJECT - Source container
    Returns:
        BOOL - True if initiated
*/

params [["_source", objNull]];

if (isNull _source) exitWith { false };

private _player = player;
if (isNull _player || {!alive _player}) exitWith { false };

if (!(missionNamespace getVariable [QGVAR(enableTransferRadius), true])) exitWith { false };
if (!([_player, _source] call FUNC(canTransfer))) exitWith { false };

private _radius = missionNamespace getVariable [QGVAR(transferRadius), 25];
private _nearbyContainers = nearestObjects [_source, ["LandVehicle", "Air", "Ship", "ReammoBox_F"], _radius];
_nearbyContainers = _nearbyContainers - [_source];

// Filter unlocked containers
private _validDests = _nearbyContainers select {
    [_player, _x] call FUNC(canTransfer)
};

if (count _validDests == 0) exitWith {
    systemChat format ["[Inventory Dumper] %1", localize "STR_ivn_dumper_Msg_NoTarget"];
    false
};

private _duration = ["transfer", _source] call FUNC(calculateDuration);

[
    localize "STR_ivn_dumper_Progress_Transferring",
    _duration,
    {
        params ["_p", "_src"];
        alive _p && {!isNull _src} && {[_p, _src] call FUNC(canTransfer)}
    },
    {
        params ["_p", "_src", "_dests"];
        private _totalTransferred = 0;
        {
            private _trans = [_src, _x] call FUNC(processTransfer);
            _totalTransferred = _totalTransferred + _trans;
        } forEach _dests;

        systemChat format ["[Inventory Dumper] " + (localize "STR_ivn_dumper_Msg_TransferSuccess"), _totalTransferred, "Nearby Containers"];
    },
    {
        params ["_p"];
        titleText [format ["<t color='#E74C3C' size='1.1'>%1</t>", localize "STR_ivn_dumper_Msg_Interrupted"], "PLAIN DOWN", 0.3, true, true];
    },
    [_player, _source, _validDests],
    ["ivn_transfer_gravelWalk", QGVAR(enableTransferSound), 1.0],
    [
        missionNamespace getVariable [QGVAR(animIcons_transfer), [
            "\transfer\ui\icon_transfer_walk_01_ca.paa",
            "\transfer\ui\icon_transfer_walk_02_ca.paa",
            "\transfer\ui\icon_transfer_walk_03_ca.paa",
            "\transfer\ui\icon_transfer_walk_04_ca.paa"
        ]],
        [1.0, 0.40, 0.0, 1.0],
        "<t color='#FF6600'>PROXIMITY TRANSFER</t>"
    ]
] call FUNC(progressBar);

true
