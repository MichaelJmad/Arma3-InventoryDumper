"""Searchable inline map picker widget for multi-map Arma 3 PBO packs.

Revealed inside Step 1 whenever the user selects an Antistasi map pack (such
as Antistasi Ultimate's 71-map ``maps.pbo``) or another multi-mission addon
pack. Pins popular terrains (Altis, Malden, Tanoa, Enoch/Livonia) at the top
when the search box is empty so server admins can find their terrain in one
click without scrolling through 70+ entries.
"""

from __future__ import annotations

from typing import Any, Callable

import customtkinter as ctk

from ui.theme import COLORS, METRICS, format_bytes, mono_font, ui_font

# ==============================================================================
# POPULAR ARMA 3 TERRAIN PINNING ORDER
# ==============================================================================

# [ARMA GOTCHA] Livonia's internal Arma 3 worldName is "Enoch" (not "Livonia"),
# so matching world_name case-insensitively against "enoch" pins Livonia cleanly.
POPULAR_WORLD_ORDER: tuple[str, ...] = ("altis", "malden", "tanoa", "enoch")

WORLD_FRIENDLY_ALIASES: dict[str, str] = {
    "enoch": "Livonia (Enoch)",
}


class MapPicker(ctk.CTkFrame):
    """Inline searchable list of ``MapEntry`` items inside a multi-map pack.

    Attributes:
        selected_map: Currently selected ``MapEntry`` object, or ``None``.
    """

    def __init__(
        self,
        master: ctk.CTkBaseClass,
        on_select: Callable[[Any], None],
        height: int = 230,
    ) -> None:
        """Initialize the searchable map picker.

        Args:
            master: Parent container widget.
            on_select: Callback invoked with the chosen ``MapEntry``.
            height: Height in pixels of the inner scrollable list.
        """
        super().__init__(
            master,
            corner_radius=METRICS.card_radius,
            fg_color=COLORS.bg_card,
            border_width=1,
            border_color=COLORS.border_subtle,
        )

        self._on_select = on_select
        self._list_height = height
        self._all_maps: list[Any] = []
        self.selected_map: Any | None = None
        self._row_frames: dict[str, ctk.CTkFrame] = {}
        self._row_badges: dict[str, ctk.CTkLabel] = {}

        self._search_var = ctk.StringVar(value="")
        self._search_var.trace_add("write", self._on_search_changed)

        self._count_label: ctk.CTkLabel | None = None
        self._clear_btn: ctk.CTkButton | None = None
        self._scroll_frame: ctk.CTkScrollableFrame | None = None

        self._build_ui()

    # --------------------------------------------------------------------------
    # UI CONSTRUCTION
    # --------------------------------------------------------------------------

    def _build_ui(self) -> None:
        """Build the header, search bar, and scrollable map list."""
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=14, pady=(12, 6))

        ctk.CTkLabel(
            header,
            text="Choose Which Map to Extract & Patch",
            font=ui_font(14, "bold"),
            text_color=COLORS.text_primary,
        ).pack(side="left")

        self._count_label = ctk.CTkLabel(
            header,
            text="0 maps",
            font=ui_font(12),
            text_color=COLORS.text_muted,
        )
        self._count_label.pack(side="right")

        # Search bar with inline clear button
        search_row = ctk.CTkFrame(self, fg_color="transparent")
        search_row.pack(fill="x", padx=14, pady=(0, 8))

        search_entry = ctk.CTkEntry(
            search_row,
            textvariable=self._search_var,
            placeholder_text="Search by map or terrain (e.g. Altis, Tanoa, Malden, Livonia, Chernarus)...",
            height=34,
            corner_radius=METRICS.button_radius,
            fg_color=COLORS.bg_input,
            border_color=COLORS.border_subtle,
            text_color=COLORS.text_primary,
            font=ui_font(12),
        )
        search_entry.pack(side="left", fill="x", expand=True)

        self._clear_btn = ctk.CTkButton(
            search_row,
            text="Clear",
            width=64,
            height=34,
            corner_radius=METRICS.button_radius,
            fg_color=COLORS.bg_card_alt,
            hover_color=COLORS.bg_card_hover,
            border_width=1,
            border_color=COLORS.border_subtle,
            text_color=COLORS.text_secondary,
            font=ui_font(12),
            command=self._clear_search,
        )
        self._clear_btn.pack(side="left", padx=(8, 0))

        self._scroll_frame = ctk.CTkScrollableFrame(
            self,
            height=self._list_height,
            corner_radius=8,
            fg_color=COLORS.bg_input,
            border_width=1,
            border_color=COLORS.border_subtle,
        )
        self._scroll_frame.pack(fill="both", expand=True, padx=14, pady=(0, 12))

    # --------------------------------------------------------------------------
    # PUBLIC DATA API
    # --------------------------------------------------------------------------

    def set_maps(
        self,
        maps: list[Any],
        preselect_folder: str | None = None,
    ) -> None:
        """Populate the map picker with ``MapEntry`` items from a detected pack.

        Args:
            maps: Sequence of ``MapEntry`` objects discovered inside the PBO.
            preselect_folder: Optional ``folder_name`` to pre-select (for
                example when returning from Step 2 to Step 1).
        """
        self._all_maps = list(maps or [])
        self.selected_map = None

        if preselect_folder:
            for entry in self._all_maps:
                if entry.folder_name.lower() == preselect_folder.lower():
                    self.selected_map = entry
                    break

        self._search_var.set("")
        self._render_rows()

    def get_selected_map(self) -> Any | None:
        """Return the currently selected ``MapEntry``, or ``None``."""
        return self.selected_map

    # --------------------------------------------------------------------------
    # FILTERING, PINNING & ROW RENDERING
    # --------------------------------------------------------------------------

    def _clear_search(self) -> None:
        """Reset the search box to show popular pinned maps first."""
        self._search_var.set("")

    def _on_search_changed(self, *_args: object) -> None:
        """Re-filter visible map rows whenever the search query changes."""
        self._render_rows()

    def _matches_query(self, entry: Any, query: str) -> bool:
        """Check whether a ``MapEntry`` matches the user's search phrase.

        Matches against display title, terrain ``world_name``, friendly terrain
        aliases (such as ``"Livonia"`` for ``"Enoch"``), and raw folder name.

        Args:
            entry: ``MapEntry`` candidate.
            query: Lowercased search text.

        Returns:
            ``True`` when the entry should remain visible.
        """
        world_lower = str(getattr(entry, "world_name", "")).lower()
        alias = WORLD_FRIENDLY_ALIASES.get(world_lower, "").lower()
        haystack = " ".join(
            [
                str(getattr(entry, "display_title", "")).lower(),
                str(getattr(entry, "template_name", "")).lower(),
                str(getattr(entry, "folder_name", "")).lower(),
                world_lower,
                alias,
            ]
        )
        return all(token in haystack for token in query.split())

    def _render_rows(self) -> None:
        """Rebuild the scrollable list with pinned popular maps at top."""
        if self._scroll_frame is None:
            return

        for child in self._scroll_frame.winfo_children():
            child.destroy()
        self._row_frames.clear()
        self._row_badges.clear()

        query = self._search_var.get().strip().lower()
        if query:
            filtered = [m for m in self._all_maps if self._matches_query(m, query)]
            filtered.sort(key=lambda m: str(m.display_title or m.folder_name).lower())
            pinned: list[Any] = []
            others = filtered
        else:
            pinned_by_world: dict[str, list[Any]] = {w: [] for w in POPULAR_WORLD_ORDER}
            others = []
            for entry in self._all_maps:
                world_key = str(getattr(entry, "world_name", "")).lower()
                if world_key in pinned_by_world:
                    pinned_by_world[world_key].append(entry)
                else:
                    others.append(entry)

            pinned = []
            for world_key in POPULAR_WORLD_ORDER:
                pinned.extend(
                    sorted(
                        pinned_by_world[world_key],
                        key=lambda m: str(m.display_title or m.folder_name).lower(),
                    )
                )
            others.sort(key=lambda m: str(m.display_title or m.folder_name).lower())

        total_shown = len(pinned) + len(others)
        if self._count_label is not None:
            if query:
                self._count_label.configure(
                    text=f"Showing {total_shown} of {len(self._all_maps)} maps"
                )
            else:
                self._count_label.configure(text=f"{len(self._all_maps)} maps ready")

        if total_shown == 0:
            ctk.CTkLabel(
                self._scroll_frame,
                text="No maps matched your search. Try another terrain name or click Clear.",
                font=ui_font(12),
                text_color=COLORS.text_muted,
            ).pack(pady=24)
            return

        if pinned:
            self._add_group_header("★  Popular Maps")
            for entry in pinned:
                self._add_map_row(entry)

        if others:
            header_text = (
                "Matching Maps"
                if query
                else ("All Other Maps (A–Z)" if pinned else "Available Maps (A–Z)")
            )
            self._add_group_header(header_text)
            for entry in others:
                self._add_map_row(entry)

    def _add_group_header(self, label: str) -> None:
        """Add a subtle uppercase group separator inside the map list."""
        if self._scroll_frame is None:
            return
        ctk.CTkLabel(
            self._scroll_frame,
            text=label,
            font=ui_font(11, "bold"),
            text_color=COLORS.text_muted,
            anchor="w",
        ).pack(fill="x", padx=6, pady=(8, 4))

    def _add_map_row(self, entry: Any) -> None:
        """Render a single clickable map card inside the scrollable list.

        Args:
            entry: ``MapEntry`` to render.
        """
        if self._scroll_frame is None:
            return

        folder_key = str(entry.folder_name)
        is_selected = (
            self.selected_map is not None
            and str(self.selected_map.folder_name) == folder_key
        )

        row = ctk.CTkFrame(
            self._scroll_frame,
            corner_radius=8,
            fg_color=COLORS.tint_green if is_selected else COLORS.bg_card_alt,
            border_width=1,
            border_color=COLORS.emerald_accent if is_selected else COLORS.border_subtle,
            cursor="hand2",
        )
        row.pack(fill="x", padx=4, pady=3)

        left = ctk.CTkFrame(row, fg_color="transparent")
        left.pack(side="left", fill="x", expand=True, padx=10, pady=7)

        world_name = str(getattr(entry, "world_name", ""))
        friendly_world = WORLD_FRIENDLY_ALIASES.get(world_name.lower(), world_name)
        title_str = str(getattr(entry, "display_title", "") or folder_key)
        if friendly_world and friendly_world.lower() not in title_str.lower():
            title_display = f"{friendly_world} — {title_str}"
        else:
            title_display = title_str

        title_lbl = ctk.CTkLabel(
            left,
            text=title_display,
            font=ui_font(13, "bold"),
            text_color=COLORS.text_primary,
            anchor="w",
        )
        title_lbl.pack(fill="x")

        meta_parts = [
            folder_key,
            f"{getattr(entry, 'file_count', 0)} files",
            format_bytes(getattr(entry, "total_bytes", 0)),
        ]
        if getattr(entry, "is_binary_sqm", False):
            meta_parts.append("Binary mission.sqm (safe passthrough)")

        sub_lbl = ctk.CTkLabel(
            left,
            text="  •  ".join(meta_parts),
            font=mono_font(11),
            text_color=COLORS.text_muted,
            anchor="w",
        )
        sub_lbl.pack(fill="x", pady=(1, 0))

        badge = ctk.CTkLabel(
            row,
            text="Selected ✓" if is_selected else "Select",
            font=ui_font(12, "bold" if is_selected else "normal"),
            text_color=COLORS.emerald_accent if is_selected else COLORS.text_muted,
        )
        badge.pack(side="right", padx=12)

        self._row_frames[folder_key] = row
        self._row_badges[folder_key] = badge

        for widget in (row, left, title_lbl, sub_lbl, badge):
            widget.bind("<Button-1>", lambda _evt, m=entry: self._select_entry(m))

    def _select_entry(self, entry: Any) -> None:
        """Highlight the clicked map row and notify the parent step.

        Args:
            entry: Chosen ``MapEntry``.
        """
        self.selected_map = entry
        selected_key = str(entry.folder_name)

        for key, frame in self._row_frames.items():
            active = key == selected_key
            frame.configure(
                fg_color=COLORS.tint_green if active else COLORS.bg_card_alt,
                border_color=COLORS.emerald_accent if active else COLORS.border_subtle,
            )
            badge = self._row_badges.get(key)
            if badge is not None:
                badge.configure(
                    text="Selected ✓" if active else "Select",
                    font=ui_font(12, "bold" if active else "normal"),
                    text_color=COLORS.emerald_accent if active else COLORS.text_muted,
                )

        self._on_select(entry)
