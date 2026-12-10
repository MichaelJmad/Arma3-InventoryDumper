#include "script_component.hpp"

class CfgPatches {
    class GVAR(transfer) {
        name = "Inventory Dumper: Logistics Edition - Transfer Component";
        units[] = {};
        weapons[] = {};
        requiredVersion = 2.0;
        requiredAddons[] = {"cba_main", QGVAR(main)};
        author = "MichaelJMAD";
        url = "";
    };
};

class CfgSounds {
    class ivn_transfer_gravelWalk {
        name = "ivn_transfer_gravelWalk";
        sound[] = {"\transfer\sounds\Gravel-walking.ogg", 1.0, 1.0};
        titles[] = {};
    };
};

class CfgFunctions {
    class PREFIX {
        class COMPONENT {
            file = "transfer\functions";
            class canTransfer {};
            class transferWalk {};
            class transferRadius {};
            class processTransfer {};
        };
    };
};
