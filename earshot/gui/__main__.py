"""Earshot's window. It runs the earshot command line and shows what it hears and answers."""

import argparse
import sys

from PySide6.QtWidgets import QApplication

from earshot.gui import theme
from earshot.gui.window import MainWindow


def main():
    parser = argparse.ArgumentParser(prog="earshot-gui", description=__doc__)
    parser.add_argument("--font", help="font to use instead of the system's, such as 'Inter 11'")
    parser.add_argument("--theme", choices=["system", "light", "dark"], default="system")
    args = parser.parse_args()

    app = QApplication(sys.argv[:1])
    app.setApplicationName("Earshot")
    app.setDesktopFileName("earshot")
    app.setStyle("Fusion")
    base = theme.system_font()
    font = theme.parse_font(args.font, base.pointSizeF()) if args.font else base
    app.setFont(font)
    dark = theme.prefers_dark(app) if args.theme == "system" else args.theme == "dark"
    colors = theme.DARK if dark else theme.LIGHT
    app.setPalette(theme.palette(colors))
    app.setStyleSheet(theme.style_sheet(colors))

    window = MainWindow(font, colors)
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
