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
            class exportSettings {};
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

// ============================================================================
// SELF-CONTAINED SETTINGS EXPORT DIALOG (SP / 3DEN / MP SAFE)
// ============================================================================
class RscDisplayInvdSettingsExport {
    idd = 78550;
    movingEnable = 1;
    enableSimulation = 1;

    class ControlsBackground {
        class Backdrop {
            idc = -1;
            type = 0;
            style = 0;
            x = 0.22 * safezoneW + safezoneX;
            y = 0.14 * safezoneH + safezoneY;
            w = 0.56 * safezoneW;
            h = 0.72 * safezoneH;
            font = "PuristaMedium";
            sizeEx = 0.03;
            colorBackground[] = {0.07, 0.09, 0.12, 0.94};
            colorText[] = {0, 0, 0, 0};
            text = "";
            shadow = 0;
        };
        class TitleBar {
            idc = -1;
            type = 0;
            style = 0;
            x = 0.22 * safezoneW + safezoneX;
            y = 0.14 * safezoneH + safezoneY;
            w = 0.56 * safezoneW;
            h = 0.044 * safezoneH;
            font = "PuristaMedium";
            sizeEx = 0.03;
            colorBackground[] = {0.13, 0.16, 0.21, 1.0};
            colorText[] = {0, 0, 0, 0};
            text = "";
            shadow = 0;
        };
        class AccentStripe {
            idc = -1;
            type = 0;
            style = 0;
            x = 0.22 * safezoneW + safezoneX;
            y = 0.14 * safezoneH + safezoneY;
            w = 0.004 * safezoneW;
            h = 0.72 * safezoneH;
            font = "PuristaMedium";
            sizeEx = 0.02;
            colorBackground[] = {0.18, 0.80, 0.44, 1.0};
            colorText[] = {0, 0, 0, 0};
            text = "";
            shadow = 0;
        };
        class TitleIcon {
            idc = -1;
            type = 0;
            style = 48 + 2048; // ST_PICTURE + ST_KEEP_ASPECT_RATIO
            x = 0.230 * safezoneW + safezoneX;
            y = 0.146 * safezoneH + safezoneY;
            w = 0.022 * safezoneW;
            h = 0.032 * safezoneH;
            font = "PuristaMedium";
            sizeEx = 0.03;
            colorBackground[] = {0, 0, 0, 0};
            colorText[] = {0.18, 0.80, 0.44, 1.0};
            text = "\main\ui\icon_inventory_dumper_ca.paa";
            shadow = 0;
        };
        class TitleText {
            idc = -1;
            type = 0;
            style = 0;
            x = 0.256 * safezoneW + safezoneX;
            y = 0.144 * safezoneH + safezoneY;
            w = 0.51 * safezoneW;
            h = 0.036 * safezoneH;
            font = "PuristaBold";
            sizeEx = "(((((safezoneW / safezoneH) min 1.2) / 1.2) / 25) * 0.96)";
            colorBackground[] = {0, 0, 0, 0};
            colorText[] = {0.96, 0.98, 1.0, 1.0};
            text = "INVENTORY DUMPER - SETTINGS EXPORT";
            shadow = 1;
        };
        class EditFrame {
            idc = -1;
            type = 0;
            style = 0;
            x = 0.232 * safezoneW + safezoneX;
            y = 0.228 * safezoneH + safezoneY;
            w = 0.536 * safezoneW;
            h = 0.556 * safezoneH;
            font = "PuristaMedium";
            sizeEx = 0.02;
            colorBackground[] = {0.04, 0.05, 0.07, 0.96};
            colorText[] = {0, 0, 0, 0};
            text = "";
            shadow = 0;
        };
    };

    class Controls {
        class TxtStatus {
            idc = 78551;
            type = 0;
            style = 0;
            x = 0.232 * safezoneW + safezoneX;
            y = 0.192 * safezoneH + safezoneY;
            w = 0.536 * safezoneW;
            h = 0.030 * safezoneH;
            font = "PuristaMedium";
            sizeEx = "(((((safezoneW / safezoneH) min 1.2) / 1.2) / 25) * 0.82)";
            colorBackground[] = {0.11, 0.14, 0.18, 0.88};
            colorText[] = {0.18, 0.80, 0.44, 1.0};
            text = "Press Ctrl+A then Ctrl+C in the box below to copy.";
            shadow = 1;
        };
        class EditExport {
            idc = 78552;
            type = 2;  // CT_EDIT
            style = 16; // ST_MULTI (multi-line selectable)
            x = 0.236 * safezoneW + safezoneX;
            y = 0.232 * safezoneH + safezoneY;
            w = 0.528 * safezoneW;
            h = 0.548 * safezoneH;
            font = "EtelkaMonospacePro";
            sizeEx = "(((((safezoneW / safezoneH) min 1.2) / 1.2) / 25) * 0.72)";
            size = 0.2;
            linespacing = 1;
            maxChars = 8192;
            canModify = 1;
            autocomplete = "";
            colorBackground[] = {0.04, 0.05, 0.07, 0.0};
            colorText[] = {0.92, 0.96, 0.98, 1.0};
            colorDisabled[] = {0.6, 0.6, 0.6, 0.5};
            colorSelection[] = {0.18, 0.80, 0.44, 0.60};
            tooltipColorText[] = {1, 1, 1, 1};
            tooltipColorBox[] = {1, 1, 1, 1};
            tooltipColorShade[] = {0, 0, 0, 0.65};
            text = "";
            shadow = 0;
        };
        class BtnAction {
            idc = 78554;
            type = 1; // CT_BUTTON
            style = 2; // ST_CENTER
            x = 0.232 * safezoneW + safezoneX;
            y = 0.796 * safezoneH + safezoneY;
            w = 0.16 * safezoneW;
            h = 0.046 * safezoneH;
            font = "PuristaBold";
            sizeEx = "(((((safezoneW / safezoneH) min 1.2) / 1.2) / 25) * 0.88)";
            text = "COPY AGAIN";
            colorText[] = {1, 1, 1, 1};
            colorDisabled[] = {1, 1, 1, 0.25};
            colorBackground[] = {0.16, 0.52, 0.34, 0.92};
            colorBackgroundDisabled[] = {0.2, 0.2, 0.2, 0.5};
            colorBackgroundActive[] = {0.20, 0.66, 0.42, 1.0};
            colorFocused[] = {0.18, 0.58, 0.38, 1.0};
            colorShadow[] = {0, 0, 0, 0};
            colorBorder[] = {0, 0, 0, 0.6};
            borderSize = 0;
            offsetX = 0;
            offsetY = 0;
            offsetPressedX = 0;
            offsetPressedY = 0;
            shadow = 1;
            soundEnter[] = {"\A3\ui_f\data\sound\RscButton\soundEnter", 0.09, 1};
            soundPush[] = {"\A3\ui_f\data\sound\RscButton\soundPush", 0.09, 1};
            soundClick[] = {"\A3\ui_f\data\sound\RscButton\soundClick", 0.09, 1};
            soundEscape[] = {"\A3\ui_f\data\sound\RscButton\soundEscape", 0.09, 1};
        };
        class BtnClose {
            idc = 78553;
            type = 1; // CT_BUTTON
            style = 2; // ST_CENTER
            x = 0.648 * safezoneW + safezoneX;
            y = 0.796 * safezoneH + safezoneY;
            w = 0.12 * safezoneW;
            h = 0.046 * safezoneH;
            font = "PuristaBold";
            sizeEx = "(((((safezoneW / safezoneH) min 1.2) / 1.2) / 25) * 0.88)";
            text = "CLOSE";
            colorText[] = {1, 1, 1, 1};
            colorDisabled[] = {1, 1, 1, 0.25};
            colorBackground[] = {0.55, 0.20, 0.20, 0.90};
            colorBackgroundDisabled[] = {0.2, 0.2, 0.2, 0.5};
            colorBackgroundActive[] = {0.72, 0.25, 0.25, 1.0};
            colorFocused[] = {0.62, 0.22, 0.22, 1.0};
            colorShadow[] = {0, 0, 0, 0};
            colorBorder[] = {0, 0, 0, 0.6};
            borderSize = 0;
            offsetX = 0;
            offsetY = 0;
            offsetPressedX = 0;
            offsetPressedY = 0;
            shadow = 1;
            soundEnter[] = {"\A3\ui_f\data\sound\RscButton\soundEnter", 0.09, 1};
            soundPush[] = {"\A3\ui_f\data\sound\RscButton\soundPush", 0.09, 1};
            soundClick[] = {"\A3\ui_f\data\sound\RscButton\soundClick", 0.09, 1};
            soundEscape[] = {"\A3\ui_f\data\sound\RscButton\soundEscape", 0.09, 1};
        };
    };
};
