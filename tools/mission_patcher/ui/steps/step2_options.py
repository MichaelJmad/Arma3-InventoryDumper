"""Step 2 wizard view: Customize Options (Safe Defaults Pre-Filled).

Lets non-technical server admins customize the output suffix with a live
Arma-safe single-dot filename preview (visually locking ``.<World>.pbo``),
choose a safe destination folder (defaulting outside Steam Workshop),
optionally drop in or paste an exported ``invd_settings.sqf`` with instant
schema validation and an expandable in-game export guide, and inspect advanced
options (Option B vs. Option A, lobby tag, unpacked copy, verbose logging,
and local payload override) inside a collapsed drawer.
"""

from __future__ import annotations

from pathlib import Path
from tkinter import filedialog
from typing import Any

import customtkinter as ctk

from core.models import DiagnosticItem, IncludeMode, Severity
from ui.steps import (
    WizardState,
    compute_output_filename_safe,
    default_safe_output_dir,
    extract_world_and_stem,
    get_include_mode_option_a,
    has_fatal_diagnostics,
    is_antistasi_target,
    is_forbidden_output_dir,
    validate_custom_settings_safe,
)
from ui.theme import COLORS, METRICS, mono_font, ui_font
from ui.widgets.diagnostic_card import DiagnosticCard

# ==============================================================================
# IN-GAME EXPORT COMMAND CONSTANT
# ==============================================================================

EXPORT_SETTINGS_SQF_CMD = "[] call ivn_dumper_fnc_exportSettings;"


class Step2OptionsView(ctk.CTkFrame):
    """Step 2 stage for output naming, save folder, custom settings & advanced options."""

    def __init__(
        self,
        master: ctk.CTkBaseClass,
        app: Any,
        state: WizardState,
    ) -> None:
        """Initialize the Step 2 options view.

        Args:
            master: Parent stage frame inside ``MissionPatcherApp``.
            app: Main ``MissionPatcherApp`` controller.
            state: Shared ``WizardState`` instance.
        """
        super().__init__(master, fg_color="transparent")
        self.app = app
        self.state = state

        self._export_hint_visible = False
        self._advanced_visible = False
        self._copy_cmd_after_id: str | None = None

        self._suffix_var = ctk.StringVar(value=self.state.output_suffix)
        self._include_mode_var = ctk.StringVar(value="option_b")
        self._briefing_tag_var = ctk.BooleanVar(value=self.state.append_briefing_tag)
        self._keep_unpacked_var = ctk.BooleanVar(value=self.state.keep_unpacked_copy)
        self._overwrite_var = ctk.BooleanVar(value=self.state.overwrite_existing)
        self._verbose_var = ctk.BooleanVar(value=self.state.verbose)

        self._scroll: ctk.CTkScrollableFrame | None = None
        self._stem_preview_lbl: ctk.CTkLabel | None = None
        self._locked_world_lbl: ctk.CTkLabel | None = None
        self._filename_diags_frame: ctk.CTkFrame | None = None
        self._output_dir_lbl: ctk.CTkLabel | None = None
        self._output_dir_warn_frame: ctk.CTkFrame | None = None

        self._settings_badge_frame: ctk.CTkFrame | None = None
        self._settings_badge_lbl: ctk.CTkLabel | None = None
        self._settings_diags_frame: ctk.CTkFrame | None = None
        self._export_hint_btn: ctk.CTkButton | None = None
        self._export_hint_body: ctk.CTkFrame | None = None
        self._copy_cmd_btn: ctk.CTkButton | None = None

        self._advanced_toggle_btn: ctk.CTkButton | None = None
        self._advanced_body: ctk.CTkFrame | None = None
        self._option_a_note_lbl: ctk.CTkLabel | None = None
        self._payload_override_lbl: ctk.CTkLabel | None = None
        self._cached_ver_menu: ctk.CTkOptionMenu | None = None

        self._build_ui()
        self._suffix_var.trace_add("write", self._on_suffix_changed)

    def destroy(self) -> None:
        """Cancel pending inline copy-confirmation timers on teardown."""
        if self._copy_cmd_after_id is not None:
            try:
                self.after_cancel(self._copy_cmd_after_id)
            except Exception:
                pass
            self._copy_cmd_after_id = None
        super().destroy()

    # --------------------------------------------------------------------------
    # UI CONSTRUCTION
    # --------------------------------------------------------------------------

    def _build_ui(self) -> None:
        """Build the 3 structured option cards inside a scrollable canvas."""
        self._scroll = ctk.CTkScrollableFrame(
            self,
            fg_color="transparent",
            corner_radius=0,
        )
        self._scroll.pack(fill="both", expand=True, padx=METRICS.pad_outer, pady=(10, 6))

        ctk.CTkLabel(
            self._scroll,
            text="Customize Options",
            font=ui_font(19, "bold"),
            text_color=COLORS.text_primary,
            anchor="w",
        ).pack(fill="x")

        ctk.CTkLabel(
            self._scroll,
            text=(
                "Safe defaults are already filled in. Most admins can leave "
                "everything as-is and click Continue."
            ),
            font=ui_font(12),
            text_color=COLORS.text_secondary,
            anchor="w",
        ).pack(fill="x", pady=(2, 12))

        self._build_output_card(self._scroll)
        self._build_settings_card(self._scroll)
        self._build_advanced_drawer(self._scroll)

    def _build_output_card(self, parent: ctk.CTkScrollableFrame) -> None:
        """Build Card 1: Output suffix, locked ``.<World>.pbo`` preview & folder."""
        card = ctk.CTkFrame(
            parent,
            corner_radius=METRICS.card_radius,
            fg_color=COLORS.bg_card,
            border_width=1,
            border_color=COLORS.border_subtle,
        )
        card.pack(fill="x", pady=(0, 10))

        body = ctk.CTkFrame(card, fg_color="transparent")
        body.pack(fill="x", padx=14, pady=12)

        ctk.CTkLabel(
            body,
            text="1. Output File Name & Save Folder",
            font=ui_font(14, "bold"),
            text_color=COLORS.text_primary,
            anchor="w",
        ).pack(fill="x", pady=(0, 8))

        # Suffix input + live locked filename preview side by side
        name_row = ctk.CTkFrame(body, fg_color="transparent")
        name_row.pack(fill="x", pady=(0, 6))

        suffix_col = ctk.CTkFrame(name_row, fg_color="transparent")
        suffix_col.pack(side="left", padx=(0, 16))

        ctk.CTkLabel(
            suffix_col,
            text="Output Suffix",
            font=ui_font(11, "bold"),
            text_color=COLORS.text_muted,
            anchor="w",
        ).pack(anchor="w")

        ctk.CTkEntry(
            suffix_col,
            textvariable=self._suffix_var,
            width=140,
            height=34,
            corner_radius=METRICS.button_radius,
            fg_color=COLORS.bg_input,
            border_color=COLORS.border_subtle,
            text_color=COLORS.text_primary,
            font=mono_font(13, "bold"),
        ).pack(anchor="w", pady=(3, 0))

        preview_col = ctk.CTkFrame(name_row, fg_color="transparent")
        preview_col.pack(side="left", fill="x", expand=True)

        ctk.CTkLabel(
            preview_col,
            text="Live Patched Filename Preview",
            font=ui_font(11, "bold"),
            text_color=COLORS.text_muted,
            anchor="w",
        ).pack(anchor="w")

        # [ARMA GOTCHA] Visually splitting the filename into <stem> and locked
        # .<World>.pbo teaches admins not to add extra periods or rename maps.
        preview_pill = ctk.CTkFrame(
            preview_col,
            height=34,
            corner_radius=METRICS.button_radius,
            fg_color=COLORS.bg_code,
            border_width=1,
            border_color=COLORS.tint_green_border,
        )
        preview_pill.pack(fill="x", pady=(3, 0))

        self._stem_preview_lbl = ctk.CTkLabel(
            preview_pill,
            text="Antistasi_ID_Altis",
            font=mono_font(13, "bold"),
            text_color=COLORS.text_primary,
            anchor="w",
        )
        self._stem_preview_lbl.pack(side="left", padx=(10, 0), pady=5)

        locked_badge = ctk.CTkFrame(
            preview_pill,
            corner_radius=6,
            fg_color=COLORS.tint_green,
        )
        locked_badge.pack(side="left", padx=(2, 8), pady=4)

        self._locked_world_lbl = ctk.CTkLabel(
            locked_badge,
            text=".Altis.pbo  🔒",
            font=mono_font(12, "bold"),
            text_color=COLORS.emerald_accent,
        )
        self._locked_world_lbl.pack(padx=7, pady=1)

        ctk.CTkLabel(
            body,
            text=(
                "Arma 3 requires the exact .<World>.pbo ending to match the map. "
                "Extra dots or spaces are cleaned automatically."
            ),
            font=ui_font(11),
            text_color=COLORS.text_muted,
            anchor="w",
        ).pack(fill="x", pady=(0, 6))

        self._filename_diags_frame = ctk.CTkFrame(body, fg_color="transparent")

        # Save To Folder row
        ctk.CTkLabel(
            body,
            text="Save Patched Copy To Folder",
            font=ui_font(11, "bold"),
            text_color=COLORS.text_muted,
            anchor="w",
        ).pack(fill="x", pady=(6, 3))

        dir_row = ctk.CTkFrame(body, fg_color="transparent")
        dir_row.pack(fill="x")

        dir_box = ctk.CTkFrame(
            dir_row,
            height=34,
            corner_radius=METRICS.button_radius,
            fg_color=COLORS.bg_input,
            border_width=1,
            border_color=COLORS.border_subtle,
        )
        dir_box.pack(side="left", fill="x", expand=True, padx=(0, 10))

        self._output_dir_lbl = ctk.CTkLabel(
            dir_box,
            text=str(self.state.output_dir),
            font=mono_font(12),
            text_color=COLORS.text_primary,
            anchor="w",
        )
        self._output_dir_lbl.pack(fill="x", padx=10, pady=6)

        ctk.CTkButton(
            dir_row,
            text="Choose Folder...",
            width=132,
            height=34,
            corner_radius=METRICS.button_radius,
            fg_color=COLORS.bg_card_alt,
            hover_color=COLORS.bg_card_hover,
            border_width=1,
            border_color=COLORS.border_strong,
            text_color=COLORS.text_primary,
            font=ui_font(12, "bold"),
            command=self._choose_output_folder,
        ).pack(side="right")

        self._output_dir_warn_frame = ctk.CTkFrame(body, fg_color="transparent")

    def _build_settings_card(self, parent: ctk.CTkScrollableFrame) -> None:
        """Build Card 2: Optional Custom Server Settings drop-in + export guide."""
        card = ctk.CTkFrame(
            parent,
            corner_radius=METRICS.card_radius,
            fg_color=COLORS.bg_card,
            border_width=1,
            border_color=COLORS.border_subtle,
        )
        card.pack(fill="x", pady=(0, 10))

        body = ctk.CTkFrame(card, fg_color="transparent")
        body.pack(fill="x", padx=14, pady=12)

        ctk.CTkLabel(
            body,
            text="2. Custom Server Settings (Optional)",
            font=ui_font(14, "bold"),
            text_color=COLORS.text_primary,
            anchor="w",
        ).pack(fill="x")

        ctk.CTkLabel(
            body,
            text=(
                "Bake your custom Inventory Dumper timers, radii, or module toggles "
                "into invd\\invd_settings.sqf without touching Antistasi's cba_settings.sqf. "
                "Skip this to use standard defaults."
            ),
            font=ui_font(12),
            text_color=COLORS.text_secondary,
            anchor="w",
            wraplength=790,
        ).pack(fill="x", pady=(2, 10))

        btn_row = ctk.CTkFrame(body, fg_color="transparent")
        btn_row.pack(fill="x", pady=(0, 8))

        ctk.CTkButton(
            btn_row,
            text="Browse invd_settings.sqf",
            height=32,
            corner_radius=METRICS.button_radius,
            fg_color=COLORS.info_blue,
            hover_color=COLORS.info_blue_hover,
            text_color=COLORS.text_on_accent,
            font=ui_font(12, "bold"),
            command=self._browse_settings_file,
        ).pack(side="left", padx=(0, 8))

        ctk.CTkButton(
            btn_row,
            text="Paste from Clipboard",
            height=32,
            corner_radius=METRICS.button_radius,
            fg_color=COLORS.bg_card_alt,
            hover_color=COLORS.bg_card_hover,
            border_width=1,
            border_color=COLORS.border_strong,
            text_color=COLORS.text_primary,
            font=ui_font(12, "bold"),
            command=self._paste_settings_from_clipboard,
        ).pack(side="left", padx=(0, 8))

        ctk.CTkButton(
            btn_row,
            text="Clear",
            width=72,
            height=32,
            corner_radius=METRICS.button_radius,
            fg_color=COLORS.bg_card_alt,
            hover_color=COLORS.bg_card_hover,
            border_width=1,
            border_color=COLORS.border_subtle,
            text_color=COLORS.text_secondary,
            font=ui_font(12),
            command=self._clear_settings,
        ).pack(side="left")

        # Inline live validation pill
        self._settings_badge_frame = ctk.CTkFrame(
            body,
            corner_radius=METRICS.pill_radius,
            fg_color=COLORS.bg_card_alt,
            border_width=1,
            border_color=COLORS.border_subtle,
        )
        self._settings_badge_frame.pack(fill="x", pady=(0, 6))

        self._settings_badge_lbl = ctk.CTkLabel(
            self._settings_badge_frame,
            text="Using standard Inventory Dumper defaults (24 server + 3 client settings).",
            font=ui_font(12),
            text_color=COLORS.text_secondary,
            anchor="w",
            wraplength=770,
        )
        self._settings_badge_lbl.pack(fill="x", padx=10, pady=7)

        self._settings_diags_frame = ctk.CTkFrame(body, fg_color="transparent")

        # Expandable "How do I export my settings from Arma 3?" hint drawer
        self._export_hint_btn = ctk.CTkButton(
            body,
            text="How do I export my settings from Arma 3? ▸",
            height=26,
            fg_color="transparent",
            hover_color=COLORS.bg_card_hover,
            text_color=COLORS.info_blue,
            font=ui_font(12, "bold"),
            anchor="w",
            command=self._toggle_export_hint,
        )
        self._export_hint_btn.pack(anchor="w", pady=(2, 0))

        self._export_hint_body = ctk.CTkFrame(
            body,
            corner_radius=8,
            fg_color=COLORS.tint_blue,
            border_width=1,
            border_color=COLORS.tint_blue_border,
        )
        hint_steps = (
            "1. Launch Arma 3 with @InventoryDumper + @CBA_A3 (Singleplayer or Eden Editor).\n"
            "2. Open ESC -> Options -> Addon Options -> Inventory Dumper and tune your sliders.\n"
            "3. Open the Debug Console and execute the command below (copies automatically in SP/3DEN;\n"
            "   in Multiplayer press Ctrl+A then Ctrl+C in the popup window).\n"
            "4. Come back here and click 'Paste from Clipboard' (or save as invd_settings.sqf and Browse)."
        )
        ctk.CTkLabel(
            self._export_hint_body,
            text=hint_steps,
            font=ui_font(12),
            text_color=COLORS.text_secondary,
            justify="left",
            anchor="w",
            wraplength=760,
        ).pack(fill="x", padx=12, pady=(10, 6))

        cmd_row = ctk.CTkFrame(self._export_hint_body, fg_color="transparent")
        cmd_row.pack(fill="x", padx=12, pady=(0, 10))

        cmd_box = ctk.CTkFrame(
            cmd_row,
            corner_radius=6,
            fg_color=COLORS.bg_code,
            border_width=1,
            border_color=COLORS.border_subtle,
        )
        cmd_box.pack(side="left", fill="x", expand=True, padx=(0, 8))
        ctk.CTkLabel(
            cmd_box,
            text=EXPORT_SETTINGS_SQF_CMD,
            font=mono_font(12, "bold"),
            text_color=COLORS.emerald_accent,
            anchor="w",
        ).pack(fill="x", padx=10, pady=5)

        self._copy_cmd_btn = ctk.CTkButton(
            cmd_row,
            text="Copy Command",
            width=120,
            height=30,
            corner_radius=METRICS.button_radius,
            fg_color=COLORS.emerald,
            hover_color=COLORS.emerald_hover,
            text_color=COLORS.text_on_accent,
            font=ui_font(12, "bold"),
            command=self._copy_export_command,
        )
        self._copy_cmd_btn.pack(side="right")

    def _build_advanced_drawer(self, parent: ctk.CTkScrollableFrame) -> None:
        """Build Card 3: Collapsed Advanced Options drawer."""
        card = ctk.CTkFrame(
            parent,
            corner_radius=METRICS.card_radius,
            fg_color=COLORS.bg_card,
            border_width=1,
            border_color=COLORS.border_subtle,
        )
        card.pack(fill="x", pady=(0, 10))

        self._advanced_toggle_btn = ctk.CTkButton(
            card,
            text="Advanced Options ▸   (Optional — safe defaults are already selected)",
            height=38,
            corner_radius=METRICS.card_radius,
            fg_color="transparent",
            hover_color=COLORS.bg_card_hover,
            text_color=COLORS.text_secondary,
            font=ui_font(13, "bold"),
            anchor="w",
            command=self._toggle_advanced_drawer,
        )
        self._advanced_toggle_btn.pack(fill="x", padx=8, pady=4)

        self._advanced_body = ctk.CTkFrame(card, fg_color="transparent")

        # 1. Antistasi include mode radio group
        ctk.CTkLabel(
            self._advanced_body,
            text="Antistasi Map-Pack Header Strategy",
            font=ui_font(12, "bold"),
            text_color=COLORS.text_primary,
            anchor="w",
        ).pack(fill="x", pady=(4, 4))

        ctk.CTkRadioButton(
            self._advanced_body,
            text="Option B — Standalone Self-Contained Bundle (Recommended Default, Windows & Linux safe)",
            variable=self._include_mode_var,
            value="option_b",
            fg_color=COLORS.emerald,
            hover_color=COLORS.emerald_hover,
            text_color=COLORS.text_primary,
            font=ui_font(12),
            command=self._on_include_mode_changed,
        ).pack(anchor="w", pady=3)

        ctk.CTkRadioButton(
            self._advanced_body,
            text="Option A — Addon VFS Prefix Rewrite (Experimental — references headers inside Antistasi maps.pbo)",
            variable=self._include_mode_var,
            value="option_a",
            fg_color=COLORS.amber,
            hover_color=COLORS.amber_hover,
            text_color=COLORS.text_secondary,
            font=ui_font(12),
            command=self._on_include_mode_changed,
        ).pack(anchor="w", pady=3)

        self._option_a_note_lbl = ctk.CTkLabel(
            self._advanced_body,
            text=(
                "⚠ Experimental: Option A depends on Arma 3 resolving nested parent includes "
                "inside an external addon PBO. Use Option B unless testing VFS behavior."
            ),
            font=ui_font(11),
            text_color=COLORS.amber,
            anchor="w",
            wraplength=760,
        )

        # Divider
        ctk.CTkFrame(
            self._advanced_body,
            height=1,
            fg_color=COLORS.border_subtle,
        ).pack(fill="x", pady=10)

        # 2. Switches
        ctk.CTkSwitch(
            self._advanced_body,
            text="Add [InvD] tag to the mission's lobby title (helps spot the patched mission in server browser)",
            variable=self._briefing_tag_var,
            progress_color=COLORS.emerald,
            font=ui_font(12),
            text_color=COLORS.text_primary,
            command=self._sync_switches_to_state,
        ).pack(anchor="w", pady=4)

        ctk.CTkSwitch(
            self._advanced_body,
            text="Keep an unpacked mission folder copy alongside the .pbo (for Eden Editor inspection)",
            variable=self._keep_unpacked_var,
            progress_color=COLORS.emerald,
            font=ui_font(12),
            text_color=COLORS.text_primary,
            command=self._sync_switches_to_state,
        ).pack(anchor="w", pady=4)

        ctk.CTkSwitch(
            self._advanced_body,
            text="Allow overwriting an existing patched .pbo with the same output name",
            variable=self._overwrite_var,
            progress_color=COLORS.amber,
            font=ui_font(12),
            text_color=COLORS.text_primary,
            command=self._sync_switches_to_state,
        ).pack(anchor="w", pady=4)

        ctk.CTkSwitch(
            self._advanced_body,
            text="Enable verbose diagnostic logging (includes extra file & config trace lines)",
            variable=self._verbose_var,
            progress_color=COLORS.info_blue,
            font=ui_font(12),
            text_color=COLORS.text_primary,
            command=self._sync_switches_to_state,
        ).pack(anchor="w", pady=4)

        # Divider
        ctk.CTkFrame(
            self._advanced_body,
            height=1,
            fg_color=COLORS.border_subtle,
        ).pack(fill="x", pady=10)

        # 3. Local payload folder override / cached version picker
        ctk.CTkLabel(
            self._advanced_body,
            text="Mission Payload Override (Optional / Offline Rollback)",
            font=ui_font(12, "bold"),
            text_color=COLORS.text_primary,
            anchor="w",
        ).pack(fill="x", pady=(0, 4))

        payload_row = ctk.CTkFrame(self._advanced_body, fg_color="transparent")
        payload_row.pack(fill="x", pady=(0, 4))

        self._payload_override_lbl = ctk.CTkLabel(
            payload_row,
            text="Auto (Latest verified GitHub Release / Local Cache)",
            font=mono_font(11),
            text_color=COLORS.text_secondary,
            anchor="w",
        )
        self._payload_override_lbl.pack(side="left", fill="x", expand=True, padx=(0, 8))

        ctk.CTkButton(
            payload_row,
            text="Local Payload Folder...",
            width=155,
            height=28,
            corner_radius=METRICS.button_radius,
            fg_color=COLORS.bg_card_alt,
            hover_color=COLORS.bg_card_hover,
            border_width=1,
            border_color=COLORS.border_subtle,
            text_color=COLORS.text_primary,
            font=ui_font(12),
            command=self._browse_payload_override,
        ).pack(side="left", padx=(0, 6))

        ctk.CTkButton(
            payload_row,
            text="Use Auto",
            width=80,
            height=28,
            corner_radius=METRICS.button_radius,
            fg_color=COLORS.bg_card_alt,
            hover_color=COLORS.bg_card_hover,
            border_width=1,
            border_color=COLORS.border_subtle,
            text_color=COLORS.text_secondary,
            font=ui_font(12),
            command=self._reset_payload_override,
        ).pack(side="left")

        # Cached version rollback dropdown (populated when > 1 cached version exists)
        ver_row = ctk.CTkFrame(self._advanced_body, fg_color="transparent")
        ver_row.pack(fill="x", pady=(4, 0))
        ctk.CTkLabel(
            ver_row,
            text="Cached Payload Version:",
            font=ui_font(11),
            text_color=COLORS.text_muted,
        ).pack(side="left", padx=(0, 8))
        self._cached_ver_menu = ctk.CTkOptionMenu(
            ver_row,
            values=["Latest (Auto)"],
            width=190,
            height=26,
            fg_color=COLORS.bg_input,
            button_color=COLORS.bg_card_hover,
            button_hover_color=COLORS.emerald_hover,
            font=ui_font(11),
            command=self._on_cached_version_selected,
        )
        self._cached_ver_menu.pack(side="left")

    # --------------------------------------------------------------------------
    # STEP LIFECYCLE & LIVE PREVIEW
    # --------------------------------------------------------------------------

    def on_enter(self) -> None:
        """Synchronize UI widgets with ``WizardState`` upon entering Step 2."""
        if self.state.selected_target is not None:
            # Ensure Steam Workshop sources never keep an accidental Workshop dir
            if is_forbidden_output_dir(
                self.state.output_dir, Path(self.state.selected_target.path)
            ):
                self.state.output_dir = default_safe_output_dir(self.state.selected_target)

        if self._suffix_var.get() != self.state.output_suffix:
            self._suffix_var.set(self.state.output_suffix)

        self._include_mode_var.set(
            "option_b"
            if self.state.include_mode == IncludeMode.BUNDLE_OPTION_B
            else "option_a"
        )
        self._briefing_tag_var.set(self.state.append_briefing_tag)
        self._keep_unpacked_var.set(self.state.keep_unpacked_copy)
        self._overwrite_var.set(self.state.overwrite_existing)
        self._verbose_var.set(self.state.verbose)

        self._refresh_filename_preview()
        self._refresh_output_dir_display()
        self._refresh_settings_badge()
        self._refresh_payload_controls()
        self._refresh_option_a_note()
        self._sync_footer_state()

    def can_continue(self) -> bool:
        """Validate whether Step 2 options are safe to proceed to Step 3."""
        if self.state.selected_target is None:
            return False
        if not self.state.output_filename:
            return False
        if has_fatal_diagnostics(self.state.output_filename_diagnostics):
            return False
        if is_forbidden_output_dir(
            self.state.output_dir, Path(self.state.selected_target.path)
        ):
            return False
        if self.state.custom_settings_text and self.state.custom_settings_valid is False:
            return False
        return True

    def _on_suffix_changed(self, *_args: object) -> None:
        """Recompute live filename preview whenever the user edits Output Suffix."""
        self.state.output_suffix = self._suffix_var.get()
        self.state.preflight_report = None
        self._refresh_filename_preview()
        self._sync_footer_state()

    def _refresh_filename_preview(self) -> None:
        """Update the locked ``.<World>.pbo`` preview and any filename diagnostics."""
        filename, diags = compute_output_filename_safe(
            self.state.selected_target,
            self.state.selected_map,
            self.state.output_suffix,
        )
        self.state.output_filename = filename
        self.state.output_filename_diagnostics = diags

        stem_part, world_ext = extract_world_and_stem(filename)
        if self._stem_preview_lbl is not None:
            self._stem_preview_lbl.configure(text=stem_part)
        if self._locked_world_lbl is not None:
            self._locked_world_lbl.configure(text=f"{world_ext}  🔒")

        if self._filename_diags_frame is not None:
            for child in self._filename_diags_frame.winfo_children():
                child.destroy()
            visible_diags = [
                d for d in diags if d.severity in (Severity.WARNING, Severity.FATAL)
            ]
            if visible_diags:
                self._filename_diags_frame.pack(fill="x", pady=(4, 4))
                for diag in visible_diags:
                    DiagnosticCard(
                        self._filename_diags_frame,
                        item=diag,
                        compact=True,
                    ).pack(fill="x", pady=(0, 4))
            else:
                self._filename_diags_frame.pack_forget()

    def _choose_output_folder(self) -> None:
        """Let the user choose a destination folder via the native folder picker."""
        initial = (
            str(self.state.output_dir)
            if self.state.output_dir.exists()
            else str(Path.home() / "Desktop")
        )
        chosen = filedialog.askdirectory(
            title="Choose Folder Where the Patched Mission .pbo Will Be Saved",
            initialdir=initial,
        )
        if not chosen:
            return
        self.state.output_dir = Path(chosen)
        self.state.preflight_report = None
        self._refresh_output_dir_display()
        self._sync_footer_state()

    def _refresh_output_dir_display(self) -> None:
        """Display the chosen folder and flag forbidden Workshop/mod directories."""
        if self._output_dir_lbl is not None:
            self._output_dir_lbl.configure(text=str(self.state.output_dir))

        if self._output_dir_warn_frame is None:
            return
        for child in self._output_dir_warn_frame.winfo_children():
            child.destroy()

        src_path = (
            Path(self.state.selected_target.path)
            if self.state.selected_target is not None
            else None
        )
        if is_forbidden_output_dir(self.state.output_dir, src_path):
            self._output_dir_warn_frame.pack(fill="x", pady=(8, 0))
            warn_item = DiagnosticItem(
                code="INVD-DIAG-003",
                stage="Pre-Flight",
                severity=Severity.FATAL,
                title="Protected Folder Selected (Steam Workshop or Mod Addons)",
                what_happened=(
                    "The chosen save folder sits inside Steam Workshop, a @Mod\\addons "
                    "folder, or directly on top of your source mission."
                ),
                why_it_matters=(
                    "Saving here can overwrite original files, break Steam Workshop "
                    "signatures, or get deleted automatically by Steam updates."
                ),
                how_to_fix=(
                    "Click 'Pick Different Folder' below and save to Desktop\\Patched_Missions "
                    "or your server's mpmissions folder instead."
                ),
                technical_details=f"Blocked output_dir: {self.state.output_dir}",
                recovery_action="change_output_folder",
            )
            DiagnosticCard(
                self._output_dir_warn_frame,
                item=warn_item,
                on_recovery_action=lambda act, _i: self._choose_output_folder()
                if act in ("change_output_folder", "pick_different_folder")
                else None,
                compact=True,
            ).pack(fill="x")
        else:
            self._output_dir_warn_frame.pack_forget()

    # --------------------------------------------------------------------------
    # CUSTOM SETTINGS LOADING, PASTING & LIVE VALIDATION
    # --------------------------------------------------------------------------

    def _browse_settings_file(self) -> None:
        """Load and validate an ``invd_settings.sqf`` file chosen by the user."""
        chosen = filedialog.askopenfilename(
            title="Select Exported Inventory Dumper Settings File",
            filetypes=[
                ("SQF / Text Files", "*.sqf;*.txt"),
                ("All Files", "*.*"),
            ],
        )
        if not chosen:
            return
        path = Path(chosen)
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            self._apply_settings_error(
                f"Could not read {path.name}",
                str(exc),
            )
            return
        self._ingest_settings_text(text, source_path=path)

    def _paste_settings_from_clipboard(self) -> None:
        """Read settings text from the clipboard without using any blocking popup."""
        try:
            text = self.clipboard_get()
        except Exception:
            text = ""

        if not text or not text.strip():
            self._apply_settings_error(
                "Clipboard Is Empty",
                (
                    "Nothing was found on your clipboard. Export your settings in Arma 3 "
                    "using [] call ivn_dumper_fnc_exportSettings;, copy the text, and click "
                    "Paste from Clipboard again."
                ),
            )
            return

        self._ingest_settings_text(text, source_path=None)

    def _ingest_settings_text(self, text: str, source_path: Path | None) -> None:
        """Run ``validate_settings_text`` and update the inline validation badge."""
        try:
            result = validate_custom_settings_safe(text)
        except Exception as exc:
            self._apply_settings_error("Settings Validation Error", str(exc))
            return

        self.state.custom_settings_text = result["normalized_text"]
        self.state.custom_settings_path = source_path
        self.state.custom_settings_valid = bool(result["valid"])
        self.state.custom_settings_summary = str(result["summary"])
        self.state.custom_settings_diagnostics = list(result["diagnostics"])
        self.state.preflight_report = None

        self._refresh_settings_badge()
        self._sync_footer_state()

    def _apply_settings_error(self, title: str, details: str) -> None:
        """Display an inline settings error without blocking popups."""
        self.state.custom_settings_text = None
        self.state.custom_settings_path = None
        self.state.custom_settings_valid = None
        self.state.custom_settings_summary = title
        self.state.custom_settings_diagnostics = [
            DiagnosticItem(
                code="INVD-DIAG-320",
                stage="Settings",
                severity=Severity.WARNING,
                title=title,
                what_happened=details,
                why_it_matters="Your mission will still work using standard Inventory Dumper defaults.",
                how_to_fix="Paste the full text exported by [] call ivn_dumper_fnc_exportSettings; or click Clear.",
                technical_details=details,
                recovery_action=None,
            )
        ]
        self._refresh_settings_badge()
        self._sync_footer_state()

    def _clear_settings(self) -> None:
        """Clear loaded custom settings and revert to standard defaults."""
        self.state.custom_settings_text = None
        self.state.custom_settings_path = None
        self.state.custom_settings_valid = None
        self.state.custom_settings_summary = ""
        self.state.custom_settings_diagnostics.clear()
        self.state.preflight_report = None
        self._refresh_settings_badge()
        self._sync_footer_state()

    def _refresh_settings_badge(self) -> None:
        """Update the custom settings status pill and any inline DiagnosticCards."""
        if (
            self._settings_badge_frame is None
            or self._settings_badge_lbl is None
            or self._settings_diags_frame is None
        ):
            return

        for child in self._settings_diags_frame.winfo_children():
            child.destroy()

        if self.state.custom_settings_text and self.state.custom_settings_valid:
            src_note = (
                f" ({self.state.custom_settings_path.name})"
                if self.state.custom_settings_path is not None
                else " (from Clipboard)"
            )
            self._settings_badge_frame.configure(
                fg_color=COLORS.tint_green,
                border_color=COLORS.tint_green_border,
            )
            self._settings_badge_lbl.configure(
                text=f"✓  {self.state.custom_settings_summary}{src_note}",
                text_color=COLORS.success_green,
            )
        elif self.state.custom_settings_text and self.state.custom_settings_valid is False:
            self._settings_badge_frame.configure(
                fg_color=COLORS.tint_red,
                border_color=COLORS.tint_red_border,
            )
            self._settings_badge_lbl.configure(
                text=f"✖  {self.state.custom_settings_summary or 'Invalid custom settings — fix or click Clear.'}",
                text_color=COLORS.danger_red,
            )
        else:
            self._settings_badge_frame.configure(
                fg_color=COLORS.bg_card_alt,
                border_color=COLORS.border_subtle,
            )
            self._settings_badge_lbl.configure(
                text="Using standard Inventory Dumper defaults (24 server + 3 client settings).",
                text_color=COLORS.text_secondary,
            )

        visible = [
            d
            for d in self.state.custom_settings_diagnostics
            if d.severity in (Severity.WARNING, Severity.FATAL)
        ]
        if visible:
            self._settings_diags_frame.pack(fill="x", pady=(4, 6))
            for diag in visible:
                DiagnosticCard(
                    self._settings_diags_frame,
                    item=diag,
                    on_recovery_action=lambda act, _i: self._clear_settings()
                    if act == "clear_settings"
                    else None,
                    compact=True,
                ).pack(fill="x", pady=(0, 4))
        else:
            self._settings_diags_frame.pack_forget()

    def _toggle_export_hint(self) -> None:
        """Expand or collapse the inline in-game settings export instructions."""
        if self._export_hint_body is None or self._export_hint_btn is None:
            return
        self._export_hint_visible = not self._export_hint_visible
        if self._export_hint_visible:
            self._export_hint_body.pack(fill="x", pady=(6, 0))
            self._export_hint_btn.configure(
                text="How do I export my settings from Arma 3? ▾"
            )
        else:
            self._export_hint_body.pack_forget()
            self._export_hint_btn.configure(
                text="How do I export my settings from Arma 3? ▸"
            )

    def _copy_export_command(self) -> None:
        """Copy the Arma 3 export command to the clipboard with inline feedback."""
        try:
            self.clipboard_clear()
            self.clipboard_append(EXPORT_SETTINGS_SQF_CMD)
            self.update_idletasks()
        except Exception:
            return

        if self._copy_cmd_btn is None:
            return
        if self._copy_cmd_after_id is not None:
            try:
                self.after_cancel(self._copy_cmd_after_id)
            except Exception:
                pass
        self._copy_cmd_btn.configure(text="Copied! ✓")
        self._copy_cmd_after_id = self.after(2000, self._reset_copy_cmd_btn)

    def _reset_copy_cmd_btn(self) -> None:
        """Reset the Copy Command button text after 2 seconds."""
        self._copy_cmd_after_id = None
        if self._copy_cmd_btn is not None and self._copy_cmd_btn.winfo_exists():
            self._copy_cmd_btn.configure(text="Copy Command")

    # --------------------------------------------------------------------------
    # ADVANCED OPTIONS DRAWER
    # --------------------------------------------------------------------------

    def _toggle_advanced_drawer(self) -> None:
        """Expand or collapse the Advanced Options drawer."""
        if self._advanced_body is None or self._advanced_toggle_btn is None:
            return
        self._advanced_visible = not self._advanced_visible
        if self._advanced_visible:
            self._advanced_body.pack(fill="x", padx=16, pady=(0, 14))
            self._advanced_toggle_btn.configure(text="Advanced Options ▾")
        else:
            self._advanced_body.pack_forget()
            self._advanced_toggle_btn.configure(
                text="Advanced Options ▸   (Optional — safe defaults are already selected)"
            )

    def _on_include_mode_changed(self) -> None:
        """Sync Option B vs. Option A selection to ``WizardState``."""
        if self._include_mode_var.get() == "option_a":
            self.state.include_mode = get_include_mode_option_a()
        else:
            self.state.include_mode = IncludeMode.BUNDLE_OPTION_B
        self.state.preflight_report = None
        self._refresh_option_a_note()

    def _refresh_option_a_note(self) -> None:
        """Show the experimental advisory when Option A is chosen."""
        if self._option_a_note_lbl is None:
            return
        if self._include_mode_var.get() == "option_a":
            self._option_a_note_lbl.pack(fill="x", padx=(24, 0), pady=(2, 4))
        else:
            self._option_a_note_lbl.pack_forget()

    def _sync_switches_to_state(self) -> None:
        """Persist Advanced toggle switches into ``WizardState``."""
        self.state.append_briefing_tag = bool(self._briefing_tag_var.get())
        self.state.keep_unpacked_copy = bool(self._keep_unpacked_var.get())
        self.state.overwrite_existing = bool(self._overwrite_var.get())
        self.state.verbose = bool(self._verbose_var.get())
        self.state.preflight_report = None

    def _browse_payload_override(self) -> None:
        """Allow advanced users to pick a local ``mission_template/invd`` directory."""
        chosen = filedialog.askdirectory(
            title="Select Local Inventory Dumper Payload Folder (contains cfgFunctions.hpp)",
        )
        if not chosen:
            return
        self.state.payload_dir_override = Path(chosen)
        self.state.preflight_report = None
        self._refresh_payload_controls()
        self.app.refresh_payload_async(override_dir=self.state.payload_dir_override)

    def _reset_payload_override(self) -> None:
        """Clear any local payload folder override and return to auto-resolved mode."""
        self.state.payload_dir_override = None
        self.state.pinned_payload_version = None
        self.state.preflight_report = None
        self._refresh_payload_controls()
        self.app.refresh_payload_async(override_dir=None)

    def _on_cached_version_selected(self, choice: str) -> None:
        """Switch to a pinned cached payload version or back to Latest (Auto)."""
        if choice == "Latest (Auto)":
            self.state.pinned_payload_version = None
        else:
            self.state.pinned_payload_version = choice
        self.state.payload_dir_override = None
        self.state.preflight_report = None
        self.app.refresh_payload_async(pinned_version=self.state.pinned_payload_version)

    def _refresh_payload_controls(self) -> None:
        """Update the payload override label and cached version dropdown."""
        if self._payload_override_lbl is not None:
            if self.state.payload_dir_override is not None:
                self._payload_override_lbl.configure(
                    text=f"Local Override: {self.state.payload_dir_override}",
                    text_color=COLORS.amber,
                )
            elif self.state.payload_status is not None and self.state.payload_status.ready:
                status = self.state.payload_status
                self._payload_override_lbl.configure(
                    text=f"Auto: v{status.version} ({status.source})",
                    text_color=COLORS.emerald_accent,
                )
            else:
                self._payload_override_lbl.configure(
                    text="Auto (Latest verified GitHub Release / Local Cache)",
                    text_color=COLORS.text_secondary,
                )

        if self._cached_ver_menu is not None:
            versions = ["Latest (Auto)"]
            if self.state.payload_status is not None:
                for ver in self.state.payload_status.available_cached_versions or []:
                    if ver and ver not in versions:
                        versions.append(str(ver))
            self._cached_ver_menu.configure(values=versions)
            current = self.state.pinned_payload_version or "Latest (Auto)"
            if current in versions:
                self._cached_ver_menu.set(current)
            else:
                self._cached_ver_menu.set("Latest (Auto)")

    # --------------------------------------------------------------------------
    # FOOTER SYNCHRONIZATION
    # --------------------------------------------------------------------------

    def _sync_footer_state(self) -> None:
        """Enable or disable Continue and update the inline footer status pill."""
        if not self.can_continue():
            self.app.set_continue_enabled(False)
            src_path = (
                Path(self.state.selected_target.path)
                if self.state.selected_target is not None
                else None
            )
            if is_forbidden_output_dir(self.state.output_dir, src_path):
                self.app.set_status_pill(
                    "Pick a save folder outside Steam Workshop / @Mod folders.",
                    tone="error",
                )
            elif self.state.custom_settings_text and self.state.custom_settings_valid is False:
                self.app.set_status_pill(
                    "Fix or clear the invalid custom settings file to continue.",
                    tone="error",
                )
            else:
                self.app.set_status_pill(
                    "Check the filename warning above before continuing.",
                    tone="error",
                )
            return

        self.app.set_continue_enabled(True)
        extra = (
            " (Antistasi save-safe Option B)"
            if is_antistasi_target(self.state.selected_target)
            and self.state.include_mode == IncludeMode.BUNDLE_OPTION_B
            else ""
        )
        self.app.set_status_pill(
            f"Output: {self.state.output_filename}{extra}",
            tone="success",
        )
