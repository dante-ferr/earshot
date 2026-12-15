"""The look: the system's font, light or dark colours following the system, and the style sheet."""

import os
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QPalette

WEIGHTS = {
    "thin": QFont.Weight.Thin, "hairline": QFont.Weight.Thin,
    "extralight": QFont.Weight.ExtraLight, "ultralight": QFont.Weight.ExtraLight,
    "light": QFont.Weight.Light, "book": QFont.Weight.Normal, "regular": QFont.Weight.Normal,
    "normal": QFont.Weight.Normal, "medium": QFont.Weight.Medium,
    "semibold": QFont.Weight.DemiBold, "demibold": QFont.Weight.DemiBold,
    "bold": QFont.Weight.Bold, "extrabold": QFont.Weight.ExtraBold,
    "ultrabold": QFont.Weight.ExtraBold, "black": QFont.Weight.Black, "heavy": QFont.Weight.Black,
}


def _gsettings(key):
    if not shutil.which("gsettings"):
        return None
    result = subprocess.run(["gsettings", "get", "org.gnome.desktop.interface", key],
                            capture_output=True, text=True, check=False)
    return result.stdout.strip().strip("'") or None if result.returncode == 0 else None


def parse_font(description, fallback_size):
    """A font from a description such as 'Noto Sans Semi-Bold Italic 11' (GTK's format)."""
    words = description.split()
    size = fallback_size
    if words and re.fullmatch(r"\d+(\.\d+)?", words[-1]):
        size = float(words.pop())
    weight, italic = None, False
    while len(words) > 1:
        word = words[-1].lower().replace("-", "")
        if word in ("italic", "oblique"):
            italic = True
        elif word in WEIGHTS and weight is None:
            weight = WEIGHTS[word]
        else:
            break
        words.pop()
    font = QFont(" ".join(words))
    font.setPointSizeF(size)
    if weight is not None:
        font.setWeight(weight)
    font.setItalic(italic)
    return font


def _config_value(path, section, key):
    """A value from an INI-style file such as qt6ct.conf or kdeglobals, or None."""
    if not path.is_file():
        return None
    current = None
    for line in path.read_text(errors="replace").splitlines():
        line = line.strip()
        if line.startswith("["):
            current = line.strip("[]")
        elif current == section and "=" in line:
            name, value = line.split("=", 1)
            if name.strip() == key:
                return value.strip().strip('"') or None
    return None


def _qt_settings_font():
    """The font set for Qt apps in qt6ct, qt5ct or KDE.

    PySide6 carries its own Qt, which cannot load the system's platform theme plugins, so their
    settings are read here.
    """
    config = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    theme = os.environ.get("QT_QPA_PLATFORMTHEME", "").lower()
    if theme in ("qt5ct", "qt6ct"):
        value = _config_value(config / theme / f"{theme}.conf", "Fonts", "general")
    elif "kde" in os.environ.get("XDG_CURRENT_DESKTOP", "").lower() or theme == "kde":
        value = _config_value(config / "kdeglobals", "General", "font")
    else:
        value = None
    font = QFont()
    return font if value and font.fromString(value) else None


def _available(font):
    return font is not None and QFontDatabase.hasFamily(font.family())


def system_font():
    """The font the desktop uses for interfaces."""
    if _available(font := _qt_settings_font()):
        return font
    qt_font = QFontDatabase.systemFont(QFontDatabase.SystemFont.GeneralFont)
    # GNOME and most other desktops (and wlroots setups) keep it in the GTK settings.
    if description := _gsettings("font-name"):
        if _available(font := parse_font(description, qt_font.pointSizeF())):
            return font
    return qt_font


def scaled(font, factor=1.0, weight=None):
    font = QFont(font)
    font.setPointSizeF(font.pointSizeF() * factor)
    if weight is not None:
        font.setWeight(weight)
    return font


def prefers_dark(app):
    setting = _gsettings("color-scheme")
    if setting in ("prefer-dark", "prefer-light"):
        return setting == "prefer-dark"
    scheme = app.styleHints().colorScheme()
    if scheme != Qt.ColorScheme.Unknown:
        return scheme == Qt.ColorScheme.Dark
    return app.palette().window().color().lightness() < 128


@dataclass(frozen=True)
class Colors:
    background: str
    panel: str
    raised: str
    border: str
    hover: str
    text: str
    muted: str
    faint: str
    accent: str
    accent_hover: str
    accent_soft: str
    on_accent: str
    ok: str
    busy: str
    danger: str
    danger_soft: str


DARK = Colors(
    background="#131417", panel="#1a1b1f", raised="#212227", border="#2b2c32", hover="#25262c",
    text="#ececf1", muted="#9a9ba5", faint="#62646d", accent="#8f80ff", accent_hover="#a194ff",
    accent_soft="#2a2744", on_accent="#ffffff", ok="#4ade80", busy="#fbbf24", danger="#f87171",
    danger_soft="#3a1f22",
)
LIGHT = Colors(
    background="#f5f5f7", panel="#ffffff", raised="#fafafb", border="#e3e3e8", hover="#f2f2f6",
    text="#18181b", muted="#686873", faint="#a1a1aa", accent="#6352ee", accent_hover="#5443e0",
    accent_soft="#eeebff", on_accent="#ffffff", ok="#16a34a", busy="#d97706", danger="#dc2626",
    danger_soft="#fdecec",
)


def palette(c):
    p = QPalette()
    for role, color in [
        (QPalette.ColorRole.Window, c.background), (QPalette.ColorRole.Base, c.panel),
        (QPalette.ColorRole.AlternateBase, c.raised), (QPalette.ColorRole.Button, c.raised),
        (QPalette.ColorRole.Text, c.text), (QPalette.ColorRole.WindowText, c.text),
        (QPalette.ColorRole.ButtonText, c.text), (QPalette.ColorRole.PlaceholderText, c.faint),
        (QPalette.ColorRole.Highlight, c.accent), (QPalette.ColorRole.HighlightedText, c.on_accent),
        (QPalette.ColorRole.ToolTipBase, c.raised), (QPalette.ColorRole.ToolTipText, c.text),
        (QPalette.ColorRole.Link, c.accent),
    ]:
        p.setColor(role, QColor(color))
    p.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text, QColor(c.faint))
    p.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.ButtonText, QColor(c.faint))
    return p


def style_sheet(c):
    """No font families here, so the system font set on the application applies everywhere."""
    return f"""
QMainWindow, QDialog {{ background: {c.background}; }}
QWidget {{ color: {c.text}; }}
QToolTip {{ background: {c.raised}; color: {c.text}; border: 1px solid {c.border};
    padding: 4px 6px; border-radius: 6px; }}

#header {{ background: {c.background}; border-bottom: 1px solid {c.border}; }}
#wordmark {{ color: {c.text}; }}
#chip {{ background: {c.raised}; border: 1px solid {c.border}; border-radius: 11px;
    padding: 3px 10px; color: {c.muted}; }}
#status {{ color: {c.muted}; }}

#panel {{ background: {c.panel}; border: 1px solid {c.border}; border-radius: 14px; }}
#panelTitle {{ color: {c.muted}; letter-spacing: 0.6px; }}
#panelHint {{ color: {c.faint}; }}
#empty {{ color: {c.faint}; }}

QScrollArea, QScrollArea > QWidget > QWidget {{ background: transparent; border: none; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {c.border}; border-radius: 3px; min-height: 32px; }}
QScrollBar::handle:vertical:hover {{ background: {c.faint}; }}
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{
    background: none; height: 0; }}

#line {{ border-radius: 8px; }}
#line[clickable="true"]:hover {{ background: {c.hover}; }}
#line[asked="true"] {{ background: {c.accent_soft}; }}
#lineNumber {{ color: {c.faint}; }}
#lineHint {{ color: {c.accent}; }}
#live {{ background: {c.accent_soft}; border: 1px solid {c.accent}; border-radius: 10px; }}
#live[clickable="true"]:hover {{ background: {c.hover}; }}
#liveTag {{ color: {c.accent}; }}
#liveText {{ font-style: italic; }}

#card {{ background: {c.raised}; border: 1px solid {c.border}; border-radius: 12px; }}
#card[failed="true"] {{ background: {c.danger_soft}; }}
#tag {{ background: {c.accent_soft}; color: {c.accent}; border-radius: 6px; padding: 2px 8px; }}
#cardTime {{ color: {c.faint}; }}
#quote {{ color: {c.muted}; border-left: 2px solid {c.border}; padding-left: 8px; }}
#thinking {{ color: {c.muted}; }}
#errorText {{ color: {c.danger}; }}

#banner {{ background: {c.danger_soft}; border: 1px solid {c.danger}; border-radius: 10px; }}
#loginBanner {{ background: {c.accent_soft}; border: 1px solid {c.accent}; border-radius: 10px; }}
#bannerText {{ color: {c.text}; }}

QPushButton {{ background: {c.raised}; border: 1px solid {c.border}; border-radius: 8px;
    padding: 6px 14px; }}
QPushButton:hover {{ background: {c.hover}; }}
QPushButton:disabled {{ color: {c.faint}; }}
QPushButton#primary {{ background: {c.accent}; border-color: {c.accent}; color: {c.on_accent}; }}
QPushButton#primary:hover {{ background: {c.accent_hover}; border-color: {c.accent_hover}; }}
QPushButton#primary[running="true"] {{ background: {c.raised}; border-color: {c.border};
    color: {c.text}; }}
QPushButton#primary[running="true"]:hover {{ background: {c.hover}; }}
QPushButton#flat {{ background: transparent; border: none; color: {c.muted}; padding: 4px 8px; }}
QPushButton#flat:hover {{ color: {c.text}; background: {c.hover}; }}

QLineEdit, QComboBox {{ background: {c.panel}; border: 1px solid {c.border}; border-radius: 8px;
    padding: 6px 10px; selection-background-color: {c.accent}; }}
QLineEdit:focus, QComboBox:focus {{ border-color: {c.accent}; }}
QComboBox {{ combobox-popup: 0; }}
QComboBox::drop-down {{ border: none; width: 22px; }}
QComboBox::down-arrow {{ image: none; width: 0; height: 0;
    border-left: 4px solid transparent; border-right: 4px solid transparent;
    border-top: 5px solid {c.muted}; }}
QComboBox QAbstractItemView {{ background: {c.panel}; color: {c.text};
    border: 1px solid {c.border}; outline: none; }}
QComboBox QAbstractItemView::item {{ color: {c.text}; min-height: 28px; padding: 4px 10px; }}
QComboBox QAbstractItemView::item:selected {{ background: {c.accent_soft}; color: {c.text}; }}
QCheckBox {{ spacing: 8px; }}
QCheckBox::indicator {{ width: 14px; height: 14px; border: 1px solid {c.faint};
    border-radius: 4px; background: {c.panel}; }}
QCheckBox::indicator:checked {{ background: {c.accent}; border-color: {c.accent}; }}
#formHint {{ color: {c.faint}; }}
QSplitter::handle {{ background: transparent; }}
"""
