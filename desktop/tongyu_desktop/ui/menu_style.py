"""Shared presentation rules for native popup menus."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QMenu


def prepare_popup_menu(menu: QMenu) -> QMenu:
    """Apply the WorkBuddy popup surface without changing menu behavior.

    Qt's native popup shadow is rectangular on Windows and remains visible
    outside a rounded QSS surface.  Disable that platform shadow and let the
    translucent QMenu surface own its corners instead.
    """
    menu.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
    # QMenu ignores NoDropShadowWindowHint when it is added through
    # setWindowFlag(); preserve the popup flags and set the complete mask.
    menu.setWindowFlags(
        menu.windowFlags()
        | Qt.WindowType.FramelessWindowHint
        | Qt.WindowType.NoDropShadowWindowHint
    )
    return menu
