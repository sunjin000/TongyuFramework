"""Native Qt presentation improvements; no backend dependency."""
from PySide6.QtCore import QRect, QSize, Qt
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import QStyledItemDelegate, QStyle
from .presentation618 import RECENT_HEIGHT, recent_date


class RecentDelegate(QStyledItemDelegate):
    """Single-line, elided title and a quiet timestamp column.

    The original item/model (including UserRole, tooltip, selection, context
    menu and keyboard navigation) is left intact.
    """
    def sizeHint(self, option, index):
        return QSize(1, RECENT_HEIGHT)

    def paint(self, painter, option, index):
        painter.save()
        try:
            rect = option.rect.adjusted(2, 1, -2, -1)
            if rect.width() <= 0 or rect.height() <= 0:
                return
            selected = bool(option.state & QStyle.StateFlag.State_Selected)
            hovered = bool(option.state & QStyle.StateFlag.State_MouseOver)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            painter.setPen(Qt.PenStyle.NoPen)
            if selected or hovered:
                painter.setBrush(QColor('#bfe2f7' if selected else '#d4eaf8'))
                painter.drawRoundedRect(rect, 7, 7)
            row = index.data(Qt.ItemDataRole.UserRole) or {}
            date = recent_date(row.get('updated_at') or row.get('created_at')) if isinstance(row, dict) else ''
            title = str(index.data(Qt.ItemDataRole.DisplayRole) or '')
            font = QFont(option.font)
            font.setPixelSize(14)
            font.setWeight(QFont.Weight.DemiBold if selected else QFont.Weight.Normal)
            tiny = QFont(font)
            tiny.setPixelSize(11)
            tiny.setWeight(QFont.Weight.Normal)
            fm = QFontMetrics(font)
            dm = QFontMetrics(tiny)
            available = max(0, rect.width() - 20)
            dw = dm.horizontalAdvance(date) + 10 if date and available >= 125 else 0
            title_rect = QRect(rect.x()+10, rect.y(), max(0, available-dw), rect.height())
            painter.setFont(font)
            painter.setPen(QColor('#183e52' if selected else '#304e60'))
            painter.drawText(title_rect, (Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter).value | Qt.TextFlag.TextSingleLine.value, fm.elidedText(title, Qt.TextElideMode.ElideRight, title_rect.width()))
            if dw:
                date_rect = QRect(rect.right()-9-dw, rect.y(), dw, rect.height())
                painter.setFont(tiny)
                painter.setPen(QColor('#718a99'))
                painter.drawText(date_rect, (Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter).value | Qt.TextFlag.TextSingleLine.value, date)
            if option.state & QStyle.StateFlag.State_HasFocus:
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.setPen(QPen(QColor('#8abbd7'), 1))
                painter.drawRoundedRect(rect.adjusted(1,1,-1,-1), 6, 6)
        finally:
            painter.restore()


# Restrict changes to the requested sidebar/chat components, not the expert
# market, task monitors, dialogs, or connector configuration pages.
CHAT_STYLE = """
QWidget#sidebar { background:#e0f1fc; border-right:1px solid #d7e8f3; }
QWidget#sidebar QLabel#brand { font-size:19px; font-weight:600; color:#173b50; padding-left:8px; }
QWidget#sidebar QLabel#muted { font-size:12px; color:#718a99; padding-left:8px; }
QWidget#sidebar QLabel#sideSection { font-size:12px; font-weight:600; color:#718a99; padding-left:8px; }
QWidget#sidebar QPushButton#newTask { font-size:14px; font-weight:500; border:0; border-radius:7px; padding:7px 10px; }
QWidget#sidebar QPushButton#newTask[active="true"] { background:#bfe2f7; font-weight:600; }
QWidget#sidebar QPushButton#newTask:hover { background:#d4eaf8; }
QWidget#sidebar QPushButton#newTask[active="true"]:hover { background:#b8dcf3; }
QWidget#sidebar QListWidget#navigation { font-size:14px; color:#294b5f; border:0; }
QWidget#sidebar QListWidget#navigation::item { padding:5px 10px; border-radius:7px; }
QWidget#sidebar QListWidget#navigation::item:selected { background:#bfe2f7; color:#173c50; font-weight:600; }
QWidget#sidebar QListWidget#recent { border:0; padding:0; background:transparent; }
QWidget#sidebar QPushButton#navAction { font-size:14px; font-weight:400; border:0; border-radius:7px; padding:6px 10px; }
QWidget#sidebar QPushButton#profile { font-size:14px; padding:0 10px; min-height:34px; max-height:34px; border:0; border-radius:7px; }
QWidget#sidebar QPushButton#profile:hover { background:#d4eaf8; }
QTreeWidget#workspaceTree { font-size:13px; }
QTreeWidget#workspaceTree::item { min-height:28px; padding:3px 5px; border-radius:6px; }
QWidget#sidebar QScrollBar:vertical { width:5px; background:transparent; }
QWidget#sidebar QScrollBar::handle:vertical { background:#b8d3e2; border-radius:2px; min-height:26px; }
QWidget#taskHome { background:#ffffff; }
QLabel#chatTitle { font-size:18px; font-weight:600; color:#203b4a; padding:7px 0 11px; border-bottom:1px solid #edf1f4; }
QTextBrowser#conversation { background:#fff; border:0; padding:0px; color:#284657; font-size:15px; }
QWidget#composerGroup { background:#dceff9; border-radius:20px; }
QFrame#composer { border:1px solid #cadfe9; border-radius:19px; background:#ffffff; }
QFrame#composer QPlainTextEdit { border:0; background:transparent; font-size:15px; padding:6px 5px; }
QFrame#composer QPushButton#chip, QFrame#composer QPushButton#thinkingChip { font-size:12px; border-radius:12px; padding:5px 9px; }
QFrame#composerFoot { background:#dceff9; border:0; border-bottom-left-radius:18px; border-bottom-right-radius:18px; }
QFrame#composerFoot QPushButton#flat { font-size:12px; padding:4px 7px; }

/* Final chat-control layer: the four composer controls paint one shared
   capsule surface in FluentArrowButton; this stylesheet only resets the
   native QPushButton surface so it cannot cover the custom capsule. */
QFrame#composer QPushButton#composerDropdown {
    background:transparent;
    color:#234e67;
    border:0;
    padding:0 10px;
}
QFrame#composer QPushButton#composerDropdown:focus { border:0; }
QFrame#composer QPushButton#sendCircle { border-radius:50%; }
QPushButton#toolbarPill {
    background:transparent;
    color:#234e67;
    border:0;
    border-radius:20px;
    padding:2px 8px;
    min-height:0;
}
QPushButton#toolbarPill:hover { background:#e5f4fb; }
QPushButton#toolbarPill:checked,
QPushButton#toolbarPill[popupOpen="true"] { background:#d8eef9; color:#174f70; }
QPushButton#toolbarPill[arrow="true"] { padding-right:24px; }
/* Research is a toggle, not a dropdown. */
QPushButton#researchToggle609 {
    background:transparent;
    color:#234e67;
    border:0;
    border-radius:16px;
    padding:2px 10px;
    min-height:0;
}
QPushButton#researchToggle609:hover { background:#eaf6fb; }
QPushButton#researchToggle609:checked { background:#eaf6fb; color:#174f70; }
QPushButton#researchToggle609:focus { border:0; }
QPushButton#sendCircle {
    min-width:36px; max-width:36px;
    min-height:36px; max-height:36px;
    height:36px; border-radius:18px;
}
"""
