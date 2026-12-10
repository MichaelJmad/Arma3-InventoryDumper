"""Step 4 wizard view: Done! Put It On Your Server.

Presents a calm hero success banner with file size and non-destructive proof,
a one-click ``Open Folder`` button that highlights the exact ``.pbo`` in
Windows Explorer (``explorer /select,<pbo>``), a ready-to-paste ``server.cfg``
snippet card with inline ``Copied! ✓`` feedback, a numbered 3-step server
upload checklist, a redacted ``Save Debug Report`` exporter, and a
``Patch Another Mission`` reset button.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from tkinter import filedialog
from typing import Any

import customtkinter as ctk

from ui.steps import (
    WizardState,
    export_diagnostics_safe,
    is_antistasi_target,
    make_fallback_server_cfg_snippet,
)
from ui.theme import COLORS, METRICS, format_bytes, mono_font, ui_font


class Step4DoneView(ctk.CTkFrame):
    """Step 4 completion stage guiding the admin through server deployment."""

    def __init__(
        self,
        master: ctk.CTkBaseClass,
        app: Any,
        state: WizardState,
    ) -> None:
        """Initialize the Step 4 completion screen.

        Args:
            master: Parent stage frame inside ``MissionPatcherApp``.
            app: Main ``MissionPatcherApp`` controller.
            state: Shared ``WizardState`` instance.
        """
        super().__init__(master, fg_color="transparent")
        self.app = app
        self.state = state

        self._copy_reset_after_id: str | None = None
        self._save_reset_after_id: str | None = None
        self._current_snippet: str = ""
        self._current_output_pbo: Path | None = None

        self._scroll: ctk.CTkScrollableFrame | None = None
        self._filename_lbl: ctk.CTkLabel | None = None
        self._meta_lbl: ctk.CTkLabel | None = None
        self._unpacked_lbl: ctk.CTkLabel | None = None
        self._snippet_box: ctk.CTkTextbox | None = None
        self._copy_snippet_btn: ctk.CTkButton | None = None
        self._step1_lbl: ctk.CTkLabel | None = None
        self._step3_lbl: ctk.CTkLabel | None = None
        self._save_report_btn: ctk.CTkButton | None = None
        self._report_notice_lbl: ctk.CTkLabel | None = None

        self._build_ui()

    def destroy(self) -> None:
        """Cancel pending inline button timers before widget teardown."""
        for timer_attr in ("_copy_reset_after_id", "_save_reset_after_id"):
            timer_id = getattr(self, timer_attr, None)
            if timer_id is not None:
                try:
                    self.after_cancel(timer_id)
                except Exception:
                    pass
                setattr(self, timer_attr, None)
        super().destroy()

    # --------------------------------------------------------------------------
    # UI CONSTRUCTION
    # --------------------------------------------------------------------------

    def _build_ui(self) -> None:
        """Construct the Hero Success Card, server.cfg card, checklist & actions."""
        self._scroll = ctk.CTkScrollableFrame(
            self,
            fg_color="transparent",
            corner_radius=0,
        )
        self._scroll.pack(fill="both", expand=True, padx=METRICS.pad_outer, pady=(10, 6))

        # 1. Hero Success Banner
        hero = ctk.CTkFrame(
            self._scroll,
            corner_radius=METRICS.card_radius,
            fg_color=COLORS.tint_green,
            border_width=1,
            border_color=COLORS.tint_green_border,
        )
        hero.pack(fill="x", pady=(0, 12))

        hero_body = ctk.CTkFrame(hero, fg_color="transparent")
        hero_body.pack(fill="x", padx=16, pady=14)

        top_row = ctk.CTkFrame(hero_body, fg_color="transparent")
        top_row.pack(fill="x")

        title_col = ctk.CTkFrame(top_row, fg_color="transparent")
        title_col.pack(side="left", fill="x", expand=True)

        ctk.CTkLabel(
            title_col,
            text="✓  Done! Your Patched Mission Is Ready",
            font=ui_font(19, "bold"),
            text_color=COLORS.success_green,
            anchor="w",
        ).pack(fill="x")

        self._filename_lbl = ctk.CTkLabel(
            title_col,
            text="Antistasi_ID_Altis.Altis.pbo",
            font=mono_font(14, "bold"),
            text_color=COLORS.text_primary,
            anchor="w",
        )
        self._filename_lbl.pack(fill="x", pady=(4, 0))

        self._meta_lbl = ctk.CTkLabel(
            title_col,
            text="",
            font=ui_font(12),
            text_color=COLORS.text_secondary,
            anchor="w",
        )
        self._meta_lbl.pack(fill="x", pady=(2, 0))

        self._unpacked_lbl = ctk.CTkLabel(
            title_col,
            text="",
            font=mono_font(11),
            text_color=COLORS.text_muted,
            anchor="w",
        )

        # Open Folder CTA
        btn_col = ctk.CTkFrame(top_row, fg_color="transparent")
        btn_col.pack(side="right", padx=(12, 0))

        ctk.CTkButton(
            btn_col,
            text="📂  Open Folder",
            height=40,
            width=150,
            corner_radius=METRICS.button_radius,
            fg_color=COLORS.emerald,
            hover_color=COLORS.emerald_hover,
            text_color=COLORS.text_on_accent,
            font=ui_font(13, "bold"),
            command=self._open_output_folder,
        ).pack(pady=(4, 6))

        pill = ctk.CTkFrame(
            btn_col,
            corner_radius=6,
            fg_color=COLORS.bg_code,
            border_width=1,
            border_color=COLORS.tint_green_border,
        )
        pill.pack()
        ctk.CTkLabel(
            pill,
            text="🛡 Original untouched",
            font=ui_font(10, "bold"),
            text_color=COLORS.emerald_accent,
        ).pack(padx=8, pady=2)

        # 2. Ready-to-Paste server.cfg Snippet Card
        cfg_card = ctk.CTkFrame(
            self._scroll,
            corner_radius=METRICS.card_radius,
            fg_color=COLORS.bg_card,
            border_width=1,
            border_color=COLORS.border_subtle,
        )
        cfg_card.pack(fill="x", pady=(0, 12))

        cfg_body = ctk.CTkFrame(cfg_card, fg_color="transparent")
        cfg_body.pack(fill="x", padx=14, pady=12)

        cfg_header = ctk.CTkFrame(cfg_body, fg_color="transparent")
        cfg_header.pack(fill="x", pady=(0, 6))

        ctk.CTkLabel(
            cfg_header,
            text="Ready-to-Paste server.cfg Snippet",
            font=ui_font(14, "bold"),
            text_color=COLORS.text_primary,
        ).pack(side="left")

        self._copy_snippet_btn = ctk.CTkButton(
            cfg_header,
            text="Copy server.cfg Snippet",
            height=30,
            width=176,
            corner_radius=METRICS.button_radius,
            fg_color=COLORS.emerald,
            hover_color=COLORS.emerald_hover,
            text_color=COLORS.text_on_accent,
            font=ui_font(12, "bold"),
            command=self._copy_server_cfg_snippet,
        )
        self._copy_snippet_btn.pack(side="right")

        ctk.CTkLabel(
            cfg_body,
            text=(
                "Notice that Arma 3 requires leaving off '.pbo' in server.cfg — "
                "we already formatted this snippet for you:"
            ),
            font=ui_font(12),
            text_color=COLORS.text_secondary,
            anchor="w",
        ).pack(fill="x", pady=(0, 6))

        self._snippet_box = ctk.CTkTextbox(
            cfg_body,
            height=112,
            corner_radius=8,
            fg_color=COLORS.bg_code,
            border_width=1,
            border_color=COLORS.border_subtle,
            text_color=COLORS.emerald_accent,
            font=mono_font(12, "bold"),
            wrap="none",
        )
        self._snippet_box.configure(state="disabled")
        self._snippet_box.pack(fill="x")

        # 3. Numbered 3-Step Upload Checklist
        guide_card = ctk.CTkFrame(
            self._scroll,
            corner_radius=METRICS.card_radius,
            fg_color=COLORS.bg_card,
            border_width=1,
            border_color=COLORS.border_subtle,
        )
        guide_card.pack(fill="x", pady=(0, 12))

        guide_body = ctk.CTkFrame(guide_card, fg_color="transparent")
        guide_body.pack(fill="x", padx=14, pady=12)

        ctk.CTkLabel(
            guide_body,
            text="3-Step Server Upload Checklist",
            font=ui_font(14, "bold"),
            text_color=COLORS.text_primary,
            anchor="w",
        ).pack(fill="x", pady=(0, 8))

        self._step1_lbl = self._add_numbered_step(
            guide_body,
            "1",
            "Upload your new .pbo file into your server's mpmissions folder.",
        )
        self._add_numbered_step(
            guide_body,
            "2",
            "Paste the server.cfg snippet above (or pick the new mission in your host's control panel).",
        )
        self._step3_lbl = self._add_numbered_step(
            guide_body,
            "3",
            "Restart your server and play — joining players get Inventory Dumper automatically with zero extra mods!",
        )

        # 4. Bottom Utility Action Row
        util_row = ctk.CTkFrame(self._scroll, fg_color="transparent")
        util_row.pack(fill="x", pady=(2, 8))

        self._save_report_btn = ctk.CTkButton(
            util_row,
            text="Save Debug Report",
            height=36,
            width=164,
            corner_radius=METRICS.button_radius,
            fg_color=COLORS.bg_card,
            hover_color=COLORS.bg_card_hover,
            border_width=1,
            border_color=COLORS.border_strong,
            text_color=COLORS.text_primary,
            font=ui_font(12, "bold"),
            command=self._save_debug_report,
        )
        self._save_report_btn.pack(side="left")

        self._report_notice_lbl = ctk.CTkLabel(
            util_row,
            text="",
            font=ui_font(12),
            text_color=COLORS.emerald_accent,
        )
        self._report_notice_lbl.pack(side="left", padx=(12, 0))

        ctk.CTkButton(
            util_row,
            text="Patch Another Mission",
            height=36,
            width=184,
            corner_radius=METRICS.button_radius,
            fg_color=COLORS.info_blue,
            hover_color=COLORS.info_blue_hover,
            text_color=COLORS.text_on_accent,
            font=ui_font(13, "bold"),
            command=self._patch_another_mission,
        ).pack(side="right")

    def _add_numbered_step(
        self,
        parent: ctk.CTkFrame,
        number: str,
        text: str,
    ) -> ctk.CTkLabel:
        """Render a single numbered instruction row inside the upload checklist."""
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", pady=4)

        badge = ctk.CTkFrame(
            row,
            width=24,
            height=24,
            corner_radius=12,
            fg_color=COLORS.emerald,
        )
        badge.pack(side="left", padx=(0, 10))
        badge.pack_propagate(False)

        ctk.CTkLabel(
            badge,
            text=number,
            font=ui_font(11, "bold"),
            text_color=COLORS.text_on_accent,
        ).place(relx=0.5, rely=0.5, anchor="center")

        lbl = ctk.CTkLabel(
            row,
            text=text,
            font=ui_font(12),
            text_color=COLORS.text_primary,
            anchor="w",
            justify="left",
            wraplength=740,
        )
        lbl.pack(side="left", fill="x", expand=True)
        return lbl

    # --------------------------------------------------------------------------
    # STEP LIFECYCLE
    # --------------------------------------------------------------------------

    def on_enter(self) -> None:
        """Populate Step 4 widgets from ``WizardState.patch_result``."""
        result = self.state.patch_result
        if result is None:
            return

        output_pbo = Path(result.output_pbo) if result.output_pbo else None
        self._current_output_pbo = output_pbo

        if self._filename_lbl is not None:
            self._filename_lbl.configure(
                text=output_pbo.name if output_pbo else self.state.output_filename
            )

        size_str = format_bytes(result.output_size_bytes)
        sha_short = (result.output_sha256 or "")[:12]
        meta_parts = [f"Size: {size_str}"]
        if output_pbo is not None:
            meta_parts.append(f"Saved in: {output_pbo.parent}")
        if sha_short:
            meta_parts.append(f"SHA-256: {sha_short}...")
        if self._meta_lbl is not None:
            self._meta_lbl.configure(text="   •   ".join(meta_parts))

        if self._unpacked_lbl is not None:
            if result.unpacked_dir:
                self._unpacked_lbl.configure(
                    text=f"Eden unpacked copy: {result.unpacked_dir}"
                )
                self._unpacked_lbl.pack(fill="x", pady=(3, 0))
            else:
                self._unpacked_lbl.pack_forget()

        snippet = (result.server_cfg_snippet or "").strip()
        if not snippet:
            template_name = (
                result.server_cfg_template
                or (output_pbo.stem if output_pbo else self.state.output_filename)
            )
            snippet = make_fallback_server_cfg_snippet(template_name)
        self._current_snippet = snippet

        if self._snippet_box is not None:
            self._snippet_box.configure(state="normal")
            self._snippet_box.delete("1.0", "end")
            self._snippet_box.insert("1.0", snippet)
            self._snippet_box.configure(state="disabled")

        # Tailor upload checklist text cleanly for Antistasi vs. standalone missions
        pbo_display = output_pbo.name if output_pbo else self.state.output_filename
        if is_antistasi_target(self.state.selected_target):
            if self._step1_lbl is not None:
                self._step1_lbl.configure(
                    text=(
                        f"Upload {pbo_display} into your server's mpmissions folder. "
                        "Keep your Antistasi mod loaded on the server as usual — you "
                        "just don't need @InventoryDumper!"
                    )
                )
            if self._step3_lbl is not None:
                self._step3_lbl.configure(
                    text=(
                        "Restart your server and play — players get Inventory Dumper "
                        "automatically with zero extra mods, and your existing Antistasi "
                        "campaign saves stay 100% intact!"
                    )
                )
        else:
            if self._step1_lbl is not None:
                self._step1_lbl.configure(
                    text=f"Upload {pbo_display} into your server's mpmissions folder."
                )
            if self._step3_lbl is not None:
                self._step3_lbl.configure(
                    text=(
                        "Restart your server and play — joining players get Inventory "
                        "Dumper automatically with zero extra Steam Workshop downloads!"
                    )
                )

        if self._report_notice_lbl is not None:
            self._report_notice_lbl.configure(text="")

        self.app.set_status_pill(
            f"Success! {pbo_display} is ready for your server.", tone="success"
        )

    def can_continue(self) -> bool:
        """Step 4 is the final step; footer Continue is hidden on Step 4."""
        return False

    # --------------------------------------------------------------------------
    # USER ACTIONS
    # --------------------------------------------------------------------------

    def _open_output_folder(self) -> None:
        """Open Windows Explorer with the newly patched ``.pbo`` highlighted."""
        target = self._current_output_pbo
        if target is None:
            return
        try:
            if sys.platform == "win32":
                # [ARMA GOTCHA] Passing /select,<path> to explorer highlights
                # the exact .pbo so admins don't grab an older mission by mistake.
                subprocess.Popen(["explorer", f"/select,{target}"])
            elif sys.platform == "darwin":
                subprocess.Popen(["open", "-R", str(target)])
            else:
                subprocess.Popen(["xdg-open", str(target.parent)])
        except OSError:
            self.app.set_status_pill(
                f"Saved at: {target.parent}", tone="info"
            )

    def _copy_server_cfg_snippet(self) -> None:
        """Copy the ``server.cfg`` block to clipboard with inline ``Copied! ✓``."""
        if not self._current_snippet:
            return
        try:
            self.clipboard_clear()
            self.clipboard_append(self._current_snippet)
            self.update_idletasks()
        except Exception:
            return

        if self._copy_snippet_btn is None:
            return
        if self._copy_reset_after_id is not None:
            try:
                self.after_cancel(self._copy_reset_after_id)
            except Exception:
                pass
        self._copy_snippet_btn.configure(
            text="Copied! ✓",
            fg_color=COLORS.success_green,
            hover_color=COLORS.emerald,
        )
        self._copy_reset_after_id = self.after(2000, self._reset_copy_snippet_btn)

    def _reset_copy_snippet_btn(self) -> None:
        """Restore the Copy snippet button label after 2 seconds."""
        self._copy_reset_after_id = None
        if self._copy_snippet_btn is not None and self._copy_snippet_btn.winfo_exists():
            self._copy_snippet_btn.configure(
                text="Copy server.cfg Snippet",
                fg_color=COLORS.emerald,
                hover_color=COLORS.emerald_hover,
            )

    def _save_debug_report(self) -> None:
        """Export a redacted support diagnostics report with inline confirmation."""
        dest = filedialog.asksaveasfilename(
            title="Save Support Debug Report",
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
        except OSError as exc:
            if self._report_notice_lbl is not None:
                self._report_notice_lbl.configure(
                    text=f"Could not save report: {exc}",
                    text_color=COLORS.danger_red,
                )
            return

        if self._report_notice_lbl is not None:
            self._report_notice_lbl.configure(
                text=f"Saved {saved.name} ✓",
                text_color=COLORS.success_green,
            )
        if self._save_report_btn is not None:
            if self._save_reset_after_id is not None:
                try:
                    self.after_cancel(self._save_reset_after_id)
                except Exception:
                    pass
            self._save_report_btn.configure(text="Saved! ✓")
            self._save_reset_after_id = self.after(2000, self._reset_save_report_btn)

    def _reset_save_report_btn(self) -> None:
        """Restore the Save Debug Report button text after 2 seconds."""
        self._save_reset_after_id = None
        if self._save_report_btn is not None and self._save_report_btn.winfo_exists():
            self._save_report_btn.configure(text="Save Debug Report")

    def _patch_another_mission(self) -> None:
        """Reset per-mission choices and return cleanly to Step 1."""
        self.state.reset_for_new_mission()
        self.app.go_to_step(1)
