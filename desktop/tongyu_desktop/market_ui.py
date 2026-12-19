"""Native Qt, responsive compact skills marketplace, backed by actual Brain IDs.
No invented counts, fake plugins, executable skill installation or network assets.
"""
import json,os,tempfile
from pathlib import Path
from PySide6.QtCore import Qt,QSize,QEvent,QTimer,QPropertyAnimation,QEasingCurve
from PySide6.QtGui import QPixmap, QPalette, QBitmap, QPainter
from PySide6.QtWidgets import (QWidget,QFrame,QLabel,QPushButton,QHBoxLayout,QVBoxLayout,QGridLayout,QScrollArea,QSizePolicy,QLineEdit,QComboBox,QDialog,QListWidget,QListWidgetItem,QMessageBox,QGraphicsOpacityEffect)
from .responsive_grid import (RESPONSIVE_GRID_MIN_CARD_WIDTH,
    RESPONSIVE_GRID_CARD_HEIGHT, RESPONSIVE_GRID_GAP, expert_catalog_columns)
from .ui.controls import CardIconButton, COMPACT_HEIGHT, CONTROL_HEIGHT, FilterButtonGroup, FormComboBox, SelectableItemList, prepare_form_dialog, set_button_role
from .ui.icons import line_icon

PALETTE={'科研学习':('#e5eefc','#496db4','research'),'技术工程':('#e4f3ea','#28876a','code'),'文档处理':('#f2eafa','#8661ad','edit'),'数据分析':('#e2f2fc','#287db4','library'),'协同办公':('#e1f5ed','#278568','team'),'效率工具':('#fff0d9','#b98331','skill')}

def label(text,style='muted',wrap=False):
    x=QLabel(str(text));x.setTextFormat(Qt.TextFormat.PlainText);x.setObjectName(style);x.setWordWrap(wrap);return x

def button(text,fn,kind='flat'):
    b=QPushButton(text);b.setObjectName(kind);b.setFixedHeight(COMPACT_HEIGHT if kind in ('chip','catalogChip') else CONTROL_HEIGHT);b.setProperty('tongyuControl', True)
    b.clicked.connect(lambda checked=False:fn());return b


class CardActionButton(QPushButton):
    """Content-sized text action button for compact cards."""
    def sizeHint(self):
        metrics=self.fontMetrics(); return QSize(metrics.horizontalAdvance(self.text())+8, metrics.height()+4)
    def minimumSizeHint(self):
        return self.sizeHint()


def card_action(text, fn, role):
    b=CardActionButton(text);b.setProperty('cardRole',role);b.setSizePolicy(QSizePolicy.Policy.Preferred,QSizePolicy.Policy.Fixed);b.clicked.connect(lambda checked=False:fn());return b


def card_add_button(fn):
    b=CardIconButton(line_icon('add','#17394b',size=20));b.setProperty('cardRole','icon');b.setProperty('cardTone','white');b.setToolTip('添加技能');b.setAccessibleName('添加技能');b.setCursor(Qt.CursorShape.PointingHandCursor);b.clicked.connect(lambda checked=False:fn());return b


class HeroCarousel(QWidget):
    """Continuous expert-category rail with fixed cards and scrollbar-driven controls."""
    CARD_WIDTH=236; CARD_HEIGHT=204; IMAGE_WIDTH=236; IMAGE_HEIGHT=96; GAP=16; STEP=252

    def __init__(self, cards, icon):
        super().__init__(); self.setObjectName('heroCarousel'); self.setMinimumHeight(self.CARD_HEIGHT); self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground,True)
        self.scroll=QScrollArea(self); self.scroll.setObjectName('heroCarouselScroll'); self.scroll.setAttribute(Qt.WidgetAttribute.WA_StyledBackground,True); self.scroll.setFrameShape(QFrame.Shape.NoFrame); self.scroll.setWidgetResizable(False); self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff); self.scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.viewport().setObjectName('heroCarouselViewport'); self.scroll.viewport().setAttribute(Qt.WidgetAttribute.WA_StyledBackground,True)
        surface=QPalette(); surface.setColor(QPalette.ColorRole.Window,'#fcfefe'); surface.setColor(QPalette.ColorRole.Base,'#fcfefe')
        for widget in (self,self.scroll,self.scroll.viewport()): widget.setPalette(surface); widget.setAutoFillBackground(True)
        self.track=QWidget(); self.track.setObjectName('heroTrack'); self.row=QHBoxLayout(self.track); self.row.setContentsMargins(0,0,0,0); self.row.setSpacing(self.GAP); self.row.setAlignment(Qt.AlignmentFlag.AlignLeft)
        self.track.setAttribute(Qt.WidgetAttribute.WA_StyledBackground,True); self.track.setPalette(surface); self.track.setAutoFillBackground(True)
        for card in cards:
            card.setFixedSize(self.CARD_WIDTH,self.CARD_HEIGHT); self.row.addWidget(card); self._install_drag_filter(card)
        self.track.setFixedSize(len(cards)*self.CARD_WIDTH+max(0,len(cards)-1)*self.GAP,self.CARD_HEIGHT); self.scroll.setWidget(self.track); self.scroll.viewport().installEventFilter(self)
        self.left_fade=self._fade(True); self.right_fade=self._fade(False)
        self.left_arrow=self._arrow('arrow-left','上一组'); self.right_arrow=self._arrow('arrow-right','下一组')
        self.left_arrow.clicked.connect(lambda:self._move(-1)); self.right_arrow.clicked.connect(lambda:self._move(1))
        self._animations={}; self._drag_start=None; self._drag_last=None; self._dragging=False
        bar=self.scroll.horizontalScrollBar(); bar.valueChanged.connect(self._sync_controls); bar.rangeChanged.connect(lambda *_:self._sync_controls())
        QTimer.singleShot(0,self._sync_controls)

    def _fade(self,left):
        fade=QFrame(self); fade.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents,True); fade.setObjectName('heroFade')
        fade.setStyleSheet('QFrame#heroFade { background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 rgba(252,254,254,245),stop:1 rgba(252,254,254,0)); }' if left else 'QFrame#heroFade { background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 rgba(252,254,254,0),stop:1 rgba(252,254,254,245)); }')
        effect=QGraphicsOpacityEffect(fade); effect.setOpacity(0); fade.setGraphicsEffect(effect); fade.hide(); return fade

    def _arrow(self,name,tip):
        b=QPushButton(self); b.setObjectName('heroCarouselArrow'); b.setFixedSize(44,44); b.setIcon(self._icon(name)); b.setIconSize(QSize(20,20)); b.setToolTip(tip); b.setCursor(Qt.CursorShape.PointingHandCursor)
        effect=QGraphicsOpacityEffect(b); effect.setOpacity(0); b.setGraphicsEffect(effect); b.hide(); return b

    def _icon(self,name):
        from .ui.icons import line_icon
        return line_icon(name,'#426e83',20)

    def _install_drag_filter(self,widget):
        widget._hero_drag_watched=True; widget.installEventFilter(self)
        for child in widget.findChildren(QWidget): child._hero_drag_watched=True; child.installEventFilter(self)

    def _set_visible(self,widget,visible):
        current=getattr(widget,'_hero_visible',None)
        if current is visible:return
        widget._hero_visible=visible; effect=widget.graphicsEffect(); old=self._animations.get(widget)
        if old:old.stop()
        if visible:widget.show()
        start=effect.opacity(); end=1.0 if visible else 0.0; effect.setOpacity(start)
        animation=QPropertyAnimation(effect,b'opacity',self); animation.setDuration(180 if widget in (self.left_arrow,self.right_arrow) else 220); animation.setEasingCurve(QEasingCurve.Type.OutCubic); animation.setStartValue(start); animation.setEndValue(end)
        if not visible:animation.finished.connect(lambda w=widget: w.hide() if not getattr(w,'_hero_visible',False) else None)
        self._animations[widget]=animation; animation.start()

    def _sync_controls(self):
        bar=self.scroll.horizontalScrollBar(); compact=self.width()<560; previous=bar.value()>0; following=bar.value()<bar.maximum()
        visible=not compact
        for widget,show in ((self.left_arrow,visible and previous),(self.right_arrow,visible and following),(self.left_fade,visible and previous),(self.right_fade,visible and following)): self._set_visible(widget,show)

    def _move(self,direction):
        bar=self.scroll.horizontalScrollBar(); target=max(0,min(bar.maximum(),bar.value()+direction*self.STEP)); animation=QPropertyAnimation(bar,b'value',self); animation.setDuration(280); animation.setEasingCurve(QEasingCurve.Type.OutCubic); animation.setStartValue(bar.value()); animation.setEndValue(target); animation.start(); self._scroll_animation=animation

    def eventFilter(self,watched,event):
        if watched is self.scroll.viewport() or watched is self.track or getattr(watched,'_hero_drag_watched',False):
            if event.type()==QEvent.Type.MouseButtonPress and event.button()==Qt.MouseButton.LeftButton:
                self._drag_start=event.globalPosition().x(); self._drag_last=self._drag_start; self._dragging=False
            elif event.type()==QEvent.Type.MouseMove and self._drag_start is not None:
                current=event.globalPosition().x()
                if not self._dragging and abs(current-self._drag_start)>=6:self._dragging=True
                if self._dragging:
                    bar=self.scroll.horizontalScrollBar(); bar.setValue(bar.value()-int(current-self._drag_last)); self._drag_last=current; return True
            elif event.type()==QEvent.Type.MouseButtonRelease and event.button()==Qt.MouseButton.LeftButton:
                dragged=self._dragging; self._drag_start=self._drag_last=None; self._dragging=False
                if dragged:return True
        return super().eventFilter(watched,event)

    def resizeEvent(self,event):
        super().resizeEvent(event); h=self.height(); self.scroll.setGeometry(0,0,self.width(),h); self.left_fade.setGeometry(0,0,min(120,self.width()),h); self.right_fade.setGeometry(max(0,self.width()-120),0,min(120,self.width()),h); y=max(0,(h-44)//2); self.left_arrow.move(12,y); self.right_arrow.move(max(12,self.width()-56),y); QTimer.singleShot(0,self._sync_controls)


def hero_cards(owner,icon):
    """Actual clickable category links rendered in a continuous hero rail."""
    specs=[('科研学习','expert-hero-research.png',[('文献调研专家','literature-expert'),('科研专家团','research-team')]),('技术工程','expert-hero-engineering.png',[('高级开发工程师','senior-dev-expert'),('编程专家团','coding-team')]),('学术写作','expert-hero-writing.png',[('学术论文润色专家','academic-polish-expert')]),('办公协同','expert-hero-collaboration.png',[('办公专家团','office-team')])]
    def pick(tid):
        p=owner._catalog_profiles.get(('team',tid)) or owner._catalog_profiles.get(('agent',tid))
        if p:owner.select_public_profile(p)
        else:owner.statusBar().showMessage('该专家尚未发布，请刷新公共目录。')
    cards=[]; asset_root=Path(__file__).resolve().parent/'ui'/'assets'
    for title,filename,links in specs:
        card=QFrame(); card.setObjectName('heroCard'); v=QVBoxLayout(card)
        # Keep the 1px outer frame visible.  QFrame already removes its border
        # from the layout contents rect, so the children must use that inner
        # size without adding a second set of layout margins.
        v.setContentsMargins(0,0,0,0); v.setSpacing(0)
        image_width,image_height=HeroCarousel.IMAGE_WIDTH-2,HeroCarousel.IMAGE_HEIGHT
        header=QFrame(); header.setObjectName('heroHeader'); header.setFixedSize(image_width,image_height)
        photo=QLabel(header); photo.setObjectName('heroImage'); photo.setFixedSize(image_width,image_height); photo.setStyleSheet('QLabel#heroImage { background:transparent; }')
        mask=QBitmap(image_width,image_height); mask.fill(Qt.GlobalColor.color0); painter=QPainter(mask); painter.setPen(Qt.PenStyle.NoPen); painter.setBrush(Qt.GlobalColor.color1); painter.drawRoundedRect(0,0,image_width,image_height,15,15); painter.drawRect(0,15,image_width,image_height-15); painter.end(); photo.setMask(mask)
        pix=QPixmap(str(asset_root/filename)); photo.setPixmap(pix.scaled(image_width,image_height,Qt.AspectRatioMode.KeepAspectRatioByExpanding,Qt.TransformationMode.SmoothTransformation)); photo.setAlignment(Qt.AlignmentFlag.AlignCenter); photo.lower()
        title_label=QLabel(title,header); title_label.setObjectName('heroTitle'); title_label.setGeometry(16,0,116,image_height); title_label.setAlignment(Qt.AlignmentFlag.AlignVCenter|Qt.AlignmentFlag.AlignLeft); v.addWidget(header)
        body=QWidget(); body.setObjectName('heroLinks'); body.setFixedSize(image_width,HeroCarousel.CARD_HEIGHT-2-image_height); links_layout=QVBoxLayout(body); links_layout.setContentsMargins(12,6,10,6); links_layout.setSpacing(3)
        for name,tid in links[:3]:
            b=button(name+'  ›',lambda t=tid:pick(t)); b.setObjectName('heroLink'); b.setFixedHeight(27); links_layout.addWidget(b)
        links_layout.addStretch(1); v.addWidget(body,0); cards.append(card)
    return HeroCarousel(cards,icon)

class SkillMarket(QWidget):
    def __init__(self,owner,icon,search):
        super().__init__();self.setObjectName('skillMarket');self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground,True);self.owner=owner;self.icon=icon;self.search=search;self.items=[];self.installed=set();self.account_path=None;self.category='全部';self.only_installed=False;self.order='综合';self.columns=0
        main=QVBoxLayout(self);main.setContentsMargins(0,0,0,0);main.setSpacing(12);self._main_layout=main
        top=QHBoxLayout();top.setObjectName('skillToolbar');top.addWidget(search,1);self.installed_button=button('已安装',lambda:None,'chip');top.addWidget(self.installed_button);self.add_button=button('添加技能',self.add_dialog,'primary');top.addWidget(self.add_button);self.refresh_button=button('',owner.load_features,'flat');top.addWidget(self.refresh_button);self._header_controls=top;main.addLayout(top)
        self.scroll=QScrollArea();self.scroll.setObjectName('skillScroll');self.scroll.setAttribute(Qt.WidgetAttribute.WA_StyledBackground,True);self.scroll.setWidgetResizable(True);self.scroll.setFrameShape(QFrame.Shape.NoFrame);self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff);main.addWidget(self.scroll,1)
        white=QPalette();white.setColor(QPalette.ColorRole.Window,'#ffffff');white.setColor(QPalette.ColorRole.Base,'#ffffff')
        for surface in (self,self.scroll,self.scroll.viewport()): surface.setPalette(white);surface.setAutoFillBackground(True)
        self.body=QWidget();self.body.setObjectName('skillBody');self.body.setAttribute(Qt.WidgetAttribute.WA_StyledBackground,True);self.body.setPalette(white);self.body.setAutoFillBackground(True);self.scroll.setWidget(self.body);self.scroll.viewport().setObjectName('skillViewport');self.scroll.viewport().setAttribute(Qt.WidgetAttribute.WA_StyledBackground,True);self.scroll.viewport().installEventFilter(self);self.layout=QVBoxLayout(self.body);self.layout.setContentsMargins(0,2,0,8);self.layout.setSpacing(12)
        self.feature_heading=label('精选技能','sectionTitle');self.layout.addWidget(self.feature_heading);self.feature=QGridLayout();self.feature.setSpacing(RESPONSIVE_GRID_GAP);self.layout.addLayout(self.feature)
        self.recommend_row=QWidget();toolbar=QHBoxLayout(self.recommend_row);toolbar.setContentsMargins(0,0,0,0);self.recommend_heading=label('推荐技能','sectionTitle');toolbar.addWidget(self.recommend_heading);toolbar.addStretch();self.sort=FormComboBox();self.sort.addItems(['综合','名称','已安装优先']);self.sort.currentTextChanged.connect(self.change_sort);toolbar.addWidget(self.sort);self.layout.addWidget(self.recommend_row)
        self.filters_box=FilterButtonGroup();self.filters_box.setObjectName('skillFilterGroup');self.filters=[]
        for name in ['全部','科研学习','技术工程','文档处理','数据分析','协同办公','效率工具']:
            b=QPushButton(name);b.setCheckable(True);b.clicked.connect(lambda checked=False,n=name:self.set_category(n));self.filters.append((name,b));self.filters_box.addButton(b)
        self.layout.addWidget(self.filters_box)
        self.info=label('公共文本技能 · 安装到个人技能列表；实际工具需相应授权');self.layout.addWidget(self.info)
        self.cards=QGridLayout();self.cards.setSpacing(RESPONSIVE_GRID_GAP);self.layout.addLayout(self.cards);self.layout.addStretch(1)
        self.search.textChanged.connect(self.filter_text);self.render()
    def _load(self):
        store=getattr(getattr(self.owner,'workspace',None),'store',None);p=store.directory/'market_skills.json' if store else None
        if self.account_path==p:return
        self.account_path=p;self.installed=set()
        if p:
            try:
                data=json.loads(p.read_text(encoding='utf-8'));self.installed={x for x in data if isinstance(x,str)} if isinstance(data,list) else set()
            except FileNotFoundError:self.installed={'outline','review'}
            except (OSError,ValueError):pass
    def _save(self):
        p=self.account_path
        if not p:return False
        temp=None
        try:
            p.parent.mkdir(parents=True,exist_ok=True)
            with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=p.parent,delete=False) as f:
                temp=Path(f.name);json.dump(sorted(self.installed),f);f.flush();os.fsync(f.fileno())
            os.replace(temp,p);return True
        except OSError:self.owner.statusBar().showMessage('无法保存个人技能列表。');return False
        finally:
            if temp:temp.unlink(missing_ok=True)
    def set_items(self,items):
        self._load();self.items=[dict(x) for x in items if isinstance(x,dict) and x.get('id') and x.get('name')];self.render()

    def take_header_controls(self):
        self._main_layout.removeItem(self._header_controls)
        return self.search,self.installed_button,self.add_button,self.refresh_button
    def clear(self):
        self.items=[];self.account_path=None;self.installed=set();self.category='全部';self.only_installed=False;self.render()
    def filter_text(self,text):self.render()
    def set_category(self,cat):self.category=cat;self.render()
    def change_sort(self,text):self.order=text;self.render()
    def set_installed(self,flag):self.only_installed=flag;self.render()
    def toggle_installed(self):self.set_installed(not self.only_installed)
    def install(self,skill):
        self._load()
        if not self.account_path or not self.owner.logged_in or skill['id'] not in {x['id'] for x in self.items}:return
        old=set(self.installed);self.installed.add(skill['id'])
        if not self._save():self.installed=old
        self.render()
    def remove(self,skill):
        old=set(self.installed);self.installed.discard(skill['id'])
        if not self._save():self.installed=old
        self.render()
    def add_dialog(self):
        d=prepare_form_dialog(QDialog(self));d.setWindowTitle('添加公共技能');d.resize(600,500);v=QVBoxLayout(d);v.addWidget(label('从实际 Brain 技能目录添加到当前账号。不会安装第三方可执行代码。','muted',True));ls=SelectableItemList('radio');v.addWidget(ls,1)
        for s in self.items:
            if s['id'] not in self.installed:
                ls.add_selectable_item(s['name']+' · '+s.get('description',''),s)
        def add():
            skill=ls.selected_data()
            if skill:self.install(skill);d.accept()
        add_button=button('添加选中技能',add,'primary');set_button_role(add_button,'primary');v.addWidget(add_button);d.exec()
    def make_card(self,s,featured=False):
        installed=s['id'] in self.installed;cat=s.get('category','效率工具');bg,fg,ic=PALETTE.get(cat,PALETTE['效率工具']);card=QFrame();card.setObjectName('marketCard');card.setFixedHeight(RESPONSIVE_GRID_CARD_HEIGHT);card.setMinimumWidth(RESPONSIVE_GRID_MIN_CARD_WIDTH);card.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Fixed);v=QVBoxLayout(card);v.setContentsMargins(13,12,12,10);v.setSpacing(6)
        r=QHBoxLayout();r.setSpacing(10);pic=QLabel();pic.setFixedSize(44,44);pic.setAlignment(Qt.AlignmentFlag.AlignCenter);pic.setStyleSheet(f'background:{bg};border-radius:12px;');pic.setPixmap(self.icon(ic,fg,25).pixmap(QSize(25,25)));r.addWidget(pic);col=QVBoxLayout();col.setSpacing(3);n=label(s['name'],'cardTitle');n.setToolTip(s['name']);col.addWidget(n);desc=label(s.get('description',''),'cardDetail',True);desc.setMaximumHeight(36);desc.setToolTip(s.get('description',''));col.addWidget(desc);r.addLayout(col,1)
        b=card_action('使用',lambda:self.owner.select_composer_skill(s),'primary') if installed else card_add_button(lambda:self.install(s));r.addWidget(b,0,Qt.AlignmentFlag.AlignTop);v.addLayout(r);v.addStretch(1)
        foot=QHBoxLayout();foot.addWidget(label(cat+' · '+('已安装' if installed else '公共文本技能')));foot.addStretch(1)
        if installed:foot.addWidget(card_action('移除',lambda:self.remove(s),'danger'))
        v.addLayout(foot);return card
    @staticmethod
    def clean(layout):
        while layout.count():
            i=layout.takeAt(0);w=i.widget()
            if w:w.hide();w.deleteLater()
    def column_count(self):return expert_catalog_columns(self.scroll.viewport().width())
    def resizeEvent(self,event):
        super().resizeEvent(event)
        if hasattr(self,'cards') and self.column_count()!=self.columns:self.render()
    def eventFilter(self,watched,event):
        if watched is self.scroll.viewport() and event.type()==QEvent.Type.Resize:
            if hasattr(self,'cards') and self.column_count()!=self.columns:self.render()
        return super().eventFilter(watched,event)
    def render(self):
        if not hasattr(self,'cards'):return
        cols=self.column_count();previous_columns=self.columns;self.columns=cols;self.clean(self.feature);self.clean(self.cards)
        ids={x['id'] for x in self.items};self.installed_button.setText(f'已安装（{len(self.installed)}）')
        if getattr(self.owner,'skill_drill_active',False) and hasattr(self.owner,'skill_drill_title'):
            self.owner.skill_drill_title.setText(f'已安装技能（{len(self.installed)}）')
        self.feature_heading.setVisible(not self.only_installed and bool(self.items));self.recommend_row.setVisible(not self.only_installed);self.filters_box.setVisible(not self.only_installed);self.info.setVisible(not self.only_installed)
        for n,b in self.filters:b.setChecked(n==self.category)
        search=self.search.text().strip().casefold();featured=not self.only_installed and not search and self.category=='全部'
        self.feature_heading.setVisible(featured and bool(self.items));chosen=[x for x in self.items if x['id'] in ('literature_review','code_review','document_summary')][:3] or self.items[:3]
        if featured:
            for i,s in enumerate(chosen):self.feature.addWidget(self.make_card(s,True),i//cols,i%cols)
        vals=[s for s in self.items if (not self.only_installed or s['id'] in self.installed) and (self.category=='全部' or s.get('category','效率工具')==self.category) and all(t in (s['name']+' '+s.get('description','')+' '+s.get('category','')).casefold() for t in search.split())]
        if self.order=='名称':vals.sort(key=lambda x:x['name'])
        elif self.order=='已安装优先':vals.sort(key=lambda x:x['id'] not in self.installed)
        for i in range(max(1,previous_columns,cols)):
            self.feature.setColumnStretch(i,int(i<cols));self.cards.setColumnStretch(i,int(i<cols))
        for i,s in enumerate(vals):self.cards.addWidget(self.make_card(s),i//cols,i%cols)
        if not vals:self.cards.addWidget(label('暂无匹配技能，请刷新或切换筛选。'),0,0,1,cols)
