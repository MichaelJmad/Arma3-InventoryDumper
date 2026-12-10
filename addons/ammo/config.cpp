#include "script_component.hpp"

class CfgPatches {
    class GVAR(ammo) {
        name = "Inventory Dumper: Logistics Edition - Ammo Component";
        units[] = {};
        weapons[] = {};
        requiredVersion = 2.0;
        requiredAddons[] = {"cba_main", QGVAR(main)};
        author = "MichaelJMAD";
        url = "";
    };
};

class CfgSounds {
    class ivn_ammo_magReload {
        name = "ivn_ammo_magReload";
        sound[] = {"\ammo\sounds\Bullet-MagReload.ogg", 1.0, 1.0};
        titles[] = {};
    };
    class ivn_ammo_bulletDrop {
        name = "ivn_ammo_bulletDrop";
        sound[] = {"\ammo\sounds\bullet-drop.ogg", 1.0, 1.0};
        titles[] = {};
    };
};

class CfgFunctions {
    class PREFIX {
        class COMPONENT {
            file = "ammo\functions";
            class areCalibersCompatible {};
            class isTracer {};
            class isRepackableMag {};
            class getCarriedMagazines {};
            class getSourceAmmo {};
            class checkBenchStance {};
            class openAmmoRepackGUI {};
            class repackMagazines {};
            class consolidateMagazines {};
        };
    };
};

// ============================================================================
// LIGHTWEIGHT AMMUNITION REPACK & BELTING DIALOG
// ============================================================================
class RscText;
class RscStructuredText;
class RscListBox;
class RscButton;
class RscCheckBox;
class RscEdit;

class RscDisplayAmmoRepack {
    idd = 78500;
    movingEnable = 1;
    enableSimulation = 1;

    class ControlsBackground {
        class MainBackground: RscText {
            idc = -1;
            x = 0.20 * safezoneW + safezoneX;
            y = 0.20 * safezoneH + safezoneY;
            w = 0.60 * safezoneW;
            h = 0.60 * safezoneH;
            colorBackground[] = {0.10, 0.12, 0.15, 0.92};
        };
        class TitleBar: RscText {
            idc = -1;
            x = 0.20 * safezoneW + safezoneX;
            y = 0.20 * safezoneH + safezoneY;
            w = 0.60 * safezoneW;
            h = 0.04 * safezoneH;
            colorBackground[] = {0.18, 0.20, 0.24, 1.0};
            text = "";
        };
        class TitleIcon {
            idc = -1;
            type = 0;
            style = 48 + 2048; // ST_PICTURE + ST_KEEP_ASPECT_RATIO
            x = 0.207 * safezoneW + safezoneX;
            y = 0.204 * safezoneH + safezoneY;
            w = 0.022 * safezoneW;
            h = 0.032 * safezoneH;
            font = "PuristaMedium";
            sizeEx = 0.03;
            colorBackground[] = {0, 0, 0, 0};
            colorText[] = {0.18, 0.80, 0.44, 1.0};
            text = "\ammo\ui\icon_mag_reload_ca.paa";
            shadow = 0;
        };
        class TitleText: RscText {
            idc = -1;
            x = 0.232 * safezoneW + safezoneX;
            y = 0.20 * safezoneH + safezoneY;
            w = 0.56 * safezoneW;
            h = 0.04 * safezoneH;
            colorBackground[] = {0, 0, 0, 0};
            text = "AMMUNITION REPACK & BELTING LOGISTICS";
            font = "PuristaBold";
            sizeEx = 0.035;
        };
    };

    class Controls {
        // Banner: Mode Status & Disclaimer
        class BannerStatus: RscStructuredText {
            idc = 78501;
            x = 0.21 * safezoneW + safezoneX;
            y = 0.245 * safezoneH + safezoneY;
            w = 0.58 * safezoneW;
            h = 0.045 * safezoneH;
            colorBackground[] = {0.14, 0.16, 0.20, 0.85};
        };

        // Source List Header
        class HeaderSource: RscText {
            idc = -1;
            x = 0.21 * safezoneW + safezoneX;
            y = 0.295 * safezoneH + safezoneY;
            w = 0.27 * safezoneW;
            h = 0.025 * safezoneH;
            text = "AVAILABLE SOURCE AMMO";
            font = "PuristaMedium";
            sizeEx = 0.026;
            colorText[] = {0.9, 0.7, 0.2, 1};
        };

        // Checkbox: Pool All Matching Sources
        class ChkPoolSources: RscCheckBox {
            idc = 78512;
            x = 0.21 * safezoneW + safezoneX;
            y = 0.322 * safezoneH + safezoneY;
            w = 0.016 * safezoneW;
            h = 0.024 * safezoneH;
        };

        class TxtPoolSources: RscText {
            idc = 78513;
            x = 0.228 * safezoneW + safezoneX;
            y = 0.322 * safezoneH + safezoneY;
            w = 0.252 * safezoneW;
            h = 0.024 * safezoneH;
            text = "Consolidate Like Sources (Pool All)";
            font = "PuristaMedium";
            sizeEx = 0.022;
            colorText[] = {0.3, 0.85, 1, 1};
        };

        // Source List Box
        class ListSourceAmmo: RscListBox {
            idc = 78502;
            x = 0.21 * safezoneW + safezoneX;
            y = 0.350 * safezoneH + safezoneY;
            w = 0.27 * safezoneW;
            h = 0.370 * safezoneH;
            colorBackground[] = {0.06, 0.08, 0.10, 0.85};
            sizeEx = 0.026;
        };

        // Consolidation Button (Under Source List)
        class BtnConsolidate: RscButton {
            idc = 78510;
            x = 0.21 * safezoneW + safezoneX;
            y = 0.735 * safezoneH + safezoneY;
            w = 0.27 * safezoneW;
            h = 0.045 * safezoneH;
            text = "CONSOLIDATE LIKE MAGS";
            font = "PuristaBold";
            sizeEx = 0.028;
            colorBackground[] = {0.2, 0.45, 0.75, 0.9};
        };

        // Target List Header
        class HeaderTarget: RscText {
            idc = 78517;
            x = 0.49 * safezoneW + safezoneX;
            y = 0.295 * safezoneH + safezoneY;
            w = 0.30 * safezoneW;
            h = 0.024 * safezoneH;
            text = "TARGET MAGAZINES";
            font = "PuristaMedium";
            sizeEx = 0.026;
            colorText[] = {0.2, 0.7, 0.9, 1};
        };

        // Override Checkbox: Show All Magazines for Carried Ammo Caliber
        class ChkOverrideTargets: RscCheckBox {
            idc = 78514;
            x = 0.49 * safezoneW + safezoneX;
            y = 0.322 * safezoneH + safezoneY;
            w = 0.016 * safezoneW;
            h = 0.024 * safezoneH;
        };

        class TxtOverrideTargets: RscText {
            idc = 78515;
            x = 0.508 * safezoneW + safezoneX;
            y = 0.322 * safezoneH + safezoneY;
            w = 0.282 * safezoneW;
            h = 0.024 * safezoneH;
            text = "Show All Magazines for Carried Ammo Caliber";
            font = "PuristaMedium";
            sizeEx = 0.022;
            colorText[] = {0.3, 0.85, 1, 1};
        };

        // Target Search Filter Field
        class EditSearchTarget: RscEdit {
            idc = 78516;
            x = 0.49 * safezoneW + safezoneX;
            y = 0.350 * safezoneH + safezoneY;
            w = 0.30 * safezoneW;
            h = 0.026 * safezoneH;
            colorBackground[] = {0.08, 0.10, 0.12, 0.95};
            colorText[] = {1, 1, 1, 1};
            font = "PuristaMedium";
            sizeEx = 0.024;
            text = "";
            tooltip = "Type caliber or name to filter (e.g. 762, 556, stanag, 45, tracer)";
        };

        // Target List Box
        class ListTargetMags: RscListBox {
            idc = 78503;
            x = 0.49 * safezoneW + safezoneX;
            y = 0.380 * safezoneH + safezoneY;
            w = 0.30 * safezoneW;
            h = 0.195 * safezoneH;
            colorBackground[] = {0.06, 0.08, 0.10, 0.85};
            sizeEx = 0.026;
        };

        // Stepper: Minus Button
        class BtnMinus: RscButton {
            idc = 78505;
            x = 0.49 * safezoneW + safezoneX;
            y = 0.585 * safezoneH + safezoneY;
            w = 0.038 * safezoneW;
            h = 0.035 * safezoneH;
            text = "-";
            font = "PuristaBold";
            sizeEx = 0.035;
        };

        // Quantity Display Text
        class TxtQuantity: RscText {
            idc = 78504;
            x = 0.532 * safezoneW + safezoneX;
            y = 0.585 * safezoneH + safezoneY;
            w = 0.102 * safezoneW;
            h = 0.035 * safezoneH;
            text = "Pack: 1 Mag";
            style = 2; // Center
            font = "PuristaBold";
            sizeEx = 0.028;
            colorBackground[] = {0.14, 0.16, 0.20, 0.85};
        };

        // Stepper: Plus Button
        class BtnPlus: RscButton {
            idc = 78506;
            x = 0.638 * safezoneW + safezoneX;
            y = 0.585 * safezoneH + safezoneY;
            w = 0.038 * safezoneW;
            h = 0.035 * safezoneH;
            text = "+";
            font = "PuristaBold";
            sizeEx = 0.035;
        };

        // Stepper: Max Button
        class BtnMax: RscButton {
            idc = 78511;
            x = 0.685 * safezoneW + safezoneX;
            y = 0.585 * safezoneH + safezoneY;
            w = 0.105 * safezoneW;
            h = 0.035 * safezoneH;
            text = "MAX";
            font = "PuristaBold";
            sizeEx = 0.028;
            colorBackground[] = {0.18, 0.45, 0.70, 0.85};
        };

        // Budget & Telemetry Display
        class TxtBudget: RscStructuredText {
            idc = 78507;
            x = 0.49 * safezoneW + safezoneX;
            y = 0.63 * safezoneH + safezoneY;
            w = 0.30 * safezoneW;
            h = 0.085 * safezoneH;
            colorBackground[] = {0.12, 0.14, 0.17, 0.85};
        };

        // Action: Pack Button
        class BtnPack: RscButton {
            idc = 78508;
            x = 0.49 * safezoneW + safezoneX;
            y = 0.735 * safezoneH + safezoneY;
            w = 0.19 * safezoneW;
            h = 0.045 * safezoneH;
            text = "PACK MAGAZINES";
            font = "PuristaBold";
            sizeEx = 0.032;
            colorBackground[] = {0.2, 0.6, 0.3, 0.9};
        };

        // Action: Close Button
        class BtnClose: RscButton {
            idc = 78509;
            x = 0.69 * safezoneW + safezoneX;
            y = 0.735 * safezoneH + safezoneY;
            w = 0.10 * safezoneW;
            h = 0.045 * safezoneH;
            text = "CLOSE";
            font = "PuristaMedium";
            sizeEx = 0.028;
            colorBackground[] = {0.5, 0.2, 0.2, 0.8};
        };
    };
};
