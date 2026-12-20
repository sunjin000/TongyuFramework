"""Owner 1: native Windows Qt workbench. Network I/O is serialized off the UI thread."""
import sys
import os
import uuid
import re
import time
from pathlib import Path
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor
from PySide6.QtCore import QObject, Signal, Slot, Qt, QTimer, QSize, QUrl, QPoint, QEvent, QRect, QDir, QVariantAnimation
from PySide6.QtGui import QTextDocument, QDesktopServices, QShortcut, QKeySequence, QFontMetrics, QIcon, QAction, QPixmap
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QFormLayout, QLabel, QLineEdit, QComboBox, QCheckBox, QPushButton, QStackedWidget,
    QListWidget, QListWidgetItem, QPlainTextEdit, QMessageBox, QFileDialog, QTabWidget,
    QInputDialog, QSpinBox, QTextBrowser, QMenu, QWidgetAction, QFrame, QSizePolicy,
    QListView, QGridLayout, QScrollArea, QSplitter, QDialog, QDialogButtonBox, QTabBar, QAbstractItemView, QLayout, QLayoutItem)
from .connection import ConnectionSettings, ConnectionErrorSafe
from .api import BrainError
from .settings import load_preferences
from .client import DesktopClient
from .workflow import Workflow, ACTIVE, TERMINAL, SUSPENDED
from .task_presentation660 import display_result, LABELS
from .context_ui660 import open_context, open_task_context
from .history_state import RecentHistory, title_for, stamp
from .executor import run_device_check, ApprovedRead
from .workspace_ui import WorkspaceUI
from .workspace import display_instruction
from .window_geometry import fit_window
from .project_ui import ProjectUI
from .connector_ui import ConnectorGrid
from .market_ui import SkillMarket, hero_cards
from .ui_perf682 import responsive_columns,stream_batched
from .responsive_grid import (RESPONSIVE_GRID_MIN_CARD_WIDTH,
    RESPONSIVE_GRID_CARD_HEIGHT, RESPONSIVE_GRID_GAP, catalog_columns,
    expert_catalog_columns)
from .chat_navigation683 import LiveChat, HistoryRead
from .live_activity674 import live_activity, live_result, view_signature
from .trace_view674 import TraceView674
from .attachments609 import AttachmentInput
from .math_view617 import MarkdownView, shutdown_math_renderer
from .presentation618 import SIDEBAR_WIDTH, READING_WIDTH, display_turns, recent_date
from .ui618 import RecentDelegate, CHAT_STYLE
from .ui.icons import line_icon, rotated_svg_icon, stylesheet_search_path
from .ui.menu_style import prepare_popup_menu
from .ui.controls import (
    CONTROL_HEIGHT,
    COMPACT_HEIGHT,
    LOGIN_HEIGHT,
    ContentPageTabBar,
    FilterButtonGroup,
    SelectableItemList,
    SplitPageHeader,
    FormComboBox,
    FramePopupComboBox,
    FormLineEdit,
    FormSpinBox,
    FormTextArea,
    prepare_form_dialog,
    set_button_role,
    FluentArrowButton,
    TrailingIconButton,
    NoteListRow,
    SearchLineEdit,
    repolish_semantic_buttons,
)


class CurrentPageStack(QStackedWidget):
    """A stacked header tool area sized by the visible page, not all pages."""
    def sizeHint(self):
        current=self.currentWidget()
        return current.sizeHint() if current is not None else QSize(0,0)

    def minimumSizeHint(self):
        current=self.currentWidget()
        return current.minimumSizeHint() if current is not None else QSize(0,0)

    def setCurrentIndex(self,index):
        super().setCurrentIndex(index)
        self.updateGeometry()


class TaskTitleLabel(QLabel):
    """Keep the collaboration-task context visible in the shared page header."""
    def setText(self, text):
        value=str(text or '')
        if value and not value.startswith('协作任务 ·'):
            value='协作任务 · '+value
        super().setText(value)


class ExpertSortPopup(QFrame):
    """Project-owned popup surface for the expert catalog sort options."""

    def __init__(self, combo: 'ExpertSortComboBox'):
        super().__init__(None, Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint | Qt.WindowType.NoDropShadowWindowHint)
        self.combo = combo
        self.setObjectName('expertSortPopup')
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setStyleSheet(
            'QFrame#expertSortPopupSurface { background:#ffffff; border:1px solid #bfd5e1; '
            'border-radius:8px; }'
            'QListView#expertSortPopupList { background:transparent; border:0; '
            'color:#17394b; padding:4px 6px; outline:0; font-size:13px; }'
            'QListView#expertSortPopupList::item { min-height:18px; padding:4px 12px; '
            'color:#17394b; border:0; outline:0; border-radius:4px; }'
            'QListView#expertSortPopupList::item:hover, '
            'QListView#expertSortPopupList::item:selected, '
            'QListView#expertSortPopupList::item:focus { background:#dff0f8; '
            'color:#17394b; border:0; outline:0; border-radius:4px; }'
        )
        self.surface = QFrame(self)
        self.surface.setObjectName('expertSortPopupSurface')
        self.surface.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.list = QListView(self.surface)
        self.list.setObjectName('expertSortPopupList')
        self.list.setFrameShape(QFrame.Shape.NoFrame)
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
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.list)

    def show_at_combo(self):
        combo = self.combo
        self.setFixedSize(max(combo.width(), 160), min(340, max(84, self.list.sizeHintForRow(0) * combo.count() + 12)))
        screen = combo.screen()
        available = screen.availableGeometry() if screen is not None else QRect(0, 0, 1920, 1080)
        origin = combo.mapToGlobal(QPoint(0, combo.height()))
        x = min(max(available.left(), origin.x()), available.right() - self.width() + 1)
        y = origin.y()
        if y + self.height() > available.bottom() + 1:
            y = combo.mapToGlobal(QPoint(0, 0)).y() - self.height()
        self.move(x, max(available.top(), y))
        self.show()
        self.list.setFocus()

    def _select(self, index):
        if index.isValid():
            self.combo.setCurrentIndex(index.row())
        self.close()
        if self.combo._expert_sort_popup is self:
            self.combo._expert_sort_popup = None

    def eventFilter(self, watched, event):
        if watched is self.list and event.type() == QEvent.Type.KeyPress:
            if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self._select(self.list.currentIndex())
                return True
            if event.key() == Qt.Key.Key_Escape:
                self.close()
                return True
        return super().eventFilter(watched, event)


class ExpertSortComboBox(QComboBox):
    """A combo-shaped control backed by a project-owned popup surface."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName('formCombo')
        self.setFixedHeight(CONTROL_HEIGHT)
        self._expert_sort_popup = None

    def showPopup(self) -> None:
        if self._expert_sort_popup is not None:
            self._expert_sort_popup.close()
        self._expert_sort_popup = ExpertSortPopup(self)
        self._expert_sort_popup.destroyed.connect(lambda *_: setattr(self, '_expert_sort_popup', None))
        self._expert_sort_popup.show_at_combo()

    def hidePopup(self) -> None:
        if self._expert_sort_popup is not None:
            self._expert_sort_popup.close()
            self._expert_sort_popup = None


# Published team IDs from expert_profiles.py. UI metadata only; availability
# and the real roster come exclusively from the authenticated capabilities API.
CUSTOMER670_IDS = {'public-670-customer-value','public-670-customer-value-team'}
TEAM_EXPERT_PROFILES = {
    'public-670-customer-value-team': ('数据分析','客户画像字段契约 · 八步证据核验 · 逐企业对接决策'),
    'literature-expert': ('科研学习', '证据整理 · 文献分析 · 研究发现'),
    'senior-dev-expert': ('技术工程', '架构设计 · 代码实现 · 质量审查'),
    'academic-polish-expert': ('科研学习', '论文润色 · 学术表达 · 逻辑复核'),
}


def public_expert_cards(experts, teams):
    featured = []
    for team in teams:
        if team['id'] not in TEAM_EXPERT_PROFILES:
            continue
        category, description = TEAM_EXPERT_PROFILES[team['id']]
        featured.append({**team, 'kind': 'team', 'description': description,
                         'category': category})
    internal = {aid for team in featured for aid in team['members']
                if aid.startswith('public-')}
    # Do not flatten internal roles into professional employee cards.
    return featured + [{**a, 'kind': 'agent'} for a in experts if a['id'] not in internal]


RESEARCH606 = {'public-606-chemical-industry','public-606-customer-discovery','public-606-chemical-team','public-606-customer-team'} | CUSTOMER670_IDS
RESEARCH606_TEAMS = {
    'public-606-chemical-team': ('数据分析','六岗位协作 · 供需价格 · 政策技术 · 联网核验'),
    'public-606-customer-team': ('数据分析','六岗位协作 · 产品匹配 · 企业检索 · 采购信号'),
}

def research_retryable607(task):
    if not isinstance(task,dict) or task.get('status') not in ('failed','interrupted','cancelled'):return False
    steps=task.get('steps',[])
    return [s.get('id') for s in steps]==['scope','research1','research2','research3','audit','report'] and steps[0].get('agent_id')=='public-606-scope' and steps[-1].get('agent_id') in ('public-606-chemical-industry','public-606-customer-discovery')

def team_profile(tid):
    return RESEARCH606_TEAMS.get(tid,TEAM_EXPERT_PROFILES.get(tid,('其他专家团','多岗位协作，按任务动态规划')))

def expert_category(a):
    ident=a.get('id',''); name=a.get('name','')
    if ident.startswith(('public-606-','public-670-')):return '数据分析'
    if any(x in name for x in ('运维','Linux','Windows','网络')):return '运维管理'
    if any(x in name for x in ('数据','行业','市场','战略')):return '数据分析'
    if any(x in name for x in ('论文','科研','研究','实验','学术','学习','视觉')):return '科研学习'
    if any(x in name for x in ('开发','代码','架构','模型','智能体','Python','软件')):return '技术工程'
    if any(x in name for x in ('办公','文档','项目','助理')):return '协同办公'
    return '综合事务'


def composer_catalog(agents, caps):
    """Account-scoped picker data; the server is the source of IDs and availability."""
    teams = [{**t, 'kind': 'team',
              'category': team_profile(t['id'])[0],
              'description': team_profile(t['id'])[1]}
             for t in caps.get('teams', []) if t.get('enabled', True)]
    cards = public_expert_cards(caps.get('experts', []), teams)
    basic = [a for a in cards if a['kind'] == 'agent' and a.get('enabled', True)]
    private = [{**a, 'kind': 'agent'} for a in agents
               if a.get('scope') == 'private' and a.get('enabled', False)]
    profiles = {(a['kind'], a['id']): a for a in teams + basic + private}
    return profiles, {a['id']: a for a in caps.get('skills', [])}, {a['id']: a for a in caps.get('connectors', [])}


def composer_entries(category, profiles, skills, connectors):
    """Menu row dictionaries; 'kind' distinguishes actual backend identifiers."""
    def row(key, title, sub, icon, payload=None, enabled=True):
        return dict(key=key, title=title, sub=sub, icon=icon, payload=payload, enabled=enabled)
    if category == 'expert':
        def priority(p):
            if p['kind'] == 'team': return 0 if p['id'] in TEAM_EXPERT_PROFILES else 1
            return 2 if p.get('scope') == 'private' else 3
        result = []
        for p in sorted(profiles.values(), key=priority):
            if p['kind'] == 'team':
                sub = '公共数字员工 · '+str(len(p.get('members', [])))+' 个候选岗位' if p['id'] in TEAM_EXPERT_PROFILES else '公共专家团 · '+str(len(p.get('members', [])))+' 个候选岗位'
                icon = {'literature-expert':'research','senior-dev-expert':'code','academic-polish-expert':'edit','public-670-customer-value-team':'research'}.get(p['id'],'team')
            else:
                sub = '我的专家 · 私人' if p.get('scope') == 'private' else '公共基础岗位 · 单智能体'
                icon = 'profile' if p.get('scope') == 'private' else 'experts'
            result.append(row('profile', p['name'], sub, icon, p))
        return result
    if category == 'skill':
        return [row('skill', a['name'], str(a.get('description','')), 'skill', a) for a in skills.values()]
    if category == 'connector':
        return [row('connector', a['name'], '待接入' if a.get('status') == 'not_implemented' else str(a.get('description','')), 'connector', a,
                    (a['id']=='feishu.cli' and a.get('status') in ('approval_required','available')) or (a['id']=='library.search' and a.get('status')=='available') or (a['id']=='workspace.read_text' and a.get('status') in ('available','approval_required')) or (a['id'] in ('github','gitlab','arxiv','semantic-scholar','openalex','crossref','huggingface') and a.get('status')=='available')) for a in connectors.values()]
    if category == 'mode':
        return [row('chat','普通对话','直接与 Tongyu 对话','assistant'), row('auto','自动团队协作','由 Brain 自动选择岗位','team'), row('advanced','高级任务设置','查看团队、技能及任务历史','task-list')]
    if category == 'file':
        return [row('attach609','上传文件（本次任务）','直接选文档、表格、PDF 或代码','paperclip'),row('folder609','选择本地文件夹','绑定完整工作区，可分析或修改','folder'),row('joint609','本地 + 联网研究','按需使用模型联网研究，无需选择目录','research'),row('workspace-file','选择工作区文件','限定已有分组的文件','folder'),row('import','导入本地文本','明确授权后保存至个人资料库','paperclip'),row('library','打开资料库','查看或管理已有资料','library')]
    return []


def filter_composer_entries(entries, text):
    terms = text.strip().casefold().split()
    return [e for e in entries if all(t in (' '.join([e['title'], e['sub'], str((e.get('payload') or {}).get('id','')), str((e.get('payload') or {}).get('description',''))])).casefold() for t in terms)]


class Bus(QObject):
    result = Signal(str, object)
    failure = Signal(str, str)
    delta = Signal(str)
    web_progress = Signal(str)


STYLE = """
QWidget { color:#17394b; font-family:'Microsoft YaHei UI','Segoe UI',sans-serif; font-size:14px; }
QMainWindow, QWidget#workspace { background:#fcfefe; }
QWidget#loginPage { background:#ffffff; }
QWidget#loginPanel { background:#ffffff; }
QLabel#loginBrand { font-size:30px; font-weight:700; color:#123f5b; }
QLabel#loginSubtitle { color:#6f8da0; font-size:14px; }
QLineEdit#loginField, QLineEdit#passwordField { padding:2px 10px; background:#ffffff; }
QLineEdit#passwordField { padding-right:36px; }
QPushButton#loginTextLink { background:transparent; border:0; color:#168bc8; padding:0; font-weight:400; }
QPushButton#loginTextLink:hover { background:transparent; color:#087ab7; text-decoration:underline; }
QWidget#sidebar { background:#e1f1fc; border-right:1px solid #dcecf5; }
QWidget#sidebar QLabel, QWidget#sidebar QListWidget, QWidget#sidebar QPushButton { background:transparent; }
QWidget#taskHome { background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #ffffff, stop:0.52 #fbfdfd, stop:1 #eef7fc); }
QWidget#homePanel { background:transparent; }
QLabel#brand { font-size:21px; font-weight:700; color:#173c50; }
QLabel#sectionTitle { font-size:24px; font-weight:600; color:#153648; }
QLabel#homeTitle { font-size:32px; font-weight:700; color:#102f40; }
QLabel#muted { color:#778c98; font-size:12px; }
QLabel#cardTitle { font-size:15px; font-weight:600; color:#16384b; }
QLabel#cardDetail { color:#5e7788; font-size:12px; }
QLabel[cardTagRole="default"] { color:#54768a; background:#edf5fa; border:0; border-radius:4px; padding:3px 6px; font-size:11px; }
QMessageBox { background:#ffffff; }
QMessageBox QLabel { background:#ffffff; color:#17394b; }
QLabel#expertSelected { color:#176489; background:#e2f1fa; border-radius:7px; padding:6px 10px; font-size:12px; font-weight:600; }
QListWidget#navigation, QListWidget#recent, QListWidget#cardList { border:0; background:transparent; padding:0; outline:0; }
QListWidget#navigation::item { padding:0 9px; border-radius:6px; }
QListWidget#navigation::item:selected { background:#b7e1f8; color:#15384a; }
QListWidget#navigation::item:hover, QListWidget#recent::item:hover { background:#cee7f7; }
QLabel#sideSection { color:#567788; font-size:13px; font-weight:600; }
QListWidget#recent::item { padding:5px 9px; border-radius:5px; }
QListWidget#recent::item:selected { background:#c0e2f5; }
QFrame#profileFooter { border-top:1px solid #c4dce9; background:transparent; }
QWidget#sidebar QPushButton#newTask, QWidget#sidebar QPushButton#navAction, QWidget#sidebar QPushButton#profile { text-align:left; border:0; border-radius:7px; padding:0 9px; min-height:34px; max-height:34px; }
QWidget#sidebar QPushButton#newTask { font-weight:600; }
QWidget#sidebar QPushButton#newTask[active="true"], QWidget#sidebar QPushButton#navAction[active="true"], QWidget#sidebar QPushButton#profile[active="true"] { background:#b7e1f8; color:#15384a; }
QWidget#sidebar QPushButton#newTask:hover, QWidget#sidebar QPushButton#navAction:hover, QWidget#sidebar QPushButton#profile:hover { background:#cde8f7; }
QPushButton#flat { border:0; background:transparent; padding:0; color:#4c8198; }
QPushButton#flat { height:34px; min-height:0; }
QPushButton#flat:hover, QPushButton#flat:checked { background:transparent; }
QWidget#sidebar QPushButton#flat { height:24px; min-height:24px; max-height:24px; padding:0; }
QPushButton#flat:disabled { color:#9aadb7; }
QPushButton[cardRole="text"] { background:transparent; border:0; border-radius:4px; padding:2px 4px; height:16px; min-width:0; max-height:16px; color:#3c6075; font-size:12px; font-weight:400; }
QPushButton[cardRole="text"]:hover { background:#edf7fc; }
QPushButton[cardRole="text"]:pressed { background:#dff0f8; }
QPushButton[cardRole="text"]:focus { background:transparent; border:0; }
QPushButton[cardRole="text"]:disabled { background:transparent; color:#9aadb7; }
QPushButton[cardRole="primary"] { background:#1681b5; border:0; border-radius:4px; padding:2px 4px; height:16px; min-width:0; max-height:16px; color:#ffffff; font-size:12px; font-weight:400; }
QPushButton[cardRole="primary"]:hover { background:#0f78a9; }
QPushButton[cardRole="primary"]:pressed { background:#0a5d87; }
QPushButton[cardRole="primary"]:focus { background:#1681b5; border:0; }
QPushButton[cardRole="primary"]:disabled { background:#c6dce6; color:#7894a1; }
QPushButton[cardRole="danger"] { background:#fff7f6; border:0; border-radius:4px; padding:2px 4px; height:16px; min-width:0; max-height:16px; color:#a34c43; font-size:12px; font-weight:400; }
QPushButton[cardRole="danger"]:hover { background:#ffefed; }
QPushButton[cardRole="danger"]:pressed { background:#fbe3df; }
QPushButton[cardRole="danger"]:focus { background:#fff7f6; border:0; }
QPushButton[cardRole="danger"]:disabled { background:#f5e5e3; color:#c08a83; }
QPushButton[cardRole="icon"] { background:#ffffff; border:0; border-radius:4px; width:20px; height:20px; min-width:0; max-width:20px; min-height:0; max-height:20px; padding:6px; color:#17394b; }
QPushButton[cardRole="icon"]:hover { background:#edf7fc; }
QPushButton[cardRole="icon"]:pressed { background:#dff0f8; }
QPushButton[cardRole="icon"]:focus { background:#ffffff; border:0; }
QPushButton[cardRole="icon"][cardTone="blue"] { background:#eaf4fa; color:#25648a; }
QPushButton[cardRole="icon"][cardTone="blue"]:hover { background:#d3eaf8; }
QPushButton[cardRole="icon"][cardTone="blue"]:pressed { background:#bde2f5; }
QPushButton[cardRole="icon"][cardTone="muted"] { background:#edf1f3; color:#7f929c; }
QPushButton[cardRole="icon"][cardTone="muted"]:hover { background:#e4eaed; }
QFrame#composer { background:#fff; border:1px solid #bdd9e8; border-radius:20px; }
QFrame#composer QPlainTextEdit { border:0; background:transparent; padding:7px; font-size:14px; }
QFrame#composerFoot { background:#dceff9; border:0; border-bottom-left-radius:18px; border-bottom-right-radius:18px; }
QFrame#card { background:#fff; border:1px solid #dce8f0; border-radius:12px; }
QFrame#card[selected='true'] { border:2px solid #4ba3d1; background:#eef8fc; }
QFrame#marketCard { background:white; border:1px solid #dce9f2; border-radius:13px; }
QFrame#marketCard:hover { border:1px solid #a9d2e8; }
QFrame#privateExpertCard { background:#ffffff; border:1px solid #dce9f2; border-radius:13px; }
QFrame#privateExpertCard:hover { border-color:#a9d2e8; }
QFrame#privateExpertCard[selected="true"] { background:#eef8fc; border:2px solid #4ba3d1; }
QPushButton[headerRole="search"] { height:32px; min-height:0; padding:0 10px; background:#ffffff; border:1px solid #d5e5ec; border-radius:8px; color:#17394b; }
QPushButton[headerRole="secondary"], QPushButton[headerRole="primary"], QPushButton[headerRole="icon"] { min-height:0; border-radius:8px; font-size:14px; font-weight:400; }
QPushButton[headerRole="secondary"] { height:32px; padding:0 12px; background:#ffffff; border:1px solid #d5e5ec; color:#17394b; }
QPushButton[headerRole="secondary"]:hover { background:#edf7fc; }
QPushButton[headerRole="secondary"]:focus { border-color:#7db9dc; }
QPushButton[headerRole="secondary"]:disabled { background:#edf2f5; color:#93a5af; }
QPushButton[headerRole="primary"] { height:32px; padding:0 12px; background:#1681b5; border:1px solid #0f709d; color:#ffffff; }
QPushButton[headerRole="primary"]:hover { background:#0f78a9; border-color:#0b638e; }
QPushButton[headerRole="primary"]:pressed { background:#0a5d87; border-color:#084e73; }
QPushButton[headerRole="primary"]:disabled { background:#c6dce6; border-color:#b4d0dc; color:#7894a1; }
QPushButton[headerRole="icon"] { width:32px; min-width:32px; max-width:32px; height:32px; min-height:32px; max-height:32px; padding:0; background:#ffffff; border:1px solid #d5e5ec; color:#17394b; }
QPushButton[headerRole="icon"]:hover { background:#edf7fc; border-color:#b9d9e8; }
QPushButton[headerRole="icon"]:disabled { background:#edf2f5; color:#93a5af; }
QDialog#privateExpertDialog { background:#ffffff; }
QFrame#privateExpertDialogSurface { background:#ffffff; border:1px solid #d7e7ef; border-radius:14px; }
QLabel#privateExpertDialogTitle { color:#17394b; font-size:16px; font-weight:700; }
QFrame#privateExpertDialogContent { background:#ffffff; }
QFrame#privateExpertDialogContent QLineEdit, QFrame#privateExpertDialogContent QPlainTextEdit { background:#ffffff; border:1px solid #d5e5ee; border-radius:8px; padding:7px 9px; }
QFrame#privateExpertDialogContent QLineEdit:focus, QFrame#privateExpertDialogContent QPlainTextEdit:focus { border-color:#7db9dc; }
QWidget#catalogPage { background:#fcfefe; }
QLabel#catalogTitle { color:#102f40; font-size:24px; font-weight:700; }
QLabel#catalogSubtitle { color:#778c98; font-size:12px; }
QTabWidget#capabilityTabs::pane { border:0; background:transparent; }
QTabBar#capabilityRootTabs::tab { min-width:118px; padding:10px 18px; color:#748895; background:transparent; border:0; }
QTabBar#capabilityRootTabs::tab:hover { color:#236b91; background:#eef7fc; border-radius:9px; }
QTabBar#capabilityRootTabs::tab:selected { color:#17394b; background:#e4f3fb; font-weight:700; border:0; }
QPushButton#capabilityNav {
    background:transparent; border:0; border-radius:0; padding:0;
    color:#596770; font-size:18px; font-weight:600; height:34px; min-height:0;
}
QPushButton#capabilityNav:hover, QPushButton#capabilityNav[active="true"] {
    background:transparent; color:#203b4a; font-size:18px; font-weight:600;
}
QPushButton#capabilityNav:pressed, QPushButton#capabilityNav:focus { background:transparent; border:0; }
QFrame#heroCard { background:#ffffff; border:1px solid #dceaf2; border-radius:16px; }
QFrame#heroCard:hover { border:1px solid #a9d6ed; }
QFrame#heroHeader { border-top-left-radius:15px; border-top-right-radius:15px; background:#e5f1f6; }
QLabel#heroTitle { color:#17394b; font-size:18px; font-weight:700; background:transparent; }
QWidget#heroLinks { background:#ffffff; border-bottom-left-radius:15px; border-bottom-right-radius:15px; }
QPushButton#heroLink { background:transparent; border:0; border-radius:8px; padding:3px 8px; text-align:left; color:#5d7b8d; font-size:12px; }
QPushButton#heroLink:hover { background:#e5f3fb; color:#1d638c; }
QPushButton#heroCarouselArrow { background:rgba(255,255,255,232); border:1px solid #c9e1ed; border-radius:22px; padding:0; }
QPushButton#heroCarouselArrow:hover { background:#e7f5fb; border-color:#8fc6e1; }
QPushButton#heroCarouselArrow:pressed { background:#cfeaf7; }
QWidget#heroCarousel, QScrollArea#heroCarouselScroll, QWidget#heroCarouselViewport, QWidget#heroTrack { background:#fcfefe; border:0; }
QWidget#skillPage, QWidget#skillMarket, QScrollArea#skillScroll, QWidget#skillViewport, QWidget#skillBody { background:#ffffff; border:0; }
QPushButton#skillDrillBack { background:transparent; border:0; border-radius:8px; padding:0; }
QPushButton#skillDrillBack:hover { background:#e7f3fa; }
QWidget#schedulePage, QWidget#libraryPage { background:#fcfefe; }
QLabel#libraryTitle { color:#102f40; font-size:24px; font-weight:700; }
QLabel#scheduleSubtitle, QLabel#librarySubtitle { color:#778c98; font-size:12px; }
QFrame#scheduleToolbar, QFrame#libraryToolbar { background:#ffffff; border:1px solid #e1edf3; border-radius:12px; }
QFrame#scheduleEditor { background:#ffffff; border:1px solid #cfe2ed; border-radius:14px; }
QDialog { background:#ffffff; }
QMessageBox { background:#ffffff; }
QMessageBox QPushButton { min-height:0; height:32px; padding:0 12px; background:#ffffff; border:1px solid #d5e5ec; border-radius:8px; color:#17394b; font-size:14px; font-weight:400; }
QMessageBox QPushButton:hover { background:#edf7fc; }
QMessageBox QPushButton:focus { border:1px solid #7db9dc; }
QDialog#scheduleDialog { background:#ffffff; }
QFrame#scheduleDialogSurface { background:#ffffff; border:1px solid #d7e7ef; border-radius:14px; }
QFrame#scheduleDialogToolbar { background:#f4fafd; border:0; border-top-left-radius:14px; border-top-right-radius:14px; }
QLabel#scheduleDialogTitle { color:#17394b; font-size:16px; font-weight:700; }
QFrame#scheduleDialogContent { background:#ffffff; border-bottom-left-radius:14px; border-bottom-right-radius:14px; }
QFrame#scheduleDialogContent QLineEdit, QFrame#scheduleDialogContent QComboBox, QFrame#scheduleDialogContent QSpinBox { height:20px; min-height:20px; max-height:20px; background:#ffffff; border:1px solid #b9d8e8; border-radius:8px; padding:6px 10px; }
QFrame#scheduleDialogContent QPlainTextEdit { background:#ffffff; border:1px solid #b9d8e8; border-radius:8px; padding:6px 10px; }
QFrame#scheduleDialogContent QLineEdit:focus, QFrame#scheduleDialogContent QPlainTextEdit:focus, QFrame#scheduleDialogContent QComboBox:focus, QFrame#scheduleDialogContent QSpinBox:focus { border-color:#65abd1; }
QLabel#scheduleSectionTitle, QLabel#librarySectionTitle { color:#17394b; font-size:15px; font-weight:700; }
QLabel#scheduleEmpty, QLabel#libraryEmpty { color:#8a9da7; font-size:13px; }
QScrollArea#scheduleList { background:transparent; border:0; padding:0; }
QWidget#scheduleCardContent { background:transparent; }
QListWidget#libraryList { background:#ffffff; border:0; border-radius:0; padding:0; outline:0; }
QLabel#historyTaskStatusTag { border:0; border-radius:4px; padding:4px; font-size:12px; }
QLabel#historyTaskStatusTag[statusRole="primary"] { background:#eaf3ff; color:#2f6fb3; }
QLabel#historyTaskStatusTag[statusRole="success"] { background:#e9f8ef; color:#277a4b; }
QLabel#historyTaskStatusTag[statusRole="danger"] { background:#fff0ee; color:#a34c43; }
QLabel#historyTaskStatusTag[statusRole="info"] { background:#edf7fc; color:#236b91; }
QLabel#historyTaskStatusTag[statusRole="warning"] { background:#fff7e6; color:#94651f; }
QFrame#scheduleCard { background:#ffffff; border:1px solid #dce8f0; border-radius:12px; }
QFrame#scheduleCard:hover { background:#f7fcfe; border-color:#a9d2e8; }
QFrame#scheduleCard[selected="true"] { background:#eef8fc; border:2px solid #4ba3d1; }
QLabel#scheduleCardTitle { color:#17394b; font-size:15px; font-weight:600; }
QLabel#scheduleCardDetail { color:#31566b; font-size:13px; }
QLabel#scheduleCardMeta { color:#6f8795; font-size:12px; }
QListWidget#libraryList::item, QListWidget#libraryList::item:hover, QListWidget#libraryList::item:selected { padding:0; border:0; border-radius:0; background:transparent; color:#31566b; }
QFrame#noteListRow { background:transparent; border:0; }
QLabel#noteListLabel { color:#236b91; text-decoration:underline; }
QWidget#libraryContent { background:#ffffff; }
QFrame#librarySidebar { background:#f4fafd; border:0; border-right:1px solid #e1edf3; border-radius:0; }
QFrame#pageHeader { background:#ffffff; border:0; border-bottom:1px solid transparent; }
QFrame#taskPageHeader { background:#ffffff; border:0; border-bottom:1px solid #d7e8f1; }
QWidget#pageHeaderTitleRegion, QWidget#pageHeaderActionRegion { background:transparent; border:0; }
QLabel#pageHeaderTitle { color:#203b4a; font-size:18px; font-weight:600; }
QWidget#collaborationTaskPage { background:#ffffff; }
QWidget#taskResultPanel, QWidget#taskStepsHost, QWidget#taskStepsPanel { background:#ffffff; border:0; }
QSplitter#taskSplit::handle { background:#dce8ef; width:1px; }
QPushButton#taskPanelToggle { background:transparent; border:0; border-radius:7px; padding:0; }
QPushButton#taskPanelToggle:hover { background:#e7f3fa; }
QPushButton#taskActionButton { background:#ffffff; color:#31566b; border:1px solid #bdd9e8; border-radius:8px; padding:6px 12px; min-height:32px; max-height:32px; }
QPushButton#taskActionButton:hover { background:#edf7fc; border-color:#8fc3df; }
QPushButton#taskActionButton:disabled { color:#a5b2ba; background:#ffffff; border-color:#dbe8ef; }
QDialog#advancedTaskDialog { background:#ffffff; }
QLabel#taskSummary { color:#5d7888; font-size:12px; }
QPushButton#libraryCollapse { background:transparent; border:0; border-radius:7px; padding:0; }
QPushButton#libraryCollapse:hover { background:#e7f3fa; }
QLabel#libraryNavTitle { color:#203b4a; font-size:18px; font-weight:600; padding:0; }
QLabel#libraryNavHint { color:#8a9da7; font-size:14px; font-weight:400; padding:0 9px; }
QFrame#libraryNavDivider { background:#e1edf3; max-height:1px; }
QFrame#libraryEditor { background:#ffffff; border:1px solid #e1edf3; border-radius:12px; }
QWidget#libraryToolbar { background:transparent; border:0; }
QDialog#libraryNoteDialog { background:#ffffff; }
QFrame#libraryDialogSurface { background:#ffffff; border:1px solid #d7e7ef; border-radius:14px; }
QFrame#libraryDialogContent { background:#ffffff; border-bottom-left-radius:14px; border-bottom-right-radius:14px; }
QFrame#libraryDialogContent QLineEdit, QFrame#libraryDialogContent QPlainTextEdit { background:#ffffff; border:1px solid #d5e5ee; border-radius:8px; padding:7px 9px; }
QFrame#libraryDialogContent QLineEdit:focus, QFrame#libraryDialogContent QPlainTextEdit:focus { border-color:#7db9dc; }
QPushButton#libraryAction { text-align:left; background:transparent; border:0; border-radius:7px; padding:0 9px; min-height:34px; max-height:34px; color:#31566b; }
QPushButton#libraryAction:hover { background:#cde8f7; color:#15384a; }
QPushButton#libraryAction[active="true"] { background:#b7e1f8; color:#15384a; }
QPushButton#libraryAction:disabled { color:#a5b2ba; background:transparent; }
QPushButton#scheduleTemplate { background:#ffffff; border:1px solid #e1edf3; border-radius:12px; padding:10px 12px; text-align:left; color:#31566b; }
QPushButton#scheduleTemplate:hover { background:#edf7fc; border-color:#cfe3ee; }
QPushButton#scheduleTemplate:disabled { color:#a5b2ba; background:#f2f6f8; }
QWidget#discoverPage, QWidget#settingsPage { background:#fcfefe; }
QLabel#discoverSubtitle, QLabel#settingsSubtitle { color:#778c98; font-size:12px; }
QWidget#settingsSection { background:transparent; }
QWidget#settingsDivider { background:#dce8ef; border:0; min-height:1px; max-height:1px; }
QFrame#discoverHero { background:#e9f5fb; border:1px solid #cfe6f2; border-radius:16px; }
QLabel#discoverHeroTitle { color:#123d54; font-size:20px; font-weight:700; }
QLabel#discoverHeroDetail { color:#547386; font-size:12px; }
QFrame#discoverCard, QFrame#settingsCard { background:#ffffff; border:1px solid #e1edf3; border-radius:12px; }
QFrame#discoverCard:hover, QFrame#settingsCard:hover { background:#f7fcfe; border-color:#cfe3ee; }
QLabel#discoverCardTitle, QLabel#settingsCardTitle { color:#17394b; font-size:15px; font-weight:700; }
QLabel#discoverCardDetail, QLabel#settingsCardDetail { color:#778c98; font-size:12px; }
QLabel#settingsGroup { color:#8a9da7; font-size:11px; font-weight:600; padding:5px 2px 1px; }
QFrame#banner { background:#f1f8fc; border:1px solid #dfebf1; border-radius:10px; }
QPushButton#toolbarPill { background:transparent; color:#234e67; border:0; border-radius:999px; padding:2px 7px; min-height:0; }
QPushButton#toolbarPill:hover { background:#e9f6fb; }
QPushButton#toolbarPill:focus { border:0; }
QPushButton#toolbarPill:checked { background:#dff1fa; color:#174f70; }
QPushButton#toolbarPill[popupOpen="true"] { background:#dff1fa; }
QPushButton#toolbarPill[arrow="true"] { padding-right:22px; }
QPushButton#toolbarPill[arrow="true"]::menu-indicator { image:url(tongyuicons:chevron-down.svg); subcontrol-position:right center; width:14px; height:14px; }
QPushButton#toolbarPill[arrow="true"][popupOpen="true"]::menu-indicator { image:url(tongyuicons:chevron-up.svg); }
QPushButton#continue605 { background:#e9f5ff; color:#205c82; border:1px solid #c2deef; border-radius:13px; padding:5px 10px; }
QPushButton#continue605:hover { background:#d3ebfc; }
QPushButton#sendCircle { background:#2089be; color:white; border:0; border-radius:50%; padding:0; }
QPushButton#sendCircle:hover { background:#136e9f; }
QPushButton#sendCircle:disabled { background:#c5e1ef; }
QTabWidget::pane { border:0; background:transparent; }
QTabBar::tab { padding:10px 18px; color:#748895; background:transparent; }
QTabBar::tab:selected { color:#17394b; font-weight:600; border-bottom:2px solid #1c8cc3; }
QLineEdit,QComboBox,QSpinBox { height:20px; min-height:20px; max-height:20px; background:#fff; border:1px solid #d5e5ee; border-radius:8px; padding:6px 10px; selection-background-color:#d7ebf7; selection-color:#14394d; }
QPlainTextEdit,QTextBrowser,QListWidget { background:#fff; border:1px solid #d5e5ee; border-radius:8px; padding:6px 10px; selection-background-color:#d7ebf7; selection-color:#14394d; }
QLineEdit#formInput, QLineEdit#searchInput, QLineEdit#compactSearchInput, QComboBox#formCombo, QSpinBox#formSpin { height:20px; min-height:20px; max-height:20px; background:#fff; border:1px solid #d5e5ee; border-radius:8px; padding:6px 10px; }
QLineEdit#formInput:focus, QLineEdit#searchInput:focus, QLineEdit#compactSearchInput:focus, QComboBox#formCombo:focus, QSpinBox#formSpin:focus { border-color:#65abd1; }
QComboBox#formCombo { padding-right:28px; }
QComboBox#formCombo::drop-down { width:26px; border:0; }
QComboBox#formCombo::down-arrow { image:url(tongyuicons:chevron-down.svg); width:16px; height:16px; }
QComboBox#formCombo::down-arrow:on { image:url(tongyuicons:chevron-up.svg); }
QSpinBox#formSpin { padding-right:28px; }
QSpinBox#formSpin::up-button, QSpinBox#formSpin::down-button { width:22px; border:0; background:transparent; }
QSpinBox#formSpin::up-button:hover, QSpinBox#formSpin::down-button:hover { background:#edf7fc; }
QSpinBox#formSpin::up-arrow { image:url(tongyuicons:chevron-up.svg); width:12px; height:12px; }
QSpinBox#formSpin::down-arrow { image:url(tongyuicons:chevron-down.svg); width:12px; height:12px; }
QPlainTextEdit#formTextArea { background:#fff; border:1px solid #d5e5ee; border-radius:8px; padding:7px 10px; }
QPlainTextEdit#formTextArea:focus { border-color:#65abd1; }
QTextBrowser#conversation { border:0; background:transparent; padding:14px; }
QListWidget::item { padding:7px; border-radius:6px; }
QListWidget::item:selected { background:#e0f0fa; color:#173c50; }
QListWidget#cardList::item { padding:0; border:0; background:transparent; }
QListWidget#cardList::item:selected { background:transparent; }
QPushButton { background:#fff; border:1px solid #d5e5ec; border-radius:8px; padding:0 12px; height:32px; min-height:0; }
QPushButton:hover { background:#edf7fc; }
QPushButton[buttonRole="secondary"] { height:32px; min-height:0; padding:0 12px; background:#ffffff; border:1px solid #d5e5ec; border-radius:8px; color:#17394b; font-size:14px; font-weight:400; }
QPushButton[buttonRole="secondary"]:hover { background:#edf7fc; border:1px solid #d5e5ec; }
QPushButton[buttonRole="secondary"]:focus { background:#ffffff; border:1px solid #7db9dc; }
QPushButton[buttonRole="secondary"]:pressed { background:#dff0f8; border:1px solid #6aa9cc; }
QPushButton[buttonRole="secondary"]:disabled { background:#edf2f5; border:1px solid #d5e0e5; color:#93a5af; }
QPushButton[buttonRole="tertiary"] { min-height:0; padding:0 12px; background:#f4f9fc; border:1px solid #e1ecf3; border-radius:8px; color:#234e67; font-size:14px; font-weight:400; }
QPushButton[buttonRole="tertiary"]:hover { background:#e4f2fa; border-color:#c1dce9; }
QPushButton[buttonRole="tertiary"]:focus { background:#f4f9fc; border-color:#a9cfe2; }
QPushButton[buttonRole="tertiary"]:pressed { background:#d9edf8; border-color:#8fbfd7; }
QPushButton[buttonRole="tertiary"]:disabled { background:#edf4f8; border-color:#dfeaf0; color:#9bb0bb; }
QPushButton[buttonRole="shortcut"] { min-height:0; padding:8px 12px; background:#f4f9fc; border:1px solid #e1ecf3; border-radius:8px; color:#234e67; font-size:14px; font-weight:400; }
QPushButton[buttonRole="shortcut"]:hover { background:#e4f2fa; border-color:#c1dce9; }
QPushButton[buttonRole="shortcut"]:focus { background:#f4f9fc; border-color:#a9cfe2; }
QPushButton[buttonRole="shortcut"]:pressed { background:#d9edf8; border-color:#8fbfd7; }
QPushButton[buttonRole="shortcut"]:disabled { background:#edf4f8; border-color:#dfeaf0; color:#9bb0bb; }
QPushButton[buttonRole="danger"] { min-height:0; padding:0 12px; background:#fff7f6; border:1px solid #f0d3ce; border-radius:8px; color:#a34c43; font-size:14px; font-weight:400; }
QPushButton[buttonRole="danger"]:hover { background:#ffefed; border-color:#e8bcb5; }
QPushButton[buttonRole="danger"]:focus { background:#fff7f6; border-color:#d98b80; }
QPushButton[buttonRole="danger"]:pressed { background:#fbe3df; border-color:#d27a6e; }
QPushButton[buttonRole="danger"]:disabled { background:#f5e5e3; border-color:#ebd4d0; color:#c08a83; }
QPushButton[buttonRole="primary"] { height:32px; min-height:0; padding:0 12px; background:#1681b5; border:1px solid #0f709d; border-radius:8px; color:#ffffff; font-size:14px; font-weight:400; }
QPushButton[buttonRole="primary"]:hover { background:#0f78a9; border-color:#0b638e; }
QPushButton[buttonRole="primary"]:focus { background:#1681b5; border-color:#a9ddf2; }
QPushButton[buttonRole="primary"]:pressed { background:#0a5d87; border-color:#084e73; }
QPushButton[buttonRole="primary"]:disabled { background:#c6dce6; border-color:#b4d0dc; color:#7894a1; }
QLineEdit[headerRole="search"] { background:#ffffff; border:1px solid #d5e5ec; border-radius:8px; padding:6px 10px; }
QLineEdit[headerRole="search"]:focus { border-color:#7db9dc; }
QPlainTextEdit#localToolOutput { background:#ffffff; border:0; border-radius:0; padding:0; }
QPushButton#chip, QPushButton#thinkingChip, QPushButton#compactChip { background:#fff; border:1px solid #e1edf3; border-radius:999px; padding:3px 9px; min-height:0; }
QPushButton#chip:hover, QPushButton#thinkingChip:hover, QPushButton#compactChip:hover { background:#edf7fc; border-color:#cfe3ee; }
QPushButton#chip:checked, QPushButton#thinkingChip[active="true"] { background:#d6ebf8; color:#174f70; border-color:#d6ebf8; }
QPushButton#sendCircle, QPushButton#libraryCollapse, QPushButton#chipRemove, QPushButton#heroCarouselArrow { min-height:0; }
QDialog[formDialog="true"], QMessageBox[formDialog="true"] { background:#ffffff; }
QPushButton:focus { border:1px solid #7db9dc; }
QPushButton:disabled { color:#93a5af; background:#edf2f5; }
QScrollArea { border:0; background:transparent; }
QWidget#marketContent { background:transparent; }
QScrollBar:vertical { background:transparent; width:8px; margin:0; }
QScrollBar::handle:vertical { background:#c5d9e4; border-radius:4px; min-height:26px; }
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical { height:0; }
QMenu { background:#ffffff; border:1px solid #d7e7ef; border-radius:12px; padding:6px; }
QMenu::item { padding:8px 12px; border-radius:8px; min-height:20px; }
QMenu::item:selected { background:#edf7fc; color:#17394b; }
QMenu::separator { height:1px; background:#b8b8b8; margin:4px 9px; }
QMenu#thinkingMenu::separator { background:#d8e1e6; margin:4px 9px; }
QLabel#thinkingMenuHint { color:#8a9da7; font-size:12px; padding:5px 12px 4px; }
QFrame#groupPopupSurface { background:#ffffff; border:1px solid #bfd5e1; border-radius:13px; }
QMenu#sidebarProfileMenu, QMenu#discoverMenu { background:#ffffff; border:1px solid #d7e7ef; border-radius:12px; padding:6px; }
QMenu#sidebarProfileMenu::item, QMenu#discoverMenu::item { padding:8px 12px; border-radius:8px; min-height:20px; }
QMenu#sidebarProfileMenu::item:selected, QMenu#discoverMenu::item:selected { background:#edf7fc; color:#17394b; }
QMenu#discoverMenu::item:checked { background:#dcedf8; color:#17394b; font-weight:600; }
QWidget#profileModelItem { background:transparent; padding:7px 12px; }
QLabel#profileModelName { color:#456678; font-size:13px; }
QSplitter::handle { background:#e4eef5; width:3px; }
QFrame#contextChip { background:#eaf4fa; border:1px solid #d2e7f3; border-radius:9px; }
QFrame#contextChip QLabel { background:transparent; color:#235d7b; border:0; padding:3px 2px; font-size:12px; }
QPushButton#chipRemove { background:transparent; border:0; border-radius:9px; padding:0; }
QPushButton#chipRemove:hover { background:#d0e7f5; }
QFrame#composerPopup { background:#ffffff; border:1px solid #dce8f0; border-radius:13px; }
QFrame#composerPopupSurface { background:#ffffff; border:1px solid #dce8f0; border-radius:13px; }
QWidget#assistantPage { background:#fcfefe; }
QLabel#assistantHeroTitle { color:#102f40; font-size:30px; font-weight:700; }
QLabel#assistantHeroSubtitle { color:#778c98; font-size:13px; }
QFrame#assistantInfoCard { background:#f6fbfe; border:1px solid #e2edf3; border-radius:12px; }
QFrame#assistantInfoCard:hover { background:#edf7fc; border-color:#cfe3ee; }
QFrame#popupRight { background:#ffffff; border-left:1px solid #e8eff4; }
QPushButton#popupCategory { background:transparent; border:0; text-align:left; border-radius:7px; padding:7px 10px; }
QPushButton#popupCategory:hover, QPushButton#popupCategory:checked { background:#e6f0f8; color:#16394e; }
QPushButton#popupCategory:disabled { background:transparent; color:#a5b2ba; }
QLineEdit#popupSearch { background:#f1f7fb; border:1px solid #eef3f6; border-radius:8px; padding:6px 10px; }
QListWidget#popupResults { background:transparent; border:0; padding:0; outline:0; }
QListWidget#popupResults::item { padding:4px 7px; border-radius:7px; }
QListWidget#popupResults::item:hover, QListWidget#popupResults::item:selected { background:#e7f2fa; color:#17394b; }
QListWidget#popupResults::item:disabled { color:#a5b2ba; }
QPushButton#popupFooter { background:transparent; border:0; text-align:left; padding:7px 9px; }
QPushButton#popupFooter { height:34px; min-height:0; }
QPushButton#popupFooter:hover { background:#eef6fb; }
QLabel#popupHint { font-size:11px; color:#8196a3; }
QTreeWidget#workspaceTree { border:0; background:transparent; padding:0; outline:0; }
QTreeWidget#workspaceTree::item { min-height:27px; padding:3px 4px; border-radius:5px; }
QTreeWidget#workspaceTree::item:hover, QTreeWidget#workspaceTree::item:selected { background:#cce8f7; color:#173c50; }


"""




class CardList(QListWidget):
    """Selectable server-backed card grid. Actions operate on the selected real item."""
    def __init__(self):
        super().__init__()
        self.setObjectName('cardList')
        self.setViewMode(QListView.ViewMode.IconMode)
        self.setMovement(QListView.Movement.Static)
        self.setResizeMode(QListView.ResizeMode.Adjust)
        self.setWrapping(True)
        self.setSpacing(6)
        self.setUniformItemSizes(True)
        self.setGridSize(QSize(250, 128))
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.currentItemChanged.connect(self._highlight)

    def _highlight(self, current=None, previous=None):
        for i in range(self.count()):
            item=self.item(i); card=self.itemWidget(item)
            if card is not None:
                card.setProperty('selected',item is current)
                card.style().unpolish(card); card.style().polish(card)

    def add_card(self, data, title, description, meta):
        item=QListWidgetItem(); item.setSizeHint(QSize(238,116)); item.setData(Qt.ItemDataRole.UserRole,data)
        # Store searchable text in a role, and avoid rich-text tooltips from arbitrary prompts.
        item.setData(Qt.ItemDataRole.UserRole.value+1,title+'\n'+description+'\n'+meta); self.addItem(item)
        card=QFrame(); card.setObjectName('card'); card.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        layout=QVBoxLayout(card); layout.setContentsMargins(12,9,12,9); layout.setSpacing(3)
        for text,style in ((title[:28]+('…' if len(title)>28 else ''),'cardTitle'),(description[:58]+('…' if len(description)>58 else ''),'cardDetail'),(meta,'muted')):
            label=QLabel(text); label.setTextFormat(Qt.TextFormat.PlainText); label.setObjectName(style); label.setWordWrap(True); layout.addWidget(label)
        layout.addStretch(1); self.setItemWidget(item,card)
        return item

    def filter_text(self, query):
        query=query.strip().casefold()
        for i in range(self.count()):
            item=self.item(i); item.setHidden(bool(query and query not in str(item.data(Qt.ItemDataRole.UserRole.value+1)).casefold()))
        if self.currentItem() and self.currentItem().isHidden():
            self.setCurrentRow(-1)


# Descriptions describe supported roles, not claims that tools have already run.
MARKET_TEXT = {
    'literature-expert': ('research','#e8eefb','#416eaf','面向研究选题、证据整理、方法对比与研究空白分析。'),
    'senior-dev-expert': ('code','#e4f2e9','#387f69','从需求与软件架构到代码实现建议、测试设计和审查。'),
    'academic-polish-expert': ('edit','#eeeafa','#7861a7','优化论文结构、学术表达、逻辑和术语一致性。'),
}


class TwoLineElidedLabel(QLabel):
    """Plain-text label that keeps a description to two visible lines."""
    def __init__(self, text='', parent=None):
        super().__init__(parent)
        self._full_text=str(text)
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setWordWrap(False)
        self.setMinimumHeight(30)
        self.setMaximumHeight(34)

    def setText(self, text):
        self._full_text=str(text)
        self._refresh_elision()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._refresh_elision()

    def _refresh_elision(self):
        width=max(1,self.contentsRect().width())
        metrics=QFontMetrics(self.font())
        lines=[]; current=''
        for char in self._full_text:
            if char=='\n':
                lines.append(current); current='';
                if len(lines)==2: break
                continue
            candidate=current+char
            if current and metrics.horizontalAdvance(candidate)>width:
                lines.append(current); current=char
                if len(lines)==2: break
            else:
                current=candidate
        if len(lines)<2 and current: lines.append(current)
        if not lines:
            lines=['']
        consumed=''.join(lines)
        if len(consumed)<len(self._full_text):
            lines=lines[:2]
            last=lines[-1].rstrip()
            while last and metrics.horizontalAdvance(last+'…')>width:
                last=last[:-1]
            lines[-1]=last+'…'
        self.setPlainText('\n'.join(lines)) if hasattr(self,'setPlainText') else QLabel.setText(self,'\n'.join(lines))


class TagFlowLayout(QLayout):
    """Wrap tag chips left-to-right according to the card's available width."""
    def __init__(self, parent=None, horizontal=8, vertical=6):
        super().__init__(parent)
        self._items=[]
        self._horizontal=horizontal
        self._vertical=vertical

    def addItem(self, item):
        self._items.append(item)

    def count(self):
        return len(self._items)

    def itemAt(self, index):
        return self._items[index] if 0 <= index < len(self._items) else None

    def takeAt(self, index):
        return self._items.pop(index) if 0 <= index < len(self._items) else None

    def expandingDirections(self):
        return Qt.Orientation(0)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, width):
        return self._do_layout(QRect(0,0,width,0), True)

    def setGeometry(self, rect):
        super().setGeometry(rect)
        self._do_layout(rect, False)

    def sizeHint(self):
        return self.minimumSize()

    def minimumSize(self):
        size=QSize(0,0)
        for item in self._items:
            size=size.expandedTo(item.minimumSize())
        margins=self.contentsMargins()
        size+=QSize(margins.left()+margins.right(),margins.top()+margins.bottom())
        return size

    def _do_layout(self, rect, test_only):
        margins=self.contentsMargins()
        area=rect.adjusted(margins.left(),margins.top(),-margins.right(),-margins.bottom())
        x=area.x(); y=area.y(); line_height=0
        for item in self._items:
            hint=item.sizeHint()
            item_x=x if x==area.x() else x+self._horizontal
            next_x=item_x+hint.width()
            if next_x-area.x()>area.width() and line_height>0:
                item_x=area.x(); y+=line_height+self._vertical; next_x=item_x+hint.width(); line_height=0
            if not test_only:
                item.setGeometry(QRect(QPoint(item_x,y),hint))
            x=next_x; line_height=max(line_height,hint.height())
        return y+line_height-area.y()+margins.top()+margins.bottom()


class CardTextButton(QPushButton):
    """Content-sized card action button with optional trailing icon."""
    def sizeHint(self):
        metrics=QFontMetrics(self.font())
        icon_width=self.iconSize().width() if not self.icon().isNull() else 0
        icon_gap=4 if icon_width else 0
        content_height=max(metrics.height(), self.iconSize().height() if icon_width else 0)
        return QSize(metrics.horizontalAdvance(self.text())+icon_width+icon_gap+8, content_height+4)

    def minimumSizeHint(self):
        return self.sizeHint()


class SidebarIconButton(QPushButton):
    """Borderless sidebar icon control with a tint-only hover state."""
    def __init__(self, icon_name, parent=None):
        super().__init__(parent)
        self._sidebar_icon_name=icon_name
        self._sidebar_icon_hovered=False
        self.setIconSize(QSize(17,17))
        self._refresh_sidebar_icon()

    def _refresh_sidebar_icon(self):
        color='#1f5d7a' if self._sidebar_icon_hovered or self.isChecked() else '#4c8198'
        self.setIcon(line_icon(self._sidebar_icon_name,color,size=17))

    def enterEvent(self,event):
        self._sidebar_icon_hovered=True
        self._refresh_sidebar_icon()
        super().enterEvent(event)

    def leaveEvent(self,event):
        self._sidebar_icon_hovered=False
        self._refresh_sidebar_icon()
        super().leaveEvent(event)

    def nextCheckState(self):
        super().nextCheckState()
        self._refresh_sidebar_icon()


class MarketGrid(QScrollArea):
    """Responsive catalog from authenticated API data, with real per-card actions."""
    def __init__(self, use, details):
        super().__init__()
        self.use=use; self.details=details; self.profiles=[]; self.names={}; self.widgets=[]
        self.query=''; self.category='全部'; self.columns=0; self.order='综合'
        self.setWidgetResizable(True); self.setFrameShape(QFrame.Shape.NoFrame); self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        inner=QWidget(); inner.setObjectName('marketContent');inner.setMinimumWidth(0); self.setWidget(inner); self.viewport().installEventFilter(self)
        self.grid=QGridLayout(inner); self.grid.setContentsMargins(0,4,0,6); self.grid.setHorizontalSpacing(RESPONSIVE_GRID_GAP); self.grid.setVerticalSpacing(RESPONSIVE_GRID_GAP)
        self.grid.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.empty=QLabel('暂无匹配专家'); self.empty.setObjectName('muted'); self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty.setMinimumHeight(120); self.grid.addWidget(self.empty,0,0)

    def set_profiles(self, profiles, names):
        if self.profiles==profiles and self.names==names:return
        self.profiles=list(profiles); self.names=dict(names)
        for widget,_ in self.widgets:
            self.grid.removeWidget(widget); widget.hide(); widget.deleteLater()
        self.widgets=[]
        for p in profiles:self.widgets.append((self.make_card(p),p))
        self.reflow()

    def clear(self):
        self.set_profiles([],{}); self.filter_text(''); self.set_category('全部')

    def filter_text(self,text):
        self.query=text.strip().casefold(); self.reflow()

    def set_category(self,category):
        self.category=category; self.reflow()

    def set_sort(self,order):
        self.order=order; self.reflow()

    def resizeEvent(self,event):
        super().resizeEvent(event)
        if hasattr(self,'grid') and self.column_count()!=self.columns:self.reflow()

    def eventFilter(self,watched,event):
        if watched is self.viewport() and event.type()==QEvent.Type.Resize:
            if hasattr(self,'grid') and self.column_count()!=self.columns:self.reflow()
        return super().eventFilter(watched,event)

    def column_count(self):
        return expert_catalog_columns(self.viewport().width())

    def reflow(self):
        if not hasattr(self,'empty'):return
        cols=self.column_count(); previous_columns=self.columns; self.columns=cols
        for j in range(max(1, previous_columns, cols)):
            self.grid.setColumnStretch(j,1 if j<cols else 0)
        count=0; self.grid.removeWidget(self.empty)
        ordered=sorted(self.widgets,key=lambda pair:str(pair[1].get('name',''))) if self.order=='名称' else (sorted(self.widgets,key=lambda pair:int(pair[1].get('catalog_version') or 0),reverse=True) if self.order=='目录版本' else self.widgets)
        for widget,p in ordered:
            self.grid.removeWidget(widget)
            names=' '.join(self.names.get(x,x) for x in p.get('members',[]))
            text=' '.join(str(p.get(k,'')) for k in ('name','description','category','id'))+' '+names
            show=(self.category=='全部' or p.get('category')==self.category) and (not self.query or self.query in text.casefold())
            widget.setVisible(show)
            if show:self.grid.addWidget(widget,count//cols,count%cols); count+=1
        self.empty.setVisible(not count)
        if not count:self.grid.addWidget(self.empty,0,0,1,cols)

    def make_card(self,p):
        from .expert_market603 import avatar, presentation
        team=p.get('kind')=='team'
        title_text=str(p['name']); category=p.get('category','综合事务')
        desc,tags= presentation(p,self.names)
        card=QFrame();card.setObjectName('marketCard');card.setFixedHeight(RESPONSIVE_GRID_CARD_HEIGHT)
        card.setMinimumWidth(RESPONSIVE_GRID_MIN_CARD_WIDTH);card.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Fixed)
        v=QVBoxLayout(card);v.setContentsMargins(18,16,18,12);v.setSpacing(8)
        head=QHBoxLayout();head.setSpacing(12);head.setAlignment(Qt.AlignmentFlag.AlignTop)
        image=QLabel();image.setFixedSize(48,48);image.setAlignment(Qt.AlignmentFlag.AlignTop|Qt.AlignmentFlag.AlignLeft);image.setPixmap(avatar(p,line_icon));head.addWidget(image,0,Qt.AlignmentFlag.AlignTop)
        col=QVBoxLayout();col.setSpacing(4);col.setAlignment(Qt.AlignmentFlag.AlignTop)
        title=QLabel(title_text);title.setTextFormat(Qt.TextFormat.PlainText);title.setObjectName('cardTitle');title.setStyleSheet('font-size:16px;font-weight:600;');title.setToolTip(title_text);title.setWordWrap(False);title.setMinimumWidth(0);title.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Fixed);col.addWidget(title)
        body=TwoLineElidedLabel(desc);body.setObjectName('cardDetail');body.setToolTip(desc);body.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Fixed);col.addWidget(body);head.addLayout(col,1);v.addLayout(head)
        tag_grid=TagFlowLayout();tag_grid.setContentsMargins(0,0,0,0)
        for i,text in enumerate(tags[:3]):
            tag=QLabel(text);tag.setTextFormat(Qt.TextFormat.PlainText);tag.setProperty('cardTagRole','default');tag.setToolTip(text);tag.setSizePolicy(QSizePolicy.Policy.Maximum,QSizePolicy.Policy.Fixed);tag_grid.addWidget(tag)
        v.addLayout(tag_grid);v.addStretch(1)
        foot=QHBoxLayout();m=QLabel(f'{len(p.get("members",[]))} 个协作岗位' if team else '公共专家');m.setObjectName('muted');foot.addWidget(m,1)
        for text,fn in [('详情',self.details),('使用',self.use)]:
            btn=CardTextButton(text);btn.setProperty('cardRole','text');btn.setSizePolicy(QSizePolicy.Policy.Preferred,QSizePolicy.Policy.Fixed);btn.setCursor(Qt.CursorShape.PointingHandCursor)
            if text=='使用':
                btn.setIcon(line_icon('chevron-right','#3c6075',size=14));btn.setIconSize(QSize(14,14));btn.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
            btn.clicked.connect(lambda checked=False,a=p,f=fn:f(a));foot.addWidget(btn)
        v.addLayout(foot);return card


class PrivateExpertCard(QFrame):
    """Selectable private-expert card used by the management drill-down."""
    selected = Signal(object)

    def __init__(self, profile, parent=None):
        super().__init__(parent)
        self.profile = profile
        self.setObjectName('privateExpertCard')
        self.setFixedHeight(RESPONSIVE_GRID_CARD_HEIGHT)
        self.setMinimumWidth(RESPONSIVE_GRID_MIN_CARD_WIDTH)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 12)
        layout.setSpacing(8)
        title = QLabel(profile.get('name', '未命名专家'))
        title.setObjectName('cardTitle')
        title.setTextFormat(Qt.TextFormat.PlainText)
        title.setWordWrap(False)
        title.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        layout.addWidget(title)
        prompt = TwoLineElidedLabel(profile.get('prompt', ''))
        prompt.setObjectName('cardDetail')
        prompt.setToolTip(profile.get('prompt', ''))
        prompt.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        layout.addWidget(prompt)
        layout.addStretch(1)
        status = QLabel('私人专家 · '+('已启用' if profile.get('enabled') else '已停用'))
        status.setObjectName('muted')
        status.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        layout.addWidget(status)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.selected.emit(self.profile)
        super().mousePressEvent(event)


class ScheduleCard(QFrame):
    """Selectable schedule summary card backed by one server schedule record."""

    selected = Signal(object)

    STATUS_LABELS = {
        'scheduled': '待运行',
        'dispatching': '执行中',
        'submitted': '已提交',
        'cancelled': '已取消',
        'failed': '失败',
        'interrupted': '已中断',
    }

    def __init__(self, data, parent=None):
        super().__init__(parent)
        self.data = data
        self.setObjectName('scheduleCard')
        self.setFixedHeight(192)
        self.setMinimumWidth(320)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 10)
        layout.setSpacing(5)

        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        header.setSpacing(8)
        status = QLabel(self.STATUS_LABELS.get(str(data.get('status', '')), str(data.get('status', '未知状态'))))
        status.setObjectName('historyTaskStatusTag')
        status.setProperty('statusRole', self._status_role(data.get('status')))
        status.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        header.addWidget(status, 0, Qt.AlignmentFlag.AlignLeft)
        due = datetime.fromtimestamp(data['due_at']).strftime('%Y-%m-%d %H:%M:%S') if data.get('due_at') else '未设置执行时间'
        due_label = QLabel(due)
        due_label.setObjectName('scheduleCardMeta')
        due_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        header.addWidget(due_label, 1, Qt.AlignmentFlag.AlignRight)
        layout.addLayout(header)

        title = QLabel(str(data.get('instruction', '')).strip() or '未填写任务指令')
        title.setObjectName('scheduleCardTitle')
        title.setWordWrap(True)
        title.setMaximumHeight(36)
        title.setToolTip(str(data.get('instruction', '')))
        title.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        layout.addWidget(title)

        target = data.get('employee_id') or data.get('team_id') or '自动团队编排'
        target_label = QLabel('执行目标：' + str(target))
        target_label.setObjectName('scheduleCardMeta')
        target_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(target_label)

        details = []
        if data.get('skill_id'):
            details.append('技能：' + str(data['skill_id']))
        if data.get('library_query'):
            details.append('资料检索：' + str(data['library_query']))
        if data.get('task_id'):
            details.append('关联任务：' + str(data['task_id']))
        if data.get('error'):
            details.append('错误：' + str(data['error']))
        detail_label = QLabel('\n'.join(details) if details else '未附加技能或资料检索条件')
        detail_label.setObjectName('scheduleCardMeta')
        detail_label.setWordWrap(True)
        detail_label.setMaximumHeight(36)
        detail_label.setToolTip('\n'.join(details))
        detail_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        layout.addWidget(detail_label)

        id_label = QLabel('定时任务 ID：' + str(data.get('id', '未知')))
        id_label.setObjectName('scheduleCardMeta')
        id_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(id_label)
        # Keep the ID directly below the details; any remaining height belongs
        # below the metadata instead of creating a misleading gap between them.
        layout.addStretch(1)

    @classmethod
    def _status_role(cls, status):
        return {'scheduled': 'primary', 'submitted': 'success', 'failed': 'danger',
                'cancelled': 'info', 'interrupted': 'warning'}.get(status, 'info')

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.selected.emit(self.data)
        super().mousePressEvent(event)


class ScheduleCardGrid(QScrollArea):
    """Responsive schedule cards using the real scroll viewport width."""

    MIN_CARD_WIDTH = 320
    GAP = 14
    selected = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.items = []
        self.cards = []
        self.columns = 0
        self.selected_id = None
        self.setObjectName('scheduleList')
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.inner = QWidget()
        self.inner.setObjectName('scheduleCardContent')
        self.setWidget(self.inner)
        self.grid = QGridLayout(self.inner)
        self.grid.setContentsMargins(0, 8, 0, 8)
        self.grid.setHorizontalSpacing(self.GAP)
        self.grid.setVerticalSpacing(self.GAP)
        self.grid.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.viewport().installEventFilter(self)

    def column_count(self):
        available = max(1, self.viewport().width())
        return max(1, (available + self.GAP) // (self.MIN_CARD_WIDTH + self.GAP))

    def set_items(self, items):
        self.items = list(items)
        if self.selected_id and not any(x.get('id') == self.selected_id for x in self.items):
            self.selected_id = None
        for card in self.cards:
            self.grid.removeWidget(card)
            card.deleteLater()
        self.cards = []
        for data in self.items:
            card = ScheduleCard(data)
            card.selected.connect(self.select)
            self.cards.append(card)
        self.reflow()

    def clear(self):
        self.items = []
        self.selected_id = None
        for card in self.cards:
            self.grid.removeWidget(card)
            card.deleteLater()
        self.cards = []

    def current_data(self):
        return next((x for x in self.items if x.get('id') == self.selected_id), None)

    def select(self, data):
        self.selected_id = data.get('id')
        for card in self.cards:
            card.setProperty('selected', card.data.get('id') == self.selected_id)
            card.style().unpolish(card)
            card.style().polish(card)
            card.update()
        self.selected.emit(data)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.column_count() != self.columns:
            self.reflow()

    def eventFilter(self, watched, event):
        if watched is self.viewport() and event.type() == QEvent.Type.Resize:
            if self.column_count() != self.columns:
                self.reflow()
        return super().eventFilter(watched, event)

    def reflow(self):
        cols = self.column_count()
        self.columns = cols
        for column in range(max(self.columns, 8)):
            self.grid.setColumnStretch(column, 1 if column < cols else 0)
        for card in self.cards:
            self.grid.removeWidget(card)
        for index, card in enumerate(self.cards):
            self.grid.addWidget(card, index // cols, index % cols)


class PrivateExpertGrid(MarketGrid):
    """Responsive, selectable private-expert catalog."""
    profile_selected = Signal(object)

    def __init__(self, parent=None):
        super().__init__(lambda *_: None, lambda *_: None)
        self._selected_profile = None

    @property
    def selected_profile(self):
        return self._selected_profile

    def set_profiles(self, profiles, names=None):
        selected_id = self._selected_profile.get('id') if self._selected_profile else None
        super().set_profiles(profiles, names or {})
        self._selected_profile = next((p for p in self.profiles if p.get('id') == selected_id), None)
        self._sync_selection()

    def make_card(self, profile):
        card = PrivateExpertCard(profile)
        card.selected.connect(self.select_profile)
        return card

    def select_profile(self, profile):
        self._selected_profile = profile
        self._sync_selection()
        self.profile_selected.emit(profile)

    def clear_selection(self):
        self._selected_profile = None
        self._sync_selection()
        self.profile_selected.emit(None)

    def filter_text(self, text):
        super().filter_text(text)
        if self._selected_profile:
            query = text.strip().casefold()
            selected_text = ' '.join(str(self._selected_profile.get(key, '')) for key in ('name', 'prompt', 'id')).casefold()
            if query and query not in selected_text:
                self.clear_selection()

    def _sync_selection(self):
        selected_id = self._selected_profile.get('id') if self._selected_profile else None
        for card, profile in self.widgets:
            card.setProperty('selected', profile.get('id') == selected_id)
            card.style().unpolish(card)
            card.style().polish(card)



class ComposerPopup(QFrame):
    """Native two-column popup, anchored to the composer + control.

    Hover or click a category to open its searchable side panel. No navigation
    or submission occurs merely by opening the popup.
    """
    CATEGORIES = [('file','添加文件','paperclip'),('screenshot','截图提问','scissors'),
                  ('mode','模式','task-list'),('expert','专家','experts'),
                  ('skill','技能','skill'),('connector','连接器','connector')]
    SEARCH_LABELS = {'expert':'搜索专家','skill':'搜索技能','connector':'搜索连接器','mode':'搜索模式','file':'搜索操作'}

    def __init__(self, owner, anchor):
        super().__init__(owner, Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint | Qt.WindowType.NoDropShadowWindowHint)
        self.setObjectName('composerPopup'); self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.owner=owner; self.anchor=anchor; self.category=None; self.rows=[]; self.picked=False
        self.category_buttons={}
        outer=QVBoxLayout(self); outer.setContentsMargins(0,0,0,0); outer.setSpacing(0)
        surface=QFrame(self); surface.setObjectName('composerPopupSurface'); surface.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True); outer.addWidget(surface)
        content=QHBoxLayout(surface); content.setContentsMargins(7,7,7,7); content.setSpacing(6)
        left=QWidget(); left.setFixedWidth(184); lv=QVBoxLayout(left); lv.setContentsMargins(1,1,1,1); lv.setSpacing(2)
        for key, title, icon in self.CATEGORIES:
            if key=='mode':
                sep=QFrame(); sep.setFixedHeight(1); sep.setStyleSheet('background:#e6edf2;border:0;'); lv.addWidget(sep); lv.addSpacing(3)
            b=QPushButton(title + ('（待接入）' if key=='screenshot' else '    ›'))
            b.setObjectName('popupCategory'); b.setIcon(line_icon(icon,size=18)); b.setIconSize(QSize(18,18)); b.setMinimumHeight(36)
            b.setCheckable(key!='screenshot'); b.setProperty('popupCategoryKey',key)
            if key=='screenshot':
                b.setEnabled(False); b.setToolTip('截图提问尚未接入，不会上传截图。')
            else:
                b.installEventFilter(self); b.clicked.connect(lambda checked=False,k=key:self.select_category(k, True))
            self.category_buttons[key]=b; lv.addWidget(b)
        content.addWidget(left,0,Qt.AlignmentFlag.AlignBottom)
        self.right=QFrame(); self.right.setObjectName('popupRight'); self.right.setFixedSize(284,330)
        rv=QVBoxLayout(self.right); rv.setContentsMargins(9,3,2,2); rv.setSpacing(5)
        bar=QHBoxLayout(); bar.setSpacing(4)
        self.search=FormLineEdit(); self.search.setObjectName('popupSearch'); self.search.installEventFilter(self); bar.addWidget(self.search,1)
        self.refresh=QPushButton(); self.refresh.setObjectName('flat'); self.refresh.setFixedSize(31,32); self.refresh.setIcon(line_icon('refresh',size=17)); self.refresh.setToolTip('从 Brain 刷新目录'); self.refresh.clicked.connect(self.refresh_catalog); bar.addWidget(self.refresh)
        rv.addLayout(bar)
        self.results=QListWidget(); self.results.setObjectName('popupResults'); self.results.setIconSize(QSize(23,23)); self.results.setSpacing(1); self.results.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff); self.results.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded); self.results.setTextElideMode(Qt.TextElideMode.ElideRight); self.results.setWordWrap(True)
        self.results.itemClicked.connect(self.pick_item); self.results.itemActivated.connect(self.pick_item); self.results.installEventFilter(self); rv.addWidget(self.results,1)
        self.empty=QLabel('暂无匹配结果'); self.empty.setObjectName('popupHint'); self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter); self.empty.hide(); rv.addWidget(self.empty)
        self.hint=QLabel(); self.hint.setObjectName('popupHint'); self.hint.setWordWrap(True); rv.addWidget(self.hint)
        self.footer=QPushButton('召唤更多专家  ›'); self.footer.setObjectName('popupFooter'); self.footer.clicked.connect(self.open_more); rv.addWidget(self.footer)
        content.addWidget(self.right)
        self.search.textChanged.connect(self.filter_results)

    def show_at_anchor(self):
        QApplication.instance().installEventFilter(self)
        self.adjustSize(); self.show(); self.reposition(); self.raise_(); self.activateWindow(); self.category_buttons['file'].setFocus()

    def reposition(self):
        self.layout().activate();self.adjustSize()
        point=self.anchor.mapToGlobal(QPoint(0,0)); screen=QApplication.screenAt(point) or self.anchor.screen()
        bounds=screen.availableGeometry()
        if self.right.isVisible():
            self.right.setFixedHeight(min(330,max(160,bounds.height()-32)));self.layout().activate();self.adjustSize()
        x=max(bounds.left()+4,min(point.x(),bounds.right()-self.width()-3))
        y=point.y()-self.height()-8
        if y<bounds.top()+4:
            y=point.y()+self.anchor.height()+8
        y=max(bounds.top()+4,min(y,bounds.bottom()-self.height()-3))
        self.move(x,y)

    def select_category(self, category, focus=False):
        if self.picked:return
        for key, button in self.category_buttons.items(): button.setChecked(key==category)
        if self.category != category:
            self.category=category
            self.rows=composer_entries(category,self.owner._catalog_profiles,self.owner._composer_skills,self.owner._composer_connectors)
            self.search.blockSignals(True); self.search.clear(); self.search.setPlaceholderText(self.SEARCH_LABELS.get(category,'搜索')); self.search.blockSignals(False)
            self.refresh.setVisible(category in ('expert','skill','connector'))
            self.footer.setText({'expert':'召唤更多专家  ›','skill':'查看全部技能  ›','connector':'查看全部连接器  ›'}.get(category,''))
            self.footer.setVisible(category in ('expert','skill','connector'))
            hint={'expert':'选中后添加至输入框，不会自动发送。','skill':'选中的技能随下一次协作任务提交。','connector':'仅显示现有能力，未接入的服务不可调用。','mode':'任务模式可随时切换。','file':'可直接添加文件或选择目录，发送时确认读取授权。也可拖入输入框。'}.get(category,'')
            self.hint.setText(hint); self.filter_results(''); self.right.show(); self.reposition()
        if focus:self.search.setFocus()

    def filter_results(self, text):
        self.results.clear()
        rows=filter_composer_entries(self.rows,text)
        for e in rows:
            color=MARKET_TEXT.get((e.get('payload') or {}).get('id'),('', '', '#416b87',''))[2]
            item=QListWidgetItem(line_icon(e['icon'],color,size=21),e['title']+'\n'+e['sub'])
            item.setData(Qt.ItemDataRole.UserRole,e); item.setSizeHint(QSize(245,46))
            if not e['enabled']:item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEnabled & ~Qt.ItemFlag.ItemIsSelectable)
            self.results.addItem(item)
        self.empty.setVisible(not rows)
        for i in range(self.results.count()):
            if self.results.item(i).data(Qt.ItemDataRole.UserRole)['enabled']:
                self.results.setCurrentRow(i); break

    def eventFilter(self, watched, event):
        if event.type()==QEvent.Type.MouseButtonPress and self.isVisible():
            if watched is not self and not self.isAncestorOf(watched):
                self.close(); return False
        if event.type()==QEvent.Type.Enter and watched in self.category_buttons.values() and watched.isEnabled():
            self.select_category(watched.property('popupCategoryKey'))
        if event.type()==QEvent.Type.KeyPress:
            key=event.key()
            if key==Qt.Key.Key_Escape:
                self.close(); return True
            if watched is self.search and key in (Qt.Key.Key_Down,Qt.Key.Key_Up):
                direction=1 if key==Qt.Key.Key_Down else -1
                index=self.results.currentRow()+direction
                while 0<=index<self.results.count():
                    if self.results.item(index).data(Qt.ItemDataRole.UserRole)['enabled']:
                        self.results.setCurrentRow(index); break
                    index+=direction
                return True
            if watched is self.search and key in (Qt.Key.Key_Return,Qt.Key.Key_Enter):
                self.pick_item(self.results.currentItem()); return True
        return super().eventFilter(watched,event)

    def keyPressEvent(self,event):
        if event.key()==Qt.Key.Key_Escape:self.close(); return
        super().keyPressEvent(event)

    def pick_item(self,item):
        if self.picked or item is None:return
        row=item.data(Qt.ItemDataRole.UserRole)
        if not row or not row['enabled']:return
        self.picked=True;owner=self.owner;self.close()
        owner.raise_();owner.activateWindow();QTimer.singleShot(100,lambda:owner.apply_composer_choice(row))

    def open_more(self):
        category=self.category
        owner=self.owner;self.close();QTimer.singleShot(0,lambda:owner.open_capability_market(category))

    def refresh_catalog(self):
        category=self.category
        owner=self.owner;self.close();QTimer.singleShot(0,lambda:owner.open_composer_menu(force=True,category=category))

    def hideEvent(self,event):
        # Qt.Popup can hide on an outside click without a close event.
        self.owner.set_composer_expanded(False)
        super().hideEvent(event)

    def closeEvent(self,event):
        app=QApplication.instance()
        if app is not None:app.removeEventFilter(self)
        super().closeEvent(event)


class Window(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle('Tongyu Desktop')
        self.setWindowIcon(QIcon(str(Path(__file__).resolve().parent / 'ui' / 'assets' / 'tongyu.ico')))
        # The main window must always use a native movable title bar; popups alone
        # use FramelessWindowHint. Work within the screen's logical usable bounds.
        self.setWindowFlags(Qt.WindowType.Window | Qt.WindowType.WindowTitleHint |
                            Qt.WindowType.WindowSystemMenuHint | Qt.WindowType.WindowMinMaxButtonsHint |
                            Qt.WindowType.WindowCloseButtonHint)
        self.resize(1200, 760)
        self.setMinimumSize(640, 420)
        self.recover_shortcut=QShortcut(QKeySequence('Ctrl+Shift+M'),self)
        self.recover_shortcut.setContext(Qt.ShortcutContext.WindowShortcut)
        self.recover_shortcut.activated.connect(self.recover_window)
        self.client = DesktopClient()
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix='tongyu-net')
        self.history_pool683=ThreadPoolExecutor(max_workers=2,thread_name_prefix='tongyu-history')
        self._live_chat683=None;self._history683=HistoryRead();self._history_future683=None
        self._chat_render_dirty683=None;self._chat_detail683={};self._feedback683={}
        self.poll_pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix='tongyu-task')
        self.trace_export_pool=ThreadPoolExecutor(max_workers=1,thread_name_prefix='tongyu-trace-export')
        self._trace_exporting674=False
        self._poll_failures674=0
        self._auth_required681=False;self._auth_target681=None;self._auth_prompted681=False;self._readonly_monitor681=None
        self._activity_signature674=None
        self.recent_state=RecentHistory();self._monitor_id=None;self._monitor_snapshot=None
        self._view_snapshot=None;self._pending_task_title=None;self._pending_task_source=None;self._leaving=False
        self.bus = Bus()
        self.bus.result.connect(self.on_result)
        self.bus.failure.connect(self.on_failure)
        self.bus.delta.connect(self.append_delta)
        self.bus.web_progress.connect(self.show_web_progress)
        self.busy = False
        self.session_id = None
        self.logged_in = False
        self.task_id = None
        self.task_active = False
        self.poll_inflight = False
        self._messages = []
        self._pending_message = None
        self._last_task_text = None
        self._task_generation = 0
        self._agent_names = {}
        self._catalog_profiles = {}
        self._chosen_expert = None
        self._composer_skills = {}; self._composer_connectors = {}; self._composer_catalog_at = None
        self._composer_skill = None; self._composer_query = None; self._composer_mode = 'chat'
        self._composer_popup = None; self._composer_pending_category = None
        self._steps_snapshot = None
        self._task_profile_names = {}
        self._pending_profile_name = None
        self.render_timer = QTimer(self); self.render_timer.setSingleShot(True)
        self._pending_delta682=[]
        self.render_timer.setInterval(150); self.render_timer.timeout.connect(self.flush_chat_preview682)
        self.task_timer = QTimer(self)
        self.task_timer.setInterval(2000)
        self.task_timer.timeout.connect(self.poll_task)
        self.trace_timer674=QTimer(self);self.trace_timer674.setSingleShot(True);self.trace_timer674.setInterval(150)
        self.trace_timer674.timeout.connect(self.paint_activity674)
        self.pages = QStackedWidget()
        # Some stacked pages have large minimum size hints. Put the stack into
        # a resizable scroll viewport rather than letting them force the OS
        # window above the screen. Normal-sized displays need no extra scrolling.
        self.screen_scroll=QScrollArea()
        self.screen_scroll.setWidgetResizable(True)
        self.screen_scroll.setMinimumSize(0,0)
        self.screen_scroll.setWidget(self.pages)
        self.setCentralWidget(self.screen_scroll)
        self.workspace=WorkspaceUI(self,line_icon)
        self.project_tools=ProjectUI(self)
        self.build_login()
        self.build_chat()
        self.statusBar().showMessage('等待连接')
        settings, user, remember = load_preferences()
        self.admin_ssh='--admin-ssh' in sys.argv
        from .connection import BRAIN_ORIGIN
        self.brain_url=BRAIN_ORIGIN
        self.mode.setCurrentIndex(3 if '--dev' in sys.argv else 2 if '--demo' in sys.argv else 0 if self.admin_ssh else 4)
        self.mode.setVisible(self.admin_ssh)
        self.form.labelForField(self.mode).setVisible(self.admin_ssh)
        self.host.setText(settings.host or 'ssh.zzai.scnet.cn')
        self.port.setText(str(settings.port))
        self.ssh_user.setText(settings.ssh_user)
        self.known_hosts.setText(settings.known_hosts)
        self.username.setText(user)
        self.remember.setChecked(remember and ((self.admin_ssh and settings.mode=='ssh') or (self.mode.currentIndex()==4 and settings.mode=='https' and settings.brain_url==self.brain_url)))
        self._saved_credentials_available = self.remember.isChecked() and bool(user)
        self.resume_credentials.setChecked(False)
        self.update_mode()
        for field in (self.username, self.password, self.confirm_password):
            field.setFixedHeight(34)
        if '--demo' in sys.argv:
            QTimer.singleShot(100, lambda: self.connect_account(False))
        elif self.remember.isChecked() and user:
            QTimer.singleShot(100, lambda: self.connect_account(True))

    def recover_window(self):
        """Fit once on startup or on demand; never fight user drag/resize."""
        if self.isMaximized() or self.isMinimized() or self.isFullScreen():self.showNormal()
        screen=self.screen() or QApplication.primaryScreen()
        if screen is None:return
        avail=screen.availableGeometry()
        frame=self.frameGeometry(); client=self.geometry()
        decoration=(max(0,frame.width()-client.width()),max(0,frame.height()-client.height()))
        x,y,w,h=fit_window((avail.x(),avail.y(),avail.width(),avail.height()),decoration)
        self.setMinimumSize(min(640,w),min(420,h))
        self.resize(w,h);self.move(x,y)

    def build_login(self):
        self.login_page = QWidget()
        self.login_page.setObjectName('loginPage')
        layout = QVBoxLayout(self.login_page)
        layout.addStretch(1)
        panel = QWidget(); panel.setObjectName('loginPanel')
        panel.setMinimumWidth(460); panel.setMaximumWidth(590)
        panel.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)
        form_layout = QVBoxLayout(panel)
        form_layout.setSpacing(20)
        form_layout.setContentsMargins(24, 20, 24, 20)
        brand_row = QHBoxLayout(); brand_row.setSpacing(14)
        logo = QLabel(); logo.setObjectName('loginLogo'); logo.setFixedSize(48, 48)
        logo.setPixmap(QIcon(str(Path(__file__).resolve().parent / 'ui' / 'assets' / 'tongyu-cat.png')).pixmap(QSize(48, 48)))
        self.login_logo = logo
        brand_row.addWidget(logo, 0, Qt.AlignmentFlag.AlignVCenter)
        title = QLabel('Tongyu'); title.setObjectName('loginBrand'); brand_row.addWidget(title)
        brand_row.addStretch(1); form_layout.addLayout(brand_row)
        sub = QLabel('个人智能体 · 安全连接云端大脑'); sub.setObjectName('loginSubtitle'); form_layout.addWidget(sub)
        form = QFormLayout(); self.form=form; form.setVerticalSpacing(20)
        form.setHorizontalSpacing(6)
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.DontWrapRows)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        form.setFormAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        self.mode = FormComboBox(height=LOGIN_HEIGHT); self.mode.addItems(['自动 SSH 隧道', '已有本地端口转发（首次真实联调）', '离线演示（无服务器）', '本地开发联调（模拟模型，18761）','VPN / 局域网直连'])
        form.addRow('连接方式', self.mode)
        self.host = FormLineEdit(height=LOGIN_HEIGHT); form.addRow('SSH 主机', self.host)
        self.port = FormLineEdit(height=LOGIN_HEIGHT); form.addRow('SSH 端口', self.port)
        self.ssh_user = FormLineEdit(height=LOGIN_HEIGHT); form.addRow('SSH 用户名', self.ssh_user)
        self.ssh_password = FormLineEdit(height=LOGIN_HEIGHT); self.ssh_password.setEchoMode(QLineEdit.EchoMode.Password); form.addRow('SSH 密码', self.ssh_password)
        self.known_hosts = FormLineEdit(height=LOGIN_HEIGHT); form.addRow('已验证主机密钥', self.known_hosts)
        self.username = FormLineEdit(height=34); self.username.setObjectName('loginField'); self.username.setPlaceholderText('例如 owner'); form.addRow('账号', self.username)
        self.password = FormLineEdit(height=34); self.password.setObjectName('passwordField'); self.password.setEchoMode(QLineEdit.EchoMode.Password); form.addRow('密码', self.password)
        self.password_toggle = QAction(self.password); self.password_toggle.setCheckable(True); self.password_toggle.setToolTip('显示密码'); self.password_toggle.setIcon(line_icon('eye-off', '#426E83', 18))
        self.password_toggle.toggled.connect(lambda visible: self._set_login_password_visibility(visible)); self.password.addAction(self.password_toggle, QLineEdit.ActionPosition.TrailingPosition)
        self.confirm_password = FormLineEdit(height=34); self.confirm_password.setObjectName('passwordField'); self.confirm_password.setEchoMode(QLineEdit.EchoMode.Password); form.addRow('确认密码', self.confirm_password)
        # Keep the visible account label column compact. Hidden SSH labels are
        # allowed to retain their natural width instead of creating a large
        # empty gap before the account fields.
        account_labels=[form.labelForField(field) for field in (self.username, self.password, self.confirm_password)]
        label_width=max(label.sizeHint().width() for label in account_labels if label is not None)
        for label in account_labels:
            if label is not None:label.setFixedWidth(label_width)
        # Match each label's outer height to its field so AlignVCenter is
        # applied inside the same row box instead of leaving the label at top.
        for field in (self.mode, self.host, self.port, self.ssh_user,
                      self.ssh_password, self.known_hosts, self.username,
                      self.password, self.confirm_password):
            label=form.labelForField(field)
            if label is not None:
                label.setFixedHeight(field.height())
                label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        # TONGYU_LOGIN_LAYOUT_FIX_V053
        for field in (self.host, self.port, self.ssh_user, self.ssh_password,
                      self.known_hosts):
            field.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        for field in (self.username, self.password, self.confirm_password):
            field.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed); field.setFixedHeight(34)
        self.mode.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        form_layout.addLayout(form)
        self.confirm_password.hide(); form.labelForField(self.confirm_password).hide()
        self.account_actions = QVBoxLayout(); self.account_actions.setContentsMargins(0, 0, 0, 0); self.account_actions.setSpacing(8)
        self.resume_credentials = QCheckBox('使用已保存凭据连接'); self.account_actions.addWidget(self.resume_credentials, 0, Qt.AlignmentFlag.AlignLeft)
        self.remember = QCheckBox('记住登录令牌（Windows 凭据管理器）'); self.account_actions.addWidget(self.remember, 0, Qt.AlignmentFlag.AlignLeft); form_layout.addLayout(self.account_actions)
        self.help = QLabel('首次连接须已通过可信渠道确认 SSH 主机密钥。Tongyu 密码不会保存在本地。直接使用 Tongyu 账号注册和登录。'); self.help.setWordWrap(True); self.help.setObjectName('muted'); form_layout.addWidget(self.help)
        self.login = QPushButton('连接并登录'); set_button_role(self.login,'primary'); self.login.clicked.connect(lambda: self.connect_account(self.resume_credentials.isChecked() and not self.password.text())); form_layout.addWidget(self.login)
        self.register_button = QPushButton('注册新账号'); self.register_button.setObjectName('loginTextLink'); self.register_button.clicked.connect(self.register_account)
        register_link_row = QHBoxLayout(); register_link_row.setContentsMargins(0, 0, 0, 0); register_link_row.addStretch(1); register_link_row.addWidget(self.register_button, 0, Qt.AlignmentFlag.AlignRight); form_layout.addLayout(register_link_row)
        self.resume_button = self.resume_credentials
        self.registration_actions = QHBoxLayout(); self.registration_actions.setSpacing(10)
        self.cancel_register_button = QPushButton('取消'); set_button_role(self.cancel_register_button,'secondary'); self.cancel_register_button.clicked.connect(self.cancel_registration)
        self.submit_register_button = QPushButton('注册'); set_button_role(self.submit_register_button,'primary'); self.submit_register_button.clicked.connect(self.register_account)
        self.registration_actions.addWidget(self.cancel_register_button, 1); self.registration_actions.addWidget(self.submit_register_button, 1); form_layout.addLayout(self.registration_actions)
        self.cancel_register_button.hide(); self.submit_register_button.hide()
        self._login_busy_widgets = (self.mode, self.host, self.port, self.ssh_user,
                                    self.ssh_password, self.known_hosts, self.username,
                                    self.password, self.confirm_password,
                                    self.resume_credentials, self.remember,
                                    self.login, self.register_button,
                                    self.cancel_register_button, self.submit_register_button)
        self._login_busy_actions = (self.password_toggle,)
        self.mode.currentIndexChanged.connect(self.update_mode)
        self.password.returnPressed.connect(lambda: self.connect_account(self.remember.isChecked() and not self.password.text()))
        self.confirm_password.returnPressed.connect(self.register_account)
        layout.addWidget(panel, alignment=Qt.AlignmentFlag.AlignHCenter)
        layout.addStretch(1)
        self.pages.addWidget(self.login_page)

    def _set_login_password_visibility(self, visible):
        mode = QLineEdit.EchoMode.Normal if visible else QLineEdit.EchoMode.Password
        self.password.setEchoMode(mode)
        self.confirm_password.setEchoMode(mode)
        self.password_toggle.setIcon(line_icon('eye' if visible else 'eye-off', '#426E83', 18))
        self.password_toggle.setToolTip('隐藏密码' if visible else '显示密码')

    def set_registration_mode(self, enabled):
        enabled = bool(enabled)
        self.registration_mode = enabled
        self.confirm_password.setVisible(enabled); self.form.labelForField(self.confirm_password).setVisible(enabled)
        self.resume_credentials.setVisible(not enabled); self.remember.setVisible(not enabled); self.register_button.setVisible(not enabled); self.help.setVisible(not enabled); self.login.setVisible(not enabled)
        self.cancel_register_button.setVisible(enabled); self.submit_register_button.setVisible(enabled)
        if not enabled: self.confirm_password.clear()

    def cancel_registration(self):
        if not self.busy: self.set_registration_mode(False)

    def update_mode(self, *_):
        ssh = self.mode.currentIndex()==0 and getattr(self,'admin_ssh',False)
        for w in (self.host,self.port,self.ssh_user,self.ssh_password,self.known_hosts):
            w.setVisible(ssh); self.form.labelForField(w).setVisible(ssh); w.setEnabled(ssh)
        secure=ssh or self.mode.currentIndex()==4
        self.remember.setEnabled(secure); self.resume_credentials.setEnabled(secure and getattr(self, '_saved_credentials_available', False)); self.resume_button.setEnabled(secure and getattr(self, '_saved_credentials_available', False))
        demo=self.mode.currentIndex()==2
        self.username.setEnabled(not demo); self.password.setEnabled(not demo); self.register_button.setEnabled(not demo)
        if not secure:
            self.remember.setChecked(False); self.resume_credentials.setChecked(False)
        if demo: label='离线演示：不联网、不持久化。'
        elif self.mode.currentIndex()==3: label='本地联调（模拟模型），请启动 dev_server.bat；直接注册。'
        elif ssh: label='负责人 SSH 联调：须核验主机密钥；SSH 凭据不向普通用户分发。'
        elif self.mode.currentIndex()==4: label='已配置 Brain：'+getattr(self,'brain_url','')+'。局域网直接使用，外网请先连接 WireGuard；直接注册或登录。业务对话及任务数据自动归档至 FancyTech 数据湖。'
        else: label='负责人联调：使用已有 18760 本地转发；普通用户请使用 VPN 直连。'
        self.help.setText(label)

    def build_chat(self):
        self.chat_page=QWidget(); outer=QHBoxLayout(self.chat_page); outer.setContentsMargins(0,0,0,0); outer.setSpacing(0)
        sidebar=QWidget(); self._stream_sidebar682=sidebar;sidebar.setObjectName('sidebar'); sidebar.setFixedWidth(SIDEBAR_WIDTH)
        side=QVBoxLayout(sidebar); side.setContentsMargins(10,17,10,9); side.setSpacing(3)
        brand=QLabel('Tongyu'); brand.setObjectName('brand'); side.addWidget(brand)
        version=QLabel('0.6.0 RC6.9.0'); version.setObjectName('muted'); side.addWidget(version)
        side.addSpacing(15)
        self.nav=QListWidget(); self.nav.setObjectName('navigation'); self.nav.setIconSize(QSize(17,17)); self.nav.setSpacing(0); self.nav.setTextElideMode(Qt.TextElideMode.ElideRight); self.nav.setUniformItemSizes(True)
        self.nav.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff); self.nav.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        for title,icon in [('新建任务','new'),('助理','assistant'),('专家·技能·连接器','experts'),('定时任务','schedule'),('资料库','library'),('发现','discover')]:
            item=QListWidgetItem(line_icon(icon),title); item.setSizeHint(QSize(1,34)); self.nav.addItem(item)
        self.nav.setFixedHeight(204); self.nav.setMouseTracking(True); self.nav.viewport().setMouseTracking(True); self.nav.installEventFilter(self); self.nav.viewport().installEventFilter(self); self.nav.currentRowChanged.connect(self.navigate_primary); self.nav.itemClicked.connect(self._primary_item_clicked); side.addWidget(self.nav)
        # Compatibility aliases: the primary entries now share one QListWidget.
        self.new=self.nav; self.discover_button=self.nav
        side.addSpacing(18)
        recent_header=QHBoxLayout(); recent_header.setSpacing(0); recent_header.setAlignment(Qt.AlignmentFlag.AlignVCenter)
        recent_label=QLabel('最近'); recent_label.setObjectName('sideSection'); recent_label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter); recent_header.addWidget(recent_label); recent_header.addStretch(1)
        self.history_filter=SidebarIconButton('task-list'); self.history_filter.setCheckable(True); self.history_filter.setObjectName('flat'); self.history_filter.setFixedSize(24,24); self.history_filter.setToolTip('仅显示协作任务记录'); self.history_filter.clicked.connect(self.toggle_task_history_filter); recent_header.addWidget(self.history_filter)
        self.refresh=SidebarIconButton('refresh'); self.refresh.setObjectName('flat'); self.refresh.setFixedSize(24,24); self.refresh.setToolTip('刷新历史'); self.refresh.clicked.connect(self.refresh_history); recent_header.addWidget(self.refresh)
        self.history_delete=SidebarIconButton('more'); self.history_delete.setObjectName('flat'); self.history_delete.setFixedSize(24,24); self.history_delete.setToolTip('管理选中的会话或协作任务'); self.history_delete.clicked.connect(self.selected_history_menu); recent_header.addWidget(self.history_delete); side.addLayout(recent_header)
        self.sessions=QListWidget(); self.sessions.setObjectName('recent'); self.sessions.setItemDelegate(RecentDelegate(self.sessions)); self.sessions.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff); self.sessions.setTextElideMode(Qt.TextElideMode.ElideRight); self.sessions.setUniformItemSizes(True); self.sessions.setMouseTracking(True); self.sessions.setMinimumHeight(52); self.sessions.setMaximumHeight(190); self.sessions.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel); self.sessions.itemClicked.connect(lambda item:self.select_session(item,None));self.sessions.itemActivated.connect(lambda item:self.select_session(item,None));self.sessions.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu);self.sessions.customContextMenuRequested.connect(self.recent_menu);side.addWidget(self.sessions,0)
        self.delete_shortcut=QShortcut(QKeySequence('Delete'),self.sessions);self.delete_shortcut.setContext(Qt.ShortcutContext.WidgetShortcut);self.delete_shortcut.activated.connect(self.delete_selected_history)
        self.history_button683=self.history_filter
        self._recent_pending_key=None
        # A task opened from a scheduled-task card is a history/detail view,
        # not an entry into the Discover workspace.
        self._task_detail_from_schedule=False
        groups=QLabel('分组'); groups.setObjectName('sideSection'); groups.setToolTip('本机项目分组与关联任务'); side.addWidget(groups)
        self.workspace.sidebar(side)
        side.addStretch(1)
        profile_row=QFrame(); profile_row.setObjectName('profileFooter'); profile_row.setFixedHeight(47); profile_layout=QHBoxLayout(profile_row); profile_layout.setContentsMargins(0,8,0,4); profile_layout.setSpacing(0)
        self.profile=QPushButton('未登录'); self.profile.setIcon(line_icon('profile')); self.profile.setIconSize(QSize(18,18)); self.profile.setObjectName('profile'); self.profile.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Fixed); self.profile.setFixedHeight(34); self.profile.clicked.connect(self.open_profile); side.addWidget(profile_row); profile_layout.addWidget(self.profile)
        self.identity=QLabel(''); self.identity.setTextFormat(Qt.TextFormat.PlainText); self.identity.setWordWrap(True); self.identity.setObjectName('muted'); self.identity.hide()
        outer.addWidget(sidebar)
        self.work_pages=QStackedWidget(); self.work_pages.setObjectName('workspace'); outer.addWidget(self.work_pages,1); self.work_pages.currentChanged.connect(self.update_home_highlight)
        self.task_tabs=QTabWidget(); self.task_tabs.tabBar().hide(); self.work_pages.addWidget(self.task_tabs)
        body=QWidget(); self._stream_body682=body;body.setObjectName('taskHome'); body_layout=QVBoxLayout(body); body_layout.setContentsMargins(0,0,0,0); body_layout.setSpacing(0)
        self.chat_header=SplitPageHeader(); self.chat_header.setObjectName('pageHeader')
        self.heading=QLabel('新任务'); self.heading.setTextFormat(Qt.TextFormat.PlainText); self.heading.setObjectName('pageHeaderTitle'); self.heading.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Fixed); self.chat_header.add_left(self.heading)
        self.context660_btn=QPushButton('上下文 / 记忆'); self.context660_btn.setProperty('headerRole','secondary'); self.context660_btn.setFixedHeight(CONTROL_HEIGHT); self.context660_btn.setSizePolicy(QSizePolicy.Policy.Preferred,QSizePolicy.Policy.Fixed); self.context660_btn.clicked.connect(self.manage_context660); self.chat_header.add_right(self.context660_btn)
        body_layout.addWidget(self.chat_header); self.chat_header.hide()
        chat_content=QWidget(); content=QVBoxLayout(chat_content); content.setContentsMargins(24,12,24,9); content.setSpacing(10); body_layout.addWidget(chat_content,1)
        self.home_panel=QWidget(); self.home_panel.setObjectName('homePanel'); home=QVBoxLayout(self.home_panel); home.setContentsMargins(0,0,0,0); home.setSpacing(18)
        home.addStretch(1)
        welcome=QLabel('Tongyu，我帮你'); welcome.setObjectName('homeTitle'); welcome.setAlignment(Qt.AlignmentFlag.AlignCenter); home.addWidget(welcome)
        chips=QHBoxLayout(); chips.setSpacing(8); chips.addStretch(1)
        self.home_scenario_buttons=[]
        for title,prompt in [('创作文档','请帮我起草一份结构化工作方案。'),('分析数据','请制定一份数据分析计划。'),('代码开发','请帮我设计一个 Python 项目的实现方案。'),('科研调研','请帮我设计科研任务的调研和实验方案。'),('论文润色','请帮我润色下面的学术论文段落：')]:
            b=QPushButton(title); b.setProperty('buttonRole','secondary'); b.setFixedHeight(CONTROL_HEIGHT); b.setSizePolicy(QSizePolicy.Policy.Preferred,QSizePolicy.Policy.Fixed); b.clicked.connect(lambda checked=False,t=prompt:self.input.setPlainText(t)); chips.addWidget(b); self.home_scenario_buttons.append(b)
        chips.addStretch(1); home.addLayout(chips); content.addWidget(self.home_panel,2)
        self.output=MarkdownView(); self.output.setObjectName('conversation'); self.output.setMaximumWidth(READING_WIDTH); self.output.setMinimumWidth(0); self.output.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded); self.output.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Expanding)
        self.reading_panel=QWidget(); reading=QHBoxLayout(self.reading_panel); reading.setContentsMargins(0,0,0,0); reading.setSpacing(0); reading.addStretch(1); reading.addWidget(self.output,100); reading.addStretch(1); content.addWidget(self.reading_panel,5); self.reading_panel.hide(); self.output.hide()
        composer=QFrame(); composer.setObjectName('composer'); composer.setMaximumWidth(READING_WIDTH); composer.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Preferred)
        comp=QVBoxLayout(composer); comp.setContentsMargins(13,9,13,9); comp.setSpacing(5)
        self.selection_strip=QWidget(); self.selection_strip.setStyleSheet('background:transparent;'); selection=QHBoxLayout(self.selection_strip); selection.setContentsMargins(0,0,0,0); selection.setSpacing(6)
        self.expert_box,self.expert_chip,self.remove_expert=self.make_context_chip(self.clear_expert,'移除专家')
        self.mode_box,self.mode_chip,_=self.make_context_chip(lambda:self.set_composer_mode('chat'),'恢复普通对话并清除所选能力')
        self.skill_box,self.skill_chip,_=self.make_context_chip(self.clear_composer_skill,'移除技能')
        self.query_box,self.query_chip,_=self.make_context_chip(self.clear_composer_query,'移除资料检索')
        for box in (self.expert_box,self.mode_box,self.skill_box,self.query_box):selection.addWidget(box); box.hide()
        self.project_tools.composer_chip(selection)
        selection.addStretch(1); comp.addWidget(self.selection_strip); self.selection_strip.hide()
        self.input=AttachmentInput(self.workspace.attach_paths609); self.input.setPlaceholderText('今天帮你做些什么？ 可添加文件、专家、技能与连接器'); self.input.setFixedHeight(82); self.input.setTabChangesFocus(False); comp.addWidget(self.input)
        row=QHBoxLayout(); row.setSpacing(5)
        self.composer_plus=FluentArrowButton(); self.composer_plus.setProperty('arrow',False); self.composer_plus.setProperty('composerCircle',True); self.composer_plus.setObjectName('composerPlus'); self.composer_plus.setStyleSheet('QPushButton#composerPlus { background:transparent; border:0; padding:0; } QPushButton#composerPlus:focus { border:0; }'); self.composer_plus.setCursor(Qt.CursorShape.PointingHandCursor); self.composer_plus.setFixedSize(34,34); self._composer_plus_source=line_icon('add',size=21); self._composer_plus_animation=None; self.composer_plus.setIcon(self._composer_plus_source); self.composer_plus.setIconSize(QSize(21,21)); self.composer_plus.setAccessibleName('添加文件、专家、技能和连接器'); self.composer_plus.setToolTip('添加文件、专家、技能、连接器'); self.composer_plus.clicked.connect(lambda:self.open_composer_menu()); row.addWidget(self.composer_plus)
        self.attach609=FluentArrowButton('文件');self.attach609.setProperty('arrow',False);self.attach609.setProperty('pillSurface',True);self.attach609.setObjectName('composerDropdown');self.attach609.setStyleSheet('QPushButton#composerDropdown { background:transparent; border:0; color:#234e67; padding:0 10px; }');self.attach609.setSizePolicy(QSizePolicy.Policy.Maximum,QSizePolicy.Policy.Fixed);self.attach609.setCursor(Qt.CursorShape.PointingHandCursor);self.attach609.setIcon(line_icon('paperclip',size=17));self.attach609.setIconSize(QSize(17,17));self.attach609.setFixedHeight(32);self.attach609.setToolTip('上传文件用于当前任务');self.attach609.clicked.connect(self.open_attach609);row.addWidget(self.attach609)
        row.addStretch(1)
        self.parallel607_chip=FluentArrowButton('并行 3');self.parallel607_chip.setProperty('arrow',False);self.parallel607_chip.setProperty('pillSurface',True);self.parallel607_chip.setObjectName('composerDropdown');self.parallel607_chip.setStyleSheet('QPushButton#composerDropdown { background:transparent; border:0; color:#234e67; padding:0 10px; }');self.parallel607_chip.setSizePolicy(QSizePolicy.Policy.Maximum,QSizePolicy.Policy.Fixed);self.parallel607_chip.setCursor(Qt.CursorShape.PointingHandCursor);self.parallel607_chip.setFixedHeight(32);self.parallel607_chip.setToolTip('设置下一次协作任务的并行数与自动修复重试');self.parallel607_chip.clicked.connect(self.open_parallel607);row.addWidget(self.parallel607_chip)
        self._effort605=None;self._levels605=[]
        self.thinking605=FluentArrowButton('模型默认');self.thinking605.setProperty('pillSurface',True);self.thinking605.setObjectName('composerDropdown');self.thinking605.setStyleSheet('QPushButton#composerDropdown { background:transparent; border:0; color:#234e67; padding:0 24px 0 10px; }');self.thinking605.setSizePolicy(QSizePolicy.Policy.Maximum,QSizePolicy.Policy.Fixed);self.thinking605.setCursor(Qt.CursorShape.PointingHandCursor);self.thinking605.setIcon(line_icon('sparkle','#367fa8',17));self.thinking605.setIconSize(QSize(17,17));self.thinking605.setFixedHeight(32);self.thinking605.setAccessibleName('思考模式');self.thinking605.setToolTip('控制当前普通对话的模型原生推理强度');self.thinking605.clicked.connect(self.open_thinking605);row.addWidget(self.thinking605)
        self.model_label=FluentArrowButton('模型'); self.model_label.setProperty('pillSurface',True); self.model_label.setObjectName('composerDropdown'); self.model_label.setStyleSheet('QPushButton#composerDropdown { background:transparent; border:0; color:#234e67; padding:0 24px 0 10px; }'); self.model_label.setSizePolicy(QSizePolicy.Policy.Maximum,QSizePolicy.Policy.Fixed); self.model_label.setCursor(Qt.CursorShape.PointingHandCursor); self.model_label.setIcon(line_icon('sparkle','#367fa8',17)); self.model_label.setIconSize(QSize(17,17)); self.model_label.setFixedHeight(32); self.model_label.clicked.connect(self.open_model_menu); row.addWidget(self.model_label)
        self.send=FluentArrowButton(); self.send.setProperty('arrow',False); self.send.setProperty('circleSurface',True); self.send.setAccessibleName('发送任务'); self.send.setCursor(Qt.CursorShape.PointingHandCursor); self.send.setIcon(line_icon('send','white',20)); self.send.setIconSize(QSize(20,20)); self.send.setObjectName('sendCircle'); self.send.setStyleSheet('QPushButton#sendCircle { background:transparent; border:0; padding:0; }'); self.send.setFixedSize(36,36); self.send.setToolTip('发送 (Ctrl+Enter)'); self.send.clicked.connect(self.send_message); row.addWidget(self.send); comp.addLayout(row); self._fit_composer_pills()
        self.send_shortcut=QShortcut(QKeySequence('Ctrl+Return'),self.input); self.send_shortcut.setContext(Qt.ShortcutContext.WidgetShortcut); self.send_shortcut.activated.connect(self.send_message)
        composer_group=QWidget(); self._stream_composer682=composer_group;composer_group.setObjectName('composerGroup');composer_group.setMaximumWidth(READING_WIDTH); cg=QVBoxLayout(composer_group); cg.setContentsMargins(0,0,0,0); cg.setSpacing(0); cg.addWidget(composer)
        self.suggestions=QWidget(); self.suggestions.setMaximumWidth(READING_WIDTH); self.suggestions.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Maximum); self.suggestions.setLayoutDirection(Qt.LayoutDirection.LeftToRight); suggestions=QVBoxLayout(self.suggestions); suggestions.setContentsMargins(0,0,0,0); suggestions.setSpacing(12)
        self.quick_task_buttons=[]
        for text in ['整理资料并生成研究报告','设计一个基于 PyTorch 的实验方案','制定 Python 项目测试计划','优化一段英文论文的学术表达']:
            b=TrailingIconButton(text,rotated_svg_icon('arrow-right','#234e67',20,-45)); b.setProperty('buttonRole','shortcut'); b.setCursor(Qt.CursorShape.PointingHandCursor); b.setAccessibleName(text+'快捷按钮'); b.clicked.connect(lambda checked=False,t=text:self.input.setPlainText(t)); suggestions.addWidget(b,alignment=Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop); self.quick_task_buttons.append(b)
        foot=QFrame(); foot.setObjectName('composerFoot'); fl=QHBoxLayout(foot); fl.setContentsMargins(13,5,13,4); fl.setSpacing(4)
        self.workspace.footer(fl); self.project_tools.footer(fl); fl.addStretch(1)
        self.continue605=QPushButton('继续生成');self.continue605.setObjectName('continue605');self.continue605.clicked.connect(self.resume605);fl.addWidget(self.continue605);self.continue605.hide()
        hint=QLabel('云端执行'); hint.setObjectName('muted'); fl.addWidget(hint); cg.addWidget(foot)
        center=QHBoxLayout(); center.setContentsMargins(0,0,0,0); center.setSpacing(0); center.addStretch(1); center.addWidget(composer_group,100); center.addStretch(1); content.addLayout(center)
        # content already contributes 10px between consecutive layout items;
        # add another 30px so the composer-to-shortcuts outer gap is 40px.
        content.addSpacing(30)
        suggestions_row=QHBoxLayout(); suggestions_row.setContentsMargins(0,0,0,0); suggestions_row.setSpacing(0); suggestions_row.addStretch(1); suggestions_row.addWidget(self.suggestions,100); suggestions_row.addStretch(1); content.addLayout(suggestions_row)
        self.workspace.chat_actions(content)
        self.home_spacer=QWidget(); self.home_spacer.setStyleSheet('background:transparent'); content.addWidget(self.home_spacer,3)
        self.detail=QLabel('内容由 AI 生成，请核实重要信息'); self.detail.setObjectName('muted'); self.detail.setAlignment(Qt.AlignmentFlag.AlignCenter); content.addWidget(self.detail)
        self.task_tabs.addTab(body,'对话')
        task_page=QWidget(); task_page.setObjectName('collaborationTaskPage'); task_layout=QVBoxLayout(task_page); task_layout.setContentsMargins(0,0,0,0); task_layout.setSpacing(0)
        task_header=SplitPageHeader(); task_header.setObjectName('taskPageHeader')
        self.task_subject=TaskTitleLabel(); self.task_subject.setText('等待任务提交'); self.task_subject.setTextFormat(Qt.TextFormat.PlainText); self.task_subject.setObjectName('pageHeaderTitle'); self.task_subject.setWordWrap(False); self.task_subject.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse); self.task_subject.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Fixed); task_header.add_left(self.task_subject)
        history_button=QPushButton('历史任务'); history_button.setProperty('headerRole','secondary'); history_button.setFixedHeight(CONTROL_HEIGHT); history_button.setSizePolicy(QSizePolicy.Policy.Preferred,QSizePolicy.Policy.Fixed); history_button.clicked.connect(self.recent_tasks); task_header.add_right(history_button)
        back_button=QPushButton('返回对话'); back_button.setProperty('headerRole','secondary'); back_button.setFixedHeight(CONTROL_HEIGHT); back_button.setSizePolicy(QSizePolicy.Policy.Preferred,QSizePolicy.Policy.Fixed); back_button.clicked.connect(self.return_chat); task_header.add_right(back_button); task_layout.addWidget(task_header)
        self.advanced_panel=QFrame(); self.advanced_panel.setObjectName('card'); advanced=QVBoxLayout(self.advanced_panel); advanced.setContentsMargins(13,11,13,11)
        info=QLabel('云端协作任务 · 已授权工作区 / 飞书可启用按需工具'); info.setWordWrap(True); info.setObjectName('muted'); advanced.addWidget(info)
        parallel_row=QHBoxLayout();parallel_row.setSpacing(10)
        parallel_row.addWidget(QLabel('最大并行智能体'))
        self.parallel607_spin=FormSpinBox();self.parallel607_spin.setRange(1,10);self.parallel607_spin.setValue(3);self.parallel607_spin.setSuffix(' 位');self.parallel607_spin.valueChanged.connect(self.update_parallel607);parallel_row.addWidget(self.parallel607_spin)
        parallel_row.addWidget(QLabel('石化自动修复重试'))
        self.retries607_spin=FormSpinBox();self.retries607_spin.setRange(0,5);self.retries607_spin.setValue(3);self.retries607_spin.setSuffix(' 次');parallel_row.addWidget(self.retries607_spin);parallel_row.addStretch(1);advanced.addLayout(parallel_row)
        cap607=QLabel('仅对下次提交生效；石化流程的三条研究分支最多同时执行 3 位。模型网关的共享限流不变。');cap607.setObjectName('muted');cap607.setWordWrap(True);advanced.addWidget(cap607)
        self.task_input=FormTextArea(); self.task_input.setPlaceholderText('描述交给专家团的任务'); self.task_input.setMaximumHeight(98); advanced.addWidget(self.task_input)
        controls=QHBoxLayout(); self.task_team=FramePopupComboBox(); self.task_team.addItem('自动团队编排',None); controls.addWidget(self.task_team,2)
        self.task_skill=FramePopupComboBox(); self.task_skill.addItem('不指定技能',None); controls.addWidget(self.task_skill,1); self.button(controls,'刷新能力',self.load_features)
        self.task_submit=QPushButton('提交任务'); set_button_role(self.task_submit,'primary'); self.task_submit.clicked.connect(self.submit_task); controls.addWidget(self.task_submit); advanced.addLayout(controls)
        self.task_library=FormLineEdit(); self.task_library.setPlaceholderText('可选：资料库检索关键词（显式授权）'); advanced.addWidget(self.task_library)
        task_row=QHBoxLayout(); self.task_id_input=FormLineEdit(); self.task_id_input.setPlaceholderText('已有任务 ID'); task_row.addWidget(self.task_id_input,1)
        self.task_refresh=self.button(task_row,'查询',self.query_task); self.task_recent=self.button(task_row,'最近任务',self.recent_tasks); advanced.addLayout(task_row); self.advanced_panel.hide()
        split=QSplitter(Qt.Orientation.Horizontal); split.setChildrenCollapsible(False);self.split660=split; split.setObjectName('taskSplit')
        result_panel=QWidget(); result_panel.setObjectName('taskResultPanel'); result_layout=QVBoxLayout(result_panel); result_layout.setContentsMargins(28,18,18,18); result_layout.setSpacing(10)
        task_tabs_row=QHBoxLayout(); task_tabs_row.setContentsMargins(0,0,0,0); task_tabs_row.setSpacing(0)
        self.task_view_tabs=ContentPageTabBar(); self.task_view_tabs.addTab('任务结果'); self.task_view_tabs.addTab('实时执行轨迹'); self.task_view_tabs.setCurrentIndex(0); task_tabs_row.addWidget(self.task_view_tabs); task_tabs_row.addStretch(1)
        self.panel_reopen_btn=QPushButton(); self.panel_reopen_btn.setObjectName('taskPanelToggle'); self.panel_reopen_btn.setFixedSize(30,30); self.panel_reopen_btn.setIcon(line_icon('expand',size=17)); self.panel_reopen_btn.setIconSize(QSize(17,17)); self.panel_reopen_btn.setToolTip('展开协作步骤'); self.panel_reopen_btn.clicked.connect(self.toggle_experts660); self.panel_reopen_btn.hide(); task_tabs_row.addWidget(self.panel_reopen_btn)
        result_layout.addLayout(task_tabs_row)
        self.task_view_stack=QStackedWidget(); result_layout.addWidget(self.task_view_stack,1)
        result_page=QWidget(); result_page_layout=QVBoxLayout(result_page); result_page_layout.setContentsMargins(0,0,0,0); result_page_layout.setSpacing(8)
        result_toolbar=QHBoxLayout(); result_toolbar.setContentsMargins(0,0,0,0); result_toolbar.setSpacing(5)
        self.task_summary=QLabel('尚未选择任务'); self.task_summary.setObjectName('taskSummary'); self.task_summary.setWordWrap(True); result_toolbar.addWidget(self.task_summary,1)
        self.advanced_task_button=self.button(result_toolbar,'高级任务设置',self.show_advanced_task_dialog); self.advanced_task_button.setProperty('buttonRole','primary'); self.advanced_task_button.setSizePolicy(QSizePolicy.Policy.Preferred,QSizePolicy.Policy.Fixed)
        self.reauth681_btn=self.button(result_toolbar,'恢复登录并监控',self.reauth_monitor681);self.reauth681_btn.setObjectName('taskActionButton');self.reauth681_btn.setFixedHeight(34);self.reauth681_btn.hide()
        self.retry607_btn=self.button(result_toolbar,'从失败节点续跑',self.retry_research607);self.retry607_btn.setObjectName('taskActionButton');self.retry607_btn.setFixedHeight(34);self.retry607_btn.hide()
        self.pause660_btn=self.button(result_toolbar,'暂停',self.pause_task660);self.pause660_btn.setObjectName('taskActionButton');self.pause660_btn.setFixedHeight(34);self.pause660_btn.hide()
        self.resume660_btn=self.button(result_toolbar,'继续 / 重试',self.resume_task660);self.resume660_btn.setProperty('buttonRole','secondary');self.resume660_btn.setSizePolicy(QSizePolicy.Policy.Preferred,QSizePolicy.Policy.Fixed);self.resume660_btn.hide()
        self.report_export606=QPushButton('导出结果.md');self.report_export606.setProperty('buttonRole','secondary');self.report_export606.setFixedHeight(CONTROL_HEIGHT);self.report_export606.setSizePolicy(QSizePolicy.Policy.Preferred,QSizePolicy.Policy.Fixed);self.report_export606.setEnabled(False);self.report_export606.clicked.connect(self.export_report606);result_toolbar.addWidget(self.report_export606)
        self.task_context660_btn=self.button(result_toolbar,'工作记忆',self.inspect_task_context660); self.task_context660_btn.setProperty('buttonRole','secondary'); self.task_context660_btn.setSizePolicy(QSizePolicy.Policy.Preferred,QSizePolicy.Policy.Fixed)
        self.task_cancel=self.button(result_toolbar,'取消任务',self.cancel_task); self.task_cancel.setProperty('buttonRole','secondary'); self.task_cancel.setSizePolicy(QSizePolicy.Policy.Preferred,QSizePolicy.Policy.Fixed); result_page_layout.addLayout(result_toolbar)
        self.task_output=MarkdownView(); self.task_output.setObjectName('conversation'); self.task_output.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded); result_page_layout.addWidget(self.task_output,1)
        self.clarify660=QPlainTextEdit();self.clarify660.setPlaceholderText('在这里补充专家需要的信息；将继续同一个任务。');self.clarify660.setMaximumHeight(120);result_page_layout.addWidget(self.clarify660);self.clarify660.hide();self.clarify_submit660=self.button(result_page_layout,'提交补充信息并继续',self.resume_task660);self.clarify_submit660.setProperty('buttonRole','primary');self.clarify_submit660.hide(); self.task_view_stack.addWidget(result_page)
        trace_page=QWidget(); trace_page_layout=QVBoxLayout(trace_page); trace_page_layout.setContentsMargins(0,0,0,0); trace_page_layout.setSpacing(8)
        trace_toolbar=QHBoxLayout(); trace_toolbar.setContentsMargins(0,0,0,0); trace_toolbar.setSpacing(9)
        self.activity_tabs608=FilterButtonGroup(); self.activity_tabs608.setObjectName('activityTabs608')
        for title in ('全部过程','运行日志','思考过程','实际输出'):self.activity_tabs608.addFilter(title,object_name='activityFilterButton')
        self.activity_tabs608.setCurrentIndex(3); trace_toolbar.addWidget(self.activity_tabs608,1)
        self.activity_all608=QCheckBox('全部智能体');self.activity_all608.setChecked(True);trace_toolbar.addWidget(self.activity_all608)
        self.activity_follow608=QCheckBox('自动滚动');self.activity_follow608.setChecked(True);trace_toolbar.addWidget(self.activity_follow608); trace_page_layout.addLayout(trace_toolbar)
        self.step_detail=TraceView674();self.step_detail.setObjectName('conversation');self.step_detail.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff);trace_page_layout.addWidget(self.step_detail,1)
        trace_footer=QHBoxLayout();self.activity_hint608=QLabel('实时轻量预览 · 完整轨迹保存在 Brain');self.activity_hint608.setObjectName('muted');self.activity_hint608.setWordWrap(True);trace_footer.addWidget(self.activity_hint608,1)
        self.trace_export674=QPushButton('导出轨迹');self.trace_export674.setObjectName('flat');self.trace_export674.setToolTip('导出当前任务截至点击时的全部云端事件（JSONL）');self.trace_export674.clicked.connect(self.export_trace674);trace_footer.addWidget(self.trace_export674);trace_page_layout.addLayout(trace_footer); self.task_view_stack.addWidget(trace_page)
        self.task_view_tabs.currentChanged.connect(self.task_view_stack.setCurrentIndex)
        self.task_view_tabs.currentChanged.connect(lambda *_: self.refresh_activity608())
        split.addWidget(result_panel)
        details_host=QWidget(); self.details_host660=details_host; details_host.setObjectName('taskStepsHost'); host_layout=QVBoxLayout(details_host); host_layout.setContentsMargins(0,0,0,0); host_layout.setSpacing(0)
        details_card=QWidget();self.details660=details_card; details_card.setObjectName('taskStepsPanel'); details_card.setMinimumWidth(265); dv=QVBoxLayout(details_card); dv.setContentsMargins(18,18,28,18); dv.setSpacing(10)
        steps_head=QHBoxLayout(); h=QLabel('协作步骤'); h.setObjectName('cardTitle'); steps_head.addWidget(h,1); self.panel660_btn=QPushButton(); self.panel660_btn.setObjectName('taskPanelToggle'); self.panel660_btn.setFixedSize(30,30); self.panel660_btn.setIcon(line_icon('collapse',size=17)); self.panel660_btn.setIconSize(QSize(17,17)); self.panel660_btn.setToolTip('收起协作步骤'); self.panel660_btn.clicked.connect(self.toggle_experts660); steps_head.addWidget(self.panel660_btn); dv.addLayout(steps_head)
        self.step_list=QListWidget(); self.step_list.setObjectName('recent'); self.step_list.setMinimumHeight(100);self.step_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff);self.step_list.setTextElideMode(Qt.TextElideMode.ElideRight);self.step_list.setStyleSheet('QListWidget::item { min-height:31px; padding:5px 7px; border-radius:6px; }'); dv.addWidget(self.step_list,1)
        host_layout.addWidget(details_card,1)
        self._activity_task608=None
        self.step_list.currentItemChanged.connect(self.show_step_detail)
        self.step_list.itemClicked.connect(self.select_activity_step608)
        self.activity_tabs608.currentChanged.connect(self.refresh_activity608)
        self.activity_all608.toggled.connect(self.refresh_activity608)
        self.activity_follow608.toggled.connect(self.refresh_activity608)
        split.addWidget(details_host);split.setStretchFactor(0,7);split.setStretchFactor(1,3);split.setSizes([730,330]);task_layout.addWidget(split,1)
        self.workspace.task_actions(task_layout)
        self.project_tools.actions(task_layout)
        self.task_tabs.addTab(task_page,'团队协作')
        self.task_tabs.currentChanged.connect(self.activity_visibility674)
        self.task_tabs.currentChanged.connect(lambda *_: self._sync_navigation_highlight())
        self.work_pages.currentChanged.connect(self.activity_visibility674)
        local_page=QWidget(); local_layout=QVBoxLayout(local_page); local_layout.setContentsMargins(0,0,0,0)
        local_header=SplitPageHeader(); title=QLabel('本地工具'); title.setObjectName('pageHeaderTitle'); local_header.add_left(title)
        self.local_read=QPushButton('选择文本文件并联调'); self.local_read.setProperty('headerRole','primary'); self.local_read.setFixedHeight(CONTROL_HEIGHT); self.local_read.setSizePolicy(QSizePolicy.Policy.Preferred,QSizePolicy.Policy.Fixed); self.local_read.clicked.connect(self.read_local); local_header.add_right(self.local_read)
        back=QPushButton('返回对话'); back.setProperty('headerRole','secondary'); back.setFixedHeight(CONTROL_HEIGHT); back.setSizePolicy(QSizePolicy.Policy.Preferred,QSizePolicy.Policy.Fixed); back.clicked.connect(self.return_chat); local_header.add_right(back); local_layout.addWidget(local_header)
        local_body=QWidget(); local_body_layout=QVBoxLayout(local_body); local_body_layout.setContentsMargins(14,14,14,14); local_body_layout.setSpacing(10)
        local_info=QLabel('仅支持单次授权读取 UTF-8 文本（最大 64 KiB）。确认后通过临时设备 WebSocket 返回当前账号的 Brain，不调用模型。离线演示不上传。'); local_info.setWordWrap(True); local_body_layout.addWidget(local_info)
        self.local_output=QPlainTextEdit(); self.local_output.setObjectName('localToolOutput'); self.local_output.setReadOnly(True); self.local_output.setPlainText('暂无数据'); local_body_layout.addWidget(self.local_output,1)
        local_layout.addWidget(local_body,1)
        self.task_tabs.addTab(local_page,'本地工具')
        self.build_feature_pages(); self.pages.addWidget(self.chat_page)
        repolish_semantic_buttons(self)

    def execution_options607(self):
        return {'max_parallel_agents':self.parallel607_spin.value(),'max_retries':self.retries607_spin.value()}

    def update_parallel607(self,value):
        self.parallel607_chip.setText(f'并行 {value}')

    def open_attach609(self):
        """Keep the file capsule's visual menu state around its existing picker."""
        self.attach609.setPopupOpen(True)
        try:
            self.workspace.attach_files609()
        finally:
            self.attach609.setPopupOpen(False)

    def open_parallel607(self):
        self.parallel607_chip.setPopupOpen(True)
        dialog=prepare_form_dialog(QDialog(self));dialog.setWindowTitle('多智能体执行设置');dialog.setMinimumWidth(420)
        layout=QVBoxLayout(dialog);layout.setContentsMargins(22,20,22,18);layout.setSpacing(12)
        title=QLabel('协作任务设置');title.setObjectName('sectionTitle');layout.addWidget(title)
        intro=QLabel('优先使用满足依赖的研究岗位，并行数量不等于模型同时请求数。');intro.setWordWrap(True);intro.setObjectName('muted');layout.addWidget(intro)
        form=QFormLayout();form.setSpacing(12)
        parallel=FormSpinBox();parallel.setRange(1,10);parallel.setValue(self.parallel607_spin.value());parallel.setSuffix(' 位');form.addRow('最大并行数',parallel)
        retries=FormSpinBox();retries.setRange(0,5);retries.setValue(self.retries607_spin.value());retries.setSuffix(' 次');form.addRow('石化自动修复重试',retries);layout.addLayout(form)
        detail=QLabel();detail.setWordWrap(True);detail.setObjectName('muted')
        def refresh(*args):
            detail.setText(f'石化三研究分支：最多 {min(parallel.value(),3)} 位同时运行。\n规划输出最多尝试 {retries.value()+1} 次（含首次）。\n设置用于下一个任务，不会改动已提交的任务。')
        parallel.valueChanged.connect(refresh);retries.valueChanged.connect(refresh);refresh();layout.addWidget(detail)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel);ok=buttons.button(QDialogButtonBox.StandardButton.Ok);cancel=buttons.button(QDialogButtonBox.StandardButton.Cancel);ok.setText('保存设置');cancel.setText('取消');set_button_role(ok,'primary');set_button_role(cancel,'secondary');buttons.accepted.connect(dialog.accept);buttons.rejected.connect(dialog.reject);layout.addWidget(buttons)
        try:
            if dialog.exec()==QDialog.DialogCode.Accepted:
                self.parallel607_spin.setValue(parallel.value());self.retries607_spin.setValue(retries.value())
        finally:
            self.parallel607_chip.setPopupOpen(False)

    def update_home_highlight(self,index):
        self._sync_navigation_highlight()

    def _navigation_context(self):
        """Return the primary and Discover-secondary state for the visible page."""
        page=self.work_pages.currentIndex()
        tab=self.task_tabs.currentIndex()
        if page==6:
            return -1,None,True
        if page==0:
            if tab==1:
                if self._task_detail_from_schedule:return -1,None,False
                return 5,'team',False
            if tab==2:return 5,'local',False
            return (0,None,False) if self.recent_selection() is None else (-1,None,False)
        if 1 <= page <= 5:return page,None,False
        return -1,None,False

    def _sync_discover_secondary_highlight(self, key):
        for action in getattr(self,'_discover_actions',()):
            action.setChecked(action.data()==key)

    def _sync_navigation_highlight(self,kind=None,row=-1):
        """Keep primary, secondary and recent selection derived from one context."""
        target,secondary,profile_active=self._navigation_context()
        self.profile.setProperty('active',profile_active)
        self.profile.style().unpolish(self.profile); self.profile.style().polish(self.profile)
        if self.nav.currentRow()!=target:
            self.nav.blockSignals(True); self.nav.setCurrentRow(target); self.nav.blockSignals(False)
        self._sync_discover_secondary_highlight(secondary)
        # Navigation changes also change whether a history row is applicable.
        # Repaint here so a route change cannot leave a stale QListWidget selection
        # visible after entering Discover or another non-history page.
        if hasattr(self,'sessions'):
            self.repaint_recent()

    def eventFilter(self,watched,event):
        if watched is getattr(self,'schedule_template_host',None) and event.type()==QEvent.Type.Resize:
            self.reflow_schedule_templates()
        if watched in (getattr(self,'nav',None),getattr(getattr(self,'nav',None),'viewport',lambda:None)()) and event.type()==QEvent.Type.MouseMove:
            row=self.nav.indexAt(event.position().toPoint()).row()
            if row != 5 and getattr(self,'_discover_menu',None) is not None and self._discover_menu.isVisible():
                self._discover_menu.close()
        return super().eventFilter(watched,event)

    def _primary_item_clicked(self,item):
        if self.nav.row(item)==5:self.show_discover_menu()

    def clear_navigation(self):
        self.nav.blockSignals(True); self.nav.setCurrentRow(-1); self.nav.blockSignals(False)

    def return_chat(self):
        self._task_detail_from_schedule=False
        self.clear_navigation(); self.work_pages.setCurrentIndex(0); self.task_tabs.setCurrentIndex(0)
        if hasattr(self,'_sync_navigation_highlight'):self._sync_navigation_highlight('new')
        if self._history683.pending and self._history683.target!=('session',self.session_id):self.cancel_history683()
        live=self._live_chat683
        if live and self.session_id==live.sid:
            self.show_live_chat683(live)
        elif self.session_id and self._chat_render_dirty683==self.session_id:
            self._chat_render_dirty683=None;self.render_conversation();self.update_continue605()
            self.detail.setText(self._chat_detail683.get(self.session_id,'云端会话历史'))
        self.repaint_recent()

    def open_new_task(self):
        if self.busy or not self.logged_in:return
        self.return_chat(); self.start_draft()

    def open_team_task(self):
        self._task_detail_from_schedule=False
        self.clear_navigation(); self.work_pages.setCurrentIndex(0); self.task_tabs.setCurrentIndex(1); self._sync_navigation_highlight('discover')
        selected=self._chosen_expert
        if selected and selected['kind']=='team':
            idx=self.task_team.findData(selected['id'])
            self.task_team.setCurrentIndex(idx)
            self.task_team.setProperty('staleSelection',selected['id'] if idx<0 else None)
        skill=getattr(self,'_composer_skill',None)
        if skill:
            idx=self.task_skill.findData(skill['id']); self.task_skill.setCurrentIndex(idx); self.task_skill.setProperty('staleSelection',skill['id'] if idx<0 else None)
        query=getattr(self,'_composer_query',None)
        if query:self.task_library.setText(query)
        text=self.input.toPlainText().strip()
        if text and not self.task_active:self.task_input.setPlainText(text)
        if self.logged_in and not self.busy:self.load_features()

    def open_local_tools(self):
        self._task_detail_from_schedule=False
        self.clear_navigation(); self.work_pages.setCurrentIndex(0); self.task_tabs.setCurrentIndex(2); self._sync_navigation_highlight('discover')

    def select_navigation(self,row):
        target=row+1
        if self.nav.currentRow()==target:self.navigate(row)
        else:self.nav.setCurrentRow(target)

    def navigate_primary(self,row):
        self._task_detail_from_schedule=False
        if row==0:
            self.open_new_task(); return
        if row==5:
            self.show_discover_menu(); return
        if 1 <= row <= 4:self.navigate(row-1)

    def navigate(self,row):
        if row < 0:return
        self._task_detail_from_schedule=False
        self.work_pages.setCurrentIndex(row+1); self._sync_navigation_highlight()
        if row in (1,2,3) and self.logged_in and not self.busy:self.load_features()

    def open_library(self):
        self.select_navigation(3)

    def open_profile(self):
        self._task_detail_from_schedule=False
        self.clear_navigation(); self.work_pages.setCurrentIndex(6); self._sync_navigation_highlight()

    def _current_model_name(self):
        name=getattr(self,'_model_name_full',None) or self.model_label.text()
        return str(name).removesuffix(' ▾').strip() or '模型未选择'

    def open_my_experts(self):
        if self.capability_tabs.currentIndex()!=0:
            self.capability_tabs.setCurrentIndex(0)
        self.expert_stack.setCurrentIndex(1)
        self.capability_nav_group.hide()
        self.expert_drill_left.show()
        self.expert_search.clear()
        self.private_expert_search.clear()
        self.capability_header_tools.setCurrentIndex(self.private_tools_index)
        self.capability_header_tools.updateGeometry()

    def close_my_experts(self):
        self.expert_stack.setCurrentIndex(0)
        self.private_expert_search.clear()
        self.expert_drill_left.hide()
        self.capability_nav_group.show()
        self.capability_header_tools.setCurrentIndex(0)
        self.capability_header_tools.updateGeometry()

    def open_model_menu(self, manage=False):
        if not self.logged_in or self.busy or getattr(self.client.api,'is_demo',False):return
        self.submit('rc2_models_manage' if manage else 'rc2_models',lambda:self.client.api._request('GET','/api/v060/models'),'正在读取模型…')

    def refresh_model600(self):
        if self.logged_in and not self.busy and not getattr(self.client.api,'is_demo',False):
            self.submit('rc2_model_selected',lambda:self.client.api._request('GET','/api/v060/models'),'正在同步模型…')

    def choose_model600(self, ident):
        self.submit('rc2_model_selected',lambda:(self.client.api._request('PUT','/api/v060/models',json={'mode':ident}),self.client.api._request('GET','/api/v060/models'))[1],'正在切换模型…')

    def display_model600(self, data):
        selected=data.get('selection','auto'); items={x['id']:x for x in data.get('items',[])}
        self._model_name_full='自动推荐' if selected=='auto' else items.get(selected,{}).get('model',selected)
        self.model_label.setText(self._model_name_full)
        self._fit_composer_pills()
        current=items.get(data.get('default','qwen') if selected=='auto' else selected,{})
        self._levels605=current.get('thinking_levels',[])
        if self._effort605 not in self._levels605:self._effort605=None
        self.update_thinking605()

    def update_thinking605(self):
        names={None:'模型默认','none':'快速回答','low':'轻度思考','high':'深度思考','xhigh':'超深度思考'}
        self.thinking605.setText(names[self._effort605]);self.thinking605.setProperty('active',self._effort605 in ('low','high','xhigh'));self.thinking605.style().unpolish(self.thinking605);self.thinking605.style().polish(self.thinking605)
        self._fit_composer_pills()

    def set_thinking605(self,value):
        if value is None or value in self._levels605:self._effort605=value;self.update_thinking605()

    def open_thinking605(self):
        if self.busy or not self.logged_in:return
        menu=prepare_popup_menu(QMenu(self));menu.setObjectName('thinkingMenu');menu.setMinimumWidth(260)
        for value,label in [(None,'模型默认 · 供应商设置'),('none','快速回答 · 不开启思考'),('low','轻度思考 · 日常问题'),('high','深度思考 · 复杂分析'),('xhigh','超深度思考 · 高难度任务')]:
            action=menu.addAction(label);action.setCheckable(True);action.setChecked(value==self._effort605);action.setEnabled(value is None or value in self._levels605);action.triggered.connect(lambda checked=False,v=value:self.set_thinking605(v))
        menu.addSeparator()
        hint=QLabel('思考强度仅用于普通对话');hint.setObjectName('thinkingMenuHint');hint.setTextFormat(Qt.TextFormat.PlainText);hint.setAlignment(Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter)
        hint_action=QWidgetAction(menu);hint_action.setDefaultWidget(hint);menu.addAction(hint_action)
        self.thinking605.setPopupOpen(True)
        menu.ensurePolished();menu.exec(self.thinking605.mapToGlobal(QPoint(self.thinking605.width()-menu.sizeHint().width(),-menu.sizeHint().height())))
        self.thinking605.setPopupOpen(False);self.update_thinking605()

    def resume605(self):
        if self.busy or not self.session_id:return
        if self.input.toPlainText().strip():
            self.statusBar().showMessage('输入框已有草稿，请先发送或清空，再继续上一条回答。');return
        self.input.setPlainText('请从上一条未完成的回答末尾继续，保持上下文与格式一致，不要重复已生成内容。');self.send_message()

    def update_continue605(self):
        last=self._messages[-1] if self._messages else {}
        self.continue605.setVisible(last.get('role')=='assistant' and last.get('finish_reason') in ('length','interrupted','cancelled') and bool(last.get('content')))

    def show_model_menu600(self,data,manage=False):
        self.display_model600(data)
        if manage:
            self.submit('rc2_admin_read',lambda:self.client.api._request('GET','/api/v060/model-config'),'正在读取个人模型配置…');return
        menu=prepare_popup_menu(QMenu(self))
        menu.setMinimumWidth(275)
        for ident,label in [('auto','自动推荐')]+[(x['id'],x['model']) for x in data.get('items',[])]:
            a=menu.addAction(label);a.setCheckable(True);a.setChecked(ident==data.get('selection'));a.triggered.connect(lambda checked=False,i=ident:self.choose_model600(i))
        menu.addSeparator();menu.addAction('测试当前模型',lambda:self.probe_model600(data.get('default','qwen') if data.get('selection','auto')=='auto' else data['selection']));menu.addAction('配置自定义模型',lambda:self.open_model_menu(True))
        self.model_label.setPopupOpen(True)
        menu.ensurePolished();menu.exec(self.model_label.mapToGlobal(QPoint(self.model_label.width()-menu.sizeHint().width(),-menu.sizeHint().height())))
        self.model_label.setPopupOpen(False);self.model_label.setText(self._model_name_full)

    def probe_model600(self,ident):
        self.submit('rc2_model_probe',lambda:self.client.api._request('POST','/api/v060/models/'+ident+'/probe'),'正在测试模型连接…')

    def open_model_config600(self,data):
        from .model_ui600 import edit_config
        config=edit_config(self,data)
        if config is not None:self.submit('rc2_admin_saved',lambda:self.client.api._request('PUT','/api/v060/model-config',json=config),'正在验证并保存模型配置…')

    def open_studio600(self):
        if not self.logged_in or not self.client.api or getattr(self.client.api,'is_demo',False):
            self.statusBar().showMessage('请先连接云端 Tongyu 账号。');return
        base=str(self.client.api.http.base_url).rstrip('/')
        QDesktopServices.openUrl(QUrl(base+'/studio600'))

    def open_lake611(self):
        if not self.logged_in or not self.client.api or getattr(self.client.api,'is_demo',False):
            self.statusBar().showMessage('请先登录真实 Brain 账号。');return
        self.submit('lake611_status',lambda:self.client.api._request('GET','/api/lake611/status'),'读取数据湖授权与同步状态…')

    def show_lake611(self,data):
        from .lake_ui611 import open_center
        action=open_center(self,data,session_id=self.session_id,task_id=self.task_id,request_id=getattr(self,'_lake611_feedback_request',None))
        if not action:return
        path,method,body=action
        name='lake611_status' if method=='GET' else 'lake611_saved'
        self.submit(name,lambda:self.client.api._request(method,path,**({'json':body} if body is not None else {})),'正在读取或提交当前账号的数据湖设置…')

    def show_discover_menu(self):
        # Opening the popup is not a navigation event. Restore the primary
        # highlight from the visible page before showing the menu.
        self._sync_navigation_highlight()
        if getattr(self,'_discover_menu',None) is not None and self._discover_menu.isVisible():return
        menu=prepare_popup_menu(QMenu(self)); menu.setObjectName('discoverMenu'); menu.setFixedWidth(246)
        self._discover_menu=menu
        self._discover_actions=[]
        for key,label,icon,callback in (
            ('team','项目任务 / 团队协作','team',self.open_team_task),
            ('library','个人资料库','library',self.open_library),
            ('local','本地工具','folder',self.open_local_tools),
            ('skill','技能中心','skill',lambda:self.open_capability_market('skill')),
            ('model','模型管理','settings',lambda:self.open_model_menu(True)),
            ('studio','工作流中心','task-list',self.open_studio600),
            ('lake','数据湖管理中心','database',self.open_lake611),
        ):
            action=menu.addAction(line_icon(icon,size=17),label); action.setData(key); action.setCheckable(True); action.triggered.connect(callback); self._discover_actions.append(action)
        self._sync_discover_secondary_highlight(self._navigation_context()[1])
        menu.addSeparator()
        for label in ['我的邮箱（待接入）','云文档（待接入）','自定义菜单（待接入）']:
            menu.addAction(label).setEnabled(False)
        item=self.nav.item(5); anchor=self.nav.visualItemRect(item).topRight()
        menu.aboutToHide.connect(lambda:self._clear_discover_menu(menu)); menu.popup(self.nav.mapToGlobal(anchor))

    def _clear_discover_menu(self,menu):
        if getattr(self,'_discover_menu',None) is menu:self._discover_menu=None

    def toggle_task_history_filter(self, checked):
        self.history_filter.setToolTip('显示全部最近记录' if checked else '仅显示协作任务记录')
        self.repaint_recent()

    def set_home(self,home):
        self.home_panel.setVisible(home); self.reading_panel.setVisible(not home); self.output.setVisible(not home); self.chat_header.setVisible(not home)
        self.suggestions.setVisible(home); self.home_spacer.setVisible(home)

    def flush_chat_preview682(self):
        text=''.join(self._pending_delta682);self._pending_delta682.clear()
        if text and self.chat_visible683():self.output.append_chat_delta(text)

    def render_conversation(self):
        self._pending_delta682.clear()
        self.output.render_chat(display_turns(self._messages),follow=True)
        if hasattr(self,'assistant_output'):
            self.assistant_output.render_chat(display_turns(self._messages),follow=True)

    def assistant_send(self):
        text=self.assistant_input.toPlainText().strip()
        if not text or self.busy:return
        self.assistant_input.clear(); self.open_new_task(); self.input.setPlainText(text); self.send_message()

    def feature_page(self,title,description):
        page=QWidget(); layout=QVBoxLayout(page); layout.setContentsMargins(28,24,28,18)
        h=QLabel(title); h.setObjectName('sectionTitle'); layout.addWidget(h)
        d=QLabel(description); d.setWordWrap(True); d.setObjectName('muted'); layout.addWidget(d)
        self.work_pages.addWidget(page); return layout

    def button(self,layout,title,callback):
        b=QPushButton(title); b.setFixedHeight(CONTROL_HEIGHT); b.setProperty('tongyuControl', True); b.clicked.connect(callback); layout.addWidget(b); return b

    @staticmethod
    def _button_state_icon(name, enabled_color, disabled_color, size):
        """Build a Fluent icon whose enabled/disabled tint follows button text."""
        icon=QIcon()
        enabled=line_icon(name,enabled_color,size=size).pixmap(size,size)
        disabled=line_icon(name,disabled_color,size=size).pixmap(size,size)
        icon.addPixmap(enabled,QIcon.Mode.Normal,QIcon.State.Off)
        icon.addPixmap(enabled,QIcon.Mode.Active,QIcon.State.Off)
        icon.addPixmap(disabled,QIcon.Mode.Disabled,QIcon.State.Off)
        return icon

    def build_feature_pages(self):
        # 1. Assistant follows the same conversation workspace as the chat
        # history page.  The send/local-tool callbacks remain unchanged; only
        # the presentation container is different from the full composer.
        l=self.feature_page('助理','当前设备 · 通过 Tongyu Brain 完成对话。微信、企业微信和飞书远程通道尚未接入。')
        page=l.itemAt(0).widget().parentWidget(); page.setObjectName('assistantPage')
        l.itemAt(0).widget().hide(); l.itemAt(1).widget().hide()
        l.setContentsMargins(0,0,0,0); l.setSpacing(10)

        header=SplitPageHeader(); header.setObjectName('pageHeader')
        assistant_title=QLabel('助理'); assistant_title.setObjectName('pageHeaderTitle'); header.add_left(assistant_title)
        local_tools=QPushButton('本地工具与设备联调'); local_tools.setProperty('headerRole','secondary'); local_tools.setFixedHeight(CONTROL_HEIGHT); local_tools.setSizePolicy(QSizePolicy.Policy.Preferred,QSizePolicy.Policy.Fixed); local_tools.clicked.connect(self.open_local_tools); header.add_right(local_tools)
        l.addWidget(header)

        conversation=QWidget(); conversation.setObjectName('assistantConversation'); conversation.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Expanding)
        conversation_layout=QHBoxLayout(conversation); conversation_layout.setContentsMargins(0,0,0,0)
        self.assistant_output=MarkdownView(); self.assistant_output.setObjectName('conversation'); self.assistant_output.setReadOnly(True); self.assistant_output.setOpenLinks(False); self.assistant_output.setMinimumWidth(420); self.assistant_output.setMaximumWidth(READING_WIDTH); self.assistant_output.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Expanding)
        self.assistant_output.render_chat(display_turns(self._messages),follow=True)
        conversation_layout.addWidget(self.assistant_output,1); l.addWidget(conversation,1)

        assistant_card=QFrame(); assistant_card.setObjectName('composer'); assistant_card.setMaximumWidth(READING_WIDTH); assistant_card.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Preferred)
        al=QVBoxLayout(assistant_card); al.setContentsMargins(13,9,13,9); al.setSpacing(5)
        self.assistant_input=QPlainTextEdit(); self.assistant_input.setPlaceholderText('今天帮你做些什么？'); self.assistant_input.setFixedHeight(82); self.assistant_input.setTabChangesFocus(False); al.addWidget(self.assistant_input)
        r=QHBoxLayout(); r.setContentsMargins(0,0,0,0); r.setSpacing(5)
        self.assistant_permission_button=FluentArrowButton('默认权限'); self.assistant_permission_button.setProperty('arrow',False); self.assistant_permission_button.setProperty('pillSurface',True); self.assistant_permission_button.setObjectName('composerDropdown'); self.assistant_permission_button.setStyleSheet('QPushButton#composerDropdown { background:transparent; border:0; color:#234e67; padding:0 10px; }'); self.assistant_permission_button.setSizePolicy(QSizePolicy.Policy.Maximum,QSizePolicy.Policy.Fixed); self.assistant_permission_button.setCursor(Qt.CursorShape.PointingHandCursor); self.assistant_permission_button.setFixedHeight(32); self.assistant_permission_button.clicked.connect(self.show_permission_info); r.addWidget(self.assistant_permission_button); r.addStretch(1)
        self.assistant_send_button=FluentArrowButton(); self.assistant_send_button.setProperty('arrow',False); self.assistant_send_button.setProperty('circleSurface',True); self.assistant_send_button.setAccessibleName('发送'); self.assistant_send_button.setCursor(Qt.CursorShape.PointingHandCursor); self.assistant_send_button.setIcon(line_icon('send','white',20)); self.assistant_send_button.setIconSize(QSize(20,20)); self.assistant_send_button.setObjectName('sendCircle'); self.assistant_send_button.setStyleSheet('QPushButton#sendCircle { background:transparent; border:0; padding:0; }'); self.assistant_send_button.setFixedSize(36,36); self.assistant_send_button.setToolTip('发送'); self.assistant_send_button.clicked.connect(self.assistant_send); r.addWidget(self.assistant_send_button); al.addLayout(r)
        composer_row=QHBoxLayout(); composer_row.setContentsMargins(0,0,0,0); composer_row.addWidget(assistant_card,1); composer_row.setAlignment(Qt.AlignmentFlag.AlignHCenter); l.addLayout(composer_row)
        # Public expert cards are the primary entry; internal agents remain separate.
        l=self.feature_page('专家 · 技能 · 连接器','选择专业专家，与云端数字员工协作。')
        page=l.itemAt(0).widget().parentWidget(); page.setObjectName('catalogPage')
        # WorkBuddy's catalog header sits close to the content edges; do not
        # inherit the wider generic feature-page side margins here.
        l.setContentsMargins(0,0,0,0)
        l.itemAt(0).widget().hide(); l.itemAt(1).widget().hide()
        header=SplitPageHeader(); header.setObjectName('pageHeader')
        self.capability_nav_buttons=[]
        self.capability_nav_group=QWidget(); self.capability_nav_group.setObjectName('capabilityNavGroup'); self.capability_nav_group.setSizePolicy(QSizePolicy.Policy.Maximum,QSizePolicy.Policy.Fixed)
        capability_nav_layout=QHBoxLayout(self.capability_nav_group); capability_nav_layout.setContentsMargins(0,0,0,0); capability_nav_layout.setSpacing(14)
        self.capability_tabs=QTabWidget(); self.capability_tabs.setObjectName('capabilityTabs'); self.capability_tabs.setDocumentMode(True); self.capability_tabs.setIconSize(QSize(21,21)); self.capability_tabs.tabBar().setObjectName('capabilityRootTabs'); self.capability_tabs.tabBar().hide()
        for index,(text,icon_name) in enumerate((('专家','experts'),('技能','skill'),('连接器','connector'))):
            nav_icon=QIcon(); default_icon=line_icon(icon_name,'#596770',size=23).pixmap(23,23); active_icon=line_icon(icon_name,'#203b4a',size=23).pixmap(23,23); nav_icon.addPixmap(default_icon,QIcon.Mode.Normal,QIcon.State.Off); nav_icon.addPixmap(active_icon,QIcon.Mode.Active,QIcon.State.Off); nav_icon.addPixmap(active_icon,QIcon.Mode.Normal,QIcon.State.On); nav_icon.addPixmap(active_icon,QIcon.Mode.Active,QIcon.State.On)
            nav=QPushButton(text); nav.setObjectName('capabilityNav'); nav.setCheckable(True); nav.setChecked(index==0); nav.setIcon(nav_icon); nav.setIconSize(QSize(23,23)); nav.setFixedHeight(CONTROL_HEIGHT); nav.setSizePolicy(QSizePolicy.Policy.Preferred,QSizePolicy.Policy.Fixed); nav.clicked.connect(lambda checked=False,i=index:self.capability_tabs.setCurrentIndex(i)); self.capability_nav_buttons.append(nav); capability_nav_layout.addWidget(nav)
        header.add_left(self.capability_nav_group)
        self.capability_header_tools=CurrentPageStack(); self.capability_header_tools.setObjectName('catalogHeaderTools'); self.capability_header_tools.setSizePolicy(QSizePolicy.Policy.Maximum,QSizePolicy.Policy.Fixed); header.add_right(self.capability_header_tools); l.insertWidget(0,header)
        catalog_body=QWidget(); catalog_body_layout=QVBoxLayout(catalog_body); catalog_body_layout.setContentsMargins(14,14,14,14); catalog_body_layout.addWidget(self.capability_tabs,1); l.addWidget(catalog_body,1)
        self.skill_drill_left=QWidget(); drill_left_layout=QHBoxLayout(self.skill_drill_left); drill_left_layout.setContentsMargins(0,0,0,0); drill_left_layout.setSpacing(6)
        self.skill_drill_back=QPushButton(); self.skill_drill_back.setObjectName('skillDrillBack'); self.skill_drill_back.setFixedSize(34,34); self.skill_drill_back.setIcon(line_icon('arrow-left','#203b4a',size=18)); self.skill_drill_back.setIconSize(QSize(18,18)); self.skill_drill_back.setToolTip('返回技能'); self.skill_drill_back.clicked.connect(self.close_installed_skills); drill_left_layout.addWidget(self.skill_drill_back)
        self.skill_drill_title=QLabel('已安装技能（0）'); self.skill_drill_title.setObjectName('pageHeaderTitle'); drill_left_layout.addWidget(self.skill_drill_title); header.add_left(self.skill_drill_left); self.skill_drill_left.hide(); self.skill_drill_active=False
        self.expert_drill_left=QWidget(); expert_drill_layout=QHBoxLayout(self.expert_drill_left); expert_drill_layout.setContentsMargins(0,0,0,0); expert_drill_layout.setSpacing(6)
        self.expert_drill_back=QPushButton(); self.expert_drill_back.setObjectName('skillDrillBack'); self.expert_drill_back.setFixedSize(34,34); self.expert_drill_back.setIcon(line_icon('arrow-left','#203b4a',size=18)); self.expert_drill_back.setIconSize(QSize(18,18)); self.expert_drill_back.setToolTip('返回专家'); self.expert_drill_back.setAccessibleName('返回专家'); self.expert_drill_back.clicked.connect(self.close_my_experts); expert_drill_layout.addWidget(self.expert_drill_back)
        self.expert_drill_title=QLabel('我的专家'); self.expert_drill_title.setObjectName('pageHeaderTitle'); expert_drill_layout.addWidget(self.expert_drill_title); header.add_left(self.expert_drill_left); self.expert_drill_left.hide()
        header.left_layout.addStretch(1)
        page=QWidget(); v=QVBoxLayout(page); v.setContentsMargins(0,8,0,0); v.setSpacing(10)
        expert_tools=QWidget(); tools=QHBoxLayout(expert_tools); tools.setContentsMargins(0,0,0,0); tools.setSpacing(7)
        self.expert_search=SearchLineEdit(line_icon('close','#547386',size=16)); self.expert_search.setObjectName('headerSearchInput'); self.expert_search.setProperty('headerRole','search'); self.expert_search.setPlaceholderText('搜索专家'); self.expert_search.setMinimumWidth(120);self.expert_search.setMaximumWidth(220); tools.addWidget(self.expert_search,1); my_experts=self.button(tools,'我的专家',self.open_my_experts); my_experts.setProperty('headerRole','secondary'); my_experts.setIcon(QIcon()); my_experts.setSizePolicy(QSizePolicy.Policy.Preferred,QSizePolicy.Policy.Fixed); expert_refresh=QPushButton(); expert_refresh.setProperty('headerRole','icon'); expert_refresh.setFixedSize(34,34); expert_refresh.setIcon(line_icon('refresh',size=17)); expert_refresh.setIconSize(QSize(17,17)); expert_refresh.setToolTip('刷新'); expert_refresh.setAccessibleName('刷新专家'); expert_refresh.clicked.connect(self.load_features); tools.addWidget(expert_refresh); self.capability_header_tools.addWidget(expert_tools)
        self.expert_stack=QStackedWidget();v.addWidget(self.expert_stack,1)
        market_page=QWidget();v=QVBoxLayout(market_page);v.setContentsMargins(0,0,0,0);self.expert_stack.addWidget(market_page)
        hero=QWidget(); hero_layout=QVBoxLayout(hero); hero_layout.setContentsMargins(0,0,0,0); hero_layout.addWidget(hero_cards(self,line_icon)); v.addWidget(hero); v.addSpacing(16)
        self.expert_tabs=QTabWidget(); self.expert_tabs.setObjectName('expertTabs'); self.expert_tabs.setDocumentMode(True); self.expert_tabs.setTabBar(ContentPageTabBar(font_size=15,tab_height=30)); v.addWidget(self.expert_tabs,1)
        self.expert_tabs.currentChanged.connect(lambda index:hero.setVisible(index in (0,1)))
        w=QWidget(); vl=QVBoxLayout(w); vl.setContentsMargins(0,6,0,0); vl.setSpacing(8)
        filters=QHBoxLayout(); filters.setContentsMargins(0,0,0,0); filters.setSpacing(9); self.market_filters=[]; self.expert_filter_group=FilterButtonGroup()
        for name in ['全部','科研学习','技术工程','协同办公','数据分析','运维管理','综合事务']:
            b=QPushButton(name); b.setObjectName('catalogChip'); b.setCheckable(True); b.setChecked(name=='全部'); b.clicked.connect(lambda checked=False,n=name:self.change_market_category(n)); self.market_filters.append((name,b)); self.expert_filter_group.addButton(b)
        filters.addWidget(self.expert_filter_group,1); self.expert_sort=ExpertSortComboBox(); self.expert_sort.addItems(['综合','名称','目录版本']); filters.addWidget(self.expert_sort); vl.addLayout(filters)
        self.expert_list=MarketGrid(self.select_public_profile,self.show_profile_details); vl.addWidget(self.expert_list,1); self.expert_tabs.addTab(w,'专家'); self.expert_sort.currentTextChanged.connect(self.expert_list.set_sort)
        self.team_list=MarketGrid(self.select_public_profile,self.show_profile_details); self.expert_tabs.addTab(self.team_list,'专家团')
        w=QWidget(); vl=QVBoxLayout(w); vl.setContentsMargins(14,8,14,14); vl.setSpacing(10); self.private_expert_list=PrivateExpertGrid(); self.private_expert_list.profile_selected.connect(self.on_private_expert_selected); vl.addWidget(self.private_expert_list,1); self.expert_stack.addWidget(w)
        self.basic_list=MarketGrid(self.select_public_profile,self.show_profile_details); self.basic_list.setParent(page);self.basic_list.hide()
        self.expert_search.textChanged.connect(self.filter_experts); self.capability_tabs.addTab(page,'专家')
        query=SearchLineEdit(line_icon('close','#547386',size=16)); query.setObjectName('headerSearchInput'); query.setProperty('headerRole','search'); query.setPlaceholderText('搜索技能'); self.skill_list_search=query
        self.skill_list=SkillMarket(self,line_icon,query); skill_search,skill_installed,skill_add,skill_refresh=self.skill_list.take_header_controls(); skill_installed.setObjectName(''); skill_installed.setProperty('headerRole','secondary'); skill_installed.setIcon(QIcon()); skill_installed.setCheckable(False); skill_installed.setFixedHeight(CONTROL_HEIGHT); skill_installed.setSizePolicy(QSizePolicy.Policy.Preferred,QSizePolicy.Policy.Fixed); skill_installed.clicked.connect(self.open_installed_skills); skill_add.setObjectName(''); skill_add.setProperty('headerRole','primary'); skill_add.setFixedHeight(CONTROL_HEIGHT); skill_add.setSizePolicy(QSizePolicy.Policy.Preferred,QSizePolicy.Policy.Fixed); skill_tools=QWidget(); self.skill_tool_layout=QHBoxLayout(skill_tools); self.skill_tool_layout.setContentsMargins(0,0,0,0); self.skill_tool_layout.setSpacing(7); self.skill_tool_layout.addWidget(skill_search,1); self.skill_installed_button=skill_installed; self.skill_tool_layout.addWidget(skill_installed); self.skill_tool_layout.addWidget(skill_add); skill_refresh.setObjectName(''); skill_refresh.setProperty('headerRole','icon'); skill_refresh.setFixedSize(34,34); skill_refresh.setIcon(line_icon('refresh',size=17)); skill_refresh.setIconSize(QSize(17,17)); skill_refresh.setToolTip('刷新'); skill_refresh.setAccessibleName('刷新技能'); self.skill_tool_layout.addWidget(skill_refresh); self.capability_header_tools.addWidget(skill_tools)
        installed_tools=QWidget(); self.installed_skill_tool_layout=QHBoxLayout(installed_tools); self.installed_skill_tool_layout.setContentsMargins(0,0,0,0); self.installed_skill_tool_layout.setSpacing(7); self.capability_header_tools.addWidget(installed_tools); self.skill_tools_index=self.capability_header_tools.count()-2; self.installed_tools_index=self.capability_header_tools.count()-1
        self.skill_page=QWidget(); self.skill_page.setObjectName('skillPage'); skill_layout=QVBoxLayout(self.skill_page); skill_layout.setContentsMargins(0,8,0,0); skill_layout.addWidget(self.skill_list,1); self.capability_tabs.addTab(self.skill_page,'技能')
        w=QWidget();w.setObjectName('connectorCatalogPage');vl=QVBoxLayout(w);vl.setContentsMargins(0,8,0,0);vl.setSpacing(12)
        self.connector_list_search=SearchLineEdit(line_icon('close','#547386',size=16));self.connector_list_search.setObjectName('headerSearchInput');self.connector_list_search.setProperty('headerRole','search');self.connector_list_search.setPlaceholderText('搜索连接器');self.connector_list_search.setMinimumWidth(120);self.connector_list_search.setMaximumWidth(300)
        connector_tools=QWidget(); connector_tool_layout=QHBoxLayout(connector_tools); connector_tool_layout.setContentsMargins(0,0,0,0); connector_tool_layout.setSpacing(7); connector_tool_layout.addWidget(self.connector_list_search,1); connector_refresh=QPushButton(); connector_refresh.setProperty('headerRole','icon'); connector_refresh.setFixedSize(34,34); connector_refresh.setIcon(line_icon('refresh',size=17)); connector_refresh.setIconSize(QSize(17,17)); connector_refresh.setToolTip('刷新'); connector_refresh.setAccessibleName('刷新连接器'); connector_refresh.clicked.connect(self.load_features); connector_tool_layout.addWidget(connector_refresh); self.capability_header_tools.addWidget(connector_tools)
        private_tools=QWidget(); private_layout=QHBoxLayout(private_tools); private_layout.setContentsMargins(0,0,0,0); private_layout.setSpacing(7)
        self.private_expert_search=SearchLineEdit(line_icon('close','#547386',size=16)); self.private_expert_search.setObjectName('headerSearchInput'); self.private_expert_search.setProperty('headerRole','search'); self.private_expert_search.setPlaceholderText('搜索我的专家'); self.private_expert_search.setFixedHeight(CONTROL_HEIGHT); self.private_expert_search.setMinimumWidth(120); self.private_expert_search.setMaximumWidth(220); private_layout.addWidget(self.private_expert_search,1)
        self.private_expert_edit=QPushButton('编辑'); self.private_expert_edit.setProperty('headerRole','primary'); self.private_expert_edit.setFixedHeight(CONTROL_HEIGHT); self.private_expert_edit.setSizePolicy(QSizePolicy.Policy.Preferred,QSizePolicy.Policy.Fixed); self.private_expert_edit.setEnabled(False); self.private_expert_edit.clicked.connect(self.open_private_expert_editor); private_layout.addWidget(self.private_expert_edit)
        private_refresh=QPushButton(); private_refresh.setProperty('headerRole','icon'); private_refresh.setFixedSize(34,34); private_refresh.setIcon(line_icon('refresh',size=17)); private_refresh.setIconSize(QSize(17,17)); private_refresh.setToolTip('刷新我的专家'); private_refresh.setAccessibleName('刷新我的专家'); private_refresh.clicked.connect(self.load_features); private_layout.addWidget(private_refresh); self.capability_header_tools.addWidget(private_tools); self.private_tools_index=self.capability_header_tools.count()-1
        self.private_expert_search.textChanged.connect(self.filter_private_experts)
        hint=QLabel('连接你的工作应用，在任务中调用已授权的能力。');hint.setObjectName('muted');vl.addWidget(hint)
        self.connector_list=ConnectorGrid(self.connector_action)
        self.connector_filters=[];self.connector_filter_group=FilterButtonGroup()
        for cat in ('全部','办公协同','知识管理','开发工具','科研工具','扩展能力','已连接'):
            button=QPushButton(cat);button.setObjectName('connectorCatalogChip');button.setCheckable(True);button.setChecked(cat=='全部');button.clicked.connect(lambda checked=False,c=cat:self.change_connector_category(c));self.connector_filters.append((cat,button));self.connector_filter_group.addButton(button)
        vl.addWidget(self.connector_filter_group);vl.addWidget(self.connector_list,1);self.connector_list_search.textChanged.connect(self.connector_list.filter_text);self.capability_tabs.addTab(w,'连接器');
        self.capability_tabs.currentChanged.connect(self.sync_capability_header); self.sync_capability_header(0)
        for i,key in enumerate(('experts','skill','connector')):self.capability_tabs.setTabIcon(i,line_icon(key,size=21))
        # 3. Schedule list + explicit create form + templates.
        l=self.feature_page('定时任务','当前支持服务端持久化的一次性任务；周期任务待接入。')
        schedule_page=l.itemAt(0).widget().parentWidget(); schedule_page.setObjectName('schedulePage')
        l.itemAt(0).widget().hide(); l.itemAt(1).widget().hide()
        l.setContentsMargins(0,0,0,0)
        header=SplitPageHeader(); header.setObjectName('pageHeader')
        schedule_title=QLabel('定时任务'); schedule_title.setObjectName('pageHeaderTitle'); header.add_left(schedule_title)
        new_schedule=QPushButton('新建任务'); new_schedule.setProperty('headerRole','primary'); new_schedule.setFixedHeight(CONTROL_HEIGHT); new_schedule.setSizePolicy(QSizePolicy.Policy.Preferred,QSizePolicy.Policy.Fixed); new_schedule.clicked.connect(self.show_schedule_dialog); header.add_right(new_schedule)
        refresh_schedule=QPushButton(); refresh_schedule.setProperty('headerRole','icon'); refresh_schedule.setFixedSize(CONTROL_HEIGHT,CONTROL_HEIGHT); refresh_schedule.setIcon(line_icon('refresh',size=17)); refresh_schedule.setIconSize(QSize(17,17)); refresh_schedule.setAccessibleName('刷新定时任务'); refresh_schedule.setToolTip('刷新'); refresh_schedule.clicked.connect(self.load_features); header.add_right(refresh_schedule)
        l.addWidget(header)
        schedule_body=QWidget(); schedule_body_layout=QVBoxLayout(schedule_body); schedule_body_layout.setContentsMargins(14,14,14,14); schedule_body_layout.setSpacing(0)
        actions=QHBoxLayout(); actions.setContentsMargins(0,0,0,0); actions.setSpacing(4)
        secondary_icon=lambda name: self._button_state_icon(name,'#17394b','#93a5af',16)
        self.cancel_schedule_button=self.button(actions,'取消待运行项',self.cancel_schedule); self.cancel_schedule_button.setProperty('buttonRole','secondary'); self.cancel_schedule_button.setSizePolicy(QSizePolicy.Policy.Preferred,QSizePolicy.Policy.Fixed); self.cancel_schedule_button.setIcon(secondary_icon('close')); self.cancel_schedule_button.setIconSize(QSize(16,16))
        self.open_schedule_button=self.button(actions,'查看关联任务',self.open_scheduled_task); self.open_schedule_button.setProperty('buttonRole','secondary'); self.open_schedule_button.setSizePolicy(QSizePolicy.Policy.Preferred,QSizePolicy.Policy.Fixed); self.open_schedule_button.setIcon(secondary_icon('folder')); self.open_schedule_button.setIconSize(QSize(16,16)); actions.addStretch(1); schedule_body_layout.addLayout(actions)
        self.cancel_schedule_button.setEnabled(False)
        self.open_schedule_button.setEnabled(False)
        self.schedule_empty=QLabel('暂无定时任务\n创建一个一次性任务后，它会出现在这里。'); self.schedule_empty.setAlignment(Qt.AlignmentFlag.AlignCenter); self.schedule_empty.setMinimumHeight(150); self.schedule_empty.setObjectName('scheduleEmpty'); schedule_body_layout.addWidget(self.schedule_empty,1)
        self.schedule_list=ScheduleCardGrid(); self.schedule_list.selected.connect(lambda *_: self.update_schedule_actions()); schedule_body_layout.addWidget(self.schedule_list,1); self.schedule_list.hide()
        self.build_schedule_dialog()
        quick_start=QWidget(); quick_start_layout=QVBoxLayout(quick_start); quick_start_layout.setContentsMargins(0,20,0,0); quick_start_layout.setSpacing(0)
        label=QLabel('快速开始'); label.setObjectName('scheduleSectionTitle'); quick_start_layout.addWidget(label)
        self.schedule_template_host=QWidget(); self.schedule_template_grid=QGridLayout(self.schedule_template_host); self.schedule_template_grid.setContentsMargins(0,0,0,0); self.schedule_template_grid.setSpacing(9); self.schedule_template_host.installEventFilter(self); self.schedule_template_buttons=[]
        for i,(title,text) in enumerate([('科研计划','制定一份下阶段科研实验计划。'),('工作周报提纲','生成一份工作周报的结构和待补充清单。'),('代码审核清单','整理 Python 项目的代码审核检查清单。'),('学习计划','制定一次 30 分钟的深度学习学习计划。'),('文档提纲','生成项目建议书的内容提纲。'),('任务复盘','给出一次任务复盘的评价维度和模板。')]):
            btn=QPushButton(title+'\n'+text); btn.setObjectName('scheduleTemplate'); btn.setMinimumHeight(64); btn.clicked.connect(lambda checked=False,t=text:self.fill_schedule_template(t)); self.schedule_template_buttons.append(btn)
        quick_start_layout.addWidget(self.schedule_template_host); schedule_body_layout.addWidget(quick_start); self.reflow_schedule_templates(); l.addWidget(schedule_body,1)
        # 4. Library: second navigation, personal notes only. No fictional shared data.
        l=self.feature_page('资料库','个人资料由当前 Tongyu 账号独立存储，支持 UTF-8 文本和关键词检索。')
        library_page=l.itemAt(0).widget().parentWidget(); library_page.setObjectName('libraryPage')
        l.itemAt(0).widget().hide(); l.itemAt(1).widget().hide(); l.setContentsMargins(0,0,0,0); l.setSpacing(0)
        area=QHBoxLayout(); area.setContentsMargins(0,0,0,0); area.setSpacing(0)
        left=QFrame(); left.setObjectName('librarySidebar'); left.setFixedWidth(214); self.library_sidebar=left; lv=QVBoxLayout(left); lv.setContentsMargins(16,0,14,18); lv.setSpacing(4)
        nav_title=QLabel('资料库'); nav_title.setObjectName('libraryNavTitle'); nav_title.setFixedHeight(52); nav_title.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter); lv.addWidget(nav_title)
        nav_group=QLabel('我的资料'); nav_group.setObjectName('sideSection'); nav_group.setSizePolicy(QSizePolicy.Policy.Preferred,QSizePolicy.Policy.Fixed); lv.addWidget(nav_group)
        recent=self.button(lv,'最近访问 / 我的资料',self.show_personal_library); recent.setObjectName('libraryAction'); recent.setIcon(line_icon('schedule',size=17)); recent.setIconSize(QSize(17,17)); self.library_recent=recent
        shared=self.button(lv,'与我共享（待接入）',lambda:None); shared.setObjectName('libraryAction'); shared.setIcon(line_icon('team',size=17)); shared.setIconSize(QSize(17,17)); shared.setEnabled(False)
        favorite=self.button(lv,'我的收藏（待接入）',lambda:None); favorite.setObjectName('libraryAction'); favorite.setIcon(line_icon('experts',size=17)); favorite.setIconSize(QSize(17,17)); favorite.setEnabled(False)
        lv.addSpacing(8); divider=QFrame(); divider.setObjectName('libraryNavDivider'); lv.addWidget(divider)
        nav_group=QLabel('本地内容'); nav_group.setObjectName('sideSection'); nav_group.setSizePolicy(QSizePolicy.Policy.Preferred,QSizePolicy.Policy.Fixed); lv.addWidget(nav_group)
        artifacts=self.button(lv,'本地产物',self.show_local_artifacts); artifacts.setObjectName('libraryAction'); artifacts.setIcon(line_icon('library',size=17)); artifacts.setIconSize(QSize(17,17)); self.library_artifacts=artifacts
        upload=self.button(lv,'上传和导入',self.import_note); upload.setObjectName('libraryAction'); upload.setIcon(line_icon('paperclip',size=17)); upload.setIconSize(QSize(17,17))
        lv.addSpacing(8); team_group=QLabel('团队空间'); team_group.setObjectName('sideSection'); team_group.setSizePolicy(QSizePolicy.Policy.Preferred,QSizePolicy.Policy.Fixed); lv.addWidget(team_group)
        tip=QLabel('授权共享功能待接入'); tip.setWordWrap(True); tip.setObjectName('libraryNavHint'); tip.setSizePolicy(QSizePolicy.Policy.Preferred,QSizePolicy.Policy.Fixed); lv.addWidget(tip); lv.addStretch(1); area.addWidget(left)
        library_content=QWidget(); library_content.setObjectName('libraryContent'); content_layout=QVBoxLayout(library_content); content_layout.setContentsMargins(0,0,0,0); content_layout.setSpacing(12)
        header=SplitPageHeader(); header.setObjectName('pageHeader')
        title_group=QWidget(); title_group_layout=QHBoxLayout(title_group); title_group_layout.setContentsMargins(0,0,0,0); title_group_layout.setSpacing(14)
        collapse=QPushButton(); collapse.setObjectName('libraryCollapse'); collapse.setFixedSize(32,32); collapse.setIcon(line_icon('collapse',size=18)); collapse.setIconSize(QSize(18,18)); collapse.setToolTip('收起资料库菜单'); collapse.clicked.connect(self.toggle_library_sidebar); self.library_collapse=collapse; title_group_layout.addWidget(collapse)
        breadcrumb_box=QWidget(); breadcrumb_box.setSizePolicy(QSizePolicy.Policy.Maximum,QSizePolicy.Policy.Fixed); breadcrumb_layout=QHBoxLayout(breadcrumb_box); breadcrumb_layout.setContentsMargins(0,0,0,0); breadcrumb_layout.setSpacing(0)
        breadcrumb=QLabel('资料库'); breadcrumb.setObjectName('pageHeaderTitle'); breadcrumb.setSizePolicy(QSizePolicy.Policy.Maximum,QSizePolicy.Policy.Fixed); breadcrumb_layout.addWidget(breadcrumb)
        separator=QLabel(' / '); separator.setObjectName('pageHeaderTitle'); separator.setSizePolicy(QSizePolicy.Policy.Maximum,QSizePolicy.Policy.Fixed); breadcrumb_layout.addWidget(separator)
        self.library_current_label=QLabel('最近资料'); self.library_current_label.setObjectName('pageHeaderTitle'); self.library_current_label.setSizePolicy(QSizePolicy.Policy.Maximum,QSizePolicy.Policy.Fixed); breadcrumb_layout.addWidget(self.library_current_label)
        title_group_layout.addWidget(breadcrumb_box); title_group_layout.addStretch(1); header.add_left(title_group)
        new_button=FluentArrowButton('新建资料'); new_button.setProperty('headerRole','primary'); new_button.setProperty('arrowColor','#ffffff'); new_button.setFixedHeight(CONTROL_HEIGHT); new_button.setSizePolicy(QSizePolicy.Policy.Preferred,QSizePolicy.Policy.Fixed); new_button.setStyleSheet('padding-right:26px;'); new_button.clicked.connect(self.library_new_menu); self.library_new=new_button; header.add_right(new_button)
        content_layout.addWidget(header)
        library_body=QWidget(); library_body_layout=QVBoxLayout(library_body); library_body_layout.setContentsMargins(14,14,14,14); library_body_layout.setSpacing(0)
        self.library_pages=QStackedWidget(); library_body_layout.addWidget(self.library_pages,1); content_layout.addWidget(library_body,1)
        w=QWidget(); v=QVBoxLayout(w); v.setContentsMargins(0,0,0,0); v.setSpacing(9)
        toolbar=QWidget(); toolbar.setObjectName('libraryToolbar'); toolbar_layout=QHBoxLayout(toolbar); toolbar_layout.setContentsMargins(0,0,0,0); toolbar_layout.setSpacing(7); toolbar_layout.setAlignment(Qt.AlignmentFlag.AlignLeft); self.note_query=SearchLineEdit(line_icon('close','#547386',size=16)); self.note_query.setObjectName('searchInput'); self.note_query.setProperty('headerRole','search'); self.note_query.setFixedHeight(CONTROL_HEIGHT); self.note_query.setMinimumWidth(120); self.note_query.setMaximumWidth(240); self.note_query.setPlaceholderText('搜索标题或内容'); self.note_query.returnPressed.connect(self.load_features); toolbar_layout.addWidget(self.note_query); search=self.button(toolbar_layout,'搜索',self.load_features); set_button_role(search,'secondary'); search.setIcon(line_icon('search','#547386',size=16)); search.setIconSize(QSize(16,16)); search.setSizePolicy(QSizePolicy.Policy.Maximum,QSizePolicy.Policy.Fixed); search.adjustSize(); v.addWidget(toolbar)
        self.note_list=QListWidget(); self.note_list.setObjectName('libraryList'); self.note_list.setSpacing(4); v.addWidget(self.note_list,1); self.build_note_dialog(); self.library_pages.addWidget(w)
        w=QWidget(); v=QVBoxLayout(w); msg=QLabel('当前版本仅支持授权文本读取，尚不支持自动生成 Office 文件。'); msg.setWordWrap(True); v.addWidget(msg); self.button(v,'打开本地工具',self.open_local_tools); v.addStretch(1); self.library_pages.addWidget(w); area.addWidget(library_content,1); l.addLayout(area,1); self.sync_library_nav()
        # 5. Discover/project landing. Keep existing actions, only change presentation.
        l=self.feature_page('发现','通过左侧发现菜单进入项目任务、个人资料或本地工具。')
        discover_page=l.itemAt(0).widget().parentWidget(); discover_page.setObjectName('discoverPage')
        l.itemAt(0).widget().hide(); l.itemAt(1).widget().hide()
        l.setContentsMargins(0,0,0,0)
        header=SplitPageHeader()
        discover_title=QLabel('发现'); discover_title.setObjectName('pageHeaderTitle'); header.add_left(discover_title); l.addWidget(header)
        hero=QFrame(); hero.setObjectName('discoverHero'); hero_layout=QVBoxLayout(hero); hero_layout.setContentsMargins(20,17,20,17); hero_layout.setSpacing(5)
        hero_title=QLabel('把想法变成可执行的协作任务'); hero_title.setObjectName('discoverHeroTitle'); hero_layout.addWidget(hero_title)
        hero_detail=QLabel('选择项目任务、专家能力或本地资料入口，继续当前工作。'); hero_detail.setObjectName('discoverHeroDetail'); hero_layout.addWidget(hero_detail)
        hero_actions=QHBoxLayout(); project_action=self.button(hero_actions,'进入项目任务',self.open_team_task); project_action.setProperty('buttonRole','primary'); project_action.setIcon(line_icon('team',size=16)); library_action=self.button(hero_actions,'打开资料库',self.open_library); set_button_role(library_action,'secondary'); library_action.setIcon(line_icon('library',size=16)); hero_actions.addWidget(project_action); hero_actions.addWidget(library_action); hero_actions.addStretch(1); hero_layout.addLayout(hero_actions); l.addWidget(hero)
        section=QLabel('常用入口'); section.setObjectName('settingsGroup'); l.addWidget(section)
        grid=QGridLayout(); grid.setSpacing(10)
        discover_cards=[('项目任务','查看团队协作任务、专家选择和执行设置。',self.open_team_task,'team','进入'),('个人资料库','搜索和维护当前账号已授权的文本资料。',self.open_library,'library','打开'),('本地工具','进入本地工具与设备联调页面。',self.open_local_tools,'folder','查看'),('技能中心','浏览可调用的技能与能力目录。',lambda:self.open_capability_market('skill'),'skill','浏览'),('工作流中心','打开已授权的工作流与项目工具入口。',self.open_studio600,'connector','打开')]
        for i,(title,detail,callback,icon,label) in enumerate(discover_cards):
            card=QFrame(); card.setObjectName('discoverCard'); card_layout=QVBoxLayout(card); card_layout.setContentsMargins(14,12,14,12); card_layout.setSpacing(5); card_title=QLabel(title); card_title.setObjectName('discoverCardTitle'); card_layout.addWidget(card_title); card_detail=QLabel(detail); card_detail.setObjectName('discoverCardDetail'); card_detail.setWordWrap(True); card_layout.addWidget(card_detail); card_layout.addStretch(1); action=self.button(card_layout,label,callback); set_button_role(action,'secondary'); action.setIcon(line_icon(icon,size=16)); grid.addWidget(card,i//2,i%2)
        l.addLayout(grid); l.addStretch(1)
        # 6. Profile/settings landing. Keep existing management and account callbacks.
        l=self.feature_page('个人设置 · 记忆与数据','导出当前账号的交互、任务计划、员工步骤及执行轨迹。仅限授权个人使用；模型未开放的内部推理不会被伪造。')
        settings_page=l.itemAt(0).widget().parentWidget(); settings_page.setObjectName('settingsPage')
        l.itemAt(0).widget().hide(); l.itemAt(1).widget().hide()
        l.setContentsMargins(0,0,0,0); l.setSpacing(0)
        header=SplitPageHeader(); header.setObjectName('pageHeader')
        settings_title=QLabel('个人设置'); settings_title.setObjectName('pageHeaderTitle'); header.add_left(settings_title); l.addWidget(header)
        settings_body=QWidget(); settings_body_layout=QVBoxLayout(settings_body); settings_body_layout.setContentsMargins(14,14,14,14); settings_body_layout.setSpacing(0); l.addWidget(settings_body,1)

        def add_settings_section(title, detail, actions):
            section=QWidget(); section.setObjectName('settingsSection'); section_layout=QHBoxLayout(section); section_layout.setContentsMargins(0,14,0,14); section_layout.setSpacing(16)
            copy=QVBoxLayout(); copy.setContentsMargins(0,0,0,0); copy.setSpacing(4)
            section_title=QLabel(title); section_title.setObjectName('settingsCardTitle'); copy.addWidget(section_title)
            section_detail=QLabel(detail); section_detail.setObjectName('settingsCardDetail'); section_detail.setWordWrap(True); copy.addWidget(section_detail); copy.addStretch(1)
            section_layout.addLayout(copy,1)
            action_row=QHBoxLayout(); action_row.setContentsMargins(0,0,0,0); action_row.setSpacing(8)
            for label, callback, role in actions:
                action=self.button(action_row,label,callback); action.setProperty('buttonRole',role); action.setSizePolicy(QSizePolicy.Policy.Preferred,QSizePolicy.Policy.Fixed); action.setIcon(QIcon())
            section_layout.addLayout(action_row)
            settings_body_layout.addWidget(section)

        self.disconnect_button=None; self.logout_button=None
        self.disconnect_button=QPushButton('断开连接'); self.disconnect_button.clicked.connect(self.disconnect); self.disconnect_button.setProperty('buttonRole','danger'); self.disconnect_button.setFixedHeight(CONTROL_HEIGHT); self.disconnect_button.setSizePolicy(QSizePolicy.Policy.Preferred,QSizePolicy.Policy.Fixed); self.disconnect_button.setIcon(line_icon('close','#a34c43',size=16)); self.disconnect_button.setIconSize(QSize(16,16))
        self.logout_button=QPushButton('退出登录'); self.logout_button.clicked.connect(self.logout); self.logout_button.setProperty('buttonRole','secondary'); self.logout_button.setFixedHeight(CONTROL_HEIGHT); self.logout_button.setSizePolicy(QSizePolicy.Policy.Preferred,QSizePolicy.Policy.Fixed); self.logout_button.setIcon(QIcon())
        # Keep the actual button instances used by set_busy/reset_features.
        account_section=QWidget(); account_section.setObjectName('settingsSection'); account_layout=QHBoxLayout(account_section); account_layout.setContentsMargins(0,14,0,14); account_layout.setSpacing(16)
        account_copy=QVBoxLayout(); account_copy.setContentsMargins(0,0,0,0); account_copy.setSpacing(4); account_title=QLabel('账号与设备'); account_title.setObjectName('settingsCardTitle'); account_copy.addWidget(account_title); account_detail=QLabel('当前账号的连接、登录和本地设备状态。'); account_detail.setObjectName('settingsCardDetail'); account_copy.addWidget(account_detail); account_copy.addStretch(1); account_layout.addLayout(account_copy,1)
        account_buttons=QHBoxLayout(); account_buttons.setContentsMargins(0,0,0,0); account_buttons.setSpacing(8); account_buttons.addWidget(self.disconnect_button); account_buttons.addWidget(self.logout_button); account_layout.addLayout(account_buttons); settings_body_layout.addWidget(account_section)
        divider=QWidget(); divider.setObjectName('settingsDivider'); divider.setFixedHeight(1); settings_body_layout.addWidget(divider)

        add_settings_section('模型管理','查看和管理当前可用的模型配置。', [('打开',lambda:self.open_model_menu(True),'secondary')])
        divider=QWidget(); divider.setObjectName('settingsDivider'); divider.setFixedHeight(1); settings_body_layout.addWidget(divider)
        add_settings_section('数据湖授权与同步','查看授权范围与同步状态。', [('打开',self.open_lake611,'secondary')])
        divider=QWidget(); divider.setObjectName('settingsDivider'); divider.setFixedHeight(1); settings_body_layout.addWidget(divider)
        add_settings_section('导出个人数据','将当前账号数据导出为 JSONL 文件。', [('导出',self.export_personal,'secondary')])
        settings_body_layout.addStretch(1)
        # Skills remain a separate primary market tab.

    def reflow_schedule_templates(self):
        if not hasattr(self,'schedule_template_grid'):return
        columns=3 if self.schedule_template_host.width() >= 820 else 2
        for i,button in enumerate(self.schedule_template_buttons):
            self.schedule_template_grid.removeWidget(button)
            self.schedule_template_grid.addWidget(button,i//columns,i%columns)
        for column in range(3):
            self.schedule_template_grid.setColumnStretch(column,1 if column<columns else 0)

    def build_schedule_dialog(self):
        dialog=QDialog(self,Qt.WindowType.Dialog)
        prepare_form_dialog(dialog); dialog.setObjectName('scheduleDialog'); dialog.setWindowTitle('新建任务'); dialog.setFixedSize(640,380)
        root=QVBoxLayout(dialog); root.setContentsMargins(0,0,0,0)
        surface=QFrame(); surface.setObjectName('scheduleDialogSurface'); surface_layout=QVBoxLayout(surface); surface_layout.setContentsMargins(0,0,0,0); surface_layout.setSpacing(0); root.addWidget(surface)
        content=QFrame(); content.setObjectName('scheduleDialogContent'); form=QVBoxLayout(content); form.setContentsMargins(22,20,22,20); form.setSpacing(10); surface_layout.addWidget(content,1)
        self.schedule_instruction=FormTextArea(); self.schedule_instruction.setPlaceholderText('任务指令'); self.schedule_instruction.setFixedHeight(self.schedule_instruction.fontMetrics().lineSpacing()*5+42); form.addWidget(self.schedule_instruction)
        row=QHBoxLayout(); self.schedule_agent=FramePopupComboBox(); self.schedule_agent.addItem('自动团队编排',None); row.addWidget(self.schedule_agent,1); self.schedule_team=FramePopupComboBox(); self.schedule_team.addItem('不指定专家团',None); row.addWidget(self.schedule_team,1); self.schedule_delay=FormSpinBox(); self.schedule_delay.setRange(1,2592000); self.schedule_delay.setValue(60); self.schedule_delay.setSuffix(' 秒后'); row.addWidget(self.schedule_delay); form.addLayout(row)
        form.addStretch(1); create_schedule=self.button(form,'创建一次性任务',self.add_schedule); set_button_role(create_schedule,'primary')
        self.schedule_dialog=dialog; self.schedule_dialog_save_pending=False

    def show_schedule_dialog(self):
        self.schedule_instruction.clear(); self.schedule_dialog_save_pending=False; self.schedule_dialog.show(); self.schedule_dialog.raise_(); self.schedule_dialog.activateWindow(); self.schedule_instruction.setFocus()

    def fill_schedule_template(self,text):
        self.show_schedule_dialog(); self.schedule_instruction.setPlainText(text); self.schedule_instruction.setFocus()

    def show_personal_library(self):
        self.library_pages.setCurrentIndex(0)
        self.library_current_label.setText('最近资料')
        self.sync_library_nav()

    def show_local_artifacts(self):
        self.library_pages.setCurrentIndex(1)
        self.library_current_label.setText('本地产物')
        self.sync_library_nav()

    def sync_library_nav(self):
        current=self.library_pages.currentIndex()
        for button,index in ((self.library_recent,0),(self.library_artifacts,1)):
            button.setProperty('active',current==index)
            button.style().unpolish(button); button.style().polish(button)

    def toggle_library_sidebar(self):
        visible=not self.library_sidebar.isHidden()
        self.library_sidebar.setVisible(not visible)
        self.library_collapse.setIcon(line_icon('expand' if visible else 'collapse',size=18))
        self.library_collapse.setToolTip('展开资料库菜单' if visible else '收起资料库菜单')

    def build_note_dialog(self):
        dialog=QDialog(self,Qt.WindowType.Dialog)
        prepare_form_dialog(dialog); dialog.setObjectName('libraryNoteDialog'); dialog.setWindowTitle('新增资料'); dialog.setFixedSize(640,500)
        root=QVBoxLayout(dialog); root.setContentsMargins(0,0,0,0)
        surface=QFrame(); surface.setObjectName('libraryDialogSurface'); surface_layout=QVBoxLayout(surface); surface_layout.setContentsMargins(0,0,0,0); surface_layout.setSpacing(0); root.addWidget(surface)
        content=QFrame(); content.setObjectName('libraryDialogContent'); form=QVBoxLayout(content); form.setContentsMargins(22,20,22,20); form.setSpacing(10); surface_layout.addWidget(content,1)
        self.note_title=FormLineEdit(); self.note_title.setPlaceholderText('标题'); form.addWidget(self.note_title)
        self.note_content=FormTextArea(); self.note_content.setPlaceholderText('文本或 Markdown 内容'); form.addWidget(self.note_content,1)
        buttons=QHBoxLayout(); buttons.addStretch(1); save=self.button(buttons,'保存为新资料',self.add_note); set_button_role(save,'primary'); import_button=self.button(buttons,'导入本地文本',self.import_note); set_button_role(import_button,'secondary'); form.addLayout(buttons)
        self.note_dialog=dialog; self.note_dialog_save_pending=False

    def show_new_note_dialog(self, title='新增资料'):
        self.note_dialog.setWindowTitle(title); self.note_title.clear(); self.note_content.clear(); self.note_dialog_save_pending=False; self.note_dialog.show(); self.note_dialog.raise_(); self.note_dialog.activateWindow(); self.note_title.setFocus()

    def library_new_menu(self):
        menu=prepare_popup_menu(QMenu(self)); menu.addAction('Markdown / 文本文档',self.new_note_draft); menu.addAction('上传和导入文本',self.import_note)
        for name in ['Word 文档（待接入）','Excel 表格（待接入）','PPT 幻灯片（待接入）','团队空间（待接入）']:
            menu.addAction(name).setEnabled(False)
        self.library_new.setPopupOpen(True)
        menu.aboutToHide.connect(lambda:self.library_new.setPopupOpen(False))
        menu.exec(self.library_new.mapToGlobal(self.library_new.rect().bottomLeft()))

    def new_note_draft(self):
        self.show_personal_library(); self.show_new_note_dialog()

    def open_studio(self):
        api=self.client.api
        if not self.logged_in or api is None or getattr(api,'is_demo',False):
            return
        # Browser must authenticate independently; do not pass a token in the URL.
        http=getattr(api,'http',None)
        if http is None:
            self.statusBar().showMessage('当前连接不支持 Studio。');return
        url=QUrl(str(http.base_url).rstrip('/')+'/studio')
        if not QDesktopServices.openUrl(url):
            self.statusBar().showMessage('无法打开浏览器，请手动访问 Brain 的 /studio。')

    def filter_experts(self,text):
        for ls in (self.expert_list,self.team_list,self.basic_list):ls.filter_text(text)

    def filter_private_experts(self,text):
        self.private_expert_list.filter_text(text)

    def on_private_expert_selected(self, profile):
        self.private_expert_edit.setEnabled(profile is not None)

    def open_private_expert_editor(self):
        profile=self.private_expert_list.selected_profile
        if not profile:return
        dialog=QDialog(self,Qt.WindowType.Dialog|Qt.WindowType.FramelessWindowHint)
        prepare_form_dialog(dialog); dialog.setObjectName('privateExpertDialog'); dialog.setModal(True); dialog.setFixedSize(560,430)
        root=QVBoxLayout(dialog); root.setContentsMargins(0,0,0,0)
        surface=QFrame(); surface.setObjectName('privateExpertDialogSurface'); surface_layout=QVBoxLayout(surface); surface_layout.setContentsMargins(0,0,0,0); surface_layout.setSpacing(0); root.addWidget(surface)
        toolbar=QFrame(); toolbar.setObjectName('privateExpertDialogContent'); toolbar_layout=QHBoxLayout(toolbar); toolbar_layout.setContentsMargins(20,16,16,12); title=QLabel('编辑私人专家'); title.setObjectName('privateExpertDialogTitle'); toolbar_layout.addWidget(title); toolbar_layout.addStretch(1)
        close=QPushButton('关闭'); set_button_role(close,'secondary'); close.setToolTip('关闭'); close.clicked.connect(dialog.reject); toolbar_layout.addWidget(close); surface_layout.addWidget(toolbar)
        content=QFrame(); content.setObjectName('privateExpertDialogContent'); form=QVBoxLayout(content); form.setContentsMargins(22,8,22,20); form.setSpacing(10); surface_layout.addWidget(content,1)
        name=FormLineEdit(); name.setPlaceholderText('私人专家名称'); name.setText(profile.get('name','')); form.addWidget(name)
        prompt=FormTextArea(); prompt.setPlaceholderText('岗位、职责、提示词'); prompt.setPlainText(profile.get('prompt','')); prompt.setMinimumHeight(100); form.addWidget(prompt,1)
        enabled=QCheckBox('启用此专家'); enabled.setChecked(bool(profile.get('enabled'))); form.addWidget(enabled)
        instruction=FormLineEdit(); instruction.setPlaceholderText('交给选中的专家执行的任务'); form.addWidget(instruction)
        buttons=QHBoxLayout(); buttons.addStretch(1); cancel=self.button(buttons,'取消',dialog.reject); set_button_role(cancel,'secondary'); save=self.button(buttons,'保存',lambda:self.save_private_expert(profile,name,prompt,enabled,dialog)); set_button_role(save,'primary'); run=self.button(buttons,'交给该专家执行',lambda:self.run_employee(profile,instruction.text())); set_button_role(run,'primary'); form.addLayout(buttons)
        dialog.show(); dialog.raise_(); dialog.activateWindow(); name.setFocus(); dialog.exec()

    def change_market_category(self,name):
        for label,b in self.market_filters:b.setChecked(label==name)
        self.expert_list.set_category(name)

    def show_permission_info(self):
        QMessageBox.information(self,'权限','当前版本的专家协作在云端完成文本任务。不会自动执行本地命令。需要本地文件内容时请通过资料库或本地工具明确授权。')

    def open_task_history(self):
        if not self.logged_in:return
        if self._live_chat683 or self._history683.pending:
            tasks=[r for r in self.recent_state.rows() if r['kind']=='task']
            if not tasks:return
            labels=[f"{r['id']} · {r['title']}" for r in tasks]
            choice,ok=QInputDialog.getItem(self,'协作任务记录','选择已有任务（当前对话继续生成）',labels,0,False)
            if ok:self.open_history('task',choice.split(' · ',1)[0])
            return
        if self.busy:return
        self.clear_navigation(); self.work_pages.setCurrentIndex(0); self.task_tabs.setCurrentIndex(1)
        if self._monitor_id:self.task_id_input.setText(self._monitor_id);self.query_task()
        else:self.recent_tasks()

    def show_profile_details(self,p):
        current=self._catalog_profiles.get((p.get('kind'),p.get('id')))
        if not current:return
        team=current['kind']=='team'
        desc=MARKET_TEXT.get(current['id'],('','','','多智能体协作' if team else '基础专业岗位'))[3]
        info=desc
        if team:
            info+='\n\n候选岗位：\n'+'\n'.join('• '+self._agent_names.get(a,a) for a in current.get('members',[]))+'\n\n实际执行岗位及依赖关系由 Brain 动态规划。'
        else:info+='\n\n'+str(current.get('prompt',''))
        box=QMessageBox(self); box.setProperty('formDialog',True); box.setModal(True); box.setWindowModality(Qt.WindowModality.ApplicationModal); box.setWindowTitle(str(current['name'])); box.setTextFormat(Qt.TextFormat.PlainText); box.setText(info); use=box.addButton('立即使用',QMessageBox.ButtonRole.AcceptRole); close=box.addButton('关闭',QMessageBox.ButtonRole.RejectRole); set_button_role(use,'primary'); set_button_role(close,'secondary')
        copy=None
        if not team:copy=box.addButton('复制为我的专家',QMessageBox.ButtonRole.ActionRole); set_button_role(copy,'tertiary')
        box.exec()
        if box.clickedButton()==use:self.select_public_profile(current)
        elif copy is not None and box.clickedButton()==copy:self.copy_basic_expert(current)

    def make_context_chip(self, remove, tooltip):
        box=QFrame(); box.setObjectName('contextChip'); layout=QHBoxLayout(box); layout.setContentsMargins(8,1,4,1); layout.setSpacing(3)
        label=QLabel(); label.setTextFormat(Qt.TextFormat.PlainText); label.setAlignment(Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter); layout.addWidget(label,0,Qt.AlignmentFlag.AlignVCenter|Qt.AlignmentFlag.AlignLeft)
        x=QPushButton(); x.setObjectName('chipRemove'); x.setIcon(line_icon('close',size=15)); x.setIconSize(QSize(15,15)); x.setFixedSize(20,20); x.setAccessibleName(tooltip); x.setToolTip(tooltip); x.clicked.connect(remove); layout.addWidget(x,0,Qt.AlignmentFlag.AlignVCenter)
        return box,label,x

    def _fit_composer_pills(self):
        for button in (self.attach609,self.parallel607_chip,self.thinking605,self.model_label):
            button.setFixedWidth(button.sizeHint().width())

    def set_composer_expanded(self, value):
        self.composer_plus.setProperty('expanded',value); self.composer_plus.style().unpolish(self.composer_plus); self.composer_plus.style().polish(self.composer_plus)
        animation=QVariantAnimation(self); animation.setDuration(180); animation.setStartValue(0 if value else 45); animation.setEndValue(45 if value else 0); animation.valueChanged.connect(self._set_composer_plus_angle); self._composer_plus_animation=animation; animation.start()

    def _set_composer_plus_angle(self, value):
        if abs(float(value)) < 0.5:
            self.composer_plus.setIcon(self._composer_plus_source)
            self.composer_plus.setIconSize(QSize(21,21))
            return
        self.composer_plus.setIcon(rotated_svg_icon('add', '#426E83', 21, float(value)))
        self.composer_plus.setIconSize(QSize(31,31))

    def cache_composer_catalog(self, agents, caps):
        self._catalog_profiles,self._composer_skills,self._composer_connectors=composer_catalog(agents,caps)
        self._agent_names={a['id']:a['name'] for a in agents}
        self._composer_catalog_at=time.monotonic(); self.update_expert_chip()

    def open_composer_menu(self, force=False, category=None):
        if self.busy or not self.logged_in:return
        popup=self._composer_popup
        if popup is not None:
            was_visible=popup.isVisible(); popup.close()
            if was_visible and not force:return
        if force or self._composer_catalog_at is None or time.monotonic()-self._composer_catalog_at>60:
            self._composer_pending_category=category
            api=self.client.api
            self.submit('composer_catalog',lambda:(api.agents(),api.capabilities()),'正在加载专家与技能…'); return
        self.show_composer_popup(category)

    def show_composer_popup(self, category=None):
        if not self.logged_in or self.busy or self.work_pages.currentIndex()!=0 or self.task_tabs.currentIndex()!=0:return
        if self._composer_popup is not None:self._composer_popup.close()
        popup=ComposerPopup(self,self.composer_plus); self._composer_popup=popup
        popup.destroyed.connect(lambda *_,p=popup:self.forget_composer_popup(p))
        self.set_composer_expanded(True); popup.show_at_anchor()
        if category:popup.select_category(category,True)

    def forget_composer_popup(self,popup):
        if self._composer_popup is popup:self._composer_popup=None

    def open_capability_market(self,category):
        self.select_navigation(1)
        self.capability_tabs.setCurrentIndex({'expert':0,'skill':1,'connector':2}.get(category,0))
        if category=='expert':self.expert_stack.setCurrentIndex(0);self.expert_tabs.setCurrentIndex(0)

    def prepare_composer_job(self):
        # A workbench job does not consume the current chat history. Be explicit.
        if self.session_id is None and not self._messages:return True
        if QMessageBox.question(self,'新建专业任务','数字员工任务将独立执行，不会自动读取本会话的历史。保留当前输入并开启新任务？')!=QMessageBox.StandardButton.Yes:return False
        draft=self.input.toPlainText(); workspace=getattr(self,'workspace',None); state=workspace.state() if workspace else None
        selected,skill,query,mode,feishu=self._chosen_expert,self._composer_skill,self._composer_query,self._composer_mode,self.project_tools.feishu
        joint=self.project_tools.joint_requested609()
        self.start_draft(); self.input.setPlainText(draft)
        self._chosen_expert,self._composer_skill,self._composer_query,self._composer_mode=selected,skill,query,mode
        self.project_tools.feishu=feishu;self.project_tools.update_attachment()
        if workspace:workspace.restore_state(state)
        self.project_tools.set_joint609(joint)
        return True

    def select_inline_profile(self, profile):
        if self.busy or not self.logged_in:return
        current=self._catalog_profiles.get((profile.get('kind'),profile.get('id')))
        if not current:self.statusBar().showMessage('专家已不可用，请刷新。');return
        if not self.prepare_composer_job():return
        self._composer_mode='chat'; self._chosen_expert={'id':current['id'],'kind':current['kind'],'name':current['name']}
        self.update_expert_chip(); self.input.setFocus()

    def set_composer_mode(self, mode):
        if mode=='auto':
            if not self.prepare_composer_job():return
            self._chosen_expert=None; self._composer_mode='auto'
        else:
            self._chosen_expert=None; self._composer_mode='chat'; self._composer_skill=None; self._composer_query=None
        self.update_expert_chip(); self.input.setFocus()

    def select_composer_skill(self, skill):
        current=self._composer_skills.get(skill['id'])
        if not current:self.statusBar().showMessage('技能已不可用，请刷新。');return
        if not self.prepare_composer_job():return
        self._composer_skill={'id':current['id'],'name':current['name']}; self.update_expert_chip(); self.input.setFocus()

    def clear_composer_skill(self):
        self._composer_skill=None; self.update_expert_chip(); self.input.setFocus()

    def clear_composer_query(self):
        self._composer_query=None; self.update_expert_chip(); self.input.setFocus()

    def clear_composer_options(self):
        self._chosen_expert=None; self._composer_skill=None; self._composer_query=None; self._composer_mode='chat'; self.update_expert_chip()
        if getattr(self,'project_tools',None):
            self.project_tools.clear_connector();self.project_tools.clear_joint609()

    def select_composer_connector(self, connector):
        current=self._composer_connectors.get(connector['id'])
        if not current or current.get('status') not in ('available','approval_required'):
            self.statusBar().showMessage('连接器不可用，请刷新。');return
        if current['id']=='feishu.cli':self.project_tools.connect_feishu(use_in_task=True);return
        if current['id']=='workspace.read_text':self.open_local_tools();return
        if current['id'] in ('github','gitlab','arxiv','semantic-scholar','openalex','crossref','huggingface'):
            self.open_studio600();return
        if current['id']!='library.search':return
        value,ok=QInputDialog.getText(self,'授权资料检索','输入检索关键词；本次任务将从当前账号的资料库检索相关文本。',text=self._composer_query or '')
        value=value.strip()
        if not ok or not value:return
        if len(value)>200:QMessageBox.warning(self,'资料检索','关键词最多 200 字符。');return
        if not self.prepare_composer_job():return
        self._composer_query=value; self.update_expert_chip(); self.input.setFocus()

    def apply_composer_choice(self, row):
        if not self.logged_in or self.busy or not row.get('enabled'):return
        key=row['key']
        if key=='profile':self.select_inline_profile(row['payload'])
        elif key=='skill':self.select_composer_skill(row['payload'])
        elif key=='connector':self.select_composer_connector(row['payload'])
        elif key in ('chat','auto'):self.set_composer_mode(key)
        elif key=='advanced':
            if self._chosen_expert and self._chosen_expert['kind']=='agent':
                QMessageBox.information(self,'高级任务设置','当前选择的是单智能体专家，请先移除专家，再进入高级团队设置。');return
            if not self.task_active:
                team=self._chosen_expert['id'] if self._chosen_expert else None
                skill=self._composer_skill['id'] if self._composer_skill else None
                for combo,value in ((self.task_team,team),(self.task_skill,skill)):
                    idx=combo.findData(value); combo.setCurrentIndex(idx); combo.setProperty('staleSelection',value if idx<0 else None)
                self.task_library.setText(self._composer_query or '')
            self.open_team_task()
        elif key=='attach609':self.workspace.attach_files609()
        elif key=='folder609':self.workspace.add_group(False)
        elif key=='joint609':self.project_tools.enable_joint609()
        elif key=='workspace-file':
            if self.workspace.group:self.workspace.choose_files()
            else:self.workspace.attach_files609()
        elif key=='import':self.import_note()
        elif key=='library':self.open_library()

    def select_public_profile(self,profile):
        if not self.logged_in or self.busy:return
        key=(profile.get('kind'),profile.get('id'))
        current=self._catalog_profiles.get(key)
        if not current:
            self.statusBar().showMessage('专家已不可用，请刷新。'); return
        # Preserve an unsent draft and selected skill/context; do not mix an old conversation with a new job.
        if not self.prepare_composer_job():return
        self.return_chat(); self._composer_mode='chat'
        self._chosen_expert={'id':current['id'],'kind':current['kind'],'name':current['name']}
        self.update_expert_chip(); self.input.setFocus()

    def update_expert_chip(self):
        selected=self._chosen_expert
        if selected:
            valid=(selected['kind'],selected['id']) in self._catalog_profiles
            name=selected['name']; self.expert_chip.setToolTip(name)
            self.expert_chip.setText(('多智能体 · ' if selected['kind']=='team' else '专家 · ')+name[:12]+('…' if len(name)>12 else '')+('（已不可用）' if not valid else ''))
        self.expert_chip.setVisible(bool(selected)); self.remove_expert.setVisible(bool(selected)); self.expert_box.setVisible(bool(selected))
        auto=not selected and (self._composer_mode=='auto' or self._composer_skill is not None or bool(self._composer_query))
        self.mode_chip.setText('自动团队协作'); self.mode_box.setVisible(auto)
        skill=self._composer_skill
        if skill:
            name=skill['name']; self.skill_chip.setToolTip(name); self.skill_chip.setText('技能 · '+name[:8]+('…' if len(name)>8 else '')+('（已不可用）' if skill['id'] not in self._composer_skills else ''))
        self.skill_box.setVisible(bool(skill))
        query=self._composer_query
        if query:
            valid=self._composer_connectors.get('library.search',{}).get('status')=='available'
            self.query_chip.setText('资料 · '+query[:10]+('…' if len(query)>10 else '')+('（已不可用）' if not valid else ''))
            self.query_chip.setToolTip(query)
        self.query_box.setVisible(bool(query)); self.selection_strip.setVisible(bool(selected or auto or skill or query or self.project_tools.feishu))

    def clear_expert(self):
        self._chosen_expert=None; self.update_expert_chip(); self.input.setFocus()

    def submit_chosen_expert(self,text):
        selected=self._chosen_expert
        if self.busy or not self.logged_in:return
        options={}; name='自动团队协作'
        if selected:
            current=self._catalog_profiles.get((selected['kind'],selected['id']))
            if not current:
                QMessageBox.warning(self,'专家','所选专家已不可用，请重新选择。不会改为自动编排。');return
            options['team_id' if current['kind']=='team' else 'employee_id']=current['id']; name=current['name']
        if options.get('employee_id') in CUSTOMER670_IDS or options.get('team_id') in CUSTOMER670_IDS:
            self.submit_customer671(text,options,name,True);return
        skill=self._composer_skill; query=self._composer_query
        if skill:
            if skill['id'] not in self._composer_skills:QMessageBox.warning(self,'技能','所选技能已不可用，请重新选择。');return
            options['skill_id']=skill['id']
        if query:
            if self._composer_connectors.get('library.search',{}).get('status')!='available':QMessageBox.warning(self,'连接器','资料检索不可用，请重新选择。');return
            options['library_query']=query
        if (options.get('employee_id') in RESEARCH606 or options.get('team_id') in RESEARCH606) and (query or self.project_tools.feishu or getattr(self.workspace,'output_only',False)):
            QMessageBox.warning(self,'行业联合研究','请移除飞书/私人资料库检索，并将工作区切换为读取模式；本地资料可独立授权后参与联合研究。');return
        exec_options=self.execution_options607()
        if getattr(self,'project_tools',None) and self.project_tools.start(text,{**options,**exec_options},name):return
        if not options and self._composer_mode!='auto':return
        if self.task_active or self.poll_inflight:
            QMessageBox.information(self,'任务','已有监控中的协作任务，请查看或取消后再提交。');return
        api=self.client.api
        detail=('\n技能：'+skill['name'] if skill else '')+('\n资料检索：'+query if query else '')
        if options.get('employee_id') in RESEARCH606 or options.get('team_id') in RESEARCH606:
            detail+='\n公开检索会将模型生成的公开搜索词发送至外部搜索服务；请确认产品及研究范围可公开。'
        if QMessageBox.question(self,'确认任务','交给「'+name+'」执行？\n当前为云端协作任务。'+detail)!=QMessageBox.StandardButton.Yes:return
        workspace=getattr(self,'workspace',None)
        prepared=workspace.prepare(text) if workspace else (text,None)
        if prepared is None:return
        wire,context=prepared
        if workspace:workspace.begin_job(context)
        self._pending_profile_name=name;self._pending_task_title=text;self._pending_task_source='task'
        self.task_subject.setText(name+' · '+text[:90]); self.task_input.setPlainText(text)
        self.submit('task_submit',lambda:api.create_job(wire,**options,**exec_options),'正在提交专业任务…')
        self.input.clear(); self.clear_composer_options()

    def submit_customer671(self,text,options,name,from_composer):
        if self.busy or not self.logged_in:return
        if self.task_active or self.poll_inflight:
            QMessageBox.information(self,'任务','已有监控中的协作任务，请查看或取消后再提交。');return
        if getattr(self.client.api,'is_demo',False):
            QMessageBox.information(self,'企业研判','请连接正式 Brain 后使用文件驱动企业研判。');return
        from .customer671 import extract_group
        ws=self.workspace;group=dict(ws.group) if ws.group and not ws.output_only else None
        files=list(ws.files) if group else []
        settings={**options,**self.execution_options607()}
        extras=bool(self._composer_skill or self._composer_query or self.project_tools.feishu or (not from_composer and (self.task_skill.currentData() or self.task_library.text().strip())))
        # Explicit files are processed automatically; do not scan the entire
        # default Desktop group unless the user actually requests a folder.
        scan_folder=bool(re.search(r'目录|文件夹|工作区|整个分组',text))
        self.submit('customer671_extract',lambda:(text,settings,name,from_composer,group,extras,extract_group(group if files or scan_folder else None,files)),'正在从选定附件提取企业名单…')

    def customer671_ready(self,result):
        text,settings,name,from_composer,group,extras,extracted=result
        if not self.logged_in or self.task_active or self.poll_inflight:return
        from .customer671 import automatic_names
        companies=automatic_names(extracted,text)
        if companies:
            origin='（字段模板示例名称，仍需公开核验）' if not extracted.names else ''
            self.statusBar().showMessage(f'已自动识别 {len(companies)} 家候选企业{origin}，正在提交研判。')
        else:
            self.statusBar().showMessage('附件未识别到企业名称，将根据正文继续规划。')
        api=self.client.api
        from .workspace import RunContext,safe_root
        ctx=RunContext(group['id'],safe_root(group['root']),group['name'],(),False,text) if group else None
        self.workspace.begin_job(ctx)
        self._pending_profile_name=name;self._pending_task_title=text;self._pending_task_source='workspace' if group else 'task'
        self.task_subject.setText(name+' · '+text[:90]);self.task_input.setPlainText(text)
        self.submit('task_submit',lambda:api.create_job(text,customer_companies=companies,**settings),'正在提交企业研判任务…')
        if from_composer:self.input.clear();self.clear_composer_options()

    def choose_team(self,aid):
        idx=self.task_team.findData(aid)
        if idx<0:
            self.statusBar().showMessage('专家团未同步，请刷新后重试。');return
        self._task_detail_from_schedule=False
        self.clear_navigation(); self.work_pages.setCurrentIndex(0);self.task_tabs.setCurrentIndex(1);self.task_team.setCurrentIndex(idx)

    @staticmethod
    def item_data(widget):
        if hasattr(widget, 'current_data'):
            return widget.current_data()
        item=widget.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    @staticmethod
    def fill_list(widget,items,label):
        if hasattr(widget, 'set_items'):
            widget.set_items(items)
            return
        selected=Window.item_data(widget); selected_id=selected.get('id') if selected else None
        widget.blockSignals(True); widget.clear(); target=None
        for data in items:
            item=QListWidgetItem(label(data)); item.setData(Qt.ItemDataRole.UserRole,data); widget.addItem(item)
            if selected_id and data.get('id')==selected_id:target=item
        if target:widget.setCurrentItem(target)
        widget.blockSignals(False)

    def fill_notes(self, items):
        selected=Window.item_data(self.note_list); selected_id=selected.get('id') if selected else None
        self.note_list.setUpdatesEnabled(False)
        self.note_list.clear()
        target=None
        for data in items:
            text=data['title']+' · '+data['preview'][:200]
            item=QListWidgetItem()
            item.setData(Qt.ItemDataRole.UserRole,data)
            self.note_list.addItem(item)
            row=NoteListRow(text,data,self.view_note_data)
            self.note_list.setItemWidget(item,row)
            item.setSizeHint(QSize(0,44))
            if selected_id and data.get('id')==selected_id:
                target=item
        if target:
            self.note_list.setCurrentItem(target)
        self.note_list.setUpdatesEnabled(True)

    @staticmethod
    def fill_cards(widget,items,description,meta):
        selected=Window.item_data(widget); selected_id=selected.get('id') if selected else None
        widget.blockSignals(True); widget.clear(); target=None
        for data in items:
            item=widget.add_card(data,data['name'],description(data),meta(data))
            if selected_id and data.get('id')==selected_id:target=item
        if target:widget.setCurrentItem(target)
        widget.blockSignals(False); widget._highlight(target)

    def load_features(self):
        if self.busy or not self.logged_in: return
        query=self.note_query.text().strip()
        def fetch():
            api=self.client.api
            return {'agents':api.agents(),'caps':api.capabilities(),'schedules':api.schedules(),'notes':api.notes(query)}
        self.submit('features',fetch,'正在同步账号内的能力与资料…')

    def render_features(self,result):
        agents=result['agents']; caps=result['caps']; names={a['id']:a['name'] for a in agents}; self._agent_names=names
        private=[a for a in agents if a.get('scope','private')=='private']
        self.private_expert_list.set_profiles(private,names)
        self.on_private_expert_selected(self.private_expert_list.selected_profile)
        cards=public_expert_cards(caps.get('experts',[]),caps.get('teams',[]))
        teams=[{**t,'kind':'team','category':team_profile(t['id'])[0],
                'description':team_profile(t['id'])[1]} for t in caps.get('teams',[])]
        featured=[a for a in cards if a['kind']=='team']
        basic=[a for a in cards if a['kind']=='agent' and a.get('enabled',True)]
        self.cache_composer_catalog(agents,caps)
        basic.sort(key=lambda a:0 if a['id'] in RESEARCH606 else 1)
        teams.sort(key=lambda t:0 if t['id'] in RESEARCH606 else 1)
        self.expert_list.set_profiles([dict(a,category=expert_category(a)) for a in basic],names)
        self.team_list.set_profiles(teams,names)
        self.basic_list.set_profiles(basic,names)
        self.update_expert_chip()
        self.skill_list.set_items(caps.get('skills',[]))
        self.connector_list.set_items(caps.get('connectors',[]))
        self.project_tools.update_connector_card()
        self.filter_experts(self.expert_search.text()); self.filter_private_experts(self.private_expert_search.text()); self.skill_list.filter_text(self.skill_list_search.text()); self.connector_list.filter_text(self.connector_list_search.text())
        self.fill_list(self.schedule_list,result['schedules'],lambda a:f"{a['status']} · {datetime.fromtimestamp(a['due_at']):%m-%d %H:%M:%S} · {a['instruction'][:50]}")
        self.update_schedule_actions()
        self.schedule_list.setVisible(bool(result['schedules'])); self.schedule_empty.setVisible(not result['schedules'])
        if self.schedule_dialog_save_pending:
            self.schedule_dialog_save_pending=False; self.schedule_dialog.accept()
        self.fill_notes(result['notes'])
        if self.note_dialog_save_pending:
            self.note_dialog_save_pending=False; self.note_dialog.accept()
        for combo,items,title in ((self.schedule_agent,[a for a in agents if a['enabled']],'自动团队编排'),(self.task_skill,caps.get('skills',[]),'不指定技能'),(self.task_team,caps.get('teams',[]),'自动团队编排'),(self.schedule_team,caps.get('teams',[]),'不指定专家团')):
            old=combo.currentData() if combo.currentIndex()>=0 else combo.property('staleSelection'); combo.clear(); combo.addItem(title,None)
            for a in items: combo.addItem(a['name'],a['id'])
            idx=combo.findData(old); combo.setCurrentIndex(idx); combo.setProperty('staleSelection',old if idx<0 else None)
            if idx<0:self.statusBar().showMessage('所选能力已不可用，请重新选择。')

    def save_private_expert(self, profile, name_widget, prompt_widget, enabled_widget, dialog):
        name=name_widget.text().strip(); prompt=prompt_widget.toPlainText().strip(); enabled=enabled_widget.isChecked()
        if not name or not prompt:
            QMessageBox.warning(dialog,'专家','填写名称及职责。'); return
        self.mutate_refresh(lambda api:api.put_agent(profile['id'],name,prompt,enabled),'保存私人专家')
        dialog.accept()

    def mutate_refresh(self,operation,label):
        query=self.note_query.text().strip()
        def work():
            api=self.client.api; operation(api)
            return {'agents':api.agents(),'caps':api.capabilities(),'schedules':api.schedules(),'notes':api.notes(query)}
        self.submit('features',work,label+'…')

    def run_employee(self, a=None, task=''):
        a=a or self.private_expert_list.selected_profile; task=task.strip()
        if self.task_active or self.poll_inflight:
            self.statusBar().showMessage('已有监控任务，请先查看或取消。');return
        if not a or not a['enabled'] or not task or self.busy: return
        if QMessageBox.question(self,'确认','将任务交给该助理（正式环境消耗模型额度）？')!=QMessageBox.StandardButton.Yes: return
        self._pending_profile_name=a['name'];self._pending_task_title=task;self._pending_task_source='task'
        exec_options=self.execution_options607()
        self.submit('task_submit',lambda:self.client.api.create_job(task,employee_id=a['id'],**exec_options),'提交专家任务…')

    def copy_basic_expert(self, profile):
        current=self._catalog_profiles.get(('agent',profile['id']))
        if not current or not current.get('prompt') or self.busy:return
        aid='agent_'+uuid.uuid4().hex[:12]
        self.mutate_refresh(lambda api:api.put_agent(aid,current['name'],current['prompt'],True),'复制私人专家')

    def change_connector_category(self,category):
        for name,button in self.connector_filters:button.setChecked(name==category)
        self.connector_list.filter_category(category)

    def sync_capability_header(self,index):
        if getattr(self,'expert_drill_left',None) and index!=0 and not self.expert_drill_left.isHidden():
            self.close_my_experts()
        if getattr(self,'skill_drill_active',False) and index!=1:
            self.close_installed_skills()
        for i,button in enumerate(self.capability_nav_buttons):
            button.setChecked(i==index)
            button.setProperty('active',i==index)
            button.style().unpolish(button); button.style().polish(button)
        self.capability_header_tools.setCurrentIndex(3 if index==2 else index)

    def _move_skill_search(self, installed):
        source=self.skill_tool_layout if installed else self.installed_skill_tool_layout
        target=self.installed_skill_tool_layout if installed else self.skill_tool_layout
        source.removeWidget(self.skill_list_search)
        target.insertWidget(0,self.skill_list_search,1)

    def open_installed_skills(self):
        if self.capability_tabs.currentIndex()!=1:
            self.capability_tabs.setCurrentIndex(1)
        self.skill_drill_active=True
        self.capability_nav_group.hide()
        self.skill_drill_left.show()
        self._move_skill_search(True)
        self.skill_list.search.clear()
        self.skill_list.set_installed(True)
        self.skill_drill_title.setText(f'已安装技能（{len(self.skill_list.installed)}）')
        self.capability_header_tools.setCurrentIndex(self.installed_tools_index)
        self.capability_header_tools.updateGeometry()

    def close_installed_skills(self):
        self.skill_drill_active=False
        self.skill_list.set_installed(False)
        self.skill_list.search.clear()
        self._move_skill_search(False)
        self.skill_drill_left.hide()
        self.capability_nav_group.show()
        self.capability_header_tools.setCurrentIndex(self.skill_tools_index)
        self.capability_header_tools.updateGeometry()

    def connector_action(self, data, action):
        if not self.logged_in or self.busy:return
        current=self._composer_connectors.get(data.get('id'))
        if not current or current.get('status') not in ('available','approval_required'):return
        if current['id']=='feishu.cli':
            if action=='details':self.project_tools.open_details()
            elif action=='disconnect':self.project_tools.disconnect_feishu()
            elif action=='use':self.project_tools.connect_feishu(True)
            else:self.project_tools.connect_feishu(False)
        elif current['id']=='library.search':self.open_library()
        elif current['id']=='workspace.read_text':self.open_local_tools()
        elif current['id'] in ('github','gitlab','arxiv','semantic-scholar','openalex','crossref','huggingface'):self.open_studio600()

    def add_schedule(self):
        task=self.schedule_instruction.toPlainText().strip(); delay=self.schedule_delay.value(); aid=self.schedule_agent.currentData(); team=self.schedule_team.currentData()
        if not task:return
        if self.schedule_agent.currentIndex()<0 or self.schedule_team.currentIndex()<0:
            QMessageBox.warning(self,'定时任务','原选中能力不可用，请重新选择。');return
        if aid and team:
            QMessageBox.warning(self,'定时任务','请选择一个专家或专家团，不能同时指定。');return
        if QMessageBox.question(self,'确认','服务端到期将执行一次任务（正式环境消耗模型额度），继续？')!=QMessageBox.StandardButton.Yes:return
        exec_options=self.execution_options607()
        self.schedule_dialog_save_pending=True
        self.mutate_refresh(lambda api:api.create_schedule(task,delay,aid,team_id=team,**exec_options),'创建定时任务')

    def cancel_schedule(self):
        a=self.item_data(self.schedule_list)
        if a and a['status']=='scheduled':self.mutate_refresh(lambda api:api.cancel_schedule(a['id']),'取消定时任务')

    def update_schedule_actions(self):
        """Reflect the selected schedule record's supported actions."""
        a=self.item_data(self.schedule_list)
        self.cancel_schedule_button.setEnabled(bool(a and a.get('status')=='scheduled'))
        self.open_schedule_button.setEnabled(bool(a and a.get('task_id')))

    def open_scheduled_task(self):
        a=self.item_data(self.schedule_list)
        if a and a.get('task_id'):
            self._task_detail_from_schedule=True
            self.clear_navigation(); self.work_pages.setCurrentIndex(0);self.task_tabs.setCurrentIndex(1);self.task_id_input.setText(a['task_id']);self.query_task()

    def add_note(self):
        title=self.note_title.text().strip();content=self.note_content.toPlainText()
        if not title or not content.strip():
            QMessageBox.warning(self,'新增资料','请填写标题和资料内容。');return
        self.note_dialog_save_pending=True; self.mutate_refresh(lambda api:api.add_note(title,content),'保存资料')

    def view_note(self):
        a=self.item_data(self.note_list)
        if a:self.view_note_data(a)

    def view_note_data(self, data):
        self.submit('note_view',lambda:self.client.api.note(data['id']),'读取个人资料…')

    def import_note(self):
        if self.busy or not self.logged_in:
            self.statusBar().showMessage('请先登录，等待当前任务请求完成。');return
        self.raise_();self.activateWindow()
        path,_=QFileDialog.getOpenFileName(self,'导入 UTF-8 文本到个人资料库',str(Path.home()),'文本 (*.txt *.md *.csv *.json)')
        if not path:return
        if QMessageBox.question(self,'授权','将选中的文件全文保存至当前账号的 Brain？不要选择密钥或敏感资料。',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:return
        from .project_tools import clean_text,relpath
        def work():
            name=Path(path).name;relpath(name);text=clean_text(ApprovedRead(path).read())
            if not text.strip():raise BrainError('文件为空。')
            self.client.api.add_note(name[:200],text)
            return name
        self.submit('import609',work,'正在导入个人资料…')

    def export_personal(self):
        if QMessageBox.question(self,'确认导出','导出包含私人对话与任务内容，请仅保存到可信目录，不作为默认训练授权。继续？')!=QMessageBox.StandardButton.Yes:return
        path,_=QFileDialog.getSaveFileName(self,'保存个人数据','tongyu-personal.jsonl','JSONL (*.jsonl)')
        if path:self.submit('export',lambda:self.client.api.export_data(path),'正在导出当前账号数据…')

    def reset_features(self):
        self._task_detail_from_schedule=False
        for widget in (self.private_expert_list,self.expert_list,self.team_list,self.basic_list,self.skill_list,self.connector_list,self.schedule_list,self.note_list):widget.clear()
        self.update_schedule_actions()
        if self._composer_popup is not None:self._composer_popup.close()
        self._catalog_profiles={}; self._composer_skills={}; self._composer_connectors={}; self._composer_catalog_at=None; self._composer_pending_category=None
        self.change_connector_category('全部')
        self.clear_composer_options(); self.change_market_category('全部')
        for widget in (self.schedule_instruction,self.note_query,self.note_title,self.note_content,self.task_library,self.assistant_input,self.expert_search,self.private_expert_search,self.skill_list_search,self.connector_list_search):widget.clear()
        self.task_skill.clear();self.task_skill.addItem('不指定技能',None)
        self.schedule_agent.clear();self.schedule_agent.addItem('自动团队编排',None)
        self.task_team.clear();self.task_team.addItem('自动团队编排',None)
        self.schedule_team.clear();self.schedule_team.addItem('不指定专家团',None)
        self.schedule_dialog.close(); self.schedule_dialog_save_pending=False; self.schedule_list.hide(); self.schedule_empty.show(); self.library_pages.setCurrentIndex(0); self.clear_navigation(); self.work_pages.setCurrentIndex(0)

    def set_busy(self, busy, status='', chat_stream=False):
        previous=getattr(self,'_stream_disabled682',[])
        for widget,enabled in previous:widget.setEnabled(enabled)
        self._stream_disabled682=[]
        self.busy = busy
        # Keep the login page and logo enabled so Qt does not render the logo's
        # pixmap in the disabled/grayscale state while the request is running.
        self.login_page.setEnabled(True)
        for widget in getattr(self, '_login_busy_widgets', ()):
            widget.setEnabled(not busy)
        for action in getattr(self, '_login_busy_actions', ()):
            action.setEnabled(not busy)
        self.chat_page.setEnabled(not busy or chat_stream)
        if busy and chat_stream:
            # Only mutation/composition is locked. The recent list and history
            # tree remain read-only navigable; their GETs use a separate pool.
            widgets=[self.nav,self._stream_composer682,*self._stream_body682.findChildren(QPushButton),
                     *self._stream_sidebar682.findChildren(QPushButton)]
            self._stream_disabled682=[(w,w.isEnabled()) for w in widgets]
            for w,_ in self._stream_disabled682:w.setEnabled(False)
        for w in (self.sessions, self.refresh, self.new, self.send, self.input, getattr(self,'assistant_send_button',None), getattr(self,'assistant_input',None), self.disconnect_button, self.logout_button, self.task_submit, self.task_input, self.task_id_input, self.task_refresh, self.task_cancel, self.task_recent, self.local_read):
            if w is None:continue
            w.setEnabled(not busy)
        if busy and chat_stream:
            self.sessions.setEnabled(True);self.history_button683.setEnabled(True)
        self.send.setEnabled(not busy and self.logged_in and not self._history683.pending)
        self.statusBar().showMessage(status)

    def submit(self, name, func, status):
        if self.busy or self._history683.pending:
            return
        self.set_busy(True, status, chat_stream=name=='stream')
        def job():
            try:
                result = func()
                self.bus.result.emit(name, result)
            except (BrainError, ConnectionErrorSafe) as exc:
                self.bus.failure.emit(name, str(exc))
            except Exception as exc:
                self.bus.failure.emit(name, '操作失败：' + type(exc).__name__ + '。请检查连接及配置。')
        self.pool.submit(job)

    def register_account(self):
        if self.busy or self.mode.currentIndex()==2:
            return
        if not getattr(self, 'registration_mode', False):
            self.registration_mode = True
            self.set_registration_mode(True)
            return
        if not self.username.text().strip() or len(self.password.text())<12:
            QMessageBox.warning(self,'注册','请先填写用户名及至少 12 字符的密码。'); return
        if self.confirm_password.text() != self.password.text():
            QMessageBox.warning(self,'注册','两次密码不一致'); return
        self.connect_account(False,True)

    def connect_account(self, automatic=False, register=False):
        if self.busy:
            return
        try:
            mode = ('ssh', 'forwarded', 'demo','dev','https')[self.mode.currentIndex()]
            settings = ConnectionSettings(mode, self.host.text().strip(), int(self.port.text()) if mode == 'ssh' else 58222,
                                          self.ssh_user.text().strip(), self.known_hosts.text().strip(), self.brain_url)
            settings.validate()
        except (ValueError, ConnectionErrorSafe) as exc:
            self.statusBar().showMessage(str(exc)); return
        username = self.username.text().strip()
        password, ssh_password = self.password.text(), self.ssh_password.text()
        remember = self.remember.isChecked() and mode in ('ssh','https')
        if automatic and not remember:
            self.statusBar().showMessage('请勾选记住凭据并使用此前保存的账号和 SSH 设置。'); return
        if mode != 'demo' and (not username or (not automatic and not password)):
            self.statusBar().showMessage('请输入 Tongyu 账号和密码'); return
        self.password.clear(); self.ssh_password.clear()
        def connect():
            result=self.client.connect(settings,username,password,ssh_password,remember,automatic,register)
            try:result['tasks']=self.client.api.tasks()
            except BrainError:result['tasks']=None;result['history_warning']='协作任务历史暂不可用，请刷新。'
            return result
        self.submit('login',connect,'正在连接云端并验证账号…')

    def recent_selection(self):
        pending=getattr(self,'_recent_pending_key',None)
        if pending:
            kind,_=pending
            if (kind=='session' and self.work_pages.currentIndex()==0 and self.task_tabs.currentIndex()==0) or (kind=='task' and self.work_pages.currentIndex()==0 and self.task_tabs.currentIndex()==1):
                return pending
        if self.work_pages.currentIndex()==0 and self.task_tabs.currentIndex()==1 and self.task_id:
            return ('task',self.task_id)
        if self.work_pages.currentIndex()==0 and self.task_tabs.currentIndex()==0 and self.session_id:
            return ('session',self.session_id)
        return None

    def repaint_recent(self):
        selection=self.recent_selection();scroll=self.sessions.verticalScrollBar().value()
        rows=self.recent_state.rows()
        if self.history_filter.isChecked():rows=[row for row in rows if row.get('kind')=='task']
        # Avoid rebuilding unchanged rows on every timer tick.
        signature=(selection,[(r['kind'],r['id'],r.get('title'),r.get('status'),r.get('source'),recent_date(r.get('updated_at') or r.get('created_at'))) for r in rows])
        if getattr(self,'_recent_signature',None)==signature:return
        self._recent_signature=signature
        self.sessions.blockSignals(True);self.sessions.clear()
        try:
            for row in rows:
                kind,rid=row['kind'],row['id'];status=row.get('status')
                prefix=('飞书 · ' if row.get('source')=='feishu' else '协作 · ') if kind=='task' else ''
                mark={'queued':'○','planning':'○','running':'●','failed':'!','incomplete':'◐','cancelled':'–','interrupted':'–','succeeded':'✓','awaiting_input':'?','paused':'Ⅱ'}.get(status,'') if kind=='task' else ''
                item=QListWidgetItem((mark+' ' if mark else '')+prefix+row['title'])
                item.setData(Qt.ItemDataRole.UserRole,dict(row));item.setToolTip(prefix+row['title']+(('\n状态：'+status) if status else '')+'\n右键管理记录')
                self.sessions.addItem(item)
                if selection==(kind,rid):self.sessions.setCurrentItem(item)
        finally:self.sessions.blockSignals(False)
        self.sessions.verticalScrollBar().setValue(scroll)

    def set_sessions(self,items,selected=None):
        self.recent_state.set_sessions(items)
        if selected:
            self._recent_pending_key=('session',selected)
        self.repaint_recent()

    def select_session(self,current,previous=None):
        if current is None or (self.busy and self._live_chat683 is None):return
        row=current.data(Qt.ItemDataRole.UserRole)
        if isinstance(row,dict):self.open_history(row['kind'],row['id'])

    def open_history(self,kind,rid):
        if not self.logged_in:return
        if self._live_chat683 is not None or self._history683.pending:
            self.browse_history683(kind,rid);return
        if self.busy:return
        if kind=='task':
            self._task_detail_from_schedule=True
            self.clear_navigation();self.work_pages.setCurrentIndex(0);self.task_tabs.setCurrentIndex(1);self._recent_pending_key=('task',rid);self.repaint_recent()
            self.task_id_input.setText(rid);self.query_task();return
        if kind!='session':return
        self.return_chat();self.clear_composer_options();self.workspace.clear_selection()
        self.session_id=None;self._recent_pending_key=('session',rid);self.render_timer.stop();self._messages=[];self.output.clear();self.input.clear();self.repaint_recent()
        self.submit('history',lambda:self.client.api.history(rid),'正在读取会话…')

    def cancel_history683(self):
        self._history683.invalidate()
        if self._history_future683:self._history_future683.cancel();self._history_future683=None
        self.send.setEnabled(self.logged_in and not self.busy)

    def chat_visible683(self):
        live=self._live_chat683
        return bool(live and live.sid==self.session_id and self.work_pages.currentIndex()==0 and self.task_tabs.currentIndex()==0 and not self._history683.pending)

    def show_live_chat683(self,live):
        # Reopen exactly the in-flight session, not its last persisted turn.
        self.session_id=live.sid;self._messages=live.messages
        self.heading.setText(live.title);self.set_home(False);self.input.clear()
        self.render_timer.stop();self._pending_delta682.clear()
        turns=display_turns(live.messages[:-1]+[{'role':'assistant','content':''}])
        self.output.begin_chat_stream(turns);self.output.append_chat_delta(live.messages[-1]['content']);self._chat_render_dirty683=None
        self.detail.setText(live.progress or '正在接收云端回答…');self.continue605.hide()
        self._lake611_feedback_request=None
        if getattr(self,'workspace',None) and live.workspace_state is not None:
            self.workspace.restore_state(live.workspace_state)
            self.workspace.chat_result=None;self.workspace.chat_button.hide()
        self.repaint_recent()

    def browse_history683(self,kind,rid):
        if kind not in ('session','task') or not rid:return
        live=self._live_chat683
        if kind=='session' and live and live.sid==rid and self.chat_visible683():return
        # If a session read is superseded by a task read, don't leave a half-loaded
        # chat underneath the task page. Return to the original live chat if possible.
        if kind=='task' and self._history683.pending and self._history683.target[0]=='session':
            self.session_id=live.sid if live else None;self._messages=live.messages if live else []
            if not live:self.heading.setText('请选择会话');self.output.clear();self.set_home(True)
        self.cancel_history683();self.render_timer.stop();self._pending_delta682.clear()
        self.clear_navigation();self.work_pages.setCurrentIndex(0)
        self._task_detail_from_schedule=(kind=='task')
        if kind=='session':
            self.task_tabs.setCurrentIndex(0)
            if live and rid==live.sid:
                self.show_live_chat683(live);return
            self.session_id=rid;self._messages=[];self._chat_render_dirty683=None
            self.heading.setText((self.recent_state.get('session',rid) or {}).get('title','正在读取会话'))
            self.set_home(False);self.input.clear();self.output.clear();self.continue605.hide()
            self._lake611_feedback_request=None;self.workspace.clear_selection()
            self.detail.setText('正在读取历史会话…')
        else:
            self.task_tabs.setCurrentIndex(1);self.task_id=rid;self.task_id_input.setText(rid)
            self._view_snapshot=None;self._last_task_text=None;self._steps_snapshot=None;self._activity_signature674=None
            self.trace_timer674.stop();self._activity_task608=None;self.advanced_panel.hide();self.step_list.clear();self.step_detail.clear()
            self.task_subject.setText((self.recent_state.get('task',rid) or {}).get('title','正在读取任务'))
            self.task_summary.setText('正在读取历史任务…');self.task_output.render('正在读取云端任务…')
            self.project_tools.label.hide();self.project_tools.review_button.hide();self.workspace.task_button.hide()
            self.clarify660.hide();self.clarify_submit660.hide();self.pause660_btn.hide();self.resume660_btn.hide();self.retry607_btn.hide()
            if rid==self._monitor_id and self._monitor_snapshot:
                self.render_task(self._monitor_snapshot);self.repaint_recent();return
        ticket=self._history683.begin(kind,rid);api=self.client.api;self.send.setEnabled(False);self.repaint_recent()
        def read():
            try:
                data=api.history(rid) if kind=='session' else Workflow(api).inspect(rid)
                if (data.get('session_id') if kind=='session' else data.get('task_id'))!=rid:raise BrainError('历史记录身份不一致。')
                error=None
            except (BrainError,ConnectionErrorSafe) as exc:data=None;error=str(exc)
            except Exception as exc:data=None;error='读取历史失败：'+type(exc).__name__
            self.bus.result.emit('history_read683',(ticket,kind,rid,api,data,error))
        self._history_future683=self.history_pool683.submit(read)

    def apply_history683(self,result):
        ticket,kind,rid,api,data,error=result
        if api is not self.client.api or not self.logged_in or not self._history683.matches(ticket,kind,rid):return
        self._history683.invalidate();self._history_future683=None
        if self.recent_selection()!=(kind,rid):
            self.send.setEnabled(self.logged_in and not self.busy);return
        if error:
            if kind=='session':self.session_id=None;self._messages=[];self.detail.setText(error)
            else:self.task_summary.setText(error);self.task_output.render('读取任务失败；点击历史记录重试，不会重新提交。')
            self.statusBar().showMessage(error,10000);self.send.setEnabled(not self.busy and kind!='session');return
        if kind=='session':
            self.render_history(data);self.workspace.restore_history(rid)
        else:
            # Polling may have received a newer snapshot while the GET ran.
            current=self._monitor_snapshot
            if rid==self._monitor_id and current and (current.get('updated_at') or '')>=(data.get('updated_at') or ''):data=current
            self.inspect_task_result(data)
        self.send.setEnabled(self.logged_in and not self.busy)

    def selected_history_menu(self):
        item=self.sessions.currentItem()
        if item:self.history_menu(item.data(Qt.ItemDataRole.UserRole),self.history_delete.mapToGlobal(QPoint(0,self.history_delete.height())))
        else:self.statusBar().showMessage('请先选择一条会话或协作任务。')

    def recent_menu(self,pos):
        item=self.sessions.itemAt(pos)
        if item:self.history_menu(item.data(Qt.ItemDataRole.UserRole),self.sessions.viewport().mapToGlobal(pos))

    def history_menu(self,row,pos):
        if not self.logged_in or not isinstance(row,dict) or (self.busy and not self._live_chat683):return
        menu=prepare_popup_menu(QMenu(self));open_action=menu.addAction('打开');delete_action=menu.addAction('删除会话' if row['kind']=='session' else '删除任务记录');delete_action.setEnabled(not self.busy and not self._history683.pending)
        choice=menu.exec(pos)
        if choice==open_action:self.open_history(row['kind'],row['id'])
        elif choice==delete_action:self.delete_history(row['kind'],row['id'])

    def delete_selected_history(self):
        item=self.sessions.currentItem()
        if item:
            row=item.data(Qt.ItemDataRole.UserRole);self.delete_history(row['kind'],row['id'])

    def delete_history(self,kind,rid):
        if self.busy or not self.logged_in or self._history683.pending:return
        row=self.recent_state.get(kind,rid) or {}
        if kind=='task' and (rid==self._monitor_id or row.get('status') in ACTIVE or (self.project_tools.run and self.project_tools.run.tid==rid)):
            QMessageBox.information(self,'删除任务','请先完成或取消该任务，再删除记录。');return
        label='会话' if kind=='session' else '协作任务'
        if QMessageBox.question(self,'确认删除','永久删除当前账号的'+label+'及其云端历史？此操作不可撤销。不会撤回已经执行的飞书操作，也不会删除本地项目文件；对应未应用的暂存修改将丢弃。',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:return
        api=self.client.api
        self.submit('history_delete',lambda:(kind,rid,api.delete_history(kind,rid)),'正在删除记录…')

    def refresh_history(self):
        sid=self.session_id if self.recent_selection() and self.recent_selection()[0]=='session' else None
        api=self.client.api
        def load():
            sessions=api.sessions();tasks=api.tasks()
            missing=False;history=None
            if sid:
                try:history=api.history(sid)
                except BrainError as exc:
                    if 'HTTP 404' not in str(exc):raise
                    missing=True
            return sessions,history,tasks,missing
        self.submit('refresh',load,'正在同步会话与协作任务…')

    def new_session(self):
        title=' '.join((self._pending_message or '新会话').split())[:40]
        def create():
            sid = self.client.api.create_session(title)
            return self.client.api.sessions(), self.client.api.history(sid)
        self.submit('refresh', create, '正在创建会话…')

    def start_draft(self):
        self._task_detail_from_schedule=False
        self.cancel_history683();self._chat_render_dirty683=None;self._lake611_feedback_request=None
        # Do not create an empty server session merely by opening the home page.
        self.clear_composer_options()
        if getattr(self,'workspace',None):self.workspace.clear_selection()
        self.session_id=None; self._recent_pending_key=None; self.render_timer.stop(); self._messages=[]; self._pending_message=None; self.continue605.hide()
        self.sessions.blockSignals(True); self.sessions.setCurrentRow(-1); self.sessions.blockSignals(False)
        self.output.clear(); self.input.clear(); self.heading.setText('新任务'); self.set_home(True); self.detail.setText('内容由 AI 生成，请核实重要信息'); self.send.setEnabled(self.logged_in and not self.busy);self.repaint_recent()

    def render_history(self, history):
        self.session_id=history['session_id']; self._recent_pending_key=None; self.heading.setText(history.get('title','会话'))
        self._chat_render_dirty683=None;self._lake611_feedback_request=self._feedback683.get(self.session_id)
        self.render_timer.stop(); self._messages=[dict(role=m['role'],content=m['content'],finish_reason=m.get('finish_reason')) for m in history['messages']]
        if history.get('updated_at') and self._messages and self._messages[-1].get('role')=='assistant':
            try:
                completed_at=datetime.fromisoformat(str(history['updated_at']).replace('Z','+00:00')).astimezone().strftime('%Y-%m-%d %H:%M:%S')
                self._messages[-1]['completion_text']='完成回答 · '+completed_at
            except (TypeError,ValueError,OverflowError,OSError):
                pass
        self.update_continue605()
        self.set_home(not self._messages); self.output.clear(); self.render_conversation()
        self.output.verticalScrollBar().setValue(self.output.verticalScrollBar().maximum())
        label='离线内存' if getattr(self.client.api,'is_demo',False) else '云端已保存'
        self.detail.setText(f"{label} {history['turns']} 轮对话"+(' · 仅展示最近记录' if history.get('truncated') else ''))
        # The history request completes after the page/tab switch. Recompute the
        # primary highlight from the loaded session instead of leaving "新建任务"
        # selected from the previous route.
        self._sync_navigation_highlight()

    @Slot(str)
    def show_web_progress(self,text):
        live=self._live_chat683
        if live:
            live.progress=text
            if self.chat_visible683():self.statusBar().showMessage(text);self.detail.setText(text)

    def append_delta(self,text):
        live=self._live_chat683
        if not live:return
        live.append(text)
        if self.chat_visible683():
            self._pending_delta682.append(text)
            if not self.render_timer.isActive():self.render_timer.start()

    def finish_chat683(self,result=None,error=None):
        live=self._live_chat683
        if live is None:return
        visible=self.chat_visible683();self.render_timer.stop();self._pending_delta682.clear()
        live.finish(result,error);self._live_chat683=None
        if result is not None:
            if live.messages and live.messages[-1].get('role')=='assistant':
                latency=result.get('latency_ms')
                if isinstance(latency,(int,float)):
                    live.messages[-1]['completion_text']=f"完成回答 · {latency / 1000:.2f}s"
            request=result.get('request_id') if result.get('history_saved') else None
            if request:self._feedback683[live.sid]=request
            else:self._feedback683.pop(live.sid,None)
            self.workspace.end_stream(result)
            if result.get('history_saved') and live.sid in self.recent_state.sessions:
                self.recent_state.sessions[live.sid]['updated_at']=stamp()
            if result.get('complete') and getattr(self.client.api,'is_demo',False):label='离线演示 · 仅内存保存'
            elif result.get('complete'):label=f"已保存 · {result.get('usage',{}).get('total_tokens','?')} Token · {result.get('latency_ms',0)/1000:.2f}s"
            elif result.get('history_saved'):label={'length':'达到模型原生输出上限','interrupted':'生成连接中断','cancelled':'生成已中止'}.get(result.get('finish_reason'),'回答未完整结束')+' · 部分内容已保存'
            elif result.get('finish_reason')=='length':label='达到模型原生输出上限，未产生可保存的正文。'
            else:label='本轮未完整保存，请刷新历史确认。'
        else:
            self._feedback683.pop(live.sid,None);self.workspace.failed('stream');label='本轮状态未确认；请刷新历史，不会自动重发。'
        self._chat_detail683[live.sid]=label
        if self.session_id==live.sid:
            self._messages=live.messages;self._lake611_feedback_request=self._feedback683.get(live.sid)
            if visible:self.render_conversation();self.update_continue605();self.detail.setText(label)
            else:self._chat_render_dirty683=live.sid
        self.set_busy(False,'当前对话已结束' if result is not None else '对话连接中断，请查看原会话')
        self.repaint_recent()
        if visible and error:QMessageBox.warning(self,'Tongyu',error)
        elif error:self.statusBar().showMessage('后台对话状态未确认：'+error,10000)

    def send_message(self):
        text=self.input.toPlainText().strip(); sid=self.session_id
        if not self.logged_in or not text or self.busy or self._history683.pending:return
        if (getattr(self,'_chosen_expert',None) or getattr(self,'_composer_mode','chat')=='auto'
                or getattr(self,'_composer_skill',None) or getattr(self,'_composer_query',None)):
            self.submit_chosen_expert(text); return
        if getattr(self,'project_tools',None) and self.project_tools.start(text,self.execution_options607(),'Tongyu · 智能执行'):return
        if not sid:
            # Create the session once, then send once after a successful response.
            self._pending_message=text; self.new_session(); return
        workspace=getattr(self,'workspace',None)
        prepared=workspace.prepare(text) if workspace else (text,None)
        if prepared is None:return
        wire,context=prepared
        if workspace:workspace.begin_stream(context,sid)
        self.set_home(False);self.input.clear()
        self._live_chat683=LiveChat(sid,self.heading.text(),self._messages,wire,workspace.state() if workspace else None)
        self._messages=self._live_chat683.messages;self._lake611_feedback_request=None;self._pending_delta682.clear();self.output.begin_chat_stream(display_turns(self._messages));self.detail.setText('生成中…')
        self.continue605.hide();effort=self._effort605
        research_mode=self.project_tools.joint_requested609()
        self.submit('stream',lambda:stream_batched(self.client.api.stream,sid,wire,self.bus.delta.emit,self.bus.web_progress.emit,effort=effort,lake_plain=context is None and wire==text,**({'web_research':True} if research_mode else {})),'正在接收云端回答…')

    def submit_task(self):
        text = self.task_input.toPlainText().strip()
        if not text or self.busy:
            return
        if self.task_active or self.poll_inflight:
            QMessageBox.information(self, 'Tongyu', '请先等待或取消当前监控任务。'); return
        demo = getattr(self.client.api, 'is_demo', False)
        if self.task_team.currentIndex()<0 or self.task_skill.currentIndex()<0:
            QMessageBox.warning(self,'确认任务','所选专家团或技能不可用，请重新选择。');return
        target=self.task_team.currentText()
        team=self.task_team.currentData()
        if team in CUSTOMER670_IDS:
            self.submit_customer671(text,{'team_id':team},target,False);return
        prompt = '提交离线模拟任务？' if demo else '执行模式：'+target+'\n将调用云端模型；正式环境消耗 Qwen API 额度。继续？'
        if QMessageBox.question(self, '确认任务', prompt) != QMessageBox.StandardButton.Yes:
            return
        skill=self.task_skill.currentData(); query=self.task_library.text().strip() or None; team=self.task_team.currentData()
        if team in RESEARCH606 and (query or self.project_tools.feishu or getattr(self.workspace,'output_only',False)):
            QMessageBox.warning(self,'行业联合研究','请移除飞书/私人资料库检索，并将工作区切换为读取模式。');return
        exec_options=self.execution_options607()
        if getattr(self,'project_tools',None) and self.project_tools.start(text,{'skill_id':skill,'library_query':query,'team_id':team,**exec_options},target):return
        workspace=getattr(self,'workspace',None)
        prepared=workspace.prepare(text) if workspace else (text,None)
        if prepared is None:return
        wire,context=prepared
        if workspace:workspace.begin_job(context)
        self._pending_profile_name=target;self._pending_task_title=text;self._pending_task_source='task'
        self.task_subject.setText(target+' · '+text[:90])
        self.submit('task_submit', lambda: self.client.api.create_job(wire,skill_id=skill,library_query=query,team_id=team,**exec_options) if not demo else Workflow(self.client.api).submit(wire), '提交任务中…')

    def query_task(self):
        tid=self.task_id_input.text().strip()
        if not tid:return
        if getattr(self,'_live_chat683',None) or (getattr(self,'_history683',None) and self._history683.pending):self.browse_history683('task',tid);return
        if self.busy:return
        if getattr(self,'_auth_required681',False):
            self._auth_target681=tid;self.reauth_monitor681();return
        # Reopen the same live task without discarding its lease, worker or timer.
        if tid==self._monitor_id:
            self.task_id=tid;self._steps_snapshot=None;self._last_task_text=None;self._activity_signature674=None
            if self._monitor_snapshot:self.render_task(self._monitor_snapshot)
            else:
                self.task_subject.setText((self.recent_state.get('task',tid) or {}).get('title','协作任务'));self.task_summary.setText('正在获取最新状态');self.task_output.render('等待云端状态…');self.step_list.clear();self.step_detail.clear();self.project_tools.review_button.hide();self.project_tools.label.hide();self.workspace.task_button.hide()
            self.repaint_recent();self.task_timer.start();self.poll_task();return
        self.clarify660.clear();self.clarify660.hide();self.clarify_submit660.hide();self.pause660_btn.hide();self.resume660_btn.hide()
        self.trace_timer674.stop();self._activity_signature674=None
        self.task_id=tid;self._recent_pending_key=None;self._view_snapshot=None;self._last_task_text=None;self.task_subject.setText('正在读取任务');self._steps_snapshot=None;self.advanced_panel.hide()
        self.step_list.clear();self.step_detail.clear();self.task_output.render('正在读取云端任务…');self.task_summary.setText('正在读取任务');self.project_tools.label.hide();self.project_tools.review_button.hide();self.workspace.task_button.hide();self.repaint_recent()
        self.submit('task_status',lambda:Workflow(self.client.api).inspect(tid),'查询任务中…')

    def mark_auth_required681(self,tid,automatic=True):
        # A monitoring failure is never a task failure. Keep the ID and the
        # last known snapshot, and explicitly label that snapshot as stale.
        self.task_timer.stop();self._auth_target681=tid;self._auth_required681=True
        self.reauth681_btn.show()
        if self.task_id==tid:self.task_summary.setText('监控已断开 · 登录失效 · 以下为最后一次同步状态')
        self.statusBar().showMessage('Brain 登录已失效；云端任务未被取消，请恢复原账号登录。')
        run=self.project_tools.run
        if run and run.tid==tid:
            # An earlier local tool result may have been accepted despite the
            # auth error. Never automatically invoke that tool again.
            self._readonly_monitor681=tid;automatic=False
        if automatic and not self._auth_prompted681 and not self.busy and self.task_id==tid and self.task_tabs.currentIndex()==1 and self.work_pages.currentIndex()==0:
            self._auth_prompted681=True
            QTimer.singleShot(0,self.reauth_monitor681)

    def reauth_monitor681(self):
        if not (self.logged_in and not self.busy and not self._leaving and not self.poll_inflight and self._auth_required681):return
        tid=self._auth_target681 or self._monitor_id
        api=self.client.api;identity=getattr(api,'identity',None) or {}
        if not tid or not identity.get('account_id'):
            self.statusBar().showMessage('无法确认原账号，请手动登录并从历史任务打开。');return
        generation=self._task_generation;account=identity['account_id']
        password,ok=QInputDialog.getText(self,'恢复 Tongyu 任务监控','原账号 '+str(identity.get('username',''))+' 登录已失效。请输入该账号密码（不会重新提交任务）：',QLineEdit.EchoMode.Password)
        if not ok or not password:
            self.statusBar().showMessage('监控仍断开；点击「恢复登录并监控」可继续原任务。');return
        # Modal prompt may run a nested Qt loop. Re-check current account and
        # task generation before sending credentials to the existing Brain.
        if self.client.api is not api or generation!=self._task_generation or not self._auth_required681 or self._auth_target681!=tid:return
        self.submit('task_reauth681',lambda:(generation,tid,self.client.reauthenticate(password,account)), '正在重新验证原账号，不重复提交任务…')

    def poll_task(self):
        # A dedicated serial polling worker services tool requests even while the
        # foreground worker loads a different conversation or streams a chat.
        if not (self.logged_in and self.task_active and not self._leaving and not self.poll_inflight and self._monitor_id and not self._auth_required681):return
        tid=self._monitor_id;generation=self._task_generation;api=self.client.api;self.poll_inflight=True
        run=self.project_tools.run;readonly=self._readonly_monitor681==tid
        def job():
            try:
                result=run.tick() if run and run.tid==tid and not readonly else Workflow(api).inspect(tid)
                if result.get('task_id')!=tid or result.get('status') not in ACTIVE|TERMINAL|SUSPENDED:raise BrainError('任务状态或身份不一致。')
                error=None
            except (BrainError,ConnectionErrorSafe) as exc:result=None;error=str(exc)
            except Exception as exc:result=None;error='查询失败：'+type(exc).__name__
            self.bus.result.emit('task_poll',(generation,tid,result,error))
        self.poll_pool.submit(job)

    def cancel_task(self):
        tid=self.task_id_input.text().strip()
        if not tid or self.busy:return
        if QMessageBox.question(self,'确认取消','取消此云端任务？已经执行的飞书操作无法撤回。')!=QMessageBox.StandardButton.Yes:return
        if tid==self._monitor_id:self.project_tools.close_gate()
        self.submit('task_cancel',lambda:Workflow(self.client.api).cancel(tid),'正在取消任务…')

    def retry_research607(self):
        task=getattr(self,'_view_snapshot',None)
        if self.busy or self.task_active or self.poll_inflight or not research_retryable607(task):return
        if QMessageBox.question(self,'续跑石化研究','创建新的只读研究任务？保留旧任务，复用无误的研究检查点，失败部分使用当前模型与设置重试。旧 RC6 无完整检查点时重新检索。')!=QMessageBox.StandardButton.Yes:return
        tid=task['task_id'];options=self.execution_options607()
        self._pending_profile_name=self._task_profile_names.get(tid,'石化研究续跑');self._pending_task_title=task.get('instruction','研究续跑');self._pending_task_source='task'
        self.workspace.begin_job(None)
        self.submit('task_submit',lambda:self.client.api.retry_research(tid,**options),'正在恢复研究任务…')

    def recent_tasks(self):
        self.submit('task_recent',lambda:Workflow(self.client.api).recent(),'获取任务列表…')

    def choose_recent_task(self, tasks):
        """Show recent tasks as a single-select list without exposing IDs."""
        dialog=prepare_form_dialog(QDialog(self));dialog.setWindowTitle('历史任务');dialog.setMinimumSize(620,360);dialog.setMaximumHeight(520);dialog.resize(620,460)
        layout=QVBoxLayout(dialog);layout.setContentsMargins(20,18,20,16);layout.setSpacing(12)
        search=FormLineEdit();search.setPlaceholderText('搜索历史任务');search.setClearButtonEnabled(True);layout.addWidget(search)
        task_list=SelectableItemList('radio');task_list.setObjectName('historyTaskList');layout.addWidget(task_list,1)
        entries=[]
        status_roles={'queued':'info','planning':'info','running':'primary','succeeded':'success','failed':'danger','cancelled':'danger','interrupted':'warning','incomplete':'warning','awaiting_input':'warning','paused':'warning','blocked':'warning'}
        for task in tasks:
            item=task_list.add_selectable_item(
                str(task.get('title') or '协作任务'),
                task,
                tag_text=LABELS.get(task.get('status'),str(task.get('status') or '未知状态')),
                tag_object_name='historyTaskStatusTag',
                tag_role=status_roles.get(task.get('status'),'info'),
                contents_margins=(10,10,10,10),
                item_height=56,
            )
            entries.append((item,task))
        if task_list.count():task_list.setCurrentRow(0)
        buttons=QHBoxLayout();buttons.addStretch(1);cancel=QPushButton('取消');ok=QPushButton('确定');set_button_role(cancel,'secondary');set_button_role(ok,'primary');cancel.clicked.connect(dialog.reject);ok.clicked.connect(dialog.accept);buttons.addWidget(cancel);buttons.addWidget(ok);layout.addLayout(buttons)
        ok.setEnabled(bool(task_list.currentItem()))
        task_list.currentItemChanged.connect(lambda current,_previous:ok.setEnabled(current is not None))
        def filter_tasks(text):
            needle=text.strip().casefold()
            visible=[]
            for item,task in entries:
                matched=not needle or needle in str(task.get('title') or '协作任务').casefold()
                item.setHidden(not matched)
                if matched:visible.append(item)
            if visible:
                current=task_list.currentItem()
                if current is None or current.isHidden():task_list.setCurrentItem(visible[0])
            else:
                task_list.clearSelection();ok.setEnabled(False)
        search.textChanged.connect(filter_tasks)
        if dialog.exec()!=QDialog.DialogCode.Accepted or task_list.currentItem() is None:return None
        return task_list.currentItem().data(Qt.ItemDataRole.UserRole)

    def toggle_experts660(self):
        visible=not self.details660.isVisible(); self.details_host660.setVisible(visible); self.details660.setVisible(visible); self.panel_reopen_btn.setVisible(not visible)
        self.panel660_btn.setIcon(line_icon('collapse' if visible else 'expand',size=17)); self.panel660_btn.setToolTip('收起协作步骤' if visible else '展开协作步骤')
        self.panel_reopen_btn.setIcon(line_icon('expand',size=17)); self.panel_reopen_btn.setToolTip('展开协作步骤')
        if visible:
            self.details_host660.setMinimumWidth(265); self.details_host660.setMaximumWidth(16777215); self.split660.setSizes([730,330]); self._activity_signature674=None; self.refresh_activity608()
        else:
            self.details_host660.setMinimumWidth(0); self.details_host660.setMaximumWidth(0); self.split660.setSizes([self.split660.width(),0]); self.trace_timer674.stop()

    def show_advanced_task_dialog(self):
        dialog=prepare_form_dialog(QDialog(self)); dialog.setObjectName('advancedTaskDialog'); dialog.setWindowTitle('高级任务设置'); dialog.setMinimumWidth(620)
        layout=QVBoxLayout(dialog); layout.setContentsMargins(18,16,18,16); layout.setSpacing(10)
        self.advanced_panel.setParent(dialog); self.advanced_panel.show(); layout.addWidget(self.advanced_panel)
        dialog.exec()
        self.advanced_panel.setParent(None); self.advanced_panel.hide()

    def manage_context660(self):
        if self.busy:return
        if not self.session_id or getattr(self.client.api,'is_demo',False):
            QMessageBox.information(self,'上下文管理','请先创建或打开正式云端会话。');return
        sid=self.session_id;api=self.client.api
        self.submit('context660_load',lambda:(sid,api.context660(sid),api.memories660()),'正在读取上下文设置…')

    def inspect_task_context660(self):
        tid=self.task_id
        if not tid or self.busy or getattr(self.client.api,'is_demo',False):return
        self.submit('task_context660',lambda:self.client.api.task_context660(tid),'正在读取协作工作记忆…')

    def pause_task660(self):
        task=getattr(self,'_view_snapshot',None)
        if not task or self.busy or not (task.get('recovery660') or {}).get('can_pause'):return
        tid=task['task_id']
        self.submit('task_pause660',lambda:self.client.api.pause660(tid),'正在暂停任务…')

    def resume_task660(self):
        task=getattr(self,'_view_snapshot',None)
        if not task or self.busy or self.task_active or self.poll_inflight:return
        recovery=task.get('recovery660') or {}
        if not recovery.get('can_resume'):return
        answer=self.clarify660.toPlainText().strip() if recovery.get('requires_answer') else None
        if recovery.get('requires_answer') and not answer:
            QMessageBox.information(self,'补充信息','请输入需要补充的内容。');return
        tid=task['task_id'];api=self.client.api
        self.submit('task_resume660',lambda:api.resume660(tid,answer),'正在恢复同一任务…')

    def render_task(self, task, update_id=True):
        old=getattr(self,'_view_snapshot',None)
        self.task_id=task['task_id']
        if update_id and self.task_id_input.text()!=self.task_id:self.task_id_input.setText(self.task_id)
        status=task['status'];self._activity_task608=task
        if getattr(self,'step_list',None) is not None:self.update_step_list(task)
        display=live_result(task)
        if display!=self._last_task_text:
            self._last_task_text=display;self.task_output.render(display)
        self._view_snapshot=task
        recovery=task.get('recovery660') or {}
        waiting=status=='awaiting_input' and recovery.get('can_resume',False)
        if old and old.get('task_id')!=self.task_id:self.clarify660.clear()
        self.clarify660.setVisible(waiting);self.clarify_submit660.setVisible(waiting)
        self.pause660_btn.setVisible(bool(recovery.get('can_pause')))
        self.resume660_btn.setVisible(bool(recovery.get('can_resume') and not waiting))
        self.retry607_btn.setVisible(research_retryable607(task) and not recovery.get('can_resume'))
        self.task_cancel.setVisible(status in ACTIVE|SUSPENDED)
        self.report_export606.setText('导出 .md / .xlsx' if (recovery.get('kind')=='customer670' or '# 企业对接价值研判报告' in (task.get('result') or '')) else '导出结果 .md')
        self.report_export606.setEnabled(bool(task.get('result')) and status in TERMINAL)
        self.workspace.task_update(task,visible=True);self.project_tools.task_update(task,visible=True)
        self.repaint_recent()

    def export_report606(self):
        task=getattr(self,'_view_snapshot',None)
        if not task or task.get('task_id')!=self.task_id or task.get('status') not in TERMINAL or not isinstance(task.get('result'),str) or not task['result']:
            QMessageBox.information(self,'导出报告','当前任务没有可导出的最终结果。');return
        default='Tongyu_report_'+self.task_id[:8]+'.md'
        customer='# 企业对接价值研判报告' in task['result']
        path,kind=QFileDialog.getSaveFileName(self,'导出当前任务结果',default,'Markdown (*.md);;Excel 研判表 (*.xlsx)' if customer else 'Markdown (*.md)')
        if not path:return
        try:
            if customer and (kind.startswith('Excel') or Path(path).suffix.lower()=='.xlsx'):
                from .customer671 import report_xlsx
                if Path(path).suffix.lower()!='.xlsx':path=str(Path(path).with_suffix('.xlsx'))
                report_xlsx(task['result'],path)
            else:Path(path).write_text(task['result'],encoding='utf-8')
            self.statusBar().showMessage('任务结果已导出：'+path,5000)
        except ImportError:QMessageBox.warning(self,'导出失败','缺少 Excel 解析依赖，请运行 install_workspace.bat。')
        except (OSError,ValueError) as exc:QMessageBox.warning(self,'导出失败',str(exc))

    def remember_task(self,task):
        tid=task['task_id'];self.recent_state.upsert_task(task)
        if tid==self._monitor_id:
            self._monitor_snapshot=task
            if task['status'] not in ACTIVE:
                self.task_active=False;self._monitor_id=None;self.task_timer.stop()
            self.workspace.task_update(task,visible=False);self.project_tools.task_update(task,visible=False)
        self.repaint_recent()

    def inspect_task_result(self,task):
        tid=task['task_id'];status=task['status']
        if status in ACTIVE and not self._monitor_id and not self.poll_inflight:
            self._monitor_id=tid;self._task_generation+=1;self.task_active=True;self.task_timer.start()
        elif not self._monitor_id and not self.poll_inflight and status not in ACTIVE:self.task_active=False
        self.remember_task(task);self.render_task(task)


    def update_step_list(self, task):
        steps=task.get('steps',[]); status=task['status']
        total=len(steps); done=sum(s.get('status')=='succeeded' for s in steps); processed=sum(s.get('status') in TERMINAL or s.get('status')=='blocked' for s in steps)
        subject=task.get('instruction')
        if subject:
            profile_name=self._task_profile_names.get(task['task_id'])
            self.task_subject.setText((profile_name+' · ' if profile_name else '')+' '.join(display_instruction(subject).split())[:120])
        summary=LABELS.get(status,status)
        if status=='incomplete' and '# 企业对接价值研判报告' in (task.get('result') or ''):summary='历史报告已交付 · 可补充研究'
        elif status=='failed' and task.get('result'):summary='有执行异常 · 已保留成果'
        running=sum(s.get('status')=='running' for s in steps)
        cfg=task.get('execution_options') or {};cap=cfg.get('max_parallel_agents')
        suffix=f'  ·  并行节点 {running}/{cap}' if isinstance(cap,int) else ''
        self.task_summary.setText(('监控已断开 · 最后一次同步：' if self._auth_required681 else '')+(f'{summary}  ·  {processed}/{total} 步已处理（{done} 步通过）' if total else summary)+suffix)
        signature=(task['task_id'],tuple((s.get('id'),s.get('agent_id'),s.get('status'),s.get('error')) for s in steps))
        if self._steps_snapshot==signature:
            self.refresh_activity608();return
        self._steps_snapshot=signature
        previous=self.step_list.currentItem(); old=previous.data(Qt.ItemDataRole.UserRole)['id'] if previous else None
        self.step_list.blockSignals(True); self.step_list.clear(); target=None
        icons={'succeeded':'✓','running':'●','failed':'!','queued':'○','cancelled':'–','blocked':'–','incomplete':'◐','interrupted':'–','awaiting_input':'?','paused':'Ⅱ'}
        labels={'succeeded':'已完成','running':'执行中','failed':'执行失败','queued':'等待执行','cancelled':'已取消','interrupted':'已中断','blocked':'上游阻塞（未执行）','incomplete':'历史部分成果','awaiting_input':'等待补充','paused':'已暂停'}
        for step in steps:
            name=self._agent_names.get(step['agent_id'],step['agent_id']); state=step['status']
            item=QListWidgetItem(f"{icons.get(state,'○')}  {name}  ·  {labels.get(state,state)}")
            item.setData(Qt.ItemDataRole.UserRole,{'id':step['id']});item.setToolTip(name+' · '+labels.get(state,state)+('\n'+str(step['error']) if step.get('error') else '')); self.step_list.addItem(item)
            if step['id']==old:target=item
        if target is None and self.step_list.count():target=self.step_list.item(0)
        if target:self.step_list.setCurrentItem(target)
        self.step_list.blockSignals(False); self.show_step_detail(target,None)

    def select_activity_step608(self,item):
        if item is None:return
        self.activity_all608.setChecked(False)
        self.show_step_detail(item,None)

    def refresh_activity608(self,*args):
        self.show_step_detail(self.step_list.currentItem(),None)

    def activity_visibility674(self,*args):
        if not hasattr(self,'step_detail'):return
        if self.work_pages.currentIndex()==0 and self.task_tabs.currentIndex()==1:
            QTimer.singleShot(0,self.refresh_visible_task682)
            self._activity_signature674=None;self.refresh_activity608()
        else:self.trace_timer674.stop()

    def refresh_visible_task682(self):
        # Navigation may first reveal the task tab, then set another history ID.
        # Never synchronously render the previous live task during that switch.
        if self.busy or self.work_pages.currentIndex()!=0 or self.task_tabs.currentIndex()!=1:return
        snapshot=getattr(self,'_monitor_snapshot',None)
        if snapshot and snapshot.get('task_id')==self.task_id and snapshot is not self._view_snapshot:self.render_task(snapshot,update_id=False)

    def show_step_detail(self,current,previous):
        # Several Qt signals can fire for a single selection/poll. Coalesce
        # them into one small paint, and do no trace work for hidden panels.
        if not hasattr(self,'trace_timer674'):return
        if not self.step_detail.isVisible():return
        if not self.trace_timer674.isActive():self.trace_timer674.start()

    def paint_activity674(self):
        if not self.step_detail.isVisible():return
        task=getattr(self,'_activity_task608',None)
        if not task or task.get('task_id')!=self.task_id:
            self._activity_signature674=None;self.step_detail.clear();return
        item=self.step_list.currentItem();sid=item.data(Qt.ItemDataRole.UserRole).get('id') if item else None
        step=next((s for s in task.get('steps',[]) if s.get('id')==sid),None)
        mode=('all','run','think','output')[max(0,self.activity_tabs608.currentIndex())]
        all_agents=self.activity_all608.isChecked() or step is None
        follow=self.activity_follow608.isChecked()
        signature=view_signature(task,sid,mode,all_agents,follow)
        if signature==self._activity_signature674:return
        content,shown,older=live_activity(task,step,mode,all_agents,self._agent_names)
        self._activity_signature674=signature
        self.step_detail.render(content,follow=follow)
        activity=task.get('activity608') or {};events=activity.get('items',[])
        active=sum(s.get('status')=='running' for s in task.get('steps',[]))
        state='执行中' if task.get('status') in ACTIVE else '历史轨迹'
        suffix=' · 较早记录可导出' if older else ''
        if activity.get('has_more'):suffix+=' · 正在续读'
        self.activity_hint608.setText(f'{state} · {active} 位运行中 · 预览 {shown} / 缓存 {len(events)} 条事件'+suffix)

    def export_trace674(self):
        if self._trace_exporting674 or not self.logged_in or not self.task_id:return
        api=self.client.api
        if not hasattr(api,'export_activity674'):
            self.statusBar().showMessage('当前离线或旧版 Brain 不支持完整轨迹导出。');return
        tid=self.task_id
        path,_=QFileDialog.getSaveFileName(self,'导出完整云端执行轨迹','Tongyu_trace_'+tid[:8]+'.jsonl','JSON Lines (*.jsonl)')
        if not path:return
        self._trace_exporting674=True;self.trace_export674.setEnabled(False)
        self.statusBar().showMessage('后台导出完整轨迹，协作任务继续运行…')
        def job():
            try:
                count=api.export_activity674(tid,path)
                self.bus.result.emit('trace_export674',(count,path))
            except (BrainError,ConnectionErrorSafe,OSError,ValueError) as e:self.bus.failure.emit('trace_export674',str(e))
            except Exception as e:self.bus.failure.emit('trace_export674','轨迹导出失败：'+type(e).__name__)
        self.trace_export_pool.submit(job)

    def read_local(self):
        path, _ = QFileDialog.getOpenFileName(self, '选择用于联调的文本文件', '', 'Text (*.txt *.md *.csv *.json *.log *.py *.yaml *.yml *.xml *.ini *.toml)')
        if not path:
            return
        demo = getattr(self.client.api, 'is_demo', False)
        prompt = ('离线演示，只读取本地文件：' if demo else '确认将以下文件的文本内容返回给你当前账号的云端 Brain？请勿选择密钥或敏感文件：')
        if QMessageBox.question(self, '授权读取', prompt + '\n' + path) != QMessageBox.StandardButton.Yes:
            return
        self.local_output.setPlainText('正在执行单次读取联调…')
        self.submit('local_read', lambda: run_device_check(self.client.api, path), '本地工具联调中…')

    def clear_chat(self):
        self.cancel_history683();self._live_chat683=None;self._chat_render_dirty683=None;self._chat_detail683.clear();self._feedback683.clear()
        self._activity_signature674=None;self.trace_timer674.stop();self._poll_failures674=0;self.task_timer.setInterval(2000)
        self._auth_required681=False;self._auth_target681=None;self._auth_prompted681=False;self._readonly_monitor681=None;self.reauth681_btn.hide()
        self._activity_task608=None;self.task_timer.stop(); self._leaving=False;self.task_active=False; self.task_id=None; self._monitor_id=None;self._monitor_snapshot=None;self._view_snapshot=None;self.recent_state.clear();self._recent_signature=None;self._pending_task_title=None;self._pending_task_source=None;self._task_generation+=1; self._last_task_text=None
        self.render_timer.stop(); self._messages=[]; self._pending_message=None; self._agent_names={}
        self._levels605=[];self._effort605=None;self.update_thinking605();self.continue605.hide()
        self.task_id_input.clear(); self.task_input.clear(); self.task_output.clear(); self.local_output.setPlainText('暂无数据')
        self._steps_snapshot=None; self._task_profile_names={}; self._pending_profile_name=None; self.step_list.clear(); self.step_detail.clear(); self.task_subject.setText('等待任务提交'); self.task_summary.setText('尚未选择任务')
        self.logged_in = False; self.session_id = None; self._recent_pending_key = None
        if getattr(self,'project_tools',None):self.project_tools.reset()
        if getattr(self,'workspace',None):self.workspace.reset()
        self.reset_features()
        self.sessions.blockSignals(True); self.sessions.clear(); self.sessions.blockSignals(False)
        self.output.clear(); self.set_home(True); self.input.clear(); self.identity.clear(); self.profile.setText('未登录'); self._model_name_full='模型未选择'; self.model_label.setText("模型未选择"); self.heading.setText('请选择或新建会话'); self.detail.setText('云端会话历史')
        self.pages.setCurrentWidget(self.login_page)

    def disconnect(self):
        if self._history683.pending:return
        if not self.project_tools.can_leave() or self.poll_inflight:return
        self._leaving=True;self.task_timer.stop();self.project_tools.close_gate()
        self.submit('disconnect', self.client.disconnect, '正在断开…')

    def logout(self):
        if self._history683.pending:return
        if not self.project_tools.can_leave() or self.poll_inflight:return
        self._leaving=True;self.task_timer.stop();self.project_tools.close_gate()
        self.submit('logout', self.client.logout, '正在退出…')

    @Slot(str, object)
    def on_result(self, name, result):
        if name=='history_read683':self.apply_history683(result);return
        if name=='stream':self.finish_chat683(result);return
        if name=='trace_export674':
            self._trace_exporting674=False;self.trace_export674.setEnabled(True)
            count,path=result;self.statusBar().showMessage(f'已导出 {count} 条云端事件：{path}',10000);return
        if name=='task_poll':
            self.poll_inflight=False
            generation,tid,task,error=result
            if not self.logged_in or generation!=self._task_generation or tid!=self._monitor_id:return
            if error:
                self._poll_failures674+=1
                # A failed monitoring request is not a failed Brain task.
                # Authorization/resource errors need user action; transient
                # transport and rate-limit errors recover automatically.
                if 'HTTP 401' in error:
                    self.mark_auth_required681(tid);return
                if 'HTTP 403' in error or 'HTTP 404' in error:
                    self.task_timer.stop()
                    if self.task_id==tid:self.task_summary.setText('监控不可用 · 无权限或任务不存在 · 状态未确认')
                    self.statusBar().showMessage(error+'；请核实账号或打开历史任务。');return
                delay=min(20000,2000*2**min(self._poll_failures674,4));self.task_timer.setInterval(delay)
                self.statusBar().showMessage(error+f'；{delay//1000} 秒后自动恢复监控，不重复提交。');return
            if getattr(self,'_poll_failures674',0):
                self._poll_failures674=0;self.task_timer.setInterval(2000);self.statusBar().showMessage('任务监控已恢复',3000)
            self.remember_task(task)
            if self.task_id==tid and self.work_pages.currentIndex()==0 and self.task_tabs.currentIndex()==1:self.render_task(task,update_id=False)
            return
        self.set_busy(False, '就绪')
        if name=='task_reauth681':
            generation,tid,auth=result
            if not self.logged_in or generation!=self._task_generation or tid!=self._auth_target681:return
            self._auth_required681=False;self._auth_target681=None;self._auth_prompted681=False;self.reauth681_btn.hide()
            self._poll_failures674=0;self.task_timer.setInterval(2000)
            if self._monitor_id and self.task_active:self.task_timer.start();self.poll_task()
            if tid!=self._monitor_id:
                self.task_id_input.setText(tid);self.query_task()
            self.statusBar().showMessage(('原账号已验证，正在读取原任务。' if self._readonly_monitor681!=tid else '原账号已验证；本地工具暂停自动执行，仅恢复状态监控，请核实工具结果。')+auth.get('warning',''),10000)
            return
        if name=='customer671_extract':
            self.customer671_ready(result);return
        if name=='context660_load':
            sid,data,memories=result
            if sid!=self.session_id:return
            values=open_context(self,sid,data,memories)
            if values is not None:
                cfg,pending=values;api=self.client.api
                def save_context():
                    for action,value in pending:api.memory660(action,value)
                    return api.save_context660(sid,cfg)
                self.submit('context660_saved',save_context,'正在保存上下文设置…')
            return
        if name=='context660_saved':
            self.statusBar().showMessage('上下文设置已保存，下一轮对话生效。');return
        if name=='task_context660':open_task_context(self,result);return
        if name in ('task_resume660','task_pause660'):
            tid=result['task_id'];self.clarify660.clear();self._last_task_text=None
            if name=='task_resume660':
                self.clarify660.hide();self.clarify_submit660.hide();self.resume660_btn.hide()
                self.task_output.render('正在恢复任务…')
                self._monitor_id=tid;self._task_generation+=1;self.task_active=True;self._monitor_snapshot=None;self.task_timer.start();self.poll_task()
            else:
                self._monitor_id=None;self._task_generation+=1;self.task_active=False;self.task_timer.stop();self.task_id_input.setText(tid);self.query_task()
            return
        if name in ('rc2_models','rc2_models_manage'):
            self.show_model_menu600(result,name=='rc2_models_manage');return
        if name=='rc2_model_selected':self.display_model600(result);return
        if name=='rc2_model_probe':QMessageBox.information(self,'模型测试',str(result.get('model',''))+'：'+('通过' if result.get('ok') else '未通过'));return
        if name=='lake611_status':self.show_lake611(result);return
        if name=='lake611_saved':
            QMessageBox.information(self,'数据湖','请求已保存。后台同步与读回验证请以管理中心状态为准。');self.open_lake611();return
        if name=='rc2_admin_read':self.open_model_config600(result);return
        if name=='rc2_admin_saved':QMessageBox.information(self,'模型管理','个人模型配置已保存并生效，无需重启 Brain。');self.refresh_model600();return
        if name == 'feishu_check':
            self.project_tools.connected(result);return
        if name == 'composer_catalog':
            category=self._composer_pending_category; self._composer_pending_category=None
            if self.logged_in:
                self.cache_composer_catalog(*result); self.show_composer_popup(category)
            return
        if name == 'features':
            self.render_features(result); return
        if name == 'import609':
            self.open_library();self.show_personal_library();QMessageBox.information(self,'导入成功',str(result)+' 已保存至当前账号资料库。');return
        if name == 'note_view':
            self.show_new_note_dialog('编辑资料'); self.note_title.setText(result['title']); self.note_content.setPlainText(result['content']); return
        if name == 'export':
            QMessageBox.information(self,'数据导出',f'已保存 {result} 条 JSONL 记录。请妥善保管个人数据。'); return
        if name == 'login':
            self._lake611_feedback_request=None
            self.logged_in = True
            self.work_pages.setCurrentIndex(0); self.task_tabs.setCurrentIndex(0)
            username=result['identity']['username']; self.identity.setText(username + '  ·  ' + result['health']['model']); self.profile.setText(username); self._model_name_full=result['health'].get('model','模型未选择'); self.model_label.setText(self._model_name_full)
            self.pages.setCurrentWidget(self.chat_page);self.recent_state.clear();self.recent_state.set_tasks(result.get('tasks') or []);self.set_sessions(result['items']); self.start_draft()
            if getattr(self,'workspace',None):self.workspace.login(result['identity'])
            QTimer.singleShot(0,self.refresh_model600)
            self.statusBar().showMessage(result.get('history_warning') or result['warning'] or ('已连接 · 旧版 Brain 仅支持原有对话与任务，扩展功能需 V0.5.0' if result['health']['version']=='0.3.0' else '已连接'))
        elif name == 'history':
            self.render_history(result); self.send.setEnabled(True)
            if getattr(self,'workspace',None):self.workspace.restore_history(result['session_id'])
        elif name == 'refresh':
            items,history=result[:2]
            if len(result)>2:
                tasks=result[2];active=self.recent_state.get('task',self._monitor_id)
                self.recent_state.set_tasks(tasks)
                if active and self._monitor_id not in self.recent_state.tasks:self.recent_state.upsert_task(active)
            self.set_sessions(items, history['session_id'] if history else None)
            if len(result)>3 and result[3]:self.start_draft();self.statusBar().showMessage('该会话已不存在。')
            if history:
                self.render_history(history); self.send.setEnabled(True)
                if self._pending_message is not None:
                    text=self._pending_message; self._pending_message=None; self.input.setPlainText(text); self.send_message()
        elif name == 'task_submit':
            self.clear_navigation(); self.work_pages.setCurrentIndex(0); self.task_tabs.setCurrentIndex(1)
            self._task_generation+=1; self._last_task_text=None
            self.task_id=result;self._monitor_id=result;self._monitor_snapshot=None;self._view_snapshot=None;self.task_id_input.setText(result);self.task_active=True
            self.recent_state.upsert_task({'id':result,'status':'queued'},source=self._pending_task_source,title=self._pending_task_title)
            self._pending_task_title=None;self._pending_task_source=None;self.repaint_recent()
            if getattr(self,'workspace',None):self.workspace.job_created(result)
            if self._pending_profile_name:self._task_profile_names[result]=self._pending_profile_name
            self._pending_profile_name=None
            self._steps_snapshot=None;self.step_list.clear();self.step_detail.clear();self.task_summary.setText('已提交 · 等待规划');self.project_tools.review_button.hide();self.project_tools.label.hide();self.workspace.task_button.hide()
            self.advanced_panel.hide();self.retry607_btn.hide()
            self.task_output.render('## 已提交任务\n任务 ID：`'+result+'`\n\n等待云端状态（不会自动重复提交）')
            self.task_timer.start();self.poll_task()
        elif name == 'task_status':
            self.inspect_task_result(result)
        elif name == 'task_cancel':
            tid=result['task_id'];self.recent_state.upsert_task(result);self.repaint_recent()
            if tid==self._monitor_id:
                # Do not dispose the local run while a tool worker is in flight.
                self.task_timer.start();self.poll_task()
            elif self.task_id==tid:self.task_id_input.setText(tid);self.query_task()
            self.statusBar().showMessage('取消请求返回：'+result['status']+'；正在核验最终状态。')
        elif name=='history_delete':
            kind,rid,_=result;selected=self.recent_selection();self.recent_state.remove(kind,rid)
            if kind=='task':
                self.project_tools.completed.pop(rid,None);self.project_tools.progress.pop(rid,None);self.workspace.jobs.pop(rid,None);self.workspace.results.pop(rid,None);self._task_profile_names.pop(rid,None)
            warning=''
            if self.workspace.store:
                try:self.workspace.store.unbind(kind,rid);self.workspace.refresh_tree()
                except (BrainError,OSError):warning='；云端已删除，本地分组关联清理失败。'
            if kind=='session':
                self._feedback683.pop(rid,None);self._chat_detail683.pop(rid,None);self.workspace.chat_results683.pop(rid,None)
                if self.session_id==rid:self.start_draft()
            if kind=='task' and self.task_id==rid:
                self.retry607_btn.hide();self.task_id=None;self._view_snapshot=None;self._last_task_text=None;self._steps_snapshot=None;self.clarify660.clear();self.clarify660.hide();self.clarify_submit660.hide();self.pause660_btn.hide();self.resume660_btn.hide();self.task_id_input.clear();self.task_subject.setText('等待任务提交');self.task_summary.setText('尚未选择任务');self.task_output.clear();self.step_list.clear();self.step_detail.clear();self.project_tools.label.hide();self.project_tools.review_button.hide();self.workspace.task_button.hide()
                if selected==('task',rid):self.return_chat()
            self.repaint_recent();self.statusBar().showMessage('已删除记录'+warning)
        elif name == 'task_recent':
            if not result:QMessageBox.information(self,'历史任务','暂无任务。')
            else:
                choice=self.choose_recent_task(result)
                if choice:self.task_id_input.setText(choice['id']); self.query_task()
        elif name == 'local_read':
            title = '离线本地读取成功（未上传）' if result['mode'] == 'demo' else '真实 HTTP / WebSocket / 本地文件往返成功'
            self.local_output.setPlainText(title + '\n' + (result.get('warning') or '') + '\n\n' + result['output'])
        elif name in ('disconnect', 'logout'):
            self.clear_chat()
            if name == 'logout':
                self.remember.setChecked(False)
            self.statusBar().showMessage(result or '已断开')

    @Slot(str, str)
    def on_failure(self, name, message):
        if name=='stream':self.finish_chat683(error=message);return
        if name=='trace_export674':
            self._trace_exporting674=False;self.trace_export674.setEnabled(True);self.statusBar().showMessage(message,10000);return
        self.set_busy(False, message)
        if name=='task_reauth681':
            self._auth_required681=True;self.reauth681_btn.show()
            self.statusBar().showMessage('原账号验证未成功；监控未恢复，未重复提交。'+message,10000);return
        if name=='task_status' and 'HTTP 401' in message and self.task_id:
            self.mark_auth_required681(self.task_id);return
        if name in ('logout','disconnect'):
            self._leaving=False
            if self.logged_in and self.client.api and self._monitor_id:self.task_timer.start()
        if getattr(self,'workspace',None):self.workspace.failed(name)
        if getattr(self,'project_tools',None):self.project_tools.failed(name)
        if name=='feishu_check' and self.project_tools.auth_failed():
            self.statusBar().showMessage('已取消飞书连接。');return
        if name == 'history':
            self.session_id = None; self.send.setEnabled(False)
        if name=='refresh':self._pending_message=None
        if name=='composer_catalog':self._composer_pending_category=None
        if name.startswith('task_'):
            self._last_task_text=None
            if name=='task_submit':
                self.task_active=True;self._pending_profile_name=None;self._pending_task_title=None;self._pending_task_source=None
            if name in ('task_submit','task_status'):self.task_summary.setText('状态未确认');self.task_output.render('状态未确认：'+message+'。请查询最近任务，不要重复提交。')
        if name == 'local_read':
            self.local_output.setPlainText(message)
        if name == 'login':
            self.clear_chat()
        QMessageBox.warning(self, 'Tongyu', message)

    def closeEvent(self, event):
        if not self.project_tools.can_leave():event.ignore();return
        if self.busy or self.poll_inflight or self._trace_exporting674 or self._history683.pending:
            self.statusBar().showMessage('当前请求或轨迹导出尚未结束。请在返回结果后关闭。')
            event.ignore(); return
        if self._composer_popup is not None:self._composer_popup.close()
        if self.workspace.popup is not None:self.workspace.popup.close()
        self._leaving=True;self.task_timer.stop();self.project_tools.close_gate()
        self.client.disconnect()
        self.pool.shutdown(wait=False, cancel_futures=True);self.poll_pool.shutdown(wait=False,cancel_futures=True);self.trace_export_pool.shutdown(wait=False,cancel_futures=True);self.history_pool683.shutdown(wait=False,cancel_futures=True)
        shutdown_math_renderer()
        event.accept()


def main():
    if sys.platform == 'win32':
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('Tongyu.Desktop')
    app = QApplication(sys.argv)
    app.setApplicationName('Tongyu Desktop')
    app.setWindowIcon(QIcon(str(Path(__file__).resolve().parent / 'ui' / 'assets' / 'tongyu.ico')))
    app.setStyle('Fusion')
    QDir.setSearchPaths('tongyuicons', stylesheet_search_path())
    app.setStyleSheet(STYLE + CHAT_STYLE)
    window = Window(); window.show()
    QTimer.singleShot(0,window.recover_window)
    return app.exec()
