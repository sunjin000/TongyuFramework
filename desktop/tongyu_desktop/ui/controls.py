"""Small reusable presentation controls shared by Tongyu pages."""

from __future__ import annotations

from PySide6.QtCore import QEvent, QRect, QSize, Qt, Signal, QVariantAnimation, QTimer, QPropertyAnimation, QEasingCurve, QSortFilterProxyModel, QPoint
from PySide6.QtGui import QAction, QColor, QFont, QFontMetrics, QIcon, QPainter
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDialog,
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QListView,
    QPlainTextEdit,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QSpinBox,
    QSizePolicy,
    QStyledItemDelegate,
    QTabBar,
    QVBoxLayout,
    QWidget,
)


CONTROL_HEIGHT = 34
COMPACT_HEIGHT = 32
LOGIN_HEIGHT = 42


class CardIconButton(QPushButton):
    """Content-sized 20px Fluent icon button for compact cards."""

    ICON_SIZE = 20
    PADDING = 6

    def __init__(self, icon: QIcon | None = None, parent: QWidget | None = None):
        super().__init__(parent)
        self.setIconSize(QSize(self.ICON_SIZE, self.ICON_SIZE))
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        if icon is not None:
            self.setIcon(icon)

    def sizeHint(self):
        return QSize(self.ICON_SIZE + self.PADDING * 2, self.ICON_SIZE + self.PADDING * 2)

    def minimumSizeHint(self):
        return self.sizeHint()


class _SelectableItemRow(QWidget):
    """One full-width selectable row with a native leading control."""

    def __init__(
        self,
        text: str,
        mode: str,
        activate,
        parent: QWidget | None = None,
        *,
        tag_text: str | None = None,
        tag_object_name: str | None = None,
        tag_role: str | None = None,
        contents_margins=(7, 7, 7, 7),
        spacing: int = 8,
    ):
        super().__init__(parent)
        self._text = str(text)
        self._activate = activate
        self.setObjectName('selectableItemRow')
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setMouseTracking(True)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(*contents_margins)
        layout.setSpacing(spacing)
        self.control = QRadioButton(self) if mode == 'radio' else QCheckBox(self)
        self.control.setObjectName('selectableItemControl')
        self.control.setText('')
        self.control.setAccessibleName(self._text)
        self.control.setCursor(Qt.CursorShape.PointingHandCursor)
        layout.addWidget(self.control, 0, Qt.AlignmentFlag.AlignVCenter)
        self.tag = None
        if tag_text is not None:
            self.tag = QLabel(str(tag_text), self)
            if tag_object_name:
                self.tag.setObjectName(tag_object_name)
            if tag_role:
                self.tag.setProperty('statusRole', tag_role)
            self.tag.setTextFormat(Qt.TextFormat.PlainText)
            self.tag.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
            layout.addWidget(self.tag, 0, Qt.AlignmentFlag.AlignVCenter)
        self.label = QLabel(self._text, self)
        self.label.setObjectName('selectableItemLabel')
        self.label.setTextFormat(Qt.TextFormat.PlainText)
        self.label.setWordWrap(False)
        self.label.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        layout.addWidget(self.label, 1, Qt.AlignmentFlag.AlignVCenter)
        self.setToolTip(self._text)
        self._update_elision()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._activate()
            event.accept()
            return
        super().mousePressEvent(event)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._update_elision()

    def _update_elision(self):
        width = max(0, self.label.width())
        visible = self.label.fontMetrics().elidedText(self._text, Qt.TextElideMode.ElideRight, width)
        self.label.setText(visible)
        self.setToolTip(self._text if visible != self._text else '')


class SelectableItemList(QListWidget):
    """Reusable radio/checkbox list with one-line, elided item labels."""

    def __init__(self, mode: str = 'radio', parent: QWidget | None = None):
        if mode not in ('radio', 'checkbox'):
            raise ValueError("mode must be 'radio' or 'checkbox'")
        super().__init__(parent)
        self.mode = mode
        self.setObjectName('selectableItemList')
        self.setProperty('selectableItemList', True)
        self.setMinimumWidth(100)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setSelectionMode(QListWidget.SelectionMode.SingleSelection)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.setWordWrap(False)
        self.setMouseTracking(True)
        self.setStyleSheet('''
            QListWidget[selectableItemList="true"] {
                background:#ffffff; border:0; border-radius:0; padding:0;
                outline:0; min-width:100px;
            }
            QListWidget[selectableItemList="true"]::item,
            QListWidget[selectableItemList="true"]::item:hover,
            QListWidget[selectableItemList="true"]::item:selected,
            QListWidget[selectableItemList="true"]::item:focus {
                padding:0; margin:0; border:0; outline:0;
                border-radius:6px; color:#17394b;
            }
            QListWidget[selectableItemList="true"]::item:hover,
            QListWidget[selectableItemList="true"]::item:selected,
            QListWidget[selectableItemList="true"]::item:selected:hover {
                background:#e7f2fa;
            }
            QWidget#selectableItemRow { background:transparent; border:0; }
            QWidget#selectableItemRow QRadioButton,
            QWidget#selectableItemRow QCheckBox {
                margin:0; padding:0; border:0; outline:0;
            }
            QLabel#selectableItemLabel {
                background:transparent; border:0; outline:0;
                color:#17394b; padding:0; margin:0;
            }
            QScrollBar:vertical {
                background:transparent; width:8px; margin:0;
            }
            QScrollBar::handle:vertical {
                background:#c5d9e4; border-radius:4px; min-height:26px;
            }
            QScrollBar:horizontal {
                background:transparent; height:8px; margin:0;
            }
            QScrollBar::handle:horizontal {
                background:#c5d9e4; border-radius:4px; min-width:26px;
            }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
            QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {
                width:0; height:0; border:0; background:transparent;
            }
            QScrollBar::add-page, QScrollBar::sub-page {
                background:transparent;
            }
        ''')
        self._buttons = QButtonGroup(self)
        self._buttons.setExclusive(mode == 'radio')
        self.currentRowChanged.connect(self._sync_control)

    def add_selectable_item(
        self,
        text: str,
        data=None,
        checked: bool = False,
        *,
        tag_text: str | None = None,
        tag_object_name: str | None = None,
        tag_role: str | None = None,
        contents_margins=(7, 7, 7, 7),
        item_height: int | None = None,
    ) -> QListWidgetItem:
        item = QListWidgetItem()
        item.setData(Qt.ItemDataRole.UserRole, data)
        row = _SelectableItemRow(
            text,
            self.mode,
            lambda: self._activate(item),
            self,
            tag_text=tag_text,
            tag_object_name=tag_object_name,
            tag_role=tag_role,
            contents_margins=contents_margins,
        )
        item.setSizeHint(QSize(0, item_height) if item_height is not None else row.sizeHint())
        self.addItem(item)
        self.setItemWidget(item, row)
        self._buttons.addButton(row.control, self.count() - 1)
        row.control.toggled.connect(lambda state, current=item: self._control_toggled(current, state))
        if checked or self.count() == 1 and self.mode == 'radio':
            self.setCurrentItem(item)
            row.control.setChecked(True)
        return item

    def _activate(self, item: QListWidgetItem):
        self.setCurrentItem(item)
        row = self.itemWidget(item)
        if row is not None:
            row.control.setChecked(True if self.mode == 'radio' else not row.control.isChecked())

    def _control_toggled(self, item: QListWidgetItem, checked: bool):
        if checked:
            self.setCurrentItem(item)

    def _sync_control(self, row_index: int):
        if self.mode != 'radio' or row_index < 0:
            return
        row = self.itemWidget(self.item(row_index))
        if row is not None and not row.control.isChecked():
            row.control.setChecked(True)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Space and self.currentItem() is not None:
            row = self.itemWidget(self.currentItem())
            if row is not None:
                row.control.setChecked(True if self.mode == 'radio' else not row.control.isChecked())
                event.accept()
                return
        super().keyPressEvent(event)

    def selected_data(self):
        item = self.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item else None


def prepare_form_dialog(dialog: QDialog) -> QDialog:
    """Apply the shared modal/white surface contract to a form dialog."""
    dialog.setProperty('formDialog', True)
    dialog.setModal(True)
    dialog.setWindowModality(Qt.WindowModality.ApplicationModal)
    return dialog


def set_button_role(button: QPushButton, role: str = 'secondary') -> QPushButton:
    """Clear legacy object-name styling and assign a DESIGN.md button role."""
    button.setObjectName('')
    button.setProperty('buttonRole', role)
    button.setFixedHeight(CONTROL_HEIGHT)
    button.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
    button.style().unpolish(button)
    button.style().polish(button)
    return button


def repolish_semantic_buttons(root: QWidget) -> None:
    """Reapply global QSS after dynamic button-role properties are assigned."""
    for button in root.findChildren(QPushButton):
        if button.property('headerRole') or button.property('buttonRole'):
            button.style().unpolish(button)
            button.style().polish(button)
            button.update()


class ContentPageTabBar(QTabBar):
    """Shared borderless text tabs for switching content inside a page."""

    def __init__(self, parent: QWidget | None = None, *, font_size: int | None = None, tab_height: int = 32):
        super().__init__(parent)
        self._tab_height = int(tab_height)
        self.setProperty('contentPageTabs', True)
        self.setDrawBase(False)
        self.setExpanding(False)
        self.setContentsMargins(0, 0, 0, 0)
        self.setFixedHeight(self._tab_height)
        font = self.font()
        font.setWeight(QFont.Weight.DemiBold)
        if font_size is not None:
            font.setPixelSize(int(font_size))
        self.setFont(font)
        self.setStyleSheet('''
            QTabBar { background:transparent; border:0; margin:0; padding:0; }
            QTabBar::tab {
                margin:0 14px 0 0; padding:0;
                color:#596770; background:transparent; border:0;
                font-weight:600;
            }
            QTabBar::tab:last { margin-right:0; }
            QTabBar::tab:hover, QTabBar::tab:selected {
                color:#203b4a; background:transparent; border:0;
                font-weight:600;
            }
        ''')

    def tabSizeHint(self, index: int) -> QSize:
        size = super().tabSizeHint(index)
        size.setHeight(self._tab_height)
        return size

    def minimumTabSizeHint(self, index: int) -> QSize:
        return self.tabSizeHint(index)


class FilterButtonGroup(QWidget):
    """Left-aligned draggable filter rail with scrollbar-driven overlay arrows."""

    currentChanged = Signal(int)
    HEIGHT = 32
    GAP = 2

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName('filterButtonGroup')
        self.setFixedHeight(self.HEIGHT)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.scroll = QScrollArea(self)
        self.scroll.setObjectName('filterButtonScroll')
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setWidgetResizable(False)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.viewport().setObjectName('filterButtonViewport')
        self.track = QWidget()
        self.track.setObjectName('filterButtonTrack')
        self.row = QHBoxLayout(self.track)
        self.row.setContentsMargins(0, 0, 0, 0)
        self.row.setSpacing(self.GAP)
        self.row.setAlignment(Qt.AlignmentFlag.AlignLeft)
        self.scroll.setWidget(self.track)
        self.buttons: list[QPushButton] = []
        self.left_fade = self._fade(True)
        self.right_fade = self._fade(False)
        self.left_arrow = self._arrow('arrow-left', '向左查看更多筛选项')
        self.right_arrow = self._arrow('arrow-right', '向右查看更多筛选项')
        self.left_arrow.clicked.connect(lambda: self._move(-1))
        self.right_arrow.clicked.connect(lambda: self._move(1))
        self._drag_start = None
        self._drag_last = None
        self._dragging = False
        self._animations = {}
        self._scroll_animation = None
        self.scroll.viewport().installEventFilter(self)
        self.track.installEventFilter(self)
        bar = self.scroll.horizontalScrollBar()
        bar.valueChanged.connect(self._sync_controls)
        bar.rangeChanged.connect(lambda *_: self._sync_controls())
        self.setStyleSheet('''
            QWidget#filterButtonGroup, QScrollArea#filterButtonScroll,
            QWidget#filterButtonViewport, QWidget#filterButtonTrack {
                background:transparent; border:0; margin:0; padding:0;
            }
            QPushButton[filterButton="true"] {
                background:transparent; border:0; border-radius:6px;
                padding:0 10px; color:#596770; font-weight:400; min-height:0;
            }
            QPushButton[filterButton="true"]:hover {
                background:#edf7fc; color:#596770; font-weight:400; border:0;
            }
            QPushButton[filterButton="true"]:checked,
            QPushButton[filterButton="true"]:checked:hover {
                background:#edf7fc; color:#203b4a; font-weight:400; border:0;
            }
            QPushButton#filterGroupArrow {
                background:#ffffff; border:1px solid #d5e5ec;
                border-radius:13px; padding:0; min-height:0;
            }
            QPushButton#filterGroupArrow:hover { background:#edf7fc; }
        ''')
        self._current_index = -1

    def addButton(self, button: QPushButton) -> QPushButton:
        button.setProperty('filterButton', True)
        button.setFixedHeight(self.HEIGHT)
        button.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.buttons.append(button)
        self.row.addWidget(button)
        button.installEventFilter(self)
        QTimer.singleShot(0, self._update_track)
        return button

    def addFilter(self, text: str, *, object_name: str = 'catalogChip') -> QPushButton:
        button = QPushButton(text)
        button.setObjectName(object_name)
        button.setCheckable(True)
        index = len(self.buttons)
        button.clicked.connect(lambda _checked=False, i=index: self.setCurrentIndex(i))
        return self.addButton(button)

    def count(self) -> int:
        return len(self.buttons)

    def currentIndex(self) -> int:
        return self._current_index

    def setCurrentIndex(self, index: int):
        if not 0 <= index < len(self.buttons):
            return
        changed = index != self._current_index
        self._current_index = index
        for i, button in enumerate(self.buttons):
            button.setChecked(i == index)
        if changed:
            self.currentChanged.emit(index)

    def _update_track(self):
        width = sum(button.sizeHint().width() for button in self.buttons)
        width += max(0, len(self.buttons) - 1) * self.GAP
        self.track.setFixedSize(width, self.HEIGHT)
        self._sync_controls()

    def _fade(self, left: bool) -> QFrame:
        fade = QFrame(self)
        fade.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        fade.setStyleSheet('background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 rgba(255,255,255,245),stop:1 rgba(255,255,255,0));' if left else 'background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 rgba(255,255,255,0),stop:1 rgba(255,255,255,245));')
        effect = QGraphicsOpacityEffect(fade)
        effect.setOpacity(0)
        fade.setGraphicsEffect(effect)
        fade.hide()
        return fade

    def _arrow(self, icon_name: str, tooltip: str) -> QPushButton:
        from .icons import line_icon
        button = QPushButton(self)
        button.setObjectName('filterGroupArrow')
        button.setFixedSize(26, 26)
        button.setIcon(line_icon(icon_name, '#426e83', 15))
        button.setIconSize(QSize(15, 15))
        button.setToolTip(tooltip)
        button.setAccessibleName(tooltip)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        effect = QGraphicsOpacityEffect(button)
        effect.setOpacity(0)
        button.setGraphicsEffect(effect)
        button.hide()
        return button

    def _set_visible(self, widget: QWidget, visible: bool):
        if getattr(widget, '_filter_visible', None) is visible:
            return
        widget._filter_visible = visible
        previous = self._animations.get(widget)
        if previous is not None:
            previous.stop()
        if visible:
            widget.show()
        effect = widget.graphicsEffect()
        animation = QPropertyAnimation(effect, b'opacity', self)
        animation.setDuration(140)
        animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        animation.setStartValue(effect.opacity())
        animation.setEndValue(1.0 if visible else 0.0)
        if not visible:
            animation.finished.connect(lambda w=widget: w.hide() if not getattr(w, '_filter_visible', False) else None)
        self._animations[widget] = animation
        animation.start()

    def _sync_controls(self):
        bar = self.scroll.horizontalScrollBar()
        previous = bar.value() > 0
        following = bar.value() < bar.maximum()
        for widget, visible in ((self.left_arrow, previous), (self.left_fade, previous),
                                (self.right_arrow, following), (self.right_fade, following)):
            self._set_visible(widget, visible)

    def _move(self, direction: int):
        bar = self.scroll.horizontalScrollBar()
        step = max(80, int(self.scroll.viewport().width() * 0.8))
        target = max(0, min(bar.maximum(), bar.value() + direction * step))
        animation = QPropertyAnimation(bar, b'value', self)
        animation.setDuration(220)
        animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        animation.setStartValue(bar.value())
        animation.setEndValue(target)
        self._scroll_animation = animation
        animation.start()

    def eventFilter(self, watched, event):
        if watched is self.scroll.viewport() or watched is self.track or watched in self.buttons:
            if event.type() == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
                self._drag_start = event.globalPosition().x()
                self._drag_last = self._drag_start
                self._dragging = False
            elif event.type() == QEvent.Type.MouseMove and self._drag_start is not None:
                current = event.globalPosition().x()
                if not self._dragging and abs(current - self._drag_start) >= 6:
                    self._dragging = True
                if self._dragging:
                    bar = self.scroll.horizontalScrollBar()
                    bar.setValue(bar.value() - int(current - self._drag_last))
                    self._drag_last = current
                    return True
            elif event.type() == QEvent.Type.MouseButtonRelease and event.button() == Qt.MouseButton.LeftButton:
                dragged = self._dragging
                self._drag_start = self._drag_last = None
                self._dragging = False
                if dragged:
                    return True
        return super().eventFilter(watched, event)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.scroll.setGeometry(self.rect())
        fade_width = min(42, self.width())
        self.left_fade.setGeometry(0, 0, fade_width, self.height())
        self.right_fade.setGeometry(max(0, self.width() - fade_width), 0, fade_width, self.height())
        y = max(0, (self.height() - 26) // 2)
        self.left_arrow.move(3, y)
        self.right_arrow.move(max(3, self.width() - 29), y)
        QTimer.singleShot(0, self._sync_controls)


def _set_control_height(widget: QWidget, height: int = CONTROL_HEIGHT) -> QWidget:
    """Set the outer geometry used by the shared single-line controls.

    Qt style-sheet ``min-height`` values are not reliable across Fusion and
    native styles because padding and style metrics can change the final
    widget geometry.  Shared controls therefore use an explicit outer height.
    """
    widget.setFixedHeight(int(height))
    widget.setProperty('tongyuControl', True)
    return widget


class FormLineEdit(QLineEdit):
    """A semantic single-line form field with a stable outer height."""

    def __init__(self, parent: QWidget | None = None, *, height: int = CONTROL_HEIGHT):
        super().__init__(parent)
        self.setObjectName('formInput')
        _set_control_height(self, height)


class FormComboBox(QComboBox):
    """A semantic combo box with a bounded, page-integrated popup."""

    LONG_LIST_THRESHOLD = 10
    POPUP_MAX_HEIGHT = 420

    def __init__(self, parent: QWidget | None = None, *, height: int = CONTROL_HEIGHT):
        super().__init__(parent)
        self.setObjectName('formCombo')
        _set_control_height(self, height)
        self.setView(FormDropdownListView(self))
        self._filter_popup = None
        self._frame_popup = None

    def showPopup(self) -> None:
        if self.count() > self.LONG_LIST_THRESHOLD:
            self._show_filter_popup()
            return
        if self._frame_popup is not None:
            self._frame_popup.close()
        self._frame_popup = FormComboFramePopup(self)
        self._frame_popup.destroyed.connect(lambda *_: setattr(self, '_frame_popup', None))
        self._frame_popup.show_at_combo()

    def hidePopup(self) -> None:
        if self._frame_popup is not None:
            self._frame_popup.close()
            self._frame_popup = None
        if self._filter_popup is not None:
            self._filter_popup.close()
            self._filter_popup = None
        super().hidePopup()

    def _show_filter_popup(self):
        if self._filter_popup is not None:
            self._filter_popup.close()
        popup = FormComboFilterPopup(self)
        self._filter_popup = popup
        popup.destroyed.connect(lambda *_: setattr(self, '_filter_popup', None))
        popup.show_at_combo()


class FormDropdownDelegate(QStyledItemDelegate):
    """Keep form dropdown labels vertically centered inside each item row."""

    def initStyleOption(self, option, index):
        super().initStyleOption(option, index)
        option.displayAlignment = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter


class FormDropdownListView(QListView):
    """Shared borderless rounded item surface for form selectors."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setLineWidth(0)
        self.setMidLineWidth(0)
        self.setItemDelegate(FormDropdownDelegate(self))
        self.setStyleSheet(
            'QListView { border:0; background:#ffffff; color:#17394b; padding:6px; outline:0; }'
            'QListView::item { min-height:20px; padding:8px 12px; color:#17394b; border:0; outline:0; border-radius:4px; }'
            'QListView::item:hover, QListView::item:selected, QListView::item:focus '
            '{ background:#dff0f8; color:#17394b; border:0; outline:0; border-radius:4px; }'
        )


class FormComboFilterPopup(QFrame):
    """Searchable bounded popup for combo boxes with long option lists."""

    def __init__(self, combo: FormComboBox):
        super().__init__(None, Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint | Qt.WindowType.NoDropShadowWindowHint)
        self.combo = combo
        self.setObjectName('formComboPopup')
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setStyleSheet(
            'QFrame#formComboPopupSurface { background:#ffffff; border:1px solid #bfd5e1; border-radius:8px; }'
            'QLineEdit#formComboPopupSearch { background:#f7fbfd; color:#17394b; border:1px solid #d5e5ec; border-radius:6px; padding:5px 9px; }'
            'QLineEdit#formComboPopupSearch:focus { border-color:#7db9dc; }'
            'QListView#formComboPopupList { background:#ffffff; color:#17394b; border:0; padding:4px; outline:0; }'
            'QListView#formComboPopupList::item { min-height:20px; padding:7px 10px; color:#17394b; border:0; border-radius:4px; }'
            'QListView#formComboPopupList::item:hover, QListView#formComboPopupList::item:selected, '
            'QListView#formComboPopupList::item:focus { background:#dff0f8; color:#17394b; border:0; outline:0; }'
            'QLabel#formComboPopupEmpty { color:#778c98; padding:12px; }'
        )
        self.proxy = QSortFilterProxyModel(self)
        self.proxy.setSourceModel(combo.model())
        self.proxy.setFilterCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.proxy.setFilterKeyColumn(combo.modelColumn())
        self.surface = QFrame(self)
        self.surface.setObjectName('formComboPopupSurface')
        self.surface.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.search = QLineEdit(self.surface)
        self.search.setObjectName('formComboPopupSearch')
        self.search.setPlaceholderText('筛选选项')
        self.search.textChanged.connect(self._filter)
        self.search.installEventFilter(self)
        self.list = FormDropdownListView(self.surface)
        self.list.setObjectName('formComboPopupList')
        self.list.setModel(self.proxy)
        self.list.clicked.connect(self._select)
        self.empty = QLabel('暂无匹配选项', self.surface)
        self.empty.setObjectName('formComboPopupEmpty')
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(self.surface)
        layout = QVBoxLayout(self.surface)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)
        layout.addWidget(self.search)
        layout.addWidget(self.list, 1)
        layout.addWidget(self.empty)
        self.empty.hide()
        self._sync_current()

    def show_at_combo(self):
        combo = self.combo
        width = max(combo.width(), 240)
        row_height = max(34, self.list.sizeHintForRow(0)) if self.proxy.rowCount() else 34
        height = min(FormComboBox.POPUP_MAX_HEIGHT, 16 + 34 + 6 + min(self.proxy.rowCount(), 9) * row_height)
        self.setFixedSize(width, max(92, height))
        screen = combo.screen()
        available = screen.availableGeometry() if screen is not None else QRect(0, 0, 1920, 1080)
        below = combo.mapToGlobal(QPoint(0, combo.height()))
        x = min(max(available.left(), below.x()), available.right() - self.width() + 1)
        y = below.y()
        if y + self.height() > available.bottom() + 1:
            y = combo.mapToGlobal(QPoint(0, 0)).y() - self.height()
        self.move(x, max(available.top(), y))
        self.show()
        self.search.setFocus()

    def _filter(self, text):
        self.proxy.setFilterFixedString(text.strip())
        self.empty.setVisible(self.proxy.rowCount() == 0)
        self.list.setVisible(self.proxy.rowCount() > 0)
        self._sync_current()

    def _sync_current(self):
        source = self.combo.currentIndex()
        if source >= 0:
            proxy_index = self.proxy.mapFromSource(self.combo.model().index(source, self.combo.modelColumn()))
            if proxy_index.isValid():
                self.list.setCurrentIndex(proxy_index)

    def _select(self, index):
        source = self.proxy.mapToSource(index)
        if source.isValid():
            self.combo.setCurrentIndex(source.row())
        self.close()

    def eventFilter(self, watched, event):
        if watched is self.search and event.type() == QEvent.Type.KeyPress:
            if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                index = self.list.currentIndex()
                if index.isValid():
                    self._select(index)
                    return True
            if event.key() == Qt.Key.Key_Escape:
                self.close()
                return True
        return super().eventFilter(watched, event)


class FormComboFramePopup(QFrame):
    """Borderless project-owned popup surface for short combo-box lists."""

    def __init__(self, combo: FormComboBox):
        super().__init__(None, Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint | Qt.WindowType.NoDropShadowWindowHint)
        self.combo = combo
        self.setObjectName('formComboFramePopup')
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setStyleSheet(
            'QFrame#formComboFramePopupSurface { background:#ffffff; border:1px solid #bfd5e1; border-radius:8px; }'
        )
        self.surface = QFrame(self)
        self.surface.setObjectName('formComboFramePopupSurface')
        self.surface.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.list = QListView(self.surface)
        self.list.setObjectName('formComboFramePopupList')
        self.list.setFrameShape(QFrame.Shape.NoFrame)
        self.list.setItemDelegate(FormDropdownDelegate(self.list))
        self.list.setStyleSheet(
            'QListView#formComboFramePopupList { background:transparent; border:0; '
            'color:#17394b; padding:6px; outline:0; font-size:13px; }'
            'QListView#formComboFramePopupList::item { min-height:20px; padding:8px 12px; '
            'color:#17394b; border:0; outline:0; border-radius:4px; }'
            'QListView#formComboFramePopupList::item:hover, '
            'QListView#formComboFramePopupList::item:selected, '
            'QListView#formComboFramePopupList::item:focus { background:#dff0f8; '
            'color:#17394b; border:0; outline:0; border-radius:4px; }'
        )
        self.list.setModel(combo.model())
        self.list.setCurrentIndex(combo.model().index(combo.currentIndex(), combo.modelColumn()))
        self.list.clicked.connect(self._select)
        self.list.activated.connect(self._select)
        self.list.installEventFilter(self)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(self.surface)
        layout = QVBoxLayout(self.surface)
        layout.setContentsMargins(1, 1, 1, 1)
        layout.setSpacing(0)
        layout.addWidget(self.list)

    def show_at_combo(self):
        combo = self.combo
        row_height = max(30, self.list.sizeHintForRow(0)) if combo.count() else 30
        height = min(combo.POPUP_MAX_HEIGHT, max(84, 12 + combo.count() * row_height))
        self.setFixedSize(max(combo.width(), 160), height)
        screen = combo.screen()
        available = screen.availableGeometry() if screen is not None else QRect(0, 0, 1920, 1080)
        below = combo.mapToGlobal(QPoint(0, combo.height()))
        x = min(max(available.left(), below.x()), available.right() - self.width() + 1)
        y = below.y()
        if y + self.height() > available.bottom() + 1:
            y = combo.mapToGlobal(QPoint(0, 0)).y() - self.height()
        self.move(x, max(available.top(), y))
        self.show()
        self.list.setFocus()

    def _select(self, index):
        if index.isValid():
            self.combo.setCurrentIndex(index.row())
        self.close()
        if self.combo._frame_popup is self:
            self.combo._frame_popup = None

    def eventFilter(self, watched, event):
        if watched is self.list and event.type() == QEvent.Type.KeyPress:
            if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self._select(self.list.currentIndex())
                return True
            if event.key() == Qt.Key.Key_Escape:
                self.close()
                if self.combo._frame_popup is self:
                    self.combo._frame_popup = None
                return True
        return super().eventFilter(watched, event)


class FramePopupComboBox(FormComboBox):
    """Compatibility name for the shared frame-popup form combo box."""

    pass

class FormSpinBox(QSpinBox):
    """A numeric form field with the same outer geometry as text fields."""

    def __init__(self, parent: QWidget | None = None, *, height: int = CONTROL_HEIGHT):
        super().__init__(parent)
        self.setObjectName('formSpin')
        _set_control_height(self, height)


class FormTextArea(QPlainTextEdit):
    """A semantic multi-line form editor.

    Height remains content-specific; this class only supplies the semantic
    selector used by the shared form QSS.
    """

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName('formTextArea')
        self.setProperty('tongyuControl', True)


class SelectButton(QPushButton):
    """A button used as a semantic menu/select entry point."""

    def __init__(self, text: str = '', parent: QWidget | None = None):
        super().__init__(text, parent)
        self.setObjectName('selectButton')
        _set_control_height(self)


class FluentArrowButton(QPushButton):
    """A normal button with a Fluent trailing chevron for custom popups.

    The popup is intentionally still owned by the caller.  This only paints
    the affordance, so existing custom ``menu.exec()`` flows and signals stay
    unchanged.
    """

    def __init__(self, text: str = '', parent: QWidget | None = None):
        super().__init__(text, parent)
        self.setProperty('arrow', True)
        self.setProperty('arrowColor', '#234e67')
        self._popup_open = False
        self._arrow_animation = QVariantAnimation(self)
        self._arrow_animation.setDuration(160)
        self._arrow_animation.valueChanged.connect(lambda _value: self.update())

    def setPopupOpen(self, open_: bool, *, animate: bool = True):
        target = 1.0 if open_ else 0.0
        self._popup_open = bool(open_)
        self.setProperty('popupOpen', bool(open_))
        if animate:
            self._arrow_animation.stop()
            self._arrow_animation.setStartValue(1.0 - target)
            self._arrow_animation.setEndValue(target)
            self._arrow_animation.start()
        else:
            self.update()
        self.style().unpolish(self)
        self.style().polish(self)
        self.update()

    def _arrow_progress(self) -> float:
        value = self._arrow_animation.currentValue()
        if value is None:
            return 1.0 if self._popup_open else 0.0
        return float(value)

    def paintEvent(self, event):
        if self.property('pillSurface'):
            active = bool(self.property('popupOpen')) or self.isChecked()
            hovered = self.underMouse()
            # Idle composer controls intentionally disappear into the white
            # editor surface. Keep only the interaction feedback: a quiet
            # hover wash and a slightly stronger open/checked wash, without a
            # border in either state.
            if active or hovered:
                painter = QPainter(self)
                painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
                painter.setBrush(QColor('#d8eef9' if active else '#eaf6fb'))
                painter.setPen(Qt.PenStyle.NoPen)
                painter.drawRoundedRect(self.rect(), 16, 16)
                painter.end()
        elif self.property('composerCircle'):
            if self.underMouse() or bool(self.property('expanded')):
                painter = QPainter(self)
                painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
                painter.setBrush(QColor('#eaf6fb'))
                painter.setPen(Qt.PenStyle.NoPen)
                painter.drawEllipse(self.rect())
                painter.end()
        elif self.property('circleSurface'):
            painter = QPainter(self)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            fill = QColor('#136e9f' if self.underMouse() else '#2089be')
            painter.setBrush(fill)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawEllipse(self.rect().adjusted(0, 0, -1, -1))
            painter.end()
        super().paintEvent(event)
        if not self.property('arrow'):
            return
        from .icons import line_icon
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        side = 14
        x = max(0, self.width() - self.rightPadding() - side)
        y = (self.height() - side) // 2
        color = str(self.property('arrowColor') or '#234e67')
        pixmap = line_icon('chevron-down', color, side).pixmap(side, side)
        painter.save()
        painter.translate(x + side // 2, y + side // 2)
        painter.rotate(180.0 * self._arrow_progress())
        painter.drawPixmap(-side / 2, -side / 2, pixmap)
        painter.restore()
        painter.end()

    def rightPadding(self) -> int:
        return 8


class PillButton(QPushButton):
    """A content-sized capsule button with optional leading/trailing icons.

    The vertical padding is fixed per instance, while the outer height is
    calculated from the current font and icon sizes.  This keeps capsules
    visually consistent without forcing every label into one arbitrary row
    height.  ``QPushButton.setMenu`` remains available for native drop-downs;
    existing clicked callbacks can also open custom popups.
    """

    def __init__(
        self,
        text: str = '',
        parent: QWidget | None = None,
        *,
        leading_icon: QIcon | None = None,
        trailing_icon: QIcon | None = None,
        padding_x: int = 10,
        padding_y: int = 5,
        font_size: int | None = None,
        text_color: str | None = None,
        variant: str = 'default',
    ):
        super().__init__('', parent)
        self.setObjectName('pillButton')
        self.setProperty('variant', variant)
        self._pill_text = ''
        self._leading_icon = QIcon(leading_icon) if leading_icon else QIcon()
        self._trailing_icon = QIcon(trailing_icon) if trailing_icon else QIcon()
        self._padding_x = max(0, int(padding_x))
        self._padding_y = max(0, int(padding_y))
        self._icon_size = QSize(16, 16)
        self._text_color = text_color
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self._content = QHBoxLayout(self)
        self._content.setContentsMargins(self._padding_x, self._padding_y, self._padding_x, self._padding_y)
        self._content.setSpacing(5)
        self._leading_label = QLabel(self)
        self._leading_label.setObjectName('pillLeadingIcon')
        self._text_label = QLabel(self)
        self._text_label.setObjectName('pillText')
        self._trailing_label = QLabel(self)
        self._trailing_label.setObjectName('pillTrailingIcon')
        for label in (self._leading_label, self._text_label, self._trailing_label):
            label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            self._content.addWidget(label)
        if font_size is not None:
            font = self.font()
            font.setPointSize(int(font_size))
            super().setFont(font)
        self.setText(text)
        self._refresh_content()

    def text(self) -> str:
        return self._pill_text

    def setText(self, text: str) -> None:
        self._pill_text = str(text)
        # Keep QPushButton's accessibility/action text in sync, but render
        # through the transparent child label so two icons are supported.
        QPushButton.setText(self, '')
        if hasattr(self, '_text_label'):
            self._text_label.setText(self._pill_text)
            self._refresh_content()

    def setIcon(self, icon: QIcon) -> None:
        self.setLeadingIcon(icon)

    def icon(self) -> QIcon:
        return QIcon(self._leading_icon)

    def setIconSize(self, size: QSize) -> None:
        self._icon_size = QSize(size)
        if hasattr(self, '_leading_label'):
            self._refresh_content()

    def setFont(self, font) -> None:
        super().setFont(font)
        if hasattr(self, '_text_label'):
            self._text_label.setFont(font)
            self._refresh_content()

    def setLeadingIcon(self, icon: QIcon | None) -> None:
        self._leading_icon = QIcon(icon) if icon else QIcon()
        self._refresh_content()

    def setTrailingIcon(self, icon: QIcon | None) -> None:
        self._trailing_icon = QIcon(icon) if icon else QIcon()
        self._refresh_content()

    def sizeHint(self) -> QSize:
        return self._content.sizeHint()

    def minimumSizeHint(self) -> QSize:
        return self.sizeHint()

    def setPrefixIcon(self, icon: QIcon | None) -> None:
        self.setLeadingIcon(icon)

    def setSuffixIcon(self, icon: QIcon | None) -> None:
        self.setTrailingIcon(icon)

    def setPadding(self, horizontal: int, vertical: int) -> None:
        self._padding_x = max(0, int(horizontal))
        self._padding_y = max(0, int(vertical))
        self._content.setContentsMargins(self._padding_x, self._padding_y, self._padding_x, self._padding_y)
        self._refresh_content()

    def setFontSize(self, point_size: int) -> None:
        font = self.font()
        font.setPointSize(int(point_size))
        self.setFont(font)

    def setTextColor(self, color: str | None) -> None:
        self._text_color = color
        self._refresh_content()

    def setDropdownMenu(self, menu) -> None:
        """Attach a native QMenu while retaining the normal clicked API."""
        self.setMenu(menu)

    def showEvent(self, event: QEvent) -> None:
        super().showEvent(event)
        # Re-apply the content-derived outer geometry after the style sheet
        # has polished the widget; Qt styles may otherwise reintroduce their
        # own QPushButton height metric.
        self._refresh_content()

    def _refresh_content(self) -> None:
        if not hasattr(self, '_text_label'):
            return
        self._text_label.setText(self._pill_text)
        self._text_label.setFont(self.font())
        if self._text_color:
            self._text_label.setStyleSheet(f'color: {self._text_color};')
        else:
            self._text_label.setStyleSheet('')
        icon_size = self._icon_size
        for label, icon in ((self._leading_label, self._leading_icon), (self._trailing_label, self._trailing_icon)):
            label.setVisible(not icon.isNull())
            if not icon.isNull():
                label.setPixmap(icon.pixmap(icon_size))
                label.setFixedSize(icon_size)
        metrics = self.fontMetrics()
        text_width = metrics.horizontalAdvance(self._pill_text)
        icon_width = (icon_size.width() if not self._leading_icon.isNull() else 0) + (icon_size.width() if not self._trailing_icon.isNull() else 0)
        gaps = self._content.spacing() * sum(bool(not icon.isNull()) for icon in (self._leading_icon, self._trailing_icon))
        content_height = max(metrics.height(), icon_size.height() if (not self._leading_icon.isNull() or not self._trailing_icon.isNull()) else 0)
        self.setFixedHeight(content_height + self._padding_y * 2 + 2)
        self.setFixedWidth(text_width + icon_width + gaps + self._padding_x * 2 + 2)
        self.updateGeometry()


class TrailingIconButton(QPushButton):
    """Content-sized button that paints its optional icon after the text."""

    TRAILING_ICON_SIZE = 20

    def __init__(self, text: str = '', trailing_icon: QIcon | None = None, parent: QWidget | None = None):
        super().__init__('', parent)
        self._text_value = str(text)
        self._trailing_icon = QIcon(trailing_icon) if trailing_icon else QIcon()
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)

    def setText(self, text: str) -> None:
        self._text_value = str(text)
        self.updateGeometry()
        self.update()

    def text(self) -> str:
        return self._text_value

    def setTrailingIcon(self, icon: QIcon | None) -> None:
        self._trailing_icon = QIcon(icon) if icon else QIcon()
        self.updateGeometry()
        self.update()

    def sizeHint(self) -> QSize:
        metrics = QFontMetrics(self.font())
        text_width = metrics.horizontalAdvance(self._text_value)
        icon_width = self.TRAILING_ICON_SIZE if not self._trailing_icon.isNull() else 0
        gap = 6 if icon_width else 0
        content_width = text_width + gap + icon_width
        content_height = max(metrics.height(), self.TRAILING_ICON_SIZE)
        return QSize(content_width + 24, content_height + 16)

    def minimumSizeHint(self) -> QSize:
        return self.sizeHint()

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        painter.setFont(self.font())
        painter.setPen(self.palette().buttonText().color())
        metrics = QFontMetrics(self.font())
        text_width = metrics.horizontalAdvance(self._text_value)
        x = 12
        painter.drawText(QRect(x, 0, text_width, self.height()), Qt.AlignmentFlag.AlignVCenter, self._text_value)
        x += text_width
        if not self._trailing_icon.isNull():
            x += 6
            pixmap = self._trailing_icon.pixmap(QSize(self.TRAILING_ICON_SIZE, self.TRAILING_ICON_SIZE))
            painter.drawPixmap(x, (self.height() - self.TRAILING_ICON_SIZE) // 2, pixmap)


class CompactChip(PillButton):
    """Backward-compatible composer capsule alias."""

    def __init__(self, text: str = '', parent: QWidget | None = None):
        super().__init__(text, parent, padding_y=4)
        self.setObjectName('compactChip')


class SplitPageHeader(QFrame):
    """A two-region page header with a flexible left side.

    The left layout receives stretch 1; the right layout keeps its natural
    width, matching the WorkBuddy page-header pattern.
    """

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName('pageHeader')
        self.setFixedHeight(52)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 0, 14, 0)
        layout.setSpacing(8)
        self.left_region = QWidget(self)
        self.left_region.setObjectName('pageHeaderTitleRegion')
        self.left_region.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.left_layout = QHBoxLayout(self.left_region)
        self.left_layout.setContentsMargins(0, 0, 0, 0)
        self.left_layout.setSpacing(6)
        self.right_region = QWidget(self)
        self.right_region.setObjectName('pageHeaderActionRegion')
        self.right_region.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Expanding)
        self.right_layout = QHBoxLayout(self.right_region)
        self.right_layout.setContentsMargins(0, 0, 0, 0)
        self.right_layout.setSpacing(8)
        layout.addWidget(self.left_region, 1)
        layout.addWidget(self.right_region, 0)

    def add_left(self, widget: QWidget) -> QWidget:
        self.left_layout.addWidget(widget)
        return widget

    def add_right(self, widget: QWidget) -> QWidget:
        self.right_layout.addWidget(widget)
        return widget


class ClearableLineEdit(QLineEdit):
    """A line edit with a trailing Fluent clear action."""

    def __init__(self, clear_icon: QIcon | None = None, parent: QWidget | None = None):
        super().__init__(parent)
        self._clear_action = QAction(self)
        if clear_icon is not None:
            self._clear_action.setIcon(clear_icon)
        self._clear_action.setToolTip('清除')
        self._clear_action.triggered.connect(self.clear)
        self.addAction(self._clear_action, QLineEdit.ActionPosition.TrailingPosition)
        self.textChanged.connect(self._sync_clear_action)
        self._sync_clear_action('')

    def _sync_clear_action(self, text: str):
        self._clear_action.setVisible(bool(text))


class SearchLineEdit(ClearableLineEdit):
    """A 34px search field, optionally with the existing clear action."""

    def __init__(self, clear_icon: QIcon | None = None, parent: QWidget | None = None, *, compact: bool = False):
        super().__init__(clear_icon, parent)
        self.setObjectName('compactSearchInput' if compact else 'searchInput')
        _set_control_height(self, COMPACT_HEIGHT if compact else CONTROL_HEIGHT)


class NoteListRow(QFrame):
    """A clickable material row that opens the note editor."""

    def __init__(self, text: str, data: dict, view_callback, parent: QWidget | None = None):
        super().__init__(parent)
        self._text = text
        self._data = data
        self._open_callback = view_callback
        self.setObjectName('noteListRow')
        self.setMinimumHeight(44)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.label = QLabel(self)
        self.label.setObjectName('noteListLabel')
        self.label.setCursor(Qt.CursorShape.PointingHandCursor)
        self.label.installEventFilter(self)
        self.label.setSizePolicy(self.label.sizePolicy().horizontalPolicy(), self.label.sizePolicy().verticalPolicy())
        layout.addWidget(self.label, 1)
        self._update_label()

    def _update_label(self):
        width = max(0, self.label.width() - 2)
        self.label.setText(QFontMetrics(self.label.font()).elidedText(
            self._text, Qt.TextElideMode.ElideRight, width))
        self.label.setToolTip(self._text if self.label.text() != self._text else '')

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._update_label()

    def eventFilter(self, watched, event):
        if watched is self.label and event.type() == QEvent.Type.MouseButtonRelease:
            if event.button() == Qt.MouseButton.LeftButton:
                self._open_callback(self._data)
                return True
        return super().eventFilter(watched, event)
