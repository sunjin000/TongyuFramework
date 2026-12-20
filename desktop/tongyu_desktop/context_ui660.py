"""Explicit account/project context controls and checkpoint inspection.
No network I/O on the Qt event thread; caller submits load/save operations.
"""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QLabel,QListWidget,QListWidgetItem,
    QPlainTextEdit,QCheckBox,QComboBox,QSpinBox,QPushButton,QMessageBox)
from .ui.controls import CONTROL_HEIGHT, FormComboBox, FormSpinBox, prepare_form_dialog, set_button_role


def _button(row,text,fn):
    b=QPushButton(text);set_button_role(b,'secondary');b.setProperty('tongyuControl', True);b.clicked.connect(fn);row.addWidget(b);return b


def _memory_text_dialog(parent, title, prompt, initial=''):
    """Use an explicit form so the memory dialog buttons are controllable."""
    dlg=prepare_form_dialog(QDialog(parent));dlg.setWindowTitle(title);dlg.setMinimumWidth(520)
    layout=QVBoxLayout(dlg);layout.setContentsMargins(18,16,18,16);layout.setSpacing(10)
    label=QLabel(prompt);label.setWordWrap(True);layout.addWidget(label)
    editor=QPlainTextEdit();editor.setPlainText(initial);editor.setMinimumHeight(150);layout.addWidget(editor,1)
    buttons=QHBoxLayout();buttons.setContentsMargins(0,0,0,0);buttons.addStretch(1)
    cancel=QPushButton('取消');confirm=QPushButton('确定')
    set_button_role(cancel,'secondary');set_button_role(confirm,'primary')
    cancel.clicked.connect(dlg.reject);confirm.clicked.connect(dlg.accept)
    buttons.addWidget(cancel);buttons.addWidget(confirm);layout.addLayout(buttons)
    editor.setFocus()
    return (editor.toPlainText(),dlg.exec()==QDialog.DialogCode.Accepted)


def open_context(owner,sid,data,memories):
    """Per-session settings. Project sources come only from the local group list."""
    settings=data['settings']; snap=data.get('last_context') or {}
    dlg=prepare_form_dialog(QDialog(owner));dlg.setWindowTitle('上下文与记忆管理');dlg.resize(760,660)
    layout=QVBoxLayout(dlg);layout.setContentsMargins(18,16,18,16);layout.setSpacing(9)
    title=QLabel('上下文管理');title.setObjectName('sectionTitle');layout.addWidget(title)
    info=QLabel('近期原文 + 历史摘录；仅检索明确选择的同分组会话及记忆。不会修改原始对话。');info.setWordWrap(True);layout.addWidget(info)
    row=QHBoxLayout();history=QCheckBox('使用本会话历史');history.setChecked(settings['history']);row.addWidget(history)
    row.addWidget(QLabel('近期完整轮次'));turns=FormSpinBox();turns.setRange(1,40);turns.setValue(settings['recent_turns']);row.addWidget(turns)
    row.addWidget(QLabel('估算输入预算'));budget=FormSpinBox();budget.setRange(4096,524288);budget.setSingleStep(4096);budget.setValue(settings['input_budget']);row.addWidget(budget);layout.addLayout(row)
    hint=QLabel('预算为保守 UTF-8 长度估算，不是供应商实际 Token 上限；当前输入始终保留。');hint.setObjectName('muted');hint.setWordWrap(True);layout.addWidget(hint)
    group=FormComboBox();group.addItem('不使用分组历史',None)
    store=getattr(owner.workspace,'store',None);groups=store.groups if store else []
    for g in groups:group.addItem(g['name'],g['id'])
    selected=settings.get('group_id')
    if not selected and store:
        local=store.group_for('session',sid) or owner.workspace.group
        if local:selected=local['id']
    i=group.findData(selected);group.setCurrentIndex(max(0,i));layout.addWidget(QLabel('项目分组 · 明确选择可引用的历史会话'));layout.addWidget(group)
    sources=QListWidget();sources.setMinimumHeight(95);layout.addWidget(sources,1)
    def load_sources():
        sources.clear();gid=group.currentData();seen=set()
        if not gid or not store:return
        for s in store.history:
            if s.get('group_id')!=gid or s.get('kind')!='session' or s.get('id')==sid or s['id'] in seen:continue
            if len(seen)>=50:break
            seen.add(s['id']);item=QListWidgetItem(s.get('title') or s['id']);item.setData(Qt.ItemDataRole.UserRole,s['id'])
            item.setFlags(item.flags()|Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked if gid==settings.get('group_id') and s['id'] in settings.get('project_sessions',[]) else Qt.CheckState.Unchecked);sources.addItem(item)
    group.currentIndexChanged.connect(load_sources);load_sources()
    use_memory=QCheckBox('启用已保存长期记忆（当前账号 / 当前分组）');use_memory.setChecked(settings.get('memories',False));layout.addWidget(use_memory)
    mem=QListWidget();mem.setMinimumHeight(75);layout.addWidget(mem,1)
    pending=[]
    def refresh():
        mem.clear()
        for m in memories:
            if m.get('group_id') not in (None,group.currentData()):continue
            item=QListWidgetItem(('项目 · ' if m.get('group_id') else '账号 · ')+' '.join(m['text'].split())[:120]);item.setToolTip(m['text']);item.setData(Qt.ItemDataRole.UserRole,m);mem.addItem(item)
    group.currentIndexChanged.connect(refresh);refresh()
    row=QHBoxLayout()
    def add():
        text,ok=_memory_text_dialog(dlg,'新增长期记忆','请输入希望未来对话参考的偏好或事实。')
        if not ok or not text.strip():return
        gid=group.currentData()
        scope=gid if gid and QMessageBox.question(dlg,'记忆范围','仅用于当前项目分组？选择否为当前账号。')==QMessageBox.StandardButton.Yes else None
        if len(text)>6000:QMessageBox.warning(dlg,'记忆过长','最多6000字符。');return
        m={'text':text.strip(),'group_id':scope,'id':None};memories.append(m);pending.append(('add',m));refresh()
    def edit():
        item=mem.currentItem()
        if not item:return
        original=item.data(Qt.ItemDataRole.UserRole)
        text,ok=_memory_text_dialog(dlg,'编辑长期记忆','内容',original['text'])
        if not ok or not text.strip():return
        if len(text)>6000:QMessageBox.warning(dlg,'记忆过长','最多6000字符。');return
        # Preserve identity for pending locally-created memories.
        target=next((m for m in memories if m==original),None)
        if target is None:return
        target['text']=text.strip()
        if target['id'] and not any(a=='edit' and v is target for a,v in pending):pending.append(('edit',target))
        refresh()
    def delete():
        item=mem.currentItem()
        if not item:return
        original=item.data(Qt.ItemDataRole.UserRole)
        if QMessageBox.question(dlg,'删除记忆','删除此记忆？不会删除原对话。')!=QMessageBox.StandardButton.Yes:return
        target=next((m for m in memories if m==original),None)
        if target is None:return
        memories.remove(target);pending[:]=[(a,m) for a,m in pending if m is not target]
        if target['id']:pending.append(('delete',target))
        refresh()
    _button(row,'新增记忆',add);_button(row,'编辑',edit);_button(row,'删除',delete);row.addStretch(1);layout.addLayout(row)
    summary=QLabel('最近一次实际上下文');summary.setObjectName('cardTitle');layout.addWidget(summary)
    preview=QPlainTextEdit();preview.setReadOnly(True);preview.setMinimumHeight(120)
    lines=[]
    if snap:
        lines.append(f"估算输入：{snap.get('estimated_input','?')} / {snap.get('budget','?')}；近期完整轮次 {snap.get('recent_turns',0)} / {snap.get('total_turns',0)}")
        if snap.get('current_input_over_budget'):lines.append('当前输入已超过估算预算，未截断用户输入。')
        labels={'recent':'近期原文','history':'历史摘录','project':'同分组历史','memory':'长期记忆'}
        for x in snap.get('sources',[]):lines.append(f"{labels.get(x['kind'],x['kind'])} · {x.get('title') or x.get('id')} · {x.get('estimated_input',0)}\n{x.get('preview','来源已不可用')}")
    else:lines.append('尚无上下文快照；发送新消息后可查看。')
    preview.setPlainText('\n\n'.join(lines));layout.addWidget(preview,2)
    buttons=QHBoxLayout();buttons.setContentsMargins(0,0,0,0);buttons.addStretch(1)
    cancel_button=QPushButton('取消');save_button=QPushButton('保存设置')
    set_button_role(cancel_button,'secondary');set_button_role(save_button,'primary')
    cancel_button.clicked.connect(dlg.reject);save_button.clicked.connect(dlg.accept)
    buttons.addWidget(cancel_button);buttons.addWidget(save_button);layout.addLayout(buttons)
    if dlg.exec()!=QDialog.DialogCode.Accepted:return None
    ids=[sources.item(i).data(Qt.ItemDataRole.UserRole) for i in range(sources.count()) if sources.item(i).checkState()==Qt.CheckState.Checked]
    return {'history':history.isChecked(),'recent_turns':turns.value(),'input_budget':budget.value(),'group_id':group.currentData(),'project_sessions':ids,'memories':use_memory.isChecked()},pending


def open_task_context(owner,data):
    dlg=prepare_form_dialog(QDialog(owner));dlg.setWindowTitle('协作工作记忆与检查点');dlg.resize(690,520);layout=QVBoxLayout(dlg)
    recovery=data.get('recovery',{});label=QLabel(f"检查点 {recovery.get('checkpoint_count',0)} 个 · 任务修订 {recovery.get('revision',0)}");layout.addWidget(label)
    preview=QPlainTextEdit();preview.setReadOnly(True);lines=[]
    for x in data.get('sources',[]):
        lines.append(f"{x['step_id']} · {owner._agent_names.get(x['agent_id'],x['agent_id'])} · {x['status']}\n依赖：{', '.join(x.get('dependencies',[])) or '无'}\n{x.get('result_excerpt','')}")
    for x in recovery.get('supplements',[]):lines.append('用户补充\n'+str(x.get('answer','')))
    if data.get('prior_revision_steps'):lines.append('保留的旧修订结果：'+', '.join(data['prior_revision_steps'])+'（需重新核验）')
    preview.setPlainText('\n\n'.join(lines) or recovery.get('reason','暂无记录'));layout.addWidget(preview,1)
    dlg.exec()
