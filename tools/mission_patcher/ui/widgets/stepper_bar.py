"""Horizontal 4-step progress stepper bar for the Mission Patcher wizard.

Displays the current position in the 4-step workflow
(Pick Mission -> Options -> Patch -> Done), visually distinguishing completed,
active, and upcoming steps while allowing safe back-navigation when unlocked.
Pure UI component with no file system access.
"""

from __future__ import annotations

from typing import Callable

import customtkinter as ctk

from ui.theme import COLORS, METRICS, ui_font

# ==============================================================================
# STEPPER DEFINITIONS
# ==============================================================================

DEFAULT_STEPS: tuple[tuple[int, str], ...] = (
    (1, "Pick Mission"),
    (2, "Options"),
    (3, "Patch"),
    (4, "Done"),
)


class StepperBar(ctk.CTkFrame):
    """Fixed-height horizontal stepper tracking progress across the 4 steps.

    Attributes:
        active_step: One-based index of the currently active step (1..4).
        locked: When ``True``, clicking previously completed steps is disabled
            to prevent navigation during active background patching I/O.
    """

    def __init__(
        self,
        master: ctk.CTkBaseClass,
        on_step_click: Callable[[int], None] | None = None,
        steps: tuple[tuple[int, str], ...] = DEFAULT_STEPS,
    ) -> None:
        """Initialize the stepper bar.

        Args:
            master: Parent container widget.
            on_step_click: Optional callback invoked when the user clicks a
                previously completed step while navigation is unlocked.
            steps: Ordered sequence of ``(step_number, label)`` tuples.
        """
        super().__init__(
            master,
            height=METRICS.stepper_height,
            corner_radius=0,
            fg_color=COLORS.bg_card_alt,
            border_width=0,
        )
        self.pack_propagate(False)

        self._steps = steps
        self._on_step_click = on_step_click
        self.active_step: int = 1
        self.locked: bool = False

        self._step_widgets: dict[int, dict[str, ctk.CTkBaseClass]] = {}
        self._connectors: list[ctk.CTkFrame] = []

        self._build_ui()
        self.set_active_step(1)

    # --------------------------------------------------------------------------
    # UI CONSTRUCTION
    # --------------------------------------------------------------------------

    def _build_ui(self) -> None:
        """Build evenly spaced step badges and connecting rails."""
        # Bottom divider line separating stepper from the stage canvas
        bottom_border = ctk.CTkFrame(
            self,
            height=1,
            corner_radius=0,
            fg_color=COLORS.border_subtle,
        )
        bottom_border.pack(side="bottom", fill="x")

        inner = ctk.CTkFrame(self, fg_color="transparent")
        inner.pack(expand=True, fill="both", padx=28)

        total_cols = len(self._steps) * 2 - 1
        for col in range(total_cols):
            # Give connector columns weight so step badges space smoothly
            weight = 1 if col % 2 == 1 else 0
            inner.grid_columnconfigure(col, weight=weight)
        inner.grid_rowconfigure(0, weight=1)

        for idx, (step_num, title) in enumerate(self._steps):
            col = idx * 2
            item_frame = ctk.CTkFrame(inner, fg_color="transparent")
            item_frame.grid(row=0, column=col, sticky="ns")

            badge = ctk.CTkFrame(
                item_frame,
                width=26,
                height=26,
                corner_radius=13,
                fg_color=COLORS.border_subtle,
            )
            badge.pack(side="left", padx=(0, 8), pady=12)
            badge.pack_propagate(False)

            badge_label = ctk.CTkLabel(
                badge,
                text=str(step_num),
                font=ui_font(12, "bold"),
                text_color=COLORS.text_muted,
            )
            badge_label.place(relx=0.5, rely=0.5, anchor="center")

            title_label = ctk.CTkLabel(
                item_frame,
                text=title,
                font=ui_font(13, "normal"),
                text_color=COLORS.text_muted,
            )
            title_label.pack(side="left", pady=12)

            # Bind click handlers across the pill so completed steps feel clickable
            for widget in (item_frame, badge, badge_label, title_label):
                widget.bind(
                    "<Button-1>",
                    lambda _evt, num=step_num: self._handle_step_click(num),
                )

            self._step_widgets[step_num] = {
                "frame": item_frame,
                "badge": badge,
                "badge_label": badge_label,
                "title_label": title_label,
            }

            if idx < len(self._steps) - 1:
                connector = ctk.CTkFrame(
                    inner,
                    height=2,
                    corner_radius=1,
                    fg_color=COLORS.border_subtle,
                )
                connector.grid(row=0, column=col + 1, sticky="ew", padx=12)
                self._connectors.append(connector)

    # --------------------------------------------------------------------------
    # STATE UPDATES & INTERACTION
    # --------------------------------------------------------------------------

    def _handle_step_click(self, step_num: int) -> None:
        """Allow jumping back to earlier completed steps when unlocked.

        Args:
            step_num: One-based step number clicked by the user.
        """
        if self.locked or self._on_step_click is None:
            return
        if step_num < self.active_step:
            self._on_step_click(step_num)

    def set_locked(self, locked: bool) -> None:
        """Lock or unlock backward step clicks during active patching tasks.

        Args:
            locked: ``True`` to disable step clicking; ``False`` to re-enable.
        """
        self.locked = locked
        self._refresh_visuals()

    def set_active_step(self, step_num: int) -> None:
        """Update visual indicators for the given active step index.

        Args:
            step_num: One-based step number (1 through 4).
        """
        self.active_step = max(1, min(step_num, len(self._steps)))
        self._refresh_visuals()

    def _refresh_visuals(self) -> None:
        """Apply completed, active, and upcoming colors across badges and rails."""
        for idx, (step_num, _title) in enumerate(self._steps):
            parts = self._step_widgets[step_num]
            badge = parts["badge"]
            badge_label = parts["badge_label"]
            title_label = parts["title_label"]
            frame = parts["frame"]

            if step_num < self.active_step:
                # Completed step
                badge.configure(fg_color=COLORS.emerald)
                badge_label.configure(text="✓", text_color=COLORS.text_on_accent)
                title_label.configure(
                    text_color=COLORS.text_primary,
                    font=ui_font(13, "normal"),
                )
                cursor = "arrow" if self.locked else "hand2"
            elif step_num == self.active_step:
                # Active step
                badge.configure(fg_color=COLORS.emerald_accent)
                badge_label.configure(
                    text=str(step_num),
                    text_color=COLORS.bg_window,
                )
                title_label.configure(
                    text_color=COLORS.text_primary,
                    font=ui_font(13, "bold"),
                )
                cursor = "arrow"
            else:
                # Upcoming step
                badge.configure(fg_color=COLORS.border_subtle)
                badge_label.configure(
                    text=str(step_num),
                    text_color=COLORS.text_muted,
                )
                title_label.configure(
                    text_color=COLORS.text_muted,
                    font=ui_font(13, "normal"),
                )
                cursor = "arrow"

            for widget in (frame, badge, badge_label, title_label):
                widget.configure(cursor=cursor)

            if idx < len(self._connectors):
                rail_color = (
                    COLORS.emerald
                    if step_num < self.active_step
                    else COLORS.border_subtle
                )
                self._connectors[idx].configure(fg_color=rail_color)
