"""Step 3 wizard view: Pre-Flight Check & Patch Execution.

Runs asynchronous traffic-light pre-flight verification before writing a single
byte, renders inline ``DiagnosticCard``s with one-click recovery buttons for
any Amber or Red findings, executes the 6-phase mission patching pipeline on a
background worker thread with real-time ``CTkProgressBar`` updates, and
automatically expands the plain-English diagnostic log on any warning or error.
Clean zero-warning runs advance automatically to Step 4; runs with Amber
warnings stay on Step 3 with an explicit ``Continue to Server Setup →`` button.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from tkinter import filedialog
from typing import Any

import customtkinter as ctk

from core.models import (
    DiagnosticItem,
    IncludeMode,
    PatchResult,
    PreFlightReport,
    Severity,
)
from ui.steps import (
    WizardState,
    build_patch_options,
    export_diagnostics_safe,
    has_fatal_diagnostics,
    has_warning_diagnostics,
    run_patch_safe,
    run_preflight,
)
from ui.theme import COLORS, METRICS, mono_font, severity_style, ui_font
from ui.widgets.diagnostic_card import DiagnosticCard

# ==============================================================================
# 6-PHASE PROGRESS LABELS
# ==============================================================================

PHASE_LABELS: dict[int, str] = {
    1: "Step 1 of 6 — Running pre-flight safety checks...",
    2: "Step 2 of 6 — Inspecting source mission archive...",
    3: "Step 3 of 6 — Extracting mission files to safe temp stage...",
    4: "Step 4 of 6 — Merging description.ext, settings & Inventory Dumper payload...",
    5: "Step 5 of 6 — Packing brand-new Arma 3 .pbo archive...",
    6: "Step 6 of 6 — Verifying cryptographic hashes & Arma 3 invariants...",
}


class Step3PatchView(ctk.CTkFrame):
    """Step 3 stage handling Pre-Flight checks and 6-phase patching."""

    def __init__(
        self,
        master: ctk.CTkBaseClass,
        app: Any,
        state: WizardState,
    ) -> None:
        """Initialize the Step 3 pre-flight and patch execution view.

        Args:
            master: Parent stage frame inside ``MissionPatcherApp``.
            app: Main ``MissionPatcherApp`` controller.
            state: Shared ``WizardState`` instance.
        """
        super().__init__(master, fg_color="transparent")
        self.app = app
        self.state = state

        self._is_checking = False
        self._is_patching = False
        self._log_expanded = False
        self._auto_advance_after_id: str | None = None
        self._awaiting_warning_continue = False

        self._scroll: ctk.CTkScrollableFrame | None = None
        self._preflight_banner: ctk.CTkFrame | None = None
        self._preflight_title_lbl: ctk.CTkLabel | None = None
        self._preflight_sub_lbl: ctk.CTkLabel | None = None
        self._recheck_btn: ctk.CTkButton | None = None
        self._checklist_container: ctk.CTkFrame | None = None
        self._preflight_cards_container: ctk.CTkFrame | None = None

        self._summary_route_lbl: ctk.CTkLabel | None = None
        self._patch_btn: ctk.CTkButton | None = None
        self._continue_after_warn_btn: ctk.CTkButton | None = None
        self._progress_bar: ctk.CTkProgressBar | None = None
        self._phase_lbl: ctk.CTkLabel | None = None

        self._log_toggle_btn: ctk.CTkButton | None = None
        self._log_body: ctk.CTkFrame | None = None
        self._log_textbox: ctk.CTkTextbox | None = None
        self._patch_cards_container: ctk.CTkFrame | None = None
        self._inline_notice_lbl: ctk.CTkLabel | None = None

        self._build_ui()

    def destroy(self) -> None:
        """Cancel any scheduled auto-advance timer before widget teardown."""
        self._cancel_auto_advance()
        super().destroy()

    def _cancel_auto_advance(self) -> None:
        """Cancel a pending automatic transition to Step 4 if active."""
        if self._auto_advance_after_id is not None:
            try:
                self.after_cancel(self._auto_advance_after_id)
            except Exception:
                pass
            self._auto_advance_after_id = None

    # --------------------------------------------------------------------------
    # UI CONSTRUCTION
    # --------------------------------------------------------------------------

    def _build_ui(self) -> None:
        """Build pre-flight traffic-light card, patch CTA bar, and diagnostic log."""
        self._scroll = ctk.CTkScrollableFrame(
            self,
            fg_color="transparent",
            corner_radius=0,
        )
        self._scroll.pack(fill="both", expand=True, padx=METRICS.pad_outer, pady=(10, 6))

        ctk.CTkLabel(
            self._scroll,
            text="Pre-Flight Check & Patch",
            font=ui_font(19, "bold"),
            text_color=COLORS.text_primary,
            anchor="w",
        ).pack(fill="x")

        ctk.CTkLabel(
            self._scroll,
            text=(
                "We check your mission, disk space, and destination safety first. "
                "No files are written until you click Patch Mission Now."
            ),
            font=ui_font(12),
            text_color=COLORS.text_secondary,
            anchor="w",
            wraplength=820,
        ).pack(fill="x", pady=(2, 12))

        # 1. Traffic-light Pre-Flight Card
        preflight_card = ctk.CTkFrame(
            self._scroll,
            corner_radius=METRICS.card_radius,
            fg_color=COLORS.bg_card,
            border_width=1,
            border_color=COLORS.border_subtle,
        )
        preflight_card.pack(fill="x", pady=(0, 10))

        self._preflight_banner = ctk.CTkFrame(
            preflight_card,
            corner_radius=8,
            fg_color=COLORS.tint_blue,
            border_width=1,
            border_color=COLORS.tint_blue_border,
        )
        self._preflight_banner.pack(fill="x", padx=12, pady=(12, 8))

        banner_text = ctk.CTkFrame(self._preflight_banner, fg_color="transparent")
        banner_text.pack(side="left", fill="x", expand=True, padx=12, pady=9)

        self._preflight_title_lbl = ctk.CTkLabel(
            banner_text,
            text="Running Pre-Flight Safety Checks...",
            font=ui_font(14, "bold"),
            text_color=COLORS.text_primary,
            anchor="w",
        )
        self._preflight_title_lbl.pack(fill="x")

        self._preflight_sub_lbl = ctk.CTkLabel(
            banner_text,
            text="Inspecting mission structure, Arma 3 naming rules, and destination permissions.",
            font=ui_font(12),
            text_color=COLORS.text_secondary,
            anchor="w",
            wraplength=610,
        )
        self._preflight_sub_lbl.pack(fill="x", pady=(2, 0))

        self._recheck_btn = ctk.CTkButton(
            self._preflight_banner,
            text="↻  Re-Run",
            width=96,
            height=30,
            corner_radius=METRICS.button_radius,
            fg_color=COLORS.bg_card_alt,
            hover_color=COLORS.bg_card_hover,
            border_width=1,
            border_color=COLORS.border_subtle,
            text_color=COLORS.text_secondary,
            font=ui_font(12),
            command=self.trigger_preflight,
        )
        self._recheck_btn.pack(side="right", padx=12)

        self._checklist_container = ctk.CTkFrame(preflight_card, fg_color="transparent")
        self._checklist_container.pack(fill="x", padx=12, pady=(0, 8))

        self._preflight_cards_container = ctk.CTkFrame(
            preflight_card, fg_color="transparent"
        )
        self._preflight_cards_container.pack(fill="x", padx=12, pady=(0, 10))

        # 2. Patch Action & 6-Phase Progress Card
        action_card = ctk.CTkFrame(
            self._scroll,
            corner_radius=METRICS.card_radius,
            fg_color=COLORS.bg_card,
            border_width=1,
            border_color=COLORS.border_subtle,
        )
        action_card.pack(fill="x", pady=(0, 10))

        action_body = ctk.CTkFrame(action_card, fg_color="transparent")
        action_body.pack(fill="x", padx=14, pady=12)

        self._summary_route_lbl = ctk.CTkLabel(
            action_body,
            text="",
            font=mono_font(12),
            text_color=COLORS.text_secondary,
            anchor="w",
            wraplength=780,
        )
        self._summary_route_lbl.pack(fill="x", pady=(0, 10))

        cta_row = ctk.CTkFrame(action_body, fg_color="transparent")
        cta_row.pack(fill="x", pady=(0, 10))

        self._patch_btn = ctk.CTkButton(
            cta_row,
            text="Patch Mission Now",
            height=42,
            width=210,
            corner_radius=METRICS.button_radius,
            fg_color=COLORS.emerald,
            hover_color=COLORS.emerald_hover,
            text_color=COLORS.text_on_accent,
            font=ui_font(14, "bold"),
            state="disabled",
            command=self.trigger_patch,
        )
        self._patch_btn.pack(side="left")

        self._continue_after_warn_btn = ctk.CTkButton(
            cta_row,
            text="Continue to Server Setup →",
            height=42,
            width=230,
            corner_radius=METRICS.button_radius,
            fg_color=COLORS.info_blue,
            hover_color=COLORS.info_blue_hover,
            text_color=COLORS.text_on_accent,
            font=ui_font(14, "bold"),
            command=lambda: self.app.go_to_step(4),
        )

        self._phase_lbl = ctk.CTkLabel(
            action_body,
            text="Waiting for pre-flight checks to finish...",
            font=ui_font(12),
            text_color=COLORS.text_secondary,
            anchor="w",
        )
        self._phase_lbl.pack(fill="x", pady=(0, 6))

        self._progress_bar = ctk.CTkProgressBar(
            action_body,
            height=12,
            corner_radius=6,
            fg_color=COLORS.bg_input,
            progress_color=COLORS.emerald_accent,
        )
        self._progress_bar.pack(fill="x")
        self._progress_bar.set(0.0)

        self._inline_notice_lbl = ctk.CTkLabel(
            action_body,
            text="",
            font=ui_font(12, "bold"),
            text_color=COLORS.emerald_accent,
            anchor="w",
            wraplength=780,
        )

        # 3. Collapsible Plain-English Diagnostic Feed
        log_card = ctk.CTkFrame(
            self._scroll,
            corner_radius=METRICS.card_radius,
            fg_color=COLORS.bg_card,
            border_width=1,
            border_color=COLORS.border_subtle,
        )
        log_card.pack(fill="x", pady=(0, 10))

        self._log_toggle_btn = ctk.CTkButton(
            log_card,
            text="▸  Patch Activity & Diagnostics Log",
            height=36,
            corner_radius=METRICS.card_radius,
            fg_color="transparent",
            hover_color=COLORS.bg_card_hover,
            text_color=COLORS.text_secondary,
            font=ui_font(13, "bold"),
            anchor="w",
            command=self._toggle_log_drawer,
        )
        self._log_toggle_btn.pack(fill="x", padx=8, pady=4)

        self._log_body = ctk.CTkFrame(log_card, fg_color="transparent")

        self._log_textbox = ctk.CTkTextbox(
            self._log_body,
            height=130,
            corner_radius=8,
            fg_color=COLORS.bg_code,
            border_width=1,
            border_color=COLORS.border_subtle,
            text_color=COLORS.text_secondary,
            font=mono_font(11),
            wrap="word",
        )
        self._log_textbox.configure(state="disabled")
        self._log_textbox.pack(fill="x", pady=(0, 8))

        self._patch_cards_container = ctk.CTkFrame(
            self._log_body, fg_color="transparent"
        )
        self._patch_cards_container.pack(fill="x")

    # --------------------------------------------------------------------------
    # STEP LIFECYCLE
    # --------------------------------------------------------------------------

    def on_enter(self) -> None:
        """Reset transient run visuals and launch async pre-flight verification."""
        self._cancel_auto_advance()
        self._awaiting_warning_continue = False
        if self._continue_after_warn_btn is not None:
            self._continue_after_warn_btn.pack_forget()
        if self._inline_notice_lbl is not None:
            self._inline_notice_lbl.pack_forget()
        if self._progress_bar is not None:
            self._progress_bar.set(0.0)
            self._progress_bar.configure(progress_color=COLORS.emerald_accent)

        self._clear_log_output()
        self._refresh_route_summary()
        self.app.set_continue_enabled(False)
        self.trigger_preflight()

    def can_continue(self) -> bool:
        """Allow manual Continue from Step 3 only after a successful warning run."""
        return self._awaiting_warning_continue

    def _refresh_route_summary(self) -> None:
        """Show the concise ``Source -> Destination`` summary above the CTA."""
        if self._summary_route_lbl is None or self.state.selected_target is None:
            return
        src_name = (
            self.state.selected_map.folder_name
            if self.state.selected_map is not None
            else Path(self.state.selected_target.path).name
        )
        dest_full = Path(self.state.output_dir) / (self.state.output_filename or "")
        self._summary_route_lbl.configure(text=f"Source: {src_name}\nOutput: {dest_full}")

    # --------------------------------------------------------------------------
    # ASYNC PRE-FLIGHT VERIFICATION
    # --------------------------------------------------------------------------

    def trigger_preflight(self) -> None:
        """Run ``core.patch_pipeline.run_preflight`` on a background worker thread."""
        if self._is_checking or self._is_patching or self.state.selected_target is None:
            return

        self._is_checking = True
        self._awaiting_warning_continue = False
        if self._continue_after_warn_btn is not None:
            self._continue_after_warn_btn.pack_forget()
        if self._patch_btn is not None:
            self._patch_btn.configure(state="disabled")
        if self._recheck_btn is not None:
            self._recheck_btn.configure(state="disabled", text="Checking...")

        self._set_preflight_banner(
            "Running Pre-Flight Safety Checks...",
            "Verifying source integrity, Arma 3 naming rules, and destination folder safety.",
            tone="info",
        )
        self._clear_preflight_lists()
        self._refresh_route_summary()
        self.app.set_status_pill("Running pre-flight checks...", tone="info")

        options = build_patch_options(self.state)

        def _worker() -> PreFlightReport:
            return run_preflight(options)

        def _on_done(report: PreFlightReport) -> None:
            self._is_checking = False
            if self._recheck_btn is not None and self._recheck_btn.winfo_exists():
                self._recheck_btn.configure(state="normal", text="↻  Re-Run")
            self.state.preflight_report = report
            if report.estimated_output_name:
                self.state.output_filename = report.estimated_output_name
                self._refresh_route_summary()
            self._render_preflight_report(report)

        def _on_error(exc: Exception) -> None:
            self._is_checking = False
            if self._recheck_btn is not None and self._recheck_btn.winfo_exists():
                self._recheck_btn.configure(state="normal", text="↻  Re-Run")
            self._set_preflight_banner(
                "Pre-Flight Check Could Not Complete",
                "An unexpected error occurred while inspecting this mission.",
                tone="error",
            )
            err_item = DiagnosticItem(
                code="INVD-DIAG-001",
                stage="Pre-Flight",
                severity=Severity.FATAL,
                title="Unexpected Pre-Flight Error",
                what_happened="The pre-flight check stopped due to an internal read error.",
                why_it_matters="No files were modified.",
                how_to_fix="Ensure Arma 3 is closed, check folder permissions, and click Retry Check.",
                technical_details=str(exc),
                recovery_action="retry_check",
            )
            if self._preflight_cards_container is not None:
                DiagnosticCard(
                    self._preflight_cards_container,
                    item=err_item,
                    on_recovery_action=self._handle_recovery_action,
                    compact=True,
                ).pack(fill="x", pady=(0, 6))
            self.app.set_status_pill("Pre-flight failed — see red card above.", tone="error")

        self.app.run_async(_worker, on_done=_on_done, on_error=_on_error)

    def _set_preflight_banner(self, title: str, subtitle: str, tone: str) -> None:
        """Style the top Pre-Flight summary banner by traffic-light tone."""
        if (
            self._preflight_banner is None
            or self._preflight_title_lbl is None
            or self._preflight_sub_lbl is None
        ):
            return
        style = severity_style(tone)
        self._preflight_banner.configure(
            fg_color=style["bg"],
            border_color=style["border"],
        )
        self._preflight_title_lbl.configure(text=f"{style['icon']}  {title}")
        self._preflight_sub_lbl.configure(text=subtitle)

    def _clear_preflight_lists(self) -> None:
        """Clear previous checklist rows and diagnostic cards."""
        if self._checklist_container is not None:
            for child in self._checklist_container.winfo_children():
                child.destroy()
        if self._preflight_cards_container is not None:
            for child in self._preflight_cards_container.winfo_children():
                child.destroy()

    def _render_preflight_report(self, report: PreFlightReport) -> None:
        """Render the traffic-light checklist and inline Amber/Red DiagnosticCards."""
        self._clear_preflight_lists()
        checks = list(report.checks or [])
        payload_ready = (
            self.state.payload_dir_override is not None
            or self.state.payload_status is None
            or self.state.payload_status.ready
        )

        # Render compact traffic-light row for every check
        if self._checklist_container is not None:
            for check in checks:
                self._add_checklist_row(check)

        # Surface EVERY Amber/Red check as a full interactive DiagnosticCard
        actionable = [
            c for c in checks if c.severity in (Severity.WARNING, Severity.FATAL)
        ]

        # If payload updater failed and no local override exists, surface card
        if not payload_ready and self.state.payload_status is not None:
            actionable.insert(
                0,
                DiagnosticItem(
                    code="INVD-DIAG-008",
                    stage="Pre-Flight",
                    severity=Severity.FATAL,
                    title="Mission Payload Not Ready Yet",
                    what_happened=(
                        self.state.payload_status.message
                        or "Could not locate a verified Inventory Dumper mission payload."
                    ),
                    why_it_matters=(
                        "The patcher needs the Inventory Dumper mission scripts and "
                        "icons before it can pack your mission."
                    ),
                    how_to_fix=(
                        "Check your internet connection and click '? Help -> Refresh Payload', "
                        "or pick a local mission_template folder under Step 2 -> Advanced Options."
                    ),
                    technical_details=(
                        f"Source: {self.state.payload_status.source}\n"
                        f"Version: {self.state.payload_status.version}"
                    ),
                    recovery_action="retry_check",
                ),
            )

        if self._preflight_cards_container is not None:
            for diag in actionable:
                DiagnosticCard(
                    self._preflight_cards_container,
                    item=diag,
                    on_recovery_action=self._handle_recovery_action,
                    compact=True,
                ).pack(fill="x", pady=(0, 6))

        can_patch = bool(report.can_proceed) and payload_ready and not has_fatal_diagnostics(checks)
        has_warns = has_warning_diagnostics(checks)

        if can_patch and not has_warns:
            self._set_preflight_banner(
                "All Pre-Flight Safety Checks Passed",
                "Everything looks clean. Click 'Patch Mission Now' to build your brand-new .pbo copy.",
                tone="success",
            )
            if self._phase_lbl is not None:
                self._phase_lbl.configure(
                    text="Ready — click Patch Mission Now to start.",
                    text_color=COLORS.emerald_accent,
                )
            self.app.set_status_pill(
                "All checks green — ready to patch!", tone="success"
            )
        elif can_patch and has_warns:
            self._set_preflight_banner(
                "Ready to Patch (Heads-Up Advisories Below)",
                "No blocking problems were found, but review the amber card(s) below before patching.",
                tone="warning",
            )
            if self._phase_lbl is not None:
                self._phase_lbl.configure(
                    text="Ready with advisories — click Patch Mission Now when ready.",
                    text_color=COLORS.amber,
                )
            self.app.set_status_pill(
                "Ready with amber heads-up notes.", tone="warning"
            )
        else:
            self._set_preflight_banner(
                "Action Required Before Patching",
                "One or more safety gates blocked patching to protect your files. Follow the red fix card below.",
                tone="error",
            )
            if self._phase_lbl is not None:
                self._phase_lbl.configure(
                    text="Patching paused until the red item above is resolved.",
                    text_color=COLORS.danger_red,
                )
            self.app.set_status_pill(
                "Resolve the red safety item above, then re-run checks.", tone="error"
            )

        if self._patch_btn is not None:
            self._patch_btn.configure(state="normal" if can_patch else "disabled")

    def _add_checklist_row(self, check: DiagnosticItem) -> None:
        """Add a single compact Green/Amber/Red traffic-light row."""
        if self._checklist_container is None:
            return

        if check.severity == Severity.FATAL:
            dot_color = COLORS.danger_red
            status_word = "BLOCKED"
        elif check.severity == Severity.WARNING:
            dot_color = COLORS.amber
            status_word = "ADVISORY"
        else:
            dot_color = COLORS.success_green
            status_word = "OK"

        row = ctk.CTkFrame(
            self._checklist_container,
            corner_radius=6,
            fg_color=COLORS.bg_card_alt,
        )
        row.pack(fill="x", pady=2)

        ctk.CTkLabel(
            row,
            text="●",
            font=ui_font(13, "bold"),
            text_color=dot_color,
            width=22,
        ).pack(side="left", padx=(8, 4), pady=5)

        ctk.CTkLabel(
            row,
            text=check.title,
            font=ui_font(12, "bold"),
            text_color=COLORS.text_primary,
            anchor="w",
        ).pack(side="left", padx=(0, 8), pady=5)

        if check.what_happened:
            ctk.CTkLabel(
                row,
                text=check.what_happened,
                font=ui_font(11),
                text_color=COLORS.text_muted,
                anchor="w",
                wraplength=440,
            ).pack(side="left", fill="x", expand=True, pady=5)

        ctk.CTkLabel(
            row,
            text=status_word,
            font=mono_font(10, "bold"),
            text_color=dot_color,
        ).pack(side="right", padx=10, pady=5)

    # --------------------------------------------------------------------------
    # 6-PHASE ASYNC PATCH EXECUTION
    # --------------------------------------------------------------------------

    def trigger_patch(self) -> None:
        """Run ``core.patch_pipeline.run_patch`` on a background worker thread."""
        if self._is_patching or self._is_checking or self.state.selected_target is None:
            return

        self._cancel_auto_advance()
        self._is_patching = True
        self._awaiting_warning_continue = False
        self.app.set_navigation_locked(True)
        self.app.set_continue_enabled(False)

        if self._patch_btn is not None:
            self._patch_btn.configure(state="disabled", text="Patching Mission...")
        if self._recheck_btn is not None:
            self._recheck_btn.configure(state="disabled")
        if self._continue_after_warn_btn is not None:
            self._continue_after_warn_btn.pack_forget()
        if self._inline_notice_lbl is not None:
            self._inline_notice_lbl.pack_forget()
        if self._progress_bar is not None:
            self._progress_bar.configure(progress_color=COLORS.emerald_accent)
            self._progress_bar.set(0.08)

        self._clear_log_output()
        self._append_log_line("Starting 6-stage non-destructive patching pipeline...")
        self.app.set_status_pill("Patching mission — please wait...", tone="info")

        options = build_patch_options(self.state)

        def _worker(emit_progress: Any) -> PatchResult:
            def _progress_adapter(*args: Any, **kwargs: Any) -> None:
                # Normalize (step, total, phase, msg), (fraction, msg), or kwargs
                fraction = 0.0
                message = ""
                if "fraction" in kwargs:
                    fraction = float(kwargs["fraction"])
                    message = str(kwargs.get("message", ""))
                elif len(args) >= 4:
                    step_i = int(args[0])
                    total_i = max(1, int(args[1]))
                    phase_name = str(args[2])
                    msg = str(args[3])
                    fraction = max(0.0, min(1.0, step_i / total_i))
                    message = (
                        f"Step {step_i} of {total_i} — {phase_name}: {msg}"
                        if msg
                        else PHASE_LABELS.get(step_i, f"Step {step_i} of {total_i} — {phase_name}")
                    )
                elif len(args) == 3:
                    step_i = int(args[0])
                    total_i = max(1, int(args[1]))
                    fraction = max(0.0, min(1.0, step_i / total_i))
                    message = str(args[2]) or PHASE_LABELS.get(step_i, "")
                elif len(args) == 2:
                    first, second = args[0], args[1]
                    if isinstance(first, float) and first <= 1.0:
                        fraction = max(0.0, min(1.0, first))
                        message = str(second)
                    else:
                        step_i = int(first)
                        fraction = max(0.0, min(1.0, step_i / 6.0))
                        message = str(second) or PHASE_LABELS.get(step_i, "")
                elif len(args) == 1:
                    message = str(args[0])
                emit_progress((fraction, message))

            return run_patch_safe(options, progress_callback=_progress_adapter)

        def _on_progress(payload: tuple[float, str]) -> None:
            fraction, message = payload
            if self._progress_bar is not None and fraction > 0.0:
                self._progress_bar.set(min(1.0, fraction))
            if self._phase_lbl is not None and message:
                self._phase_lbl.configure(text=message, text_color=COLORS.text_primary)
            if message:
                self._append_log_line(message)

        def _on_done(result: PatchResult) -> None:
            self._is_patching = False
            self.app.set_navigation_locked(False)
            if self._patch_btn is not None and self._patch_btn.winfo_exists():
                self._patch_btn.configure(text="Patch Mission Now")
            if self._recheck_btn is not None and self._recheck_btn.winfo_exists():
                self._recheck_btn.configure(state="normal")
            self.state.patch_result = result
            self._handle_patch_result(result)

        def _on_error(exc: Exception) -> None:
            self._is_patching = False
            self.app.set_navigation_locked(False)
            if self._patch_btn is not None and self._patch_btn.winfo_exists():
                self._patch_btn.configure(state="normal", text="Patch Mission Now")
            if self._recheck_btn is not None and self._recheck_btn.winfo_exists():
                self._recheck_btn.configure(state="normal")
            if self._progress_bar is not None:
                self._progress_bar.configure(progress_color=COLORS.danger_red)
            if self._phase_lbl is not None:
                self._phase_lbl.configure(
                    text="Patching stopped due to an unexpected error. Original file untouched.",
                    text_color=COLORS.danger_red,
                )
            self._append_log_line(f"FATAL ERROR: {exc}")
            self._expand_log_drawer()
            err_item = DiagnosticItem(
                code="INVD-DIAG-401",
                stage="Pack",
                severity=Severity.FATAL,
                title="Unexpected Patching Error",
                what_happened="The patching pipeline encountered an unexpected runtime error.",
                why_it_matters="Atomic commit protection ensured no half-written .pbo was left behind.",
                how_to_fix="Save a debug report or check that your output folder is writable, then try again.",
                technical_details=str(exc),
                recovery_action="retry_check",
            )
            if self._patch_cards_container is not None:
                DiagnosticCard(
                    self._patch_cards_container,
                    item=err_item,
                    on_recovery_action=self._handle_recovery_action,
                    compact=True,
                ).pack(fill="x", pady=(0, 6))
            self.app.set_status_pill("Patch failed — original file untouched.", tone="error")

        self.app.run_async(
            _worker,
            on_done=_on_done,
            on_error=_on_error,
            on_progress=_on_progress,
        )

    def _handle_patch_result(self, result: PatchResult) -> None:
        """Process a completed ``PatchResult`` and route cleanly to Step 4 or inline review."""
        diags = list(result.diagnostics or [])
        for diag in diags:
            sev_name = getattr(diag.severity, "name", str(diag.severity))
            self._append_log_line(f"[{diag.stage}][{sev_name}][{diag.code}] {diag.title}")

        important = [
            d for d in diags if d.severity in (Severity.WARNING, Severity.FATAL)
        ]

        if self._patch_cards_container is not None:
            for child in self._patch_cards_container.winfo_children():
                child.destroy()
            for diag in important:
                DiagnosticCard(
                    self._patch_cards_container,
                    item=diag,
                    on_recovery_action=self._handle_recovery_action,
                    compact=True,
                ).pack(fill="x", pady=(0, 6))

            # Offer Manual Integration Guide & Debug Report inline on failures/refusals
            if not result.success or result.manual_guide_text:
                util_row = ctk.CTkFrame(
                    self._patch_cards_container, fg_color="transparent"
                )
                util_row.pack(fill="x", pady=(4, 2))

                if result.manual_guide_text:
                    ctk.CTkButton(
                        util_row,
                        text="Save Manual Integration Guide (.txt)",
                        height=32,
                        corner_radius=METRICS.button_radius,
                        fg_color=COLORS.info_blue,
                        hover_color=COLORS.info_blue_hover,
                        text_color=COLORS.text_on_accent,
                        font=ui_font(12, "bold"),
                        command=self._save_manual_guide,
                    ).pack(side="left", padx=(0, 8))

                ctk.CTkButton(
                    util_row,
                    text="Save Debug Report (.txt)",
                    height=32,
                    corner_radius=METRICS.button_radius,
                    fg_color=COLORS.bg_card_alt,
                    hover_color=COLORS.bg_card_hover,
                    border_width=1,
                    border_color=COLORS.border_subtle,
                    text_color=COLORS.text_primary,
                    font=ui_font(12),
                    command=self._save_debug_report,
                ).pack(side="left")

        if result.success:
            has_warns = bool(result.has_warnings) or has_warning_diagnostics(diags)
            if self._progress_bar is not None:
                self._progress_bar.set(1.0)
                self._progress_bar.configure(
                    progress_color=COLORS.amber if has_warns else COLORS.success_green
                )

            if not has_warns:
                # Clean 0-warning success -> auto-advance smoothly to Step 4!
                if self._phase_lbl is not None:
                    self._phase_lbl.configure(
                        text="✓  Step 6 of 6 — All verification gates passed! Opening Server Setup...",
                        text_color=COLORS.success_green,
                    )
                self.app.set_status_pill(
                    "Mission patched cleanly — opening Server Setup...",
                    tone="success",
                )
                self._auto_advance_after_id = self.after(
                    550, lambda: self.app.go_to_step(4)
                )
            else:
                # Amber warnings present -> stay on Step 3 & auto-expand cards!
                self._awaiting_warning_continue = True
                self._expand_log_drawer()
                if self._phase_lbl is not None:
                    self._phase_lbl.configure(
                        text=(
                            "⚠  Patched with Amber advisories — review the card(s) below, "
                            "then click Continue to Server Setup →."
                        ),
                        text_color=COLORS.amber,
                    )
                if self._patch_btn is not None:
                    self._patch_btn.configure(state="normal")
                if self._continue_after_warn_btn is not None:
                    self._continue_after_warn_btn.pack(side="left", padx=(12, 0))
                self.app.set_continue_enabled(True)
                self.app.set_status_pill(
                    "Patched with heads-up warnings — review below, then Continue →",
                    tone="warning",
                )
        else:
            # Fatal error or clean refusal -> expand log & keep original intact
            self._expand_log_drawer()
            if self._progress_bar is not None:
                self._progress_bar.configure(progress_color=COLORS.danger_red)
            if self._phase_lbl is not None:
                self._phase_lbl.configure(
                    text=(
                        "✖  Patching halted safely to protect your mission. "
                        "See the plain-English fix card below."
                    ),
                    text_color=COLORS.danger_red,
                )
            if self._patch_btn is not None:
                self._patch_btn.configure(state="normal")
            self.app.set_status_pill(
                "Patch halted safely — see fix card below.", tone="error"
            )

    # --------------------------------------------------------------------------
    # INLINE RECOVERY CALLBACKS & LOG CONTROLS
    # --------------------------------------------------------------------------

    def _handle_recovery_action(self, action: str, _item: DiagnosticItem) -> None:
        """Handle inline recovery CTA clicks from Pre-Flight or Patch DiagnosticCards."""
        if action in ("change_output_folder", "pick_different_folder"):
            chosen = filedialog.askdirectory(
                title="Pick a Safe Save Folder Outside Steam Workshop",
                initialdir=str(Path.home() / "Desktop"),
            )
            if chosen:
                self.state.output_dir = Path(chosen)
                self._refresh_route_summary()
                self.trigger_preflight()
        elif action == "retry_check":
            self.trigger_preflight()
        elif action == "switch_option_b":
            self.state.include_mode = IncludeMode.BUNDLE_OPTION_B
            self.trigger_preflight()
        elif action == "enable_overwrite":
            self.state.overwrite_existing = True
            self.trigger_preflight()
        elif action == "clear_settings":
            self.state.custom_settings_text = None
            self.state.custom_settings_path = None
            self.state.custom_settings_valid = None
            self.state.custom_settings_diagnostics.clear()
            self.trigger_preflight()
        elif action == "save_manual_guide":
            self._save_manual_guide()

    def _save_manual_guide(self) -> None:
        """Save the tailored ``MANUAL_INTEGRATION_GUIDE.txt`` via OS Save dialog."""
        guide_text = (
            self.state.patch_result.manual_guide_text
            if self.state.patch_result is not None
            else None
        )
        if not guide_text:
            self._show_inline_notice(
                "No manual integration guide was generated for this run.",
                color=COLORS.amber,
            )
            return

        dest = filedialog.asksaveasfilename(
            title="Save Manual Integration Guide",
            defaultextension=".txt",
            initialfile="MANUAL_INTEGRATION_GUIDE.txt",
            filetypes=[("Text Files", "*.txt"), ("All Files", "*.*")],
        )
        if not dest:
            return
        try:
            Path(dest).write_text(guide_text, encoding="utf-8")
            self._show_inline_notice(
                f"Saved Manual Integration Guide ✓  ({Path(dest).name})",
                color=COLORS.success_green,
            )
        except OSError as exc:
            self._show_inline_notice(
                f"Could not save guide: {exc}",
                color=COLORS.danger_red,
            )

    def _save_debug_report(self) -> None:
        """Export a redacted plain-text diagnostics report."""
        dest = filedialog.asksaveasfilename(
            title="Save Debug Report",
            defaultextension=".txt",
            initialfile="patch_diagnostics_report.txt",
            filetypes=[("Text Files", "*.txt"), ("All Files", "*.*")],
        )
        if not dest:
            return
        try:
            saved = export_diagnostics_safe(
                Path(dest),
                patch_result=self.state.patch_result,
                preflight_report=self.state.preflight_report,
                state=self.state,
            )
            self._show_inline_notice(
                f"Saved Debug Report ✓  ({saved.name})",
                color=COLORS.success_green,
            )
        except OSError as exc:
            self._show_inline_notice(
                f"Could not save report: {exc}",
                color=COLORS.danger_red,
            )

    def _show_inline_notice(self, text: str, color: str) -> None:
        """Show a non-blocking inline confirmation line below the progress bar."""
        if self._inline_notice_lbl is not None:
            self._inline_notice_lbl.configure(text=text, text_color=color)
            self._inline_notice_lbl.pack(fill="x", pady=(8, 0))

    def _toggle_log_drawer(self) -> None:
        """Toggle visibility of the collapsible diagnostic feed."""
        if self._log_expanded:
            self._collapse_log_drawer()
        else:
            self._expand_log_drawer()

    def _expand_log_drawer(self) -> None:
        """Expand the diagnostic feed (called manually or automatically on warn/error)."""
        if self._log_body is None or self._log_toggle_btn is None:
            return
        if not self._log_expanded:
            self._log_expanded = True
            self._log_body.pack(fill="x", padx=12, pady=(0, 12))
            self._log_toggle_btn.configure(
                text="▾  Hide Patch Activity & Diagnostics Log"
            )

    def _collapse_log_drawer(self) -> None:
        """Collapse the diagnostic feed."""
        if self._log_body is None or self._log_toggle_btn is None:
            return
        if self._log_expanded:
            self._log_expanded = False
            self._log_body.pack_forget()
            self._log_toggle_btn.configure(text="▸  Patch Activity & Diagnostics Log")

    def _clear_log_output(self) -> None:
        """Clear previous log lines and patch diagnostic cards."""
        if self._log_textbox is not None:
            self._log_textbox.configure(state="normal")
            self._log_textbox.delete("1.0", "end")
            self._log_textbox.configure(state="disabled")
        if self._patch_cards_container is not None:
            for child in self._patch_cards_container.winfo_children():
                child.destroy()

    def _append_log_line(self, line: str) -> None:
        """Append a timestamped plain-English status line to the diagnostic feed."""
        if self._log_textbox is None or not self._log_textbox.winfo_exists():
            return
        stamp = datetime.now().strftime("%H:%M:%S")
        self._log_textbox.configure(state="normal")
        self._log_textbox.insert("end", f"[{stamp}] {line}\n")
        self._log_textbox.see("end")
        self._log_textbox.configure(state="disabled")
