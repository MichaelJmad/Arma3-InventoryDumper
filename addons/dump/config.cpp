#include "script_component.hpp"

class CfgPatches {
    class GVAR(dump) {
        name = "Inventory Dumper: Logistics Edition - Dump Component";
        units[] = {};
        weapons[] = {};
        requiredVersion = 2.0;
        requiredAddons[] = {"cba_main", QGVAR(main)};
        author = "MichaelJMAD";
        url = "";
    };
};

class CfgFunctions {
    class PREFIX {
        class COMPONENT {
            file = "dump\functions";
            class canDump {};
            class dump {};
            class processDump {};
            class spawnItems {};
        };
    };
};
