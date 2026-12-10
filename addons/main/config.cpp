#include "script_component.hpp"

class CfgPatches {
    class GVAR(main) {
        name = "Inventory Dumper: Logistics Edition - Main Component";
        units[] = {};
        weapons[] = {};
        requiredVersion = 2.0;
        requiredAddons[] = {"cba_main"};
        author = "MichaelJMAD";
        url = "";
    };
};

class CfgSounds {
    class hintCAD_open {
        name = "hintCAD_open";
        sound[] = {"\A3\ui_f\data\sound\RscButton\soundClick", 0.8, 1.0};
        titles[] = {};
    };
    class hintCAD_failed {
        name = "hintCAD_failed";
        sound[] = {"\A3\ui_f\data\sound\RscButton\soundClick", 0.8, 0.7};
        titles[] = {};
    };
};

class CfgFunctions {
    class PREFIX {
        class COMPONENT {
            file = "main\functions";
            class isLocked {};
            class isScrollVisible {};
            class isAceVisible {};
            class progressBar {};
            class calculateDuration {};
            class collectCargo {};
            class stripUnit {};
            class getItemMass {};
            class getContainerCapacity {};
            class getFilterDefinitions {};
            class setupAceActions {};
            class setupPlayerActions {};
        };
    };
};

class Extended_PreInit_EventHandlers {
    class GVAR(preInit) {
        init = "call compile preprocessFileLineNumbers 'main\XEH_preInit.sqf'";
    };
};

class Extended_PostInit_EventHandlers {
    class GVAR(postInit) {
        init = "call compile preprocessFileLineNumbers 'main\XEH_postInit.sqf'";
    };
};

// ============================================================================
// CUSTOM TACTICAL LOGISTICS & MAGAZINE RELOAD PROGRESS BAR HUD
// ============================================================================
class RscTitles {
    class RscTitleIvnProgressBar {
        idd = 78600;
        fadein = 0.05;
        fadeout = 0.1;
        duration = 999999;
        movingEnable = 0;
        enableSimulation = 1;
        onLoad = "uiNamespace setVariable ['ivn_dumper_progressDisplay', _this select 0];";
        onUnload = "uiNamespace setVariable ['ivn_dumper_progressDisplay', displayNull];";

        class ControlsBackground {
            class Backdrop {
                idc = 78601;
                type = 0;
                style = 0;
                x = 0.34 * safezoneW + safezoneX;
                y = 0.14 * safezoneH + safezoneY;
                w = 0.32 * safezoneW;
                h = 0.090 * safezoneH;
                font = "PuristaMedium";
                sizeEx = 0.03;
                colorBackground[] = {0.06, 0.08, 0.11, 0.88};
                colorText[] = {0, 0, 0, 0};
                text = "";
                shadow = 0;
            };
            class TopBorder {
                idc = -1;
                type = 0;
                style = 0;
                x = 0.34 * safezoneW + safezoneX;
                y = 0.14 * safezoneH + safezoneY;
                w = 0.32 * safezoneW;
                h = 0.0018 * safezoneH;
                font = "PuristaMedium";
                sizeEx = 0.02;
                colorBackground[] = {1, 1, 1, 0.14};
                colorText[] = {0, 0, 0, 0};
                text = "";
                shadow = 0;
            };
            class BottomBorder {
                idc = -1;
                type = 0;
                style = 0;
                x = 0.34 * safezoneW + safezoneX;
                y = 0.2282 * safezoneH + safezoneY;
                w = 0.32 * safezoneW;
                h = 0.0018 * safezoneH;
                font = "PuristaMedium";
                sizeEx = 0.02;
                colorBackground[] = {1, 1, 1, 0.14};
                colorText[] = {0, 0, 0, 0};
                text = "";
                shadow = 0;
            };
            class AccentStripe {
                idc = 78602;
                type = 0;
                style = 0;
                x = 0.34 * safezoneW + safezoneX;
                y = 0.14 * safezoneH + safezoneY;
                w = 0.0035 * safezoneW;
                h = 0.090 * safezoneH;
                font = "PuristaMedium";
                sizeEx = 0.02;
                colorBackground[] = {0.18, 0.80, 0.44, 1.0};
                colorText[] = {0, 0, 0, 0};
                text = "";
                shadow = 0;
            };
            class IconFrame {
                idc = 78603;
                type = 0;
                style = 0;
                x = 0.349 * safezoneW + safezoneX;
                y = 0.150 * safezoneH + safezoneY;
                w = 0.042 * safezoneW;
                h = 0.070 * safezoneH;
                font = "PuristaMedium";
                sizeEx = 0.02;
                colorBackground[] = {0.10, 0.13, 0.18, 0.92};
                colorText[] = {0, 0, 0, 0};
                text = "";
                shadow = 0;
            };
            class BarTrack {
                idc = 78607;
                type = 0;
                style = 0;
                x = 0.398 * safezoneW + safezoneX;
                y = 0.181 * safezoneH + safezoneY;
                w = 0.254 * safezoneW;
                h = 0.015 * safezoneH;
                font = "PuristaMedium";
                sizeEx = 0.02;
                colorBackground[] = {0.13, 0.16, 0.21, 0.96};
                colorText[] = {0, 0, 0, 0};
                text = "";
                shadow = 0;
            };
        };

        class Controls {
            class IconPicture {
                idc = 78604;
                type = 0;
                style = 48 + 2048; // ST_PICTURE + ST_KEEP_ASPECT_RATIO
                x = 0.353 * safezoneW + safezoneX;
                y = 0.156 * safezoneH + safezoneY;
                w = 0.034 * safezoneW;
                h = 0.058 * safezoneH;
                font = "PuristaMedium";
                sizeEx = 0.03;
                colorBackground[] = {0, 0, 0, 0};
                colorText[] = {1, 1, 1, 1};
                text = "\main\ui\icon_inventory_dumper_ca.paa";
                shadow = 0;
            };
            class TxtTitle {
                idc = 78605;
                type = 0;
                style = 0;
                x = 0.398 * safezoneW + safezoneX;
                y = 0.150 * safezoneH + safezoneY;
                w = 0.182 * safezoneW;
                h = 0.024 * safezoneH;
                font = "PuristaBold";
                sizeEx = "(((((safezoneW / safezoneH) min 1.2) / 1.2) / 25) * 0.92)";
                colorBackground[] = {0, 0, 0, 0};
                colorText[] = {0.96, 0.98, 1.0, 1.0};
                text = "WORKING...";
                shadow = 1;
            };
            class TxtPercent {
                idc = 78606;
                type = 0;
                style = 1; // ST_RIGHT
                x = 0.580 * safezoneW + safezoneX;
                y = 0.150 * safezoneH + safezoneY;
                w = 0.072 * safezoneW;
                h = 0.024 * safezoneH;
                font = "PuristaBold";
                sizeEx = "(((((safezoneW / safezoneH) min 1.2) / 1.2) / 25) * 0.88)";
                colorBackground[] = {0, 0, 0, 0};
                colorText[] = {1.0, 0.82, 0.25, 1.0};
                text = "0%";
                shadow = 1;
            };
            class BarFill {
                idc = 78608;
                type = 0;
                style = 0;
                x = 0.398 * safezoneW + safezoneX;
                y = 0.181 * safezoneH + safezoneY;
                w = 0.0 * safezoneW;
                h = 0.015 * safezoneH;
                font = "PuristaMedium";
                sizeEx = 0.02;
                colorBackground[] = {0.18, 0.80, 0.44, 0.95};
                colorText[] = {0, 0, 0, 0};
                text = "";
                shadow = 0;
            };
            class BarPip {
                idc = 78609;
                type = 0;
                style = 0;
                x = 0.398 * safezoneW + safezoneX;
                y = 0.181 * safezoneH + safezoneY;
                w = 0.0022 * safezoneW;
                h = 0.015 * safezoneH;
                font = "PuristaMedium";
                sizeEx = 0.02;
                colorBackground[] = {1.0, 1.0, 1.0, 0.90};
                colorText[] = {0, 0, 0, 0};
                text = "";
                shadow = 0;
            };
            class TxtSubtitle {
                idc = 78610;
                type = 13; // CT_STRUCTURED_TEXT
                style = 0;
                x = 0.398 * safezoneW + safezoneX;
                y = 0.201 * safezoneH + safezoneY;
                w = 0.254 * safezoneW;
                h = 0.022 * safezoneH;
                size = "(((((safezoneW / safezoneH) min 1.2) / 1.2) / 25) * 0.76)";
                colorBackground[] = {0, 0, 0, 0};
                text = "";
                class Attributes {
                    font = "PuristaMedium";
                    color = "#A0B0C0";
                    align = "left";
                    shadow = 1;
                };
            };
        };
    };
};
