"""Step 1 wizard view: Pick Your Mission or Antistasi Mod.

Auto-discovers installed Steam Workshop Antistasi map packs and local
``mpmissions\\`` targets on a background worker thread, offers manual Browse
pickers for any ``.pbo`` or unpacked mission folder, reveals the searchable
inline ``MapPicker`` for multi-map packs, surfaces Amber advisories for
untested multi-mission addons or already-patched missions (with a 1-click
Unpatch / Clean Restore flow), and reassures users that original files are
never modified.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from tkinter import filedialog
from typing import Any

import customtkinter as ctk

from core.models import DetectedTarget, DiagnosticItem, MapEntry, PatchResult, Severity
from ui.steps import (
    WizardState,
    default_safe_output_dir,
    has_fatal_diagnostics,
    inspect_source,
    is_multi_map_target,
    is_rejected_target,
    is_untested_multi_mission_addon,
    run_unpatch_safe,
    scan_steam_and_local_sources,
)
from ui.theme import COLORS, METRICS, mono_font, ui_font
from ui.widgets.diagnostic_card import DiagnosticCard
from ui.widgets.map_picker import MapPicker

# ==============================================================================
# STEP 1 VIEW
# ==============================================================================


class Step1SourceView(ctk.CTkFrame):
    """Step 1 stage allowing the admin to pick a mission or Antistasi map pack."""

    def __init__(
        self,
        master: ctk.CTkBaseClass,
        app: Any,
        state: WizardState,
    ) -> None:
        """Initialize the Step 1 source selection stage.

        Args:
            master: Parent stage frame inside ``MissionPatcherApp``.
            app: Main ``MissionPatcherApp`` controller exposing ``run_async``
                and footer/navigation update helpers.
            state: Shared ``WizardState`` instance.
        """
        super().__init__(master, fg_color="transparent")
        self.app = app
        self.state = state

        self._has_scanned_once = False
        self._is_scanning = False
        self._is_unpatching = False
        self._source_card_widgets: dict[str, tuple[ctk.CTkFrame, ctk.CTkLabel]] = {}

        self._scroll: ctk.CTkScrollableFrame | None = None
        self._rescan_btn: ctk.CTkButton | None = None
        self._sources_container: ctk.CTkFrame | None = None
        self._inspect_status_label: ctk.CTkLabel | None = None
        self._advisories_container: ctk.CTkFrame | None = None
        self._unpatch_bar: ctk.CTkFrame | None = None
        self._unpatch_status_frame: ctk.CTkFrame | None = None
        self._map_picker_container: ctk.CTkFrame | None = None
        self._map_picker: MapPicker | None = None

        self._build_ui()

    # --------------------------------------------------------------------------
    # UI CONSTRUCTION
    # --------------------------------------------------------------------------

    def _build_ui(self) -> None:
        """Build the scrollable Step 1 layout and persistent Safe Mode banner."""
        # Fixed Safe Mode reassurance strip anchored at the bottom of Step 1
        safe_strip = ctk.CTkFrame(
            self,
            corner_radius=METRICS.card_radius,
            fg_color=COLORS.tint_green,
            border_width=1,
            border_color=COLORS.tint_green_border,
        )
        safe_strip.pack(side="bottom", fill="x", padx=METRICS.pad_outer, pady=(6, 10))

        ctk.CTkLabel(
            safe_strip,
            text=(
                "🛡  Safe Mode: Your original mission or Steam Workshop mod is "
                "NEVER modified. This tool always creates a brand-new patched copy."
            ),
            font=ui_font(12, "bold"),
            text_color=COLORS.success_green,
            anchor="w",
            wraplength=820,
        ).pack(fill="x", padx=12, pady=8)

        # Scrollable main body so long map lists and diagnostic cards never clip
        self._scroll = ctk.CTkScrollableFrame(
            self,
            fg_color="transparent",
            corner_radius=0,
        )
        self._scroll.pack(fill="both", expand=True, padx=METRICS.pad_outer, pady=(10, 0))

        # Heading
        ctk.CTkLabel(
            self._scroll,
            text="Pick Your Mission or Antistasi Mod",
            font=ui_font(19, "bold"),
            text_color=COLORS.text_primary,
            anchor="w",
        ).pack(fill="x")

        ctk.CTkLabel(
            self._scroll,
            text=(
                "Choose an auto-detected Antistasi install or local mission below, "
                "or browse to any Arma 3 mission .pbo or Eden Editor folder."
            ),
            font=ui_font(12),
            text_color=COLORS.text_secondary,
            anchor="w",
            wraplength=820,
        ).pack(fill="x", pady=(2, 12))

        # Auto-detected sources card
        detected_card = ctk.CTkFrame(
            self._scroll,
            corner_radius=METRICS.card_radius,
            fg_color=COLORS.bg_card,
            border_width=1,
            border_color=COLORS.border_subtle,
        )
        detected_card.pack(fill="x", pady=(0, 10))

        det_header = ctk.CTkFrame(detected_card, fg_color="transparent")
        det_header.pack(fill="x", padx=14, pady=(10, 6))

        ctk.CTkLabel(
            det_header,
            text="Auto-Detected on This PC",
            font=ui_font(14, "bold"),
            text_color=COLORS.text_primary,
        ).pack(side="left")

        self._rescan_btn = ctk.CTkButton(
            det_header,
            text="↻  Rescan",
            width=96,
            height=28,
            corner_radius=METRICS.button_radius,
            fg_color=COLORS.bg_card_alt,
            hover_color=COLORS.bg_card_hover,
            border_width=1,
            border_color=COLORS.border_subtle,
            text_color=COLORS.text_secondary,
            font=ui_font(12),
            command=self.trigger_scan,
        )
        self._rescan_btn.pack(side="right")

        self._sources_container = ctk.CTkFrame(detected_card, fg_color="transparent")
        self._sources_container.pack(fill="x", padx=12, pady=(0, 10))

        # Manual browse actions card
        browse_card = ctk.CTkFrame(
            self._scroll,
            corner_radius=METRICS.card_radius,
            fg_color=COLORS.bg_card,
            border_width=1,
            border_color=COLORS.border_subtle,
        )
        browse_card.pack(fill="x", pady=(0, 10))

        browse_inner = ctk.CTkFrame(browse_card, fg_color="transparent")
        browse_inner.pack(fill="x", padx=14, pady=12)

        ctk.CTkLabel(
            browse_inner,
            text="Or Pick a Mission File / Folder Manually",
            font=ui_font(13, "bold"),
            text_color=COLORS.text_primary,
            anchor="w",
        ).pack(fill="x", pady=(0, 8))

        btn_row = ctk.CTkFrame(browse_inner, fg_color="transparent")
        btn_row.pack(fill="x")

        ctk.CTkButton(
            btn_row,
            text="Browse Mission .pbo",
            height=36,
            corner_radius=METRICS.button_radius,
            fg_color=COLORS.emerald,
            hover_color=COLORS.emerald_hover,
            text_color=COLORS.text_on_accent,
            font=ui_font(13, "bold"),
            command=self._browse_pbo,
        ).pack(side="left", padx=(0, 10))

        ctk.CTkButton(
            btn_row,
            text="Browse Mission Folder",
            height=36,
            corner_radius=METRICS.button_radius,
            fg_color=COLORS.info_blue,
            hover_color=COLORS.info_blue_hover,
            text_color=COLORS.text_on_accent,
            font=ui_font(13, "bold"),
            command=self._browse_folder,
        ).pack(side="left")

        self._inspect_status_label = ctk.CTkLabel(
            browse_inner,
            text="",
            font=ui_font(12),
            text_color=COLORS.text_secondary,
            anchor="w",
            wraplength=780,
        )

        # Conditional advisories (untested pack, already-patched manifest, errors)
        self._advisories_container = ctk.CTkFrame(self._scroll, fg_color="transparent")
        self._unpatch_bar = ctk.CTkFrame(self._scroll, fg_color="transparent")
        self._unpatch_status_frame = ctk.CTkFrame(self._scroll, fg_color="transparent")

        # Conditional inline MapPicker for multi-map packs
        self._map_picker_container = ctk.CTkFrame(self._scroll, fg_color="transparent")
        self._map_picker = MapPicker(
            self._map_picker_container,
            on_select=self._on_map_selected,
            height=225,
        )
        self._map_picker.pack(fill="x")

    # --------------------------------------------------------------------------
    # STEP LIFECYCLE
    # --------------------------------------------------------------------------

    def on_enter(self) -> None:
        """Called whenever the wizard displays Step 1."""
        if not self._has_scanned_once:
            self._has_scanned_once = True
            self.trigger_scan()
        else:
            self._render_source_cards()
            self._refresh_target_details()
        self._sync_footer_state()

    def can_continue(self) -> bool:
        """Check whether the user has made a valid selection for Step 2.

        Returns:
            ``True`` if a non-rejected target is selected (plus a map if it is
            a multi-map pack).
        """
        target = self.state.selected_target
        if target is None or is_rejected_target(target):
            return False
        if is_multi_map_target(target) and self.state.selected_map is None:
            return False
        return True

    # --------------------------------------------------------------------------
    # ASYNC SOURCE SCANNING & MANUAL BROWSING
    # --------------------------------------------------------------------------

    def trigger_scan(self) -> None:
        """Scan Steam Workshop libraries and local ``mpmissions`` asynchronously."""
        if self._is_scanning:
            return
        self._is_scanning = True
        if self._rescan_btn is not None:
            self._rescan_btn.configure(state="disabled", text="Scanning...")

        self._render_scanning_placeholder()
        self.app.set_status_pill(
            "Scanning Steam Workshop & Arma 3 mpmissions...",
            tone="info",
        )

        def _worker() -> list[DetectedTarget]:
            return list(scan_steam_and_local_sources() or [])

        def _on_done(sources: list[DetectedTarget]) -> None:
            self._is_scanning = False
            if self._rescan_btn is not None and self._rescan_btn.winfo_exists():
                self._rescan_btn.configure(state="normal", text="↻  Rescan")
            self.state.detected_sources = sources
            self._render_source_cards()
            self._sync_footer_state()

        def _on_error(exc: Exception) -> None:
            self._is_scanning = False
            if self._rescan_btn is not None and self._rescan_btn.winfo_exists():
                self._rescan_btn.configure(state="normal", text="↻  Rescan")
            self.state.detected_sources = []
            self._render_source_cards(
                empty_note=(
                    f"Auto-scan hit an unexpected read issue ({exc}). "
                    "You can still use Browse Mission .pbo or Browse Mission Folder below."
                )
            )
            self._sync_footer_state()

        self.app.run_async(_worker, on_done=_on_done, on_error=_on_error)

    def _browse_pbo(self) -> None:
        """Open the native OS file picker for a ``.pbo`` mission or map pack."""
        chosen = filedialog.askopenfilename(
            title="Select Arma 3 Mission or Antistasi Map Pack (.pbo)",
            filetypes=[
                ("Arma 3 PBO Archives", "*.pbo"),
                ("All Files", "*.*"),
            ],
        )
        if not chosen:
            return
        self._inspect_manual_path(Path(chosen))

    def _browse_folder(self) -> None:
        """Open the native OS folder picker for an unpacked Arma 3 mission."""
        chosen = filedialog.askdirectory(
            title="Select Unpacked Arma 3 Mission Folder (containing mission.sqm)",
        )
        if not chosen:
            return
        self._inspect_manual_path(Path(chosen))

    def _inspect_manual_path(self, chosen_path: Path) -> None:
        """Inspect a manually browsed mission path on a background thread.

        Args:
            chosen_path: User-selected ``.pbo`` file or unpacked mission folder.
        """
        if self._inspect_status_label is not None:
            self._inspect_status_label.configure(
                text=f"Inspecting {chosen_path.name}...",
                text_color=COLORS.info_blue,
            )
            self._inspect_status_label.pack(fill="x", pady=(8, 0))
        self.app.set_status_pill(f"Inspecting {chosen_path.name}...", tone="info")

        def _worker() -> DetectedTarget:
            return inspect_source(chosen_path)

        def _on_done(target: DetectedTarget) -> None:
            if self._inspect_status_label is not None:
                self._inspect_status_label.configure(
                    text=f"Loaded: {target.path}",
                    text_color=COLORS.emerald_accent
                    if not is_rejected_target(target)
                    else COLORS.danger_red,
                )
            # Add to detected list if not already present so the user sees it clearly
            existing_paths = {
                str(Path(src.path)).lower() for src in self.state.detected_sources
            }
            if str(Path(target.path)).lower() not in existing_paths:
                self.state.detected_sources.insert(0, target)
            self._select_target(target)
            self._render_source_cards()

        def _on_error(exc: Exception) -> None:
            if self._inspect_status_label is not None:
                self._inspect_status_label.configure(
                    text=f"Could not inspect {chosen_path.name}: {exc}",
                    text_color=COLORS.danger_red,
                )
            self.app.set_status_pill(
                "Could not read selected file — pick another mission.",
                tone="error",
            )

        self.app.run_async(_worker, on_done=_on_done, on_error=_on_error)

    # --------------------------------------------------------------------------
    # RENDERING DETECTED CARDS & TARGET DETAILS
    # --------------------------------------------------------------------------

    def _render_scanning_placeholder(self) -> None:
        """Display a calm scanning placeholder inside the detected sources card."""
        if self._sources_container is None:
            return
        for child in self._sources_container.winfo_children():
            child.destroy()
        self._source_card_widgets.clear()

        ctk.CTkLabel(
            self._sources_container,
            text="Searching Steam libraries and local Arma 3 folders...",
            font=ui_font(12),
            text_color=COLORS.text_muted,
        ).pack(pady=14)

    def _render_source_cards(self, empty_note: str | None = None) -> None:
        """Render clickable cards for every auto-detected or browsed source."""
        if self._sources_container is None:
            return

        for child in self._sources_container.winfo_children():
            child.destroy()
        self._source_card_widgets.clear()

        if not self.state.detected_sources:
            ctk.CTkLabel(
                self._sources_container,
                text=(
                    empty_note
                    or "No Steam Antistasi packs or local mpmissions were found "
                    "automatically. Use Browse Mission .pbo or Browse Mission Folder below."
                ),
                font=ui_font(12),
                text_color=COLORS.text_muted,
                wraplength=760,
                justify="left",
            ).pack(pady=12, padx=4, anchor="w")
            return

        selected_path_key = (
            str(Path(self.state.selected_target.path)).lower()
            if self.state.selected_target is not None
            else ""
        )

        for target in self.state.detected_sources:
            path_key = str(Path(target.path)).lower()
            is_selected = path_key == selected_path_key

            card = ctk.CTkFrame(
                self._sources_container,
                corner_radius=8,
                fg_color=COLORS.tint_green if is_selected else COLORS.bg_card_alt,
                border_width=1,
                border_color=COLORS.emerald_accent
                if is_selected
                else COLORS.border_subtle,
                cursor="hand2",
            )
            card.pack(fill="x", pady=4)

            left = ctk.CTkFrame(card, fg_color="transparent")
            left.pack(side="left", fill="x", expand=True, padx=12, pady=9)

            top_row = ctk.CTkFrame(left, fg_color="transparent")
            top_row.pack(fill="x")

            origin_badge_color = (
                COLORS.info_blue if target.is_steam_workshop else COLORS.emerald
            )
            origin_text = (
                target.source_origin
                or ("Steam Workshop" if target.is_steam_workshop else "Local Mission")
            )
            badge_frame = ctk.CTkFrame(
                top_row,
                corner_radius=5,
                fg_color=origin_badge_color,
            )
            badge_frame.pack(side="left", padx=(0, 8))
            badge_lbl = ctk.CTkLabel(
                badge_frame,
                text=origin_text,
                font=ui_font(10, "bold"),
                text_color=COLORS.text_on_accent,
            )
            badge_lbl.pack(padx=7, pady=1)

            label_w = ctk.CTkLabel(
                top_row,
                text=target.label or Path(target.path).name,
                font=ui_font(13, "bold"),
                text_color=COLORS.text_primary,
                anchor="w",
            )
            label_w.pack(side="left", fill="x", expand=True)

            sub_w = ctk.CTkLabel(
                left,
                text=target.subtitle or str(target.path),
                font=ui_font(12),
                text_color=COLORS.text_secondary,
                anchor="w",
                wraplength=630,
            )
            sub_w.pack(fill="x", pady=(3, 0))

            path_w = ctk.CTkLabel(
                left,
                text=str(target.path),
                font=mono_font(10),
                text_color=COLORS.text_muted,
                anchor="w",
                wraplength=630,
            )
            path_w.pack(fill="x", pady=(2, 0))

            status_lbl = ctk.CTkLabel(
                card,
                text="Selected ✓" if is_selected else "Click to Select",
                font=ui_font(12, "bold" if is_selected else "normal"),
                text_color=COLORS.emerald_accent if is_selected else COLORS.text_muted,
            )
            status_lbl.pack(side="right", padx=14)

            self._source_card_widgets[path_key] = (card, status_lbl)

            for widget in (
                card,
                left,
                top_row,
                badge_frame,
                badge_lbl,
                label_w,
                sub_w,
                path_w,
                status_lbl,
            ):
                widget.bind(
                    "<Button-1>",
                    lambda _evt, t=target: self._on_card_clicked(t),
                )

    def _on_card_clicked(self, target: DetectedTarget) -> None:
        """Handle clicking an auto-detected source card."""
        self._select_target(target)

    def _select_target(self, target: DetectedTarget) -> None:
        """Select a ``DetectedTarget``, update defaults, and reveal map picker."""
        previous_path = (
            str(Path(self.state.selected_target.path)).lower()
            if self.state.selected_target is not None
            else ""
        )
        new_path = str(Path(target.path)).lower()

        self.state.selected_target = target
        if previous_path != new_path:
            self.state.selected_map = None
            self.state.output_dir = default_safe_output_dir(target)
            self.state.preflight_report = None
            self.state.patch_result = None

        # Update highlight border across existing source cards
        for key, (frame, badge) in self._source_card_widgets.items():
            active = key == new_path
            frame.configure(
                fg_color=COLORS.tint_green if active else COLORS.bg_card_alt,
                border_color=COLORS.emerald_accent if active else COLORS.border_subtle,
            )
            badge.configure(
                text="Selected ✓" if active else "Click to Select",
                font=ui_font(12, "bold" if active else "normal"),
                text_color=COLORS.emerald_accent if active else COLORS.text_muted,
            )

        self._refresh_target_details()
        self._sync_footer_state()

    def _refresh_target_details(self) -> None:
        """Render conditional DiagnosticCards, Unpatch bar, and MapPicker."""
        if (
            self._advisories_container is None
            or self._unpatch_bar is None
            or self._unpatch_status_frame is None
            or self._map_picker_container is None
            or self._map_picker is None
        ):
            return

        for container in (
            self._advisories_container,
            self._unpatch_bar,
            self._unpatch_status_frame,
        ):
            for child in container.winfo_children():
                child.destroy()
            container.pack_forget()
        self._map_picker_container.pack_forget()

        target = self.state.selected_target
        if target is None:
            return

        # Gather advisories to display inline
        advisories: list[DiagnosticItem] = [
            diag
            for diag in (target.diagnostics or [])
            if diag.severity in (Severity.WARNING, Severity.FATAL)
        ]

        # Ensure untested generic multi-mission packs always display INVD-DIAG-112
        existing_codes = {str(d.code).upper() for d in advisories}
        if (
            is_untested_multi_mission_addon(target)
            and "INVD-DIAG-112" not in existing_codes
        ):
            advisories.insert(
                0,
                DiagnosticItem(
                    code="INVD-DIAG-112",
                    stage="Inspect",
                    severity=Severity.WARNING,
                    title="Untested Multi-Mission Mod Pack",
                    what_happened=(
                        "This .pbo contains multiple missions inside a mod pack "
                        "that is not one of the tested Antistasi variants."
                    ),
                    why_it_matters=(
                        "This mod pack has not been tested with the patcher and "
                        "may use custom shared includes that behave unexpectedly."
                    ),
                    how_to_fix=(
                        "Generalized bundling will be attempted safely into a new "
                        "copy. Please test the patched mission locally before "
                        "deploying it to a live server."
                    ),
                    technical_details=(
                        f"Source: {target.path}\n"
                        f"Prefix: {target.pbo_prefix or '(none)'}\n"
                        f"Detected maps: {len(target.maps)}"
                    ),
                    recovery_action=None,
                ),
            )

        # Surface already-patched manifest advisory + 1-click Unpatch action
        if target.already_patched_manifest and "INVD-DIAG-109" not in existing_codes:
            manifest = target.already_patched_manifest
            prev_ver = (
                manifest.get("invd_version", "an earlier version")
                if isinstance(manifest, dict)
                else "an earlier version"
            )
            advisories.append(
                DiagnosticItem(
                    code="INVD-DIAG-109",
                    stage="Inspect",
                    severity=Severity.WARNING,
                    title="This Mission Is Already Patched with Inventory Dumper",
                    what_happened=(
                        f"Detected an existing Inventory Dumper patch manifest "
                        f"({prev_ver}) inside this mission."
                    ),
                    why_it_matters=(
                        "Continuing will cleanly strip the older injection and "
                        "upgrade it to the latest payload without creating "
                        "duplicate entries. Or you can restore a clean unpatched "
                        "copy in one click."
                    ),
                    how_to_fix=(
                        "Click Continue to upgrade this mission, or click "
                        "Unpatch / Clean Restore below to remove Inventory Dumper."
                    ),
                    technical_details=f"Manifest: {manifest}",
                    recovery_action="unpatch_mission",
                ),
            )

        if advisories:
            self._advisories_container.pack(fill="x", pady=(0, 10))
            for diag in advisories:
                DiagnosticCard(
                    self._advisories_container,
                    item=diag,
                    on_recovery_action=self._handle_diagnostic_recovery,
                    compact=True,
                ).pack(fill="x", pady=(0, 6))

        # Dedicated 1-click Unpatch / Clean Restore bar whenever manifest exists
        if target.already_patched_manifest:
            self._unpatch_bar.pack(fill="x", pady=(0, 10))
            bar_card = ctk.CTkFrame(
                self._unpatch_bar,
                corner_radius=METRICS.card_radius,
                fg_color=COLORS.tint_amber,
                border_width=1,
                border_color=COLORS.tint_amber_border,
            )
            bar_card.pack(fill="x")

            ctk.CTkLabel(
                bar_card,
                text="Want to remove Inventory Dumper from this mission instead of upgrading?",
                font=ui_font(12, "bold"),
                text_color=COLORS.text_primary,
                anchor="w",
            ).pack(side="left", padx=12, pady=10)

            ctk.CTkButton(
                bar_card,
                text="Unpatch / Clean Restore",
                height=32,
                corner_radius=METRICS.button_radius,
                fg_color=COLORS.amber,
                hover_color=COLORS.amber_hover,
                text_color=COLORS.bg_window,
                font=ui_font(12, "bold"),
                command=self._start_unpatch_flow,
            ).pack(side="right", padx=12, pady=8)

        # Reveal inline searchable MapPicker for multi-map packs
        if not is_rejected_target(target) and is_multi_map_target(target):
            self._map_picker_container.pack(fill="x", pady=(0, 10))
            preselect = (
                self.state.selected_map.folder_name
                if self.state.selected_map is not None
                else None
            )
            self._map_picker.set_maps(target.maps, preselect_folder=preselect)

    def _on_map_selected(self, map_entry: MapEntry) -> None:
        """Record the chosen map inside a multi-map pack and update the footer."""
        self.state.selected_map = map_entry
        self.state.preflight_report = None
        self._sync_footer_state()

    # --------------------------------------------------------------------------
    # INLINE UNPATCH / CLEAN RESTORE WORKFLOW
    # --------------------------------------------------------------------------

    def _handle_diagnostic_recovery(self, action: str, _item: DiagnosticItem) -> None:
        """Dispatch inline recovery buttons clicked on Step 1 DiagnosticCards."""
        if action == "unpatch_mission":
            self._start_unpatch_flow()

    def _start_unpatch_flow(self) -> None:
        """Prompt for a clean output folder and run ``run_unpatch`` asynchronously."""
        target = self.state.selected_target
        if target is None or self._is_unpatching:
            return

        dest_folder = filedialog.askdirectory(
            title="Choose Folder to Save the Clean Unpatched Mission Copy",
            initialdir=str(default_safe_output_dir(target)),
        )
        if not dest_folder:
            return

        dest_path = Path(dest_folder)
        self._is_unpatching = True
        self.app.set_navigation_locked(True)
        self.app.set_status_pill(
            "Creating a clean unpatched copy of this mission...",
            tone="info",
        )

        def _worker() -> PatchResult:
            return run_unpatch_safe(
                source_path=Path(target.path),
                output_dir=dest_path,
                overwrite=True,
            )

        def _on_done(result: PatchResult) -> None:
            self._is_unpatching = False
            self.app.set_navigation_locked(False)
            self._show_unpatch_result(result)

        def _on_error(exc: Exception) -> None:
            self._is_unpatching = False
            self.app.set_navigation_locked(False)
            self._show_unpatch_error(str(exc))

        self.app.run_async(_worker, on_done=_on_done, on_error=_on_error)

    def _show_unpatch_result(self, result: PatchResult) -> None:
        """Render an inline success or error card for the Unpatch action."""
        if self._unpatch_status_frame is None:
            return
        for child in self._unpatch_status_frame.winfo_children():
            child.destroy()

        self._unpatch_status_frame.pack(fill="x", pady=(0, 10))
        if result.success and result.output_pbo:
            out_pbo = Path(result.output_pbo)
            banner = ctk.CTkFrame(
                self._unpatch_status_frame,
                corner_radius=METRICS.card_radius,
                fg_color=COLORS.tint_green,
                border_width=1,
                border_color=COLORS.tint_green_border,
            )
            banner.pack(fill="x")

            ctk.CTkLabel(
                banner,
                text=f"✓  Clean unpatched copy saved: {out_pbo.name}",
                font=ui_font(12, "bold"),
                text_color=COLORS.success_green,
                anchor="w",
            ).pack(side="left", padx=12, pady=10, fill="x", expand=True)

            ctk.CTkButton(
                banner,
                text="Open Folder",
                height=30,
                width=110,
                corner_radius=METRICS.button_radius,
                fg_color=COLORS.emerald,
                hover_color=COLORS.emerald_hover,
                text_color=COLORS.text_on_accent,
                font=ui_font(12, "bold"),
                command=lambda p=out_pbo: self._open_in_explorer(p),
            ).pack(side="right", padx=12, pady=8)

            self.app.set_status_pill("Clean unpatched copy created ✓", tone="success")
        else:
            for diag in result.diagnostics or []:
                DiagnosticCard(
                    self._unpatch_status_frame,
                    item=diag,
                    compact=True,
                ).pack(fill="x", pady=(0, 6))
            self.app.set_status_pill(
                "Could not unpatch mission — see details above.",
                tone="error",
            )

    def _show_unpatch_error(self, message: str) -> None:
        """Render an inline error card when unpatching raises an exception."""
        if self._unpatch_status_frame is None:
            return
        for child in self._unpatch_status_frame.winfo_children():
            child.destroy()
        self._unpatch_status_frame.pack(fill="x", pady=(0, 10))
        err_item = DiagnosticItem(
            code="INVD-DIAG-401",
            stage="Unpatch",
            severity=Severity.FATAL,
            title="Could Not Create Unpatched Copy",
            what_happened="An unexpected error stopped the clean restore operation.",
            why_it_matters="Your original mission file was not modified.",
            how_to_fix="Choose a writable output folder (such as Desktop) and try again.",
            technical_details=message,
            recovery_action=None,
        )
        DiagnosticCard(self._unpatch_status_frame, item=err_item, compact=True).pack(
            fill="x"
        )
        self.app.set_status_pill("Unpatch failed — original file untouched.", tone="error")

    @staticmethod
    def _open_in_explorer(file_path: Path) -> None:
        """Reveal a saved ``.pbo`` in Windows Explorer with the file highlighted."""
        try:
            if sys.platform == "win32":
                subprocess.Popen(["explorer", f"/select,{file_path}"])
            else:
                subprocess.Popen(["xdg-open", str(file_path.parent)])
        except OSError:
            pass

    # --------------------------------------------------------------------------
    # FOOTER SYNCHRONIZATION
    # --------------------------------------------------------------------------

    def _sync_footer_state(self) -> None:
        """Update the wizard's Continue button and inline status pill."""
        target = self.state.selected_target
        if target is None:
            self.app.set_continue_enabled(False)
            if not self._is_scanning:
                self.app.set_status_pill(
                    "Pick an auto-detected mission or browse to a .pbo to begin.",
                    tone="muted",
                )
            return

        if is_rejected_target(target) or has_fatal_diagnostics(target.diagnostics):
            self.app.set_continue_enabled(False)
            self.app.set_status_pill(
                "This file cannot be patched — see the red card above.",
                tone="error",
            )
            return

        if is_multi_map_target(target) and self.state.selected_map is None:
            self.app.set_continue_enabled(False)
            self.app.set_status_pill(
                f"Pick one of the {len(target.maps)} maps above to continue.",
                tone="info",
            )
            return

        self.app.set_continue_enabled(True)
        chosen_name = (
            self.state.selected_map.display_title
            if self.state.selected_map is not None
            else (target.label or Path(target.path).name)
        )
        self.app.set_status_pill(f"Ready: {chosen_name} — click Continue →", tone="success")
