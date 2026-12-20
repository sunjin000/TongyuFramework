import ast
from copy import deepcopy
from datetime import datetime, timedelta
import importlib.util
import os
from pathlib import Path
import unittest
from unittest.mock import patch

from tongyu_desktop.presentation618 import display_turns, recent_date, safe_markdown, READING_WIDTH, SIDEBAR_WIDTH

ROOT = Path(__file__).resolve().parents[1]


class PresentationTests(unittest.TestCase):
    def test_display_projection_preserves_original(self):
        messages = [{'role':'user','content':'PPO: $r_t$\n\n[Tongyu local workspace]\nPrivate document text\n[/Tongyu local workspace]'},
                    {'role':'assistant','content':'## PPO\n\n$$x^2$$','finish_reason':'length'}]
        original = deepcopy(messages)
        turns = display_turns(messages)
        self.assertEqual(messages, original)
        self.assertIsInstance(turns, tuple)
        self.assertIn('PPO: $r_t$', turns[0][1])
        self.assertNotIn('Private document text', turns[0][1])
        self.assertIn('已发送本次授权的工作区文本', turns[0][1])
        self.assertIn('$$x^2$$', turns[1][1])
        self.assertIn('可继续生成', turns[1][1])

    def test_empty_stream_and_role_projection(self):
        self.assertEqual(display_turns([]), ())
        self.assertEqual(display_turns([{'role':'user','content':'test'},{'role':'assistant','content':''}]), (('user','test'),('assistant','')))

    def test_date_format_uses_local_clock(self):
        now = datetime.now().astimezone().replace(hour=12,minute=0,second=0,microsecond=0)
        self.assertEqual(recent_date(now.isoformat(), now), '12:00')
        self.assertEqual(recent_date((now-timedelta(days=1)).isoformat(), now), '昨天')
        other = now.replace(year=now.year-1,month=3,day=4)
        self.assertEqual(recent_date(other.isoformat(), now), f'{other.year%100:02d}/03/04')
        self.assertEqual(recent_date('invalid date', now), '')
        self.assertEqual(recent_date(None, now), '')

    def test_image_omission_preserves_math(self):
        self.assertEqual(safe_markdown('$$x^2$$\n![x](https://example.invalid/a.png)'), '$$x^2$$\n[图片引用已省略]')

    def test_style_scoped_and_handlers_retained(self):
        s=(ROOT/'tongyu_desktop'/'app.py').read_text(encoding='utf-8')
        ast.parse(s)
        self.assertIn('self.output.render_chat(display_turns(self._messages),follow=True)',s)
        self.assertIn('self.output.setMaximumWidth(READING_WIDTH)',s)
        self.assertIn('composer_group.setMaximumWidth(READING_WIDTH)',s)
        self.assertIn('self.sessions.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)',s)
        self.assertIn('self.sessions.customContextMenuRequested.connect(self.recent_menu)',s)
        self.assertIn('self.send.clicked.connect(self.send_message)',s)
        self.assertIn('app.setStyleSheet(STYLE + CHAT_STYLE)',s)
        self.assertEqual(READING_WIDTH,860)
        self.assertEqual(SIDEBAR_WIDTH,268)

    def test_math_view_keeps_isolated_parsing_and_safe_resources(self):
        s=(ROOT/'tongyu_desktop'/'math_view617.py').read_text(encoding='utf-8')
        tree=ast.parse(s)
        self.assertIn('QTextDocumentFragment.fromMarkdown(markdown, features)',s)
        self.assertIn('MarkdownNoHTML',s)
        self.assertIn('self._math_items.extend(items)',s)
        self.assertIn('QTextImageFormat()',s)
        self.assertIn('self._load_markdown(doc)',s)
        self.assertTrue(tree.body)


@unittest.skipUnless(importlib.util.find_spec('PySide6'), 'PySide6 not installed; Qt GUI test requires desktop runtime')
class QtPresentationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication
        cls.app=QApplication.instance() or QApplication([])

    def test_message_isolation_and_math_placeholders(self):
        from tongyu_desktop.math_view617 import MarkdownView
        view=MarkdownView()
        view.resize(720,480)
        with patch.object(view,'_queue_math'):
            view.render_chat((('user','```python\nprint(1)'),('assistant','## PPO\n\n$$x^2$$\n\n正文')))
            text=view.document().toPlainText()
            self.assertNotIn('你',text)
            self.assertIn('Tongyu',text)
            self.assertIn('PPO',text)
            self.assertIn('$$x^2$$',text)
            self.assertNotIn('TYMATH',text)
            self.assertFalse(view._presentation_fallback)
            self.assertEqual(view.loadResource(None,None),None)
        view.close()

    def test_recent_delegate_paints_long_title(self):
        from PySide6.QtCore import Qt, QRect
        from PySide6.QtGui import QPixmap,QPainter
        from PySide6.QtWidgets import QListWidget,QListWidgetItem,QStyleOptionViewItem,QStyle
        from tongyu_desktop.ui618 import RecentDelegate
        view=QListWidget()
        delegate=RecentDelegate(view)
        view.setItemDelegate(delegate)
        item=QListWidgetItem('这是一个长度很长的历史任务标题'*20)
        item.setData(Qt.ItemDataRole.UserRole,{'updated_at':datetime.now().astimezone().isoformat()})
        view.addItem(item)
        option=QStyleOptionViewItem()
        option.rect=QRect(0,0,240,34)
        option.state=QStyle.StateFlag.State_Selected|QStyle.StateFlag.State_HasFocus
        option.font=view.font()
        pixmap=QPixmap(240,34)
        painter=QPainter(pixmap)
        try:delegate.paint(painter,option,view.indexFromItem(item))
        finally:painter.end()
        self.assertEqual(delegate.sizeHint(option,view.indexFromItem(item)).height(),34)
        view.close()


if __name__=='__main__':unittest.main()
