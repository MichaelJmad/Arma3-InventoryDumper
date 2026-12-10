#include "script_component.hpp"

class CfgPatches {
    class GVAR(collect) {
        name = "Inventory Dumper: Logistics Edition - Collect Component";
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
            file = "collect\functions";
            class canCollect {};
            class collect {};
            class processCollect {};
        };
    };
};
