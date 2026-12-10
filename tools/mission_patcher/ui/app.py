"""Main 4-Step Guided Wizard window for the Inventory Dumper Mission Patcher.

Manages the calm ``920x700`` (``minsize 820x620``) window shell consisting of:
- 64px Header with dynamic ``version.json`` badge, live asynchronous Payload
  status pill, and an inline ``? Help`` overlay panel (zero native popups).
- 52px Horizontal ``StepperBar`` tracking Steps 1 through 4.
- Swappable Step Content Stage preserving choices across Back/Continue moves.
- 62px Footer with ``← Back``, contextual inline status pill, and ``Continue →``.

All background I/O (Steam scanning, GitHub payload checks, pre-flight audits,
and PBO patching) runs on daemon worker threads that communicate exclusively
through a thread-safe ``queue.Queue`` drained every 50ms on the Tk main thread.
"""

from __future__ import annotations

import json
import queue
import threading
from pathlib import Path
from typing import Any, Callable

import customtkinter as ctk

from core.models import IncludeMode, PayloadStatus
from ui.steps import (
    WizardState,
    get_include_mode_option_a,
    resolve_bundled_resource,
    resolve_payload_safe,
)
from ui.steps.step1_source import Step1SourceView
from ui.steps.step2_options import Step2OptionsView
from ui.steps.step3_patch import Step3PatchView
from ui.steps.step4_done import Step4DoneView
from ui.theme import COLORS, METRICS, apply_theme, mono_font, severity_style, ui_font
from ui.widgets.stepper_bar import StepperBar

# ==============================================================================
# VERSION & CONFIG METADATA LOADERS
# ==============================================================================


def load_patcher_version() -> str:
    """Read the Mission Patcher semantic version dynamically from ``version.json``.

    Returns:
        Formatted version string such as ``"v0.1.0-alpha"``.
    """
    version_file = resolve_bundled_resource("version.json")
    try:
        data = json.loads(version_file.read_text(encoding="utf-8"))
        raw = str(data.get("currentVersion", "1.0.0")).strip()
        return raw if raw.lower().startswith("v") else f"v{raw}"
    except Exception:
        return "v1.0.0"


def load_patcher_config() -> dict[str, Any]:
    """Load default settings and GitHub Releases configuration from ``config.json``.

    Returns:
        Parsed JSON dictionary, or an empty dictionary if unreadable.
    """
    config_file = resolve_bundled_resource("config.json")
    try:
        return json.loads(config_file.read_text(encoding="utf-8"))
    except Exception:
        return {}


# ==============================================================================
# MAIN APPLICATION WINDOW
# ==============================================================================


class MissionPatcherApp(ctk.CTk):
    """Root CustomTkinter desktop wizard with thread-safe ``queue.Queue`` loop."""

    def __init__(self, offline: bool = False) -> None:
        """Initialize the Mission Patcher desktop application.

        Args:
            offline: When ``True``, resolves the mission payload purely from
                local cache or bundled fallback without querying GitHub.
        """
        apply_theme()
        super().__init__()

        self._offline = offline
        self._version_label = load_patcher_version()
        self._config = load_patcher_config()

        self.state = WizardState()
        self._apply_config_defaults()

        self.current_step: int = 1
        self._nav_locked: bool = False
        self._help_visible: bool = False
        self._is_closing: bool = False

        # Thread-safe UI marshaling queue drained every 50ms on the main thread
        self._ui_queue: queue.Queue[tuple[str, Any]] = queue.Queue()
        self._queue_after_id: str | None = None

        # Widget handles populated during _build_shell()
        self._payload_pill_btn: ctk.CTkButton | None = None
        self._help_btn: ctk.CTkButton | None = None
        self._stepper: StepperBar | None = None
        self._stage_host: ctk.CTkFrame | None = None
        self._help_overlay: ctk.CTkFrame | None = None
        self._help_payload_info_lbl: ctk.CTkLabel | None = None
        self._back_btn: ctk.CTkButton | None = None
        self._status_pill_frame: ctk.CTkFrame | None = None
        self._status_pill_lbl: ctk.CTkLabel | None = None
        self._continue_btn: ctk.CTkButton | None = None

        self._step_views: dict[int, ctk.CTkFrame] = {}

        self._configure_window()
        self._build_shell()
        self._build_step_views()
        self._build_help_overlay()

        # Start UI queue drain loop, display Step 1, and fetch payload asynchronously
        self._schedule_queue_drain()
        self.go_to_step(1)
        self.refresh_payload_async()

    # --------------------------------------------------------------------------
    # WINDOW SETUP & CONFIG DEFAULTS
    # --------------------------------------------------------------------------

    def _apply_config_defaults(self) -> None:
        """Seed ``WizardState`` with default values from ``config.json``."""
        defaults = self._config.get("defaults", {})
        if isinstance(defaults, dict):
            suffix = str(defaults.get("output_suffix", "_ID")).strip()
            if suffix:
                self.state.output_suffix = suffix
            mode_str = str(defaults.get("antistasi_include_mode", "bundle_option_b")).lower()
            if "option_a" in mode_str or "vfs" in mode_str:
                self.state.include_mode = get_include_mode_option_a()
            else:
                self.state.include_mode = IncludeMode.BUNDLE_OPTION_B
            self.state.keep_unpacked_copy = bool(defaults.get("keep_unpacked_copy", False))
            self.state.verbose = bool(defaults.get("verbose_diagnostics", False))

    def _configure_window(self) -> None:
        """Configure calm geometry, minimum window size, and close hook."""
        self.title("Inventory Dumper — Mission Patcher")
        self.configure(fg_color=COLORS.bg_window)
        self.geometry(f"{METRICS.window_width}x{METRICS.window_height}")
        self.minsize(METRICS.min_width, METRICS.min_height)
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _on_close(self) -> None:
        """Cleanly cancel timers and shut down the window."""
        self._is_closing = True
        if self._queue_after_id is not None:
            try:
                self.after_cancel(self._queue_after_id)
            except Exception:
                pass
            self._queue_after_id = None
        self.destroy()

    # --------------------------------------------------------------------------
    # SHELL CONSTRUCTION (HEADER / STEPPER / STAGE / FOOTER)
    # --------------------------------------------------------------------------

    def _build_shell(self) -> None:
        """Build the 4 permanent layout regions of the wizard."""
        # 1. HEADER (64px)
        header = ctk.CTkFrame(
            self,
            height=METRICS.header_height,
            corner_radius=0,
            fg_color=COLORS.bg_chrome,
        )
        header.pack(side="top", fill="x")
        header.pack_propagate(False)

        header_border = ctk.CTkFrame(
            header, height=1, corner_radius=0, fg_color=COLORS.border_subtle
        )
        header_border.pack(side="bottom", fill="x")

        header_inner = ctk.CTkFrame(header, fg_color="transparent")
        header_inner.pack(fill="both", expand=True, padx=18)

        # Left brand title + dynamic version pill
        brand_row = ctk.CTkFrame(header_inner, fg_color="transparent")
        brand_row.pack(side="left", pady=14)

        ctk.CTkLabel(
            brand_row,
            text="Inventory Dumper — Mission Patcher",
            font=ui_font(17, "bold"),
            text_color=COLORS.text_primary,
        ).pack(side="left")

        ver_pill = ctk.CTkFrame(
            brand_row,
            corner_radius=6,
            fg_color=COLORS.bg_card_alt,
            border_width=1,
            border_color=COLORS.border_subtle,
        )
        ver_pill.pack(side="left", padx=(10, 0))
        ctk.CTkLabel(
            ver_pill,
            text=self._version_label,
            font=mono_font(11, "bold"),
            text_color=COLORS.emerald_accent,
        ).pack(padx=8, pady=2)

        # Right live payload pill + inline ? Help button
        right_row = ctk.CTkFrame(header_inner, fg_color="transparent")
        right_row.pack(side="right", pady=14)

        self._payload_pill_btn = ctk.CTkButton(
            right_row,
            text="Payload: Checking...",
            height=30,
            corner_radius=METRICS.pill_radius,
            fg_color=COLORS.tint_blue,
            hover_color=COLORS.bg_card_hover,
            border_width=1,
            border_color=COLORS.tint_blue_border,
            text_color=COLORS.text_primary,
            font=ui_font(11, "bold"),
            command=self._toggle_help_overlay,
        )
        self._payload_pill_btn.pack(side="left", padx=(0, 8))

        self._help_btn = ctk.CTkButton(
            right_row,
            text="?  Help",
            width=78,
            height=30,
            corner_radius=METRICS.button_radius,
            fg_color=COLORS.bg_card_alt,
            hover_color=COLORS.bg_card_hover,
            border_width=1,
            border_color=COLORS.border_subtle,
            text_color=COLORS.text_primary,
            font=ui_font(12, "bold"),
            command=self._toggle_help_overlay,
        )
        self._help_btn.pack(side="left")

        # 2. STEPPER (52px)
        self._stepper = StepperBar(self, on_step_click=self._on_stepper_click)
        self._stepper.pack(side="top", fill="x")

        # 4. FOOTER (62px) — packed before stage so it stays anchored at bottom
        footer = ctk.CTkFrame(
            self,
            height=METRICS.footer_height,
            corner_radius=0,
            fg_color=COLORS.bg_chrome,
        )
        footer.pack(side="bottom", fill="x")
        footer.pack_propagate(False)

        ctk.CTkFrame(
            footer, height=1, corner_radius=0, fg_color=COLORS.border_subtle
        ).pack(side="top", fill="x")

        footer_inner = ctk.CTkFrame(footer, fg_color="transparent")
        footer_inner.pack(fill="both", expand=True, padx=18, pady=10)

        self._back_btn = ctk.CTkButton(
            footer_inner,
            text="←  Back",
            width=110,
            height=38,
            corner_radius=METRICS.button_radius,
            fg_color=COLORS.bg_card_alt,
            hover_color=COLORS.bg_card_hover,
            border_width=1,
            border_color=COLORS.border_subtle,
            text_color=COLORS.text_primary,
            font=ui_font(13, "bold"),
            command=self._go_back,
        )
        self._back_btn.pack(side="left")

        self._continue_btn = ctk.CTkButton(
            footer_inner,
            text="Continue  →",
            width=142,
            height=38,
            corner_radius=METRICS.button_radius,
            fg_color=COLORS.emerald,
            hover_color=COLORS.emerald_hover,
            text_color=COLORS.text_on_accent,
            font=ui_font(13, "bold"),
            state="disabled",
            command=self._go_next,
        )
        self._continue_btn.pack(side="right")

        self._status_pill_frame = ctk.CTkFrame(
            footer_inner,
            corner_radius=METRICS.pill_radius,
            fg_color=COLORS.bg_card_alt,
            border_width=1,
            border_color=COLORS.border_subtle,
        )
        self._status_pill_frame.pack(side="left", fill="x", expand=True, padx=14, pady=2)

        self._status_pill_lbl = ctk.CTkLabel(
            self._status_pill_frame,
            text="Pick a mission to begin.",
            font=ui_font(12),
            text_color=COLORS.text_secondary,
            anchor="center",
        )
        self._status_pill_lbl.pack(fill="both", expand=True, padx=10, pady=4)

        # 3. SWAPPABLE STEP CONTENT STAGE
        self._stage_host = ctk.CTkFrame(
            self,
            corner_radius=0,
            fg_color=COLORS.bg_window,
        )
        self._stage_host.pack(side="top", fill="both", expand=True)

    def _build_step_views(self) -> None:
        """Instantiate all 4 step views once so user choices survive Back clicks."""
        assert self._stage_host is not None
        self._step_views = {
            1: Step1SourceView(self._stage_host, app=self, state=self.state),
            2: Step2OptionsView(self._stage_host, app=self, state=self.state),
            3: Step3PatchView(self._stage_host, app=self, state=self.state),
            4: Step4DoneView(self._stage_host, app=self, state=self.state),
        }

    def _build_help_overlay(self) -> None:
        """Build the inline ``? Help`` slide-over panel (zero native dialogs)."""
        assert self._stage_host is not None
        self._help_overlay = ctk.CTkFrame(
            self._stage_host,
            corner_radius=METRICS.card_radius,
            fg_color=COLORS.bg_chrome,
            border_width=1,
            border_color=COLORS.emerald,
        )

        head = ctk.CTkFrame(self._help_overlay, fg_color="transparent")
        head.pack(fill="x", padx=16, pady=(14, 8))

        ctk.CTkLabel(
            head,
            text="Quick Help — How the Mission Patcher Works",
            font=ui_font(16, "bold"),
            text_color=COLORS.text_primary,
        ).pack(side="left")

        ctk.CTkButton(
            head,
            text="✕  Close Help",
            width=110,
            height=30,
            corner_radius=METRICS.button_radius,
            fg_color=COLORS.bg_card_alt,
            hover_color=COLORS.bg_card_hover,
            border_width=1,
            border_color=COLORS.border_subtle,
            text_color=COLORS.text_primary,
            font=ui_font(12, "bold"),
            command=self._toggle_help_overlay,
        ).pack(side="right")

        scroll = ctk.CTkScrollableFrame(self._help_overlay, fg_color="transparent")
        scroll.pack(fill="both", expand=True, padx=14, pady=(0, 14))

        # Plain-English overview card
        overview = ctk.CTkFrame(
            scroll,
            corner_radius=8,
            fg_color=COLORS.bg_card,
            border_width=1,
            border_color=COLORS.border_subtle,
        )
        overview.pack(fill="x", pady=(0, 10))
        ctk.CTkLabel(
            overview,
            text=(
                "The Sealed Shipping Box Idea:\n"
                "An Arma 3 mission .pbo is like a sealed shipping box sent to every player who "
                "joins your server. This tool makes a brand-new copy of your mission box, tucks "
                "Inventory Dumper cleanly inside, and seals it under a new Arma-safe name — so "
                "players do NOT need to download @InventoryDumper from Steam Workshop.\n\n"
                "• Your original .pbo or Steam Workshop Antistasi mod is NEVER modified.\n"
                "• Existing Antistasi Ultimate campaign saves stay 100% compatible.\n"
                "• Works on both @CBA_A3 servers (Antistasi) and pure-vanilla servers (Wasteland, I&A)."
            ),
            font=ui_font(12),
            text_color=COLORS.text_secondary,
            justify="left",
            anchor="w",
            wraplength=760,
        ).pack(fill="x", padx=14, pady=12)

        # Live Payload status + refresh card
        payload_card = ctk.CTkFrame(
            scroll,
            corner_radius=8,
            fg_color=COLORS.bg_card,
            border_width=1,
            border_color=COLORS.border_subtle,
        )
        payload_card.pack(fill="x", pady=(0, 10))

        p_inner = ctk.CTkFrame(payload_card, fg_color="transparent")
        p_inner.pack(fill="x", padx=14, pady=12)

        ctk.CTkLabel(
            p_inner,
            text="Inventory Dumper Mission Payload Status",
            font=ui_font(13, "bold"),
            text_color=COLORS.text_primary,
            anchor="w",
        ).pack(fill="x")

        self._help_payload_info_lbl = ctk.CTkLabel(
            p_inner,
            text="Checking latest verified release payload...",
            font=ui_font(12),
            text_color=COLORS.text_secondary,
            justify="left",
            anchor="w",
            wraplength=740,
        )
        self._help_payload_info_lbl.pack(fill="x", pady=(4, 8))

        ctk.CTkButton(
            p_inner,
            text="↻  Refresh Payload from GitHub",
            height=30,
            corner_radius=METRICS.button_radius,
            fg_color=COLORS.emerald,
            hover_color=COLORS.emerald_hover,
            text_color=COLORS.text_on_accent,
            font=ui_font(12, "bold"),
            command=lambda: self.refresh_payload_async(force_online=True),
        ).pack(anchor="w")

        # Troubleshooting quick tips
        tips_card = ctk.CTkFrame(
            scroll,
            corner_radius=8,
            fg_color=COLORS.bg_card,
            border_width=1,
            border_color=COLORS.border_subtle,
        )
        tips_card.pack(fill="x")
        ctk.CTkLabel(
            tips_card,
            text=(
                "Quick Troubleshooting Tips:\n"
                "• File locked error (WinError 32)? Close Arma 3 or your local server first.\n"
                "• Running Antistasi? Keep @Antistasi Ultimate loaded on your server — only drop @InventoryDumper.\n"
                "• Players already subscribed to @InventoryDumper? No problem! The mission version "
                "automatically yields to the client mod so there are zero duplicate actions."
            ),
            font=ui_font(12),
            text_color=COLORS.text_secondary,
            justify="left",
            anchor="w",
            wraplength=760,
        ).pack(fill="x", padx=14, pady=12)

    def _toggle_help_overlay(self) -> None:
        """Show or hide the inline Help overlay panel inside the main window."""
        if self._help_overlay is None:
            return
        self._help_visible = not self._help_visible
        if self._help_visible:
            self._help_overlay.place(
                relx=0.5, rely=0.5, anchor="center", relwidth=0.94, relheight=0.92
            )
            self._help_overlay.lift()
        else:
            self._help_overlay.place_forget()

    # --------------------------------------------------------------------------
    # THREAD-SAFE QUEUE.QUEUE MARSHALING (50MS POLL ON MAIN THREAD)
    # --------------------------------------------------------------------------

    def run_async(
        self,
        worker_fn: Callable[..., Any],
        on_done: Callable[[Any], None] | None = None,
        on_error: Callable[[Exception], None] | None = None,
        on_progress: Callable[[Any], None] | None = None,
    ) -> None:
        """Execute ``worker_fn`` on a daemon thread and marshal results safely.

        Worker threads NEVER mutate Tkinter or CustomTkinter widgets directly;
        they push structured tuples into ``self._ui_queue`` for main-thread
        dispatch.

        Args:
            worker_fn: Callable executed in a background thread. If
                ``on_progress`` is provided, ``worker_fn`` receives a single
                ``emit_progress(payload)`` callback argument.
            on_done: Callback invoked on the main UI thread with the return value.
            on_error: Callback invoked on the main UI thread on uncaught error.
            on_progress: Optional callback invoked on the main UI thread for
                incremental progress events.
        """
        def _emit_progress(payload: Any) -> None:
            if on_progress is not None:
                self._ui_queue.put(("progress", (on_progress, payload)))

        def _runner() -> None:
            try:
                result = (
                    worker_fn(_emit_progress)
                    if on_progress is not None
                    else worker_fn()
                )
                if on_done is not None:
                    self._ui_queue.put(("done", (on_done, result)))
            except Exception as exc:
                if on_error is not None:
                    self._ui_queue.put(("error", (on_error, exc)))

        thread = threading.Thread(target=_runner, daemon=True)
        thread.start()

    def _schedule_queue_drain(self) -> None:
        """Schedule the next 50ms queue drain tick on the Tk event loop."""
        if not self._is_closing:
            self._queue_after_id = self.after(50, self._drain_ui_queue)

    def _drain_ui_queue(self) -> None:
        """Drain all queued background-thread events on the Tk main thread."""
        if self._is_closing:
            return
        try:
            while True:
                event_type, payload = self._ui_queue.get_nowait()
                callback, data = payload
                try:
                    if event_type in ("done", "error", "progress") and callable(callback):
                        callback(data)
                except Exception:
                    pass
        except queue.Empty:
            pass
        finally:
            self._schedule_queue_drain()

    # --------------------------------------------------------------------------
    # ASYNC PAYLOAD STATUS UPDATER
    # --------------------------------------------------------------------------

    def refresh_payload_async(
        self,
        override_dir: Path | None = None,
        pinned_version: str | None = None,
        force_online: bool = False,
    ) -> None:
        """Resolve or refresh the Inventory Dumper mission payload asynchronously.

        Args:
            override_dir: Optional user-picked local payload folder.
            pinned_version: Optional cached version tag selected in Advanced.
            force_online: When ``True``, bypasses ``self._offline`` for manual
                refresh clicks.
        """
        effective_override = (
            override_dir if override_dir is not None else self.state.payload_dir_override
        )
        effective_pinned = (
            pinned_version
            if pinned_version is not None
            else self.state.pinned_payload_version
        )
        use_offline = False if force_online else self._offline

        if self._payload_pill_btn is not None:
            self._payload_pill_btn.configure(
                text="Payload: Checking...",
                fg_color=COLORS.tint_blue,
                border_color=COLORS.tint_blue_border,
                text_color=COLORS.text_primary,
            )

        def _worker() -> PayloadStatus:
            return resolve_payload_safe(
                override_dir=effective_override,
                offline=use_offline,
                pinned_version=effective_pinned,
            )

        def _on_done(status: PayloadStatus) -> None:
            self.state.payload_status = status
            self._apply_payload_status(status)

        def _on_error(exc: Exception) -> None:
            fallback_status = PayloadStatus(
                ready=False,
                version="unknown",
                build=0,
                source="error",
                payload_dir=None,
                message=f"Could not check payload: {exc}",
                available_cached_versions=[],
                diagnostics=[],
            )
            self.state.payload_status = fallback_status
            self._apply_payload_status(fallback_status)

        self.run_async(_worker, on_done=_on_done, on_error=_on_error)

    def _apply_payload_status(self, status: PayloadStatus) -> None:
        """Update the header payload pill and Help overlay text from ``PayloadStatus``."""
        if self._payload_pill_btn is not None and self._payload_pill_btn.winfo_exists():
            ver_tag = (
                status.version
                if str(status.version).lower().startswith("v")
                else f"v{status.version}"
            )
            src_lower = str(status.source or "").lower()
            if status.ready and ("github" in src_lower or "online" in src_lower or "latest" in src_lower):
                self._payload_pill_btn.configure(
                    text=f"Payload: {ver_tag} — Up to date ✓",
                    fg_color=COLORS.tint_green,
                    border_color=COLORS.tint_green_border,
                    text_color=COLORS.success_green,
                )
            elif status.ready:
                tag_note = "Local" if "override" in src_lower or "local" in src_lower else "Cached"
                if "bundle" in src_lower:
                    tag_note = "Bundled"
                self._payload_pill_btn.configure(
                    text=f"Payload: {ver_tag} ({tag_note}) ✓",
                    fg_color=COLORS.tint_blue,
                    border_color=COLORS.tint_blue_border,
                    text_color=COLORS.text_primary,
                )
            else:
                self._payload_pill_btn.configure(
                    text="Payload: Unavailable — Click for Help",
                    fg_color=COLORS.tint_red,
                    border_color=COLORS.tint_red_border,
                    text_color=COLORS.danger_red,
                )

        if self._help_payload_info_lbl is not None and self._help_payload_info_lbl.winfo_exists():
            info_lines = [
                f"Status: {'Ready' if status.ready else 'Not Ready'}",
                f"Version: {status.version} (Build {status.build})   •   Source: {status.source}",
                status.message or "",
            ]
            if status.payload_dir:
                info_lines.append(f"Folder: {status.payload_dir}")
            self._help_payload_info_lbl.configure(
                text="\n".join(line for line in info_lines if line)
            )

        # Refresh Step 2 cached-version dropdown if the user is viewing Step 2
        step2 = self._step_views.get(2)
        if step2 is not None and hasattr(step2, "_refresh_payload_controls"):
            step2._refresh_payload_controls()  # type: ignore[attr-defined]

    # --------------------------------------------------------------------------
    # NAVIGATION & FOOTER CONTROL API (USED BY STEP VIEWS)
    # --------------------------------------------------------------------------

    def go_to_step(self, step_num: int) -> None:
        """Mount the requested wizard step (1..4) and synchronize chrome widgets."""
        if self._nav_locked:
            return

        target_step = max(1, min(4, step_num))
        if self._help_visible:
            self._toggle_help_overlay()

        for num, view in self._step_views.items():
            if num == target_step:
                view.pack(fill="both", expand=True)
            else:
                view.pack_forget()

        self.current_step = target_step
        if self._stepper is not None:
            self._stepper.set_active_step(target_step)

        self._update_footer_buttons_for_step(target_step)

        active_view = self._step_views[target_step]
        if hasattr(active_view, "on_enter"):
            active_view.on_enter()  # type: ignore[attr-defined]

    def _on_stepper_click(self, step_num: int) -> None:
        """Jump back when the user clicks an earlier completed step badge."""
        if not self._nav_locked and step_num < self.current_step:
            self.go_to_step(step_num)

    def _go_back(self) -> None:
        """Navigate to the previous wizard step when unlocked."""
        if self._nav_locked or self.current_step <= 1:
            return
        self.go_to_step(self.current_step - 1)

    def _go_next(self) -> None:
        """Navigate to the next wizard step if current step validation passes."""
        if self._nav_locked or self.current_step >= 4:
            return
        active_view = self._step_views[self.current_step]
        if hasattr(active_view, "can_continue") and not active_view.can_continue():  # type: ignore[attr-defined]
            return
        self.go_to_step(self.current_step + 1)

    def _update_footer_buttons_for_step(self, step_num: int) -> None:
        """Adjust footer Back and Continue button labels/visibility per step."""
        if self._back_btn is not None:
            if step_num == 1:
                self._back_btn.configure(state="disabled")
            else:
                self._back_btn.configure(state="normal")

        if self._continue_btn is not None:
            if step_num in (1, 2):
                self._continue_btn.configure(text="Continue  →")
                if not self._continue_btn.winfo_ismapped():
                    self._continue_btn.pack(side="right")
            elif step_num == 3:
                self._continue_btn.configure(
                    text="Continue to Setup →",
                    state="disabled",
                )
                if not self._continue_btn.winfo_ismapped():
                    self._continue_btn.pack(side="right")
            else:
                # Step 4 has its own 'Patch Another Mission' CTA
                self._continue_btn.pack_forget()

    def set_continue_enabled(self, enabled: bool) -> None:
        """Enable or disable the footer Continue button."""
        if self._continue_btn is not None and not self._nav_locked:
            self._continue_btn.configure(state="normal" if enabled else "disabled")

    def set_navigation_locked(self, locked: bool) -> None:
        """Lock or unlock Stepper and Back/Continue buttons during active I/O."""
        self._nav_locked = locked
        if self._stepper is not None:
            self._stepper.set_locked(locked)
        if self._back_btn is not None:
            self._back_btn.configure(
                state="disabled" if (locked or self.current_step == 1) else "normal"
            )
        if self._continue_btn is not None and locked:
            self._continue_btn.configure(state="disabled")

    def set_status_pill(self, message: str, tone: str = "muted") -> None:
        """Update the inline center status pill in the footer (zero popups).

        Args:
            message: Short plain-English status sentence.
            tone: Visual tone: ``"muted"``, ``"info"``, ``"success"``,
                ``"warning"``, or ``"error"``.
        """
        if self._status_pill_frame is None or self._status_pill_lbl is None:
            return

        if tone == "muted":
            self._status_pill_frame.configure(
                fg_color=COLORS.bg_card_alt,
                border_color=COLORS.border_subtle,
            )
            self._status_pill_lbl.configure(
                text=message,
                text_color=COLORS.text_secondary,
            )
            return

        style = severity_style(tone)
        self._status_pill_frame.configure(
            fg_color=style["bg"],
            border_color=style["border"],
        )
        self._status_pill_lbl.configure(
            text=message,
            text_color=COLORS.text_primary
            if tone == "info"
            else style["stripe"],
        )


def launch_gui(offline: bool = False) -> int:
    """Create and run the CustomTkinter 4-Step Mission Patcher GUI.

    Args:
        offline: When ``True``, skips remote GitHub payload checks on launch.

    Returns:
        Process exit code (``0`` on clean exit).
    """
    app = MissionPatcherApp(offline=offline)
    app.mainloop()
    return 0
