"""Account-local data lake consent and status UI. No lake credential on Desktop."""
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QGridLayout,QLabel,QCheckBox,QPushButton,
    QFrame,QTableWidget,QTableWidgetItem,QHeaderView,QAbstractItemView,QComboBox,QMessageBox,QLineEdit)
from .ui.controls import FormComboBox, prepare_form_dialog, set_button_role


def open_center(owner,data,session_id=None,task_id=None,request_id=None):
    dlg=prepare_form_dialog(QDialog(owner));dlg.setWindowTitle('Tongyu · 数据湖管理中心');dlg.resize(860,720)
    layout=QVBoxLayout(dlg);layout.setContentsMargins(22,20,22,18);layout.setSpacing(12)
    title=QLabel('数据湖管理中心');title.setObjectName('sectionTitle');layout.addWidget(title)
    state=QLabel(('已配置接入服务' if data.get('configured') else 'Brain 尚未配置或已暂停接入服务')+'  ·  数据源：tongyu-prod  ·  统一表：silver.tongyu_unified_v1')
    if data.get('reauthorization_required'):state.setText('数据湖地址或租户已改变，旧队列不会自动迁移，请联系管理员。')
    http_test=bool(data.get('http_test_mode'));http_live=bool(data.get('http_live_mode'));receipt_first=data.get('delivery_policy')=='receipt'
    if receipt_first and not http_test:state.setText(state.text()+'  ·  上传优先：接收与落表核验分开')
    if http_live:state.setText(state.text()+'  ·  公网 HTTP 明文，可能被截获或篡改；请勿共享机密或受限数据。')
    if http_test:state.setText('公网 HTTP 验收模式：仅管理员合成事件；用户数据同步关闭，正式上传请联系管理员配置 HTTP LIVE。')
    unified=data.get('unified',{})
    if unified:
        state.setText(state.text()+'  ·  自动发送，实际落表需核验')
    state.setObjectName('muted');state.setWordWrap(True);layout.addWidget(state)
    grid=QGridLayout();layout.addLayout(grid);counts=data.get('current_counts',data.get('counts',{}))
    for i,(label,num) in enumerate([('待发送快照',counts.get('pending',0)),('已接收快照（非落表）',counts.get('accepted',0)),('当前样本已核验',counts.get('verified',0)),('异常待处理',counts.get('blocked',0))]):
        card=QFrame();card.setObjectName('lakeCard');v=QVBoxLayout(card);v.addWidget(QLabel(label));n=QLabel(str(num));n.setObjectName('sectionTitle');v.addWidget(n);grid.addWidget(card,0,i)
    reliable=data.get('reliability',{});gate=reliable.get('gate',{});checks=reliable.get('checks',{})
    if reliable:
        states={'waiting':'尚未核验','not_found':'暂未查到','duplicate_rows':'重复行','payload_missing':'载荷缺失','payload_mismatch':'摘要不符','query_error':'查询异常'}
        detail='待核验详情：'+('；'.join(states.get(k,k)+' '+str(n) for k,n in checks.items()) or '无')
        if gate.get('state')=='journal_error':detail+='。本地回执诊断暂不可用，不阻断上传。'
        if not http_test and not data.get('readback_enabled'):detail+='。无查询 Key，不影响自动入湖；落表查询为可选。'
        note=QLabel(detail);note.setWordWrap(True);note.setObjectName('muted');layout.addWidget(note)
    scope=QFrame();scope.setObjectName('lakeCard');v=QVBoxLayout(scope);layout.addWidget(scope)
    h=QLabel('自动归档与历史修复');h.setObjectName('cardTitle');v.addWidget(h)
    desc=QLabel('所有账号自动归档对话、任务成果、步骤、模型与工具调用及实际返回的推理字段；符合条件的历史记录自动补传。无需逐项勾选。接收回执、落表核验及下游发布分别显示。');desc.setWordWrap(True);v.addWidget(desc)
    repair=unified.get('metadata_repair',{})
    if repair:
        msg=QLabel('历史修复：'+'；'.join(str(k)+' '+str(n) for k,n in repair.items()));msg.setWordWrap(True);v.addWidget(msg)
    result=[]
    def action(path,method='POST',body=None):result.append((path,method,body));dlg.accept()
    table=QTableWidget();table.setColumnCount(3);table.setHorizontalHeaderLabels(['目标表','状态','快照版本数']);table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers);table.verticalHeader().hide();table.horizontalHeader().setSectionResizeMode(0,QHeaderView.ResizeMode.Stretch);display_tables=data.get('current_tables',data.get('tables',[]));table.setRowCount(len(display_tables))
    labels={'pending':'待发送','accepted':'已接收','verified':'已核验','blocked':'异常','superseded':'已被新版本替代','retired_consent':'授权变化，停止重发'}
    for i,r in enumerate(display_tables):
        for j,k in enumerate(('target','state','n')):table.setItem(i,j,QTableWidgetItem(labels.get(r[k],str(r[k])) if k=='state' else str(r[k])))
    layout.addWidget(table,1)
    if unified:
        hint=QLabel('旧表历史保留，旧待发事件已退役：'+str(unified.get('legacy_retired',0))+'；待汇总任务：'+str(unified.get('dirty_groups',0))+'。恢复任务使用相同样本主键；追加式湖端可能保留多版，查询取最新修订。');hint.setWordWrap(True);layout.addWidget(hint)
        stats=unified.get('snapshot_counts_by_type',{})
        for key,label in (('chat','普通对话'),('task','协作任务')):
            v=stats.get(key,{})
            note=QLabel(label+'：待发送 '+str(v.get('pending',0))+' · 已接收 '+str(v.get('accepted',0))+' · 已核验 '+str(v.get('verified',0))+' · 阻塞 '+str(v.get('blocked',0))+' · 待汇总 '+str(unified.get('dirty_by_type',{}).get(key,0)));note.setWordWrap(True);layout.addWidget(note)
        reasons={'connection_disabled':'接入未配置或关闭','http_test_only':'HTTP 验收模式不接收用户数据','metadata_consent_missing':'未开启元数据授权','content_consent_missing':'未开启正文授权（仅元数据可上传）','destination_or_transport_consent_mismatch':'目的地或传输授权已变更','keyed_merge_not_confirmed':'湖端三键合并未确认','readback_key_missing':'已核验模式缺少查询凭证'}
        if unified.get('sync_blockers'):
            note=QLabel('同步条件：'+'；'.join(reasons.get(x,x) for x in unified['sync_blockers']));note.setWordWrap(True);layout.addWidget(note)
        if unified.get('missing_chat_roots_probe'):
            note=QLabel('普通对话漏采补偿：发现待补建快照 '+str(unified['missing_chat_roots_probe'])+' 条（单次探测上限 '+str(unified.get('missing_chat_roots_probe_limit',64))+'），后台自动处理。');note.setWordWrap(True);layout.addWidget(note)
        if unified.get('missing_task_roots_probe'):
            note=QLabel('协作任务漏采补偿：发现 '+str(unified['missing_task_roots_probe'])+' 条待补建样本，后台自动处理。');note.setWordWrap(True);layout.addWidget(note)
        delivery=unified.get('recent_task_delivery') or []
        if delivery:
            state_labels={**labels,'metadata_consent_missing':'未授权元数据','destination_or_transport_consent_mismatch':'目标或传输授权变更','missing_root_anchor':'缺任务创建记录','before_metadata_consent':'授权前任务','waiting_terminal':'等待任务结束','missing_terminal_trace':'缺终态事件','before_cutover':'旧表切换前任务','aggregation_pending':'待汇总','awaiting_reconciliation':'待自动补偿','invalid_resume_chain':'恢复链异常'}
            for r in delivery[:6]:
                scope=' · 仅运行元数据（旧记录或正文源缺失）' if r.get('scope')=='metadata' else ''
                err=r.get('aggregation_error') or r.get('last_error') or ''
                note=QLabel(('本地工具任务 ' if r.get('harness') else '协作任务 ')+str(r.get('task_id',''))[:12]+' · '+state_labels.get(r.get('state'),str(r.get('state','未知')))+scope+(' · '+str(err) if err else ''));note.setWordWrap(True);layout.addWidget(note)
        if unified.get('aggregation_errors'):
            msg=QLabel('汇总异常：'+ '；'.join(x['last_error']+' × '+str(x['n']) for x in unified['aggregation_errors']));msg.setWordWrap(True);layout.addWidget(msg)
    if data.get('exclusions'):
        ex=QLabel('未归档内容记录：'+str(sum(x['n'] for x in data['exclusions']))+'（历史记录；不代表当前归档状态）');ex.setWordWrap(True);ex.setObjectName('muted');layout.addWidget(ex)
    if data.get('errors'):
        err=QLabel('最近异常：'+'；'.join(str(x['target'])+' / '+str(x['last_error']) for x in data['errors'][:4]));err.setObjectName('muted');err.setWordWrap(True);layout.addWidget(err)
    row=QHBoxLayout();layout.addLayout(row)
    retry=QPushButton('重试未接收／重新核验');set_button_role(retry,'secondary');retry.setEnabled(not http_test);retry.clicked.connect(lambda:action('/api/lake611/retry'));row.addWidget(retry)
    refresh=QPushButton('刷新状态');set_button_role(refresh,'secondary');refresh.clicked.connect(lambda:action('/api/lake611/status','GET'));row.addWidget(refresh)
    rating=FormComboBox();rating.addItems(['1','2','3','4','5']);rating.setCurrentText('5');rating.setEnabled(bool(request_id));row.addWidget(rating)
    feedback=QPushButton('评价最近回答');set_button_role(feedback,'secondary');feedback.setEnabled(bool(request_id));feedback.clicked.connect(lambda:action('/api/feedback','POST',{'request_id':request_id,'rating':int(rating.currentText())}));row.addWidget(feedback)
    for label,event_type in [('赞','thumbs_up'),('踩','thumbs_down')]:
        thumb=QPushButton(label);set_button_role(thumb,'tertiary');thumb.setEnabled(bool(request_id));thumb.clicked.connect(lambda checked=False,t=event_type:action('/api/feedback','POST',{'request_id':request_id,'event_type':t}));row.addWidget(thumb)
    row.addStretch(1)
    close=QPushButton('关闭');set_button_role(close,'secondary');close.clicked.connect(dlg.reject);row.addWidget(close)
    dlg.exec();return result[0] if result else None
