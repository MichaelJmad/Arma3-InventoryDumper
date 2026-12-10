"""Dark and Emerald design system tokens for the Inventory Dumper Mission Patcher.

Centralizes all color constants, traffic-light surface tints, typography
factories, and layout metrics so every wizard step and widget shares one
consistent visual language. Pure presentation layer with zero side effects on
user files.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import customtkinter as ctk

# ==============================================================================
# COLOR PALETTE & TRAFFIC-LIGHT SURFACE TINTS
# ==============================================================================


@dataclass(frozen=True)
class ThemeColors:
    """Immutable color palette tokens for the dark-mode wizard interface."""

    # Core window and surface elevation tokens
    bg_window: str = "#15181C"
    bg_chrome: str = "#1C2026"
    bg_card: str = "#2B2B2B"  # CustomTkinter gray17 equivalent
    bg_card_alt: str = "#23272E"
    bg_card_hover: str = "#343942"
    bg_input: str = "#1A1E24"
    bg_code: str = "#14181D"

    # Structural borders
    border_subtle: str = "#383E47"
    border_strong: str = "#4D5562"

    # Primary brand emerald accents
    emerald: str = "#2AA876"
    emerald_hover: str = "#207B57"
    emerald_accent: str = "#2CC985"

    # Semantic signal colors
    info_blue: str = "#3B8ED0"
    info_blue_hover: str = "#2D73AD"
    amber: str = "#F39C12"
    amber_hover: str = "#C97E0C"
    success_green: str = "#2ECC71"
    danger_red: str = "#E74C3C"
    danger_red_hover: str = "#C0392B"

    # Traffic-light surface tints and borders
    tint_green: str = "#182921"
    tint_green_border: str = "#295C44"
    tint_amber: str = "#2B2416"
    tint_amber_border: str = "#7C5A1B"
    tint_red: str = "#2C1919"
    tint_red_border: str = "#7E2D2D"
    tint_blue: str = "#162432"
    tint_blue_border: str = "#2B5A80"

    # Typography colors
    text_primary: str = "#F2F5F9"
    text_secondary: str = "#B8C1CE"
    text_muted: str = "#848F9E"
    text_on_accent: str = "#FFFFFF"


@dataclass(frozen=True)
class ThemeMetrics:
    """Layout dimensions and spacing invariants for the 4-step wizard."""

    window_width: int = 920
    window_height: int = 700
    min_width: int = 820
    min_height: int = 620
    header_height: int = 64
    stepper_height: int = 52
    footer_height: int = 62
    card_radius: int = 10
    pill_radius: int = 8
    button_radius: int = 8
    pad_outer: int = 18
    pad_card: int = 14


COLORS = ThemeColors()
METRICS = ThemeMetrics()

FONT_FAMILY_UI = "Segoe UI"
FONT_FAMILY_MONO = "Consolas"

# ==============================================================================
# THEME APPLICATION & FONT HELPERS
# ==============================================================================


def apply_theme() -> None:
    """Configure CustomTkinter global appearance and default accent theme.

    Must be called before instantiating the root ``CTk`` application window.
    """
    ctk.set_appearance_mode("dark")
    ctk.set_default_color_theme("green")


def ui_font(size: int = 13, weight: str = "normal") -> ctk.CTkFont:
    """Create a proportional UI font using the application sans-serif family.

    Args:
        size: Point size of the font.
        weight: Font weight, typically ``"normal"`` or ``"bold"``.

    Returns:
        Configured ``CTkFont`` instance.
    """
    return ctk.CTkFont(family=FONT_FAMILY_UI, size=size, weight=weight)


def mono_font(size: int = 12, weight: str = "normal") -> ctk.CTkFont:
    """Create a monospace font for filenames, paths, snippets, and diagnostics.

    Args:
        size: Point size of the font.
        weight: Font weight, typically ``"normal"`` or ``"bold"``.

    Returns:
        Configured monospace ``CTkFont`` instance.
    """
    return ctk.CTkFont(family=FONT_FAMILY_MONO, size=size, weight=weight)


# ==============================================================================
# SEVERITY & DISPLAY FORMATTING UTILITIES
# ==============================================================================


def severity_style(severity: Any) -> dict[str, str]:
    """Resolve visual tokens for a ``Severity`` enum or status string.

    Accepts ``Severity`` enum members (``INFO``, ``WARNING``, ``FATAL``) as
    well as lowercase string names (including ``"success"`` and ``"pass"``) so
    both core diagnostics and pre-flight check rows map consistently.

    Args:
        severity: ``Severity`` enum value or string identifier.

    Returns:
        Dictionary with keys ``stripe``, ``bg``, ``border``, ``badge_fg``,
        ``icon``, and ``label``.
    """
    raw_name = getattr(severity, "name", str(severity)).strip().upper()

    if raw_name in ("FATAL", "ERROR", "FAIL", "RED"):
        return {
            "stripe": COLORS.danger_red,
            "bg": COLORS.tint_red,
            "border": COLORS.tint_red_border,
            "badge_fg": COLORS.danger_red,
            "icon": "✖",
            "label": "ACTION REQUIRED",
        }
    if raw_name in ("WARNING", "WARN", "AMBER"):
        return {
            "stripe": COLORS.amber,
            "bg": COLORS.tint_amber,
            "border": COLORS.tint_amber_border,
            "badge_fg": COLORS.amber,
            "icon": "⚠",
            "label": "HEADS UP",
        }
    if raw_name in ("SUCCESS", "PASS", "OK", "GREEN"):
        return {
            "stripe": COLORS.success_green,
            "bg": COLORS.tint_green,
            "border": COLORS.tint_green_border,
            "badge_fg": COLORS.emerald,
            "icon": "✓",
            "label": "PASSED",
        }
    return {
        "stripe": COLORS.info_blue,
        "bg": COLORS.tint_blue,
        "border": COLORS.tint_blue_border,
        "badge_fg": COLORS.info_blue,
        "icon": "ℹ",
        "label": "INFO",
    }


def format_bytes(num_bytes: int | float | None) -> str:
    """Format a byte count into a human-readable size string.

    Args:
        num_bytes: File or archive size in bytes.

    Returns:
        Compact formatted string such as ``"1.84 MB"`` or ``"42.0 KB"``.
    """
    if num_bytes is None or num_bytes < 0:
        return "0 B"
    value = float(num_bytes)
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1024.0 or unit == "GB":
            if unit == "B":
                return f"{int(value)} B"
            return f"{value:.2f} {unit}" if value < 10 else f"{value:.1f} {unit}"
        value /= 1024.0
    return f"{num_bytes} B"
