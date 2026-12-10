"""Reusable inline plain-English diagnostic card widget.

Renders a structured ``DiagnosticItem`` directly inside the wizard flow without
ever opening a native blocking dialog popup. Displays a 4px left severity
stripe, plain-English explanations (What Happened / Why It Matters / How To
Fix It), a collapsible read-only technical details drawer, an inline copy
button with temporary ``Copied! ✓`` feedback, and an optional recovery action
button.
"""

from __future__ import annotations

from typing import Any, Callable

import customtkinter as ctk

from ui.theme import COLORS, METRICS, mono_font, severity_style, ui_font

# ==============================================================================
# RECOVERY ACTION BUTTON LABELS
# ==============================================================================

RECOVERY_ACTION_LABELS: dict[str, str] = {
    "change_output_folder": "Pick Different Folder",
    "pick_different_folder": "Pick Different Folder",
    "retry_check": "Retry Check",
    "save_manual_guide": "Save Manual Guide",
    "switch_option_b": "Switch to Safe Mode (Option B)",
    "unpatch_mission": "Unpatch / Clean Restore",
    "clear_settings": "Remove Custom Settings",
    "enable_overwrite": "Allow Overwriting Existing File",
    "open_output_folder": "Open Output Folder",
}


class DiagnosticCard(ctk.CTkFrame):
    """Inline traffic-light card presenting a single ``DiagnosticItem``.

    Designed for zero-jargon clarity: non-technical server admins immediately
    see what happened and what button to click next, while full technical
    details remain one click away for troubleshooting or bug reports.
    """

    def __init__(
        self,
        master: ctk.CTkBaseClass,
        item: Any,
        on_recovery_action: Callable[[str, Any], None] | None = None,
        compact: bool = False,
    ) -> None:
        """Create a diagnostic card from a ``DiagnosticItem`` instance.

        Args:
            master: Parent container widget.
            item: ``DiagnosticItem`` object exposing ``code``, ``stage``,
                ``severity``, ``title``, ``what_happened``, ``why_it_matters``,
                ``how_to_fix``, ``technical_details``, and ``recovery_action``.
            on_recovery_action: Optional callback ``(action_key, item)`` fired
                when the user clicks the inline recovery CTA button.
            compact: When ``True``, uses slightly tighter padding for dense
                diagnostic lists such as the Step 3 live feed.
        """
        self.item = item
        self._on_recovery_action = on_recovery_action
        self._compact = compact
        self._details_visible = False
        self._copy_reset_after_id: str | None = None

        self._style = severity_style(getattr(item, "severity", "INFO"))

        super().__init__(
            master,
            corner_radius=METRICS.card_radius,
            fg_color=self._style["bg"],
            border_width=1,
            border_color=self._style["border"],
        )

        self._details_toggle_btn: ctk.CTkButton | None = None
        self._details_box: ctk.CTkTextbox | None = None
        self._copy_btn: ctk.CTkButton | None = None

        self._build_ui()

    # --------------------------------------------------------------------------
    # WIDGET LIFECYCLE
    # --------------------------------------------------------------------------

    def destroy(self) -> None:
        """Cancel any pending inline button-reset timer before widget teardown."""
        if self._copy_reset_after_id is not None:
            try:
                self.after_cancel(self._copy_reset_after_id)
            except Exception:
                pass
            self._copy_reset_after_id = None
        super().destroy()

    # --------------------------------------------------------------------------
    # UI CONSTRUCTION
    # --------------------------------------------------------------------------

    def _build_ui(self) -> None:
        """Assemble the 4px severity stripe, 3-part narrative, and action row."""
        pad_y = 8 if self._compact else 12
        pad_x = 12 if self._compact else 14

        # Outer horizontal container holding the 4px left stripe and card body
        wrapper = ctk.CTkFrame(self, fg_color="transparent")
        wrapper.pack(fill="both", expand=True, padx=2, pady=2)

        stripe = ctk.CTkFrame(
            wrapper,
            width=4,
            corner_radius=2,
            fg_color=self._style["stripe"],
        )
        stripe.pack(side="left", fill="y", padx=(4, 0), pady=4)

        content = ctk.CTkFrame(wrapper, fg_color="transparent")
        content.pack(side="left", fill="both", expand=True, padx=pad_x, pady=pad_y)

        # Header: severity glyph + plain-English title + code badge
        header = ctk.CTkFrame(content, fg_color="transparent")
        header.pack(fill="x")

        title_text = f"{self._style['icon']}  {getattr(self.item, 'title', 'Notice')}"
        title_label = ctk.CTkLabel(
            header,
            text=title_text,
            font=ui_font(14 if not self._compact else 13, "bold"),
            text_color=COLORS.text_primary,
            anchor="w",
            justify="left",
            wraplength=580,
        )
        title_label.pack(side="left", fill="x", expand=True)

        code = str(getattr(self.item, "code", "") or "").strip()
        if code:
            code_pill = ctk.CTkFrame(
                header,
                corner_radius=6,
                fg_color=COLORS.bg_code,
                border_width=1,
                border_color=self._style["border"],
            )
            code_pill.pack(side="right", padx=(10, 0))
            ctk.CTkLabel(
                code_pill,
                text=code,
                font=mono_font(11, "bold"),
                text_color=self._style["stripe"],
            ).pack(padx=8, pady=2)

        # Plain-English three-section explanation
        self._add_section(
            content,
            "WHAT HAPPENED",
            getattr(self.item, "what_happened", ""),
        )
        self._add_section(
            content,
            "WHY IT MATTERS",
            getattr(self.item, "why_it_matters", ""),
        )
        self._add_section(
            content,
            "HOW TO FIX IT",
            getattr(self.item, "how_to_fix", ""),
        )

        # Action bar: recovery CTA + collapsible technical details + inline Copy
        actions = ctk.CTkFrame(content, fg_color="transparent")
        actions.pack(fill="x", pady=(8, 0))

        recovery_action = getattr(self.item, "recovery_action", None)
        if recovery_action and self._on_recovery_action is not None:
            cta_label = RECOVERY_ACTION_LABELS.get(
                str(recovery_action),
                str(recovery_action).replace("_", " ").strip().title(),
            )
            cta_color = (
                COLORS.emerald
                if self._style["stripe"] != COLORS.danger_red
                else COLORS.info_blue
            )
            cta_hover = (
                COLORS.emerald_hover
                if self._style["stripe"] != COLORS.danger_red
                else COLORS.info_blue_hover
            )
            ctk.CTkButton(
                actions,
                text=cta_label,
                height=30,
                corner_radius=METRICS.button_radius,
                fg_color=cta_color,
                hover_color=cta_hover,
                text_color=COLORS.text_on_accent,
                font=ui_font(12, "bold"),
                command=self._invoke_recovery,
            ).pack(side="left", padx=(0, 8))

        technical = self._build_technical_text()
        if technical:
            self._details_toggle_btn = ctk.CTkButton(
                actions,
                text="▸ Technical Details",
                height=28,
                width=142,
                corner_radius=METRICS.button_radius,
                fg_color=COLORS.bg_card_alt,
                hover_color=COLORS.bg_card_hover,
                border_width=1,
                border_color=COLORS.border_subtle,
                text_color=COLORS.text_secondary,
                font=ui_font(12, "normal"),
                command=self._toggle_technical_details,
            )
            self._details_toggle_btn.pack(side="left", padx=(0, 8))

        self._copy_btn = ctk.CTkButton(
            actions,
            text="Copy Details",
            height=28,
            width=106,
            corner_radius=METRICS.button_radius,
            fg_color=COLORS.bg_card_alt,
            hover_color=COLORS.bg_card_hover,
            border_width=1,
            border_color=COLORS.border_subtle,
            text_color=COLORS.text_secondary,
            font=ui_font(12, "normal"),
            command=self._copy_details_to_clipboard,
        )
        self._copy_btn.pack(side="right")

        # Hidden read-only Consolas technical drawer (expanded on click)
        if technical:
            self._details_box = ctk.CTkTextbox(
                content,
                height=96,
                corner_radius=6,
                fg_color=COLORS.bg_code,
                border_width=1,
                border_color=COLORS.border_subtle,
                text_color=COLORS.text_secondary,
                font=mono_font(11),
                wrap="word",
            )
            self._details_box.insert("1.0", technical)
            self._details_box.configure(state="disabled")

    def _add_section(
        self,
        parent: ctk.CTkFrame,
        heading: str,
        body: str | None,
    ) -> None:
        """Render a labeled plain-English paragraph when text is provided.

        Args:
            parent: Container frame inside the card.
            heading: Short uppercase section heading.
            body: Plain-English explanation text.
        """
        cleaned = (body or "").strip()
        if not cleaned:
            return

        block = ctk.CTkFrame(parent, fg_color="transparent")
        block.pack(fill="x", pady=(6 if not self._compact else 4, 0))

        ctk.CTkLabel(
            block,
            text=heading,
            font=ui_font(10, "bold"),
            text_color=COLORS.text_muted,
            anchor="w",
        ).pack(fill="x")

        ctk.CTkLabel(
            block,
            text=cleaned,
            font=ui_font(12),
            text_color=COLORS.text_secondary,
            anchor="w",
            justify="left",
            wraplength=690,
        ).pack(fill="x", pady=(1, 0))

    # --------------------------------------------------------------------------
    # INTERACTIONS (ZERO BLOCKING POPUPS)
    # --------------------------------------------------------------------------

    def _build_technical_text(self) -> str:
        """Format stage, code, and technical details for display or clipboard.

        Returns:
            Plain text block suitable for monospace display.
        """
        lines: list[str] = []
        code = getattr(self.item, "code", "")
        stage = getattr(self.item, "stage", "")
        severity = getattr(self.item, "severity", "")
        sev_name = getattr(severity, "name", str(severity))
        if code or stage:
            lines.append(f"[{stage}] [{sev_name}] {code}".strip())
        details = (getattr(self.item, "technical_details", "") or "").strip()
        if details:
            lines.append(details)
        return "\n".join(lines).strip()

    def _toggle_technical_details(self) -> None:
        """Expand or collapse the inline monospace technical details box."""
        if self._details_box is None or self._details_toggle_btn is None:
            return

        self._details_visible = not self._details_visible
        if self._details_visible:
            self._details_box.pack(fill="x", pady=(8, 0))
            self._details_toggle_btn.configure(text="▾ Technical Details")
        else:
            self._details_box.pack_forget()
            self._details_toggle_btn.configure(text="▸ Technical Details")

    def _copy_details_to_clipboard(self) -> None:
        """Copy full diagnostic details to the clipboard with inline feedback."""
        payload_lines = [
            f"Code: {getattr(self.item, 'code', 'N/A')}",
            f"Title: {getattr(self.item, 'title', '')}",
            f"What Happened: {getattr(self.item, 'what_happened', '')}",
            f"Why It Matters: {getattr(self.item, 'why_it_matters', '')}",
            f"How To Fix It: {getattr(self.item, 'how_to_fix', '')}",
        ]
        technical = self._build_technical_text()
        if technical:
            payload_lines.append("Technical Details:")
            payload_lines.append(technical)

        clipboard_text = "\n".join(line for line in payload_lines if line)
        try:
            self.clipboard_clear()
            self.clipboard_append(clipboard_text)
            self.update_idletasks()
        except Exception:
            # Never crash if OS clipboard is momentarily locked by another app
            return

        if self._copy_btn is None:
            return

        if self._copy_reset_after_id is not None:
            try:
                self.after_cancel(self._copy_reset_after_id)
            except Exception:
                pass

        self._copy_btn.configure(
            text="Copied! ✓",
            fg_color=COLORS.emerald,
            hover_color=COLORS.emerald_hover,
            text_color=COLORS.text_on_accent,
            border_color=COLORS.emerald,
        )
        self._copy_reset_after_id = self.after(2000, self._reset_copy_button)

    def _reset_copy_button(self) -> None:
        """Restore the Copy Details button appearance after the 2-second confirmation."""
        self._copy_reset_after_id = None
        if self._copy_btn is not None and self._copy_btn.winfo_exists():
            self._copy_btn.configure(
                text="Copy Details",
                fg_color=COLORS.bg_card_alt,
                hover_color=COLORS.bg_card_hover,
                text_color=COLORS.text_secondary,
                border_color=COLORS.border_subtle,
            )

    def _invoke_recovery(self) -> None:
        """Trigger the registered inline recovery callback for this diagnostic."""
        action = getattr(self.item, "recovery_action", None)
        if action and self._on_recovery_action is not None:
            self._on_recovery_action(str(action), self.item)
