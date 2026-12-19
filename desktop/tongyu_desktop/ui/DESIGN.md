# UI 设计规范

本文档约束 `desktop/tongyu_desktop/ui` 中可复用的语义按钮样式。按钮的
业务含义由 Qt 动态属性表达，样式不得依赖按钮文字、父级位置或偶然的
`objectName`。

## 次要按钮（白色按钮）

白色按钮使用 `buttonRole="secondary"`：

```python
button = QPushButton("取消")
button.setProperty("buttonRole", "secondary")
button.setFixedHeight(34)
button.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
```

对应 QSS：

```qss
QPushButton[buttonRole="secondary"] {
    height: 34px;
    min-height: 0;
    padding: 0 12px;
    background: #ffffff;
    border: 1px solid #d5e5ec;
    border-radius: 8px;
    color: #17394b;
    font-size: 14px;
    font-weight: 400;
}

QPushButton[buttonRole="secondary"]:hover {
    background: #edf7fc;
}

QPushButton[buttonRole="secondary"]:focus {
    background: #ffffff;
    border-color: #7db9dc;
}

QPushButton[buttonRole="secondary"]:pressed {
    background: #dff0f8;
    border-color: #6aa9cc;
}

QPushButton[buttonRole="secondary"]:disabled {
    background: #edf2f5;
    border-color: #d5e0e5;
    color: #93a5af;
}
```

### 几何与行为要求

- 实际外部高度必须为 `34px`；不能只依赖 QSS 的 `height`，应在控件上
  使用 `setFixedHeight(34)` 或等价的统一控件辅助方法。
- 水平方向使用 `12px` 内边距，宽度默认由文字和内边距自然撑开；不要
  设置任意固定宽度。
- 水平方向使用允许 size hint 生效的尺寸策略，垂直方向保持固定尺寸。
- 默认、hover、focus、pressed、disabled 状态都必须保留 `1px` 边框，
  避免焦点或按下时发生布局跳动。
- 文本按钮统一使用 `14px`、`400` 字重、`8px` 圆角、白色默认背景。
- 放入按钮行时，统一使用零上下边距的布局，并通过布局间距和垂直居中
  对齐，不使用单个按钮的上下 margin 补偿高度。

## 浅蓝色辅助按钮

浅蓝色按钮使用 `buttonRole="tertiary"`，用于低强调的上下文建议、快捷
入口或辅助操作，例如“新建任务”页面中的“整理资料并生成研究报告”。
它沿用现有 `quickTask` 的浅蓝色配色，但统一为标准文本按钮几何：

```python
button = QPushButton("整理资料并生成研究报告")
button.setProperty("buttonRole", "tertiary")
button.setFixedHeight(34)
button.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
```

对应 QSS：

```qss
QPushButton[buttonRole="tertiary"] {
    height: 34px;
    min-height: 0;
    padding: 0 12px;
    background: #f4f9fc;
    border: 1px solid #e1ecf3;
    border-radius: 8px;
    color: #234e67;
    font-size: 14px;
    font-weight: 400;
}

QPushButton[buttonRole="tertiary"]:hover {
    background: #e4f2fa;
    border-color: #c1dce9;
}

QPushButton[buttonRole="tertiary"]:focus {
    background: #f4f9fc;
    border-color: #a9cfe2;
}

QPushButton[buttonRole="tertiary"]:pressed {
    background: #d9edf8;
    border-color: #8fbfd7;
}

QPushButton[buttonRole="tertiary"]:disabled {
    background: #edf4f8;
    border-color: #dfeaf0;
    color: #9bb0bb;
}
```

浅蓝色辅助按钮的宽度由文字和 `12px` 水平内边距自然撑开，不设置固定宽度；
实际外部高度为 `34px`，使用 `1px` 边框、`8px` 圆角、`14px` 字号和
`400` 字重。所有状态均保留 `1px` 边框，避免 focus 或 pressed 引起布局
跳动。将现有 `QPushButton#quickTask` 样式迁移到该语义属性时，应清除旧
对象名样式、旧的 `padding: 8px 13px` 和 `border-radius: 17px`，不再追加
覆盖规则。

## 危险按钮

危险按钮使用 `buttonRole="danger"`，用于断开连接、删除、撤销等具有
破坏性或不可逆影响的操作。颜色参考“个人设置”中的“断开连接”按钮：
默认背景为 `#fff7f6`，边框为 `#f0d3ce`，文字为 `#a34c43`，hover
背景为 `#ffefed`。

```python
button = QPushButton("断开连接")
button.setProperty("buttonRole", "danger")
button.setFixedHeight(34)
button.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
```

对应 QSS：

```qss
QPushButton[buttonRole="danger"] {
    height: 34px;
    min-height: 0;
    padding: 0 12px;
    background: #fff7f6;
    border: 1px solid #f0d3ce;
    border-radius: 8px;
    color: #a34c43;
    font-size: 14px;
    font-weight: 400;
}

QPushButton[buttonRole="danger"]:hover {
    background: #ffefed;
    border-color: #e8bcb5;
}

QPushButton[buttonRole="danger"]:focus {
    background: #fff7f6;
    border-color: #d98b80;
}

QPushButton[buttonRole="danger"]:pressed {
    background: #fbe3df;
    border-color: #d27a6e;
}

QPushButton[buttonRole="danger"]:disabled {
    background: #f5e5e3;
    border-color: #ebd4d0;
    color: #c08a83;
}
```

危险按钮与次要按钮保持相同的 `34px` 高度、`12px` 水平内边距、`8px`
圆角、`14px` 字号和 `400` 字重。所有状态均保留 `1px` 边框，避免
focus 或 pressed 引起布局跳动。将现有 `QPushButton#settingsDanger`
样式迁移到该语义属性时，应同时清除旧对象名样式和按钮自身的内联样式。

## 快捷按钮

快捷按钮使用 `buttonRole="shortcut"`，视觉颜色与浅蓝色辅助按钮一致，但不固定外部高度：

- 背景为 `#f4f9fc`，边框为 `1px solid #e1ecf3`，文字为 `#234e67`。
- hover、focus、pressed 和 disabled 状态沿用浅蓝色辅助按钮的颜色语义。
- 使用 `8px 12px` 内边距和 `8px` 圆角，控件高度由文字、图标和内边距自然计算，不设置固定高度或固定宽度。
- 快捷按钮内部的文字、图标和内容组合不做额外结构约束，由调用场景决定。

```python
button = QPushButton("整理资料并生成研究报告")
button.setProperty("buttonRole", "shortcut")
button.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)
```

## 主题色按钮

主题色按钮使用 `buttonRole="primary"`，用于页头或当前场景中最主要的
操作。它使用主题蓝色背景，不得继续沿用旧的 `font-weight: 600` 规则：

```python
button = QPushButton("创建任务")
button.setProperty("buttonRole", "primary")
button.setFixedHeight(34)
button.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
```

对应 QSS：

```qss
QPushButton[buttonRole="primary"] {
    height: 34px;
    min-height: 0;
    padding: 0 12px;
    background: #1681b5;
    border: 1px solid #0f709d;
    border-radius: 8px;
    color: #ffffff;
    font-size: 14px;
    font-weight: 400;
}

QPushButton[buttonRole="primary"]:hover {
    background: #0f78a9;
    border-color: #0b638e;
}

QPushButton[buttonRole="primary"]:focus {
    background: #1681b5;
    border-color: #a9ddf2;
}

QPushButton[buttonRole="primary"]:pressed {
    background: #0a5d87;
    border-color: #084e73;
}

QPushButton[buttonRole="primary"]:disabled {
    background: #c6dce6;
    border-color: #b4d0dc;
    color: #7894a1;
}
```

主题色按钮与白色按钮使用相同的 `34px` 高度、`12px` 水平内边距、
`8px` 圆角、`14px` 字号和 `400` 字重。所有状态均保留 `1px` 边框，
确保 focus 或 pressed 不改变布局几何。

表单中的 primary 和白色按钮不使用功能图标，按钮文字统一使用中文；按钮的
业务回调、禁用状态和默认/取消语义保持不变。页头、卡片和纯图标操作不受此条
限制，但仍需使用对应的语义按钮属性。

## 图标按钮

仅包含图标的按钮使用 `buttonRole="icon"`。图标按钮必须是精确的
`34 x 34px` 方形，不使用文字撑开尺寸：

```python
button = QPushButton()
button.setProperty("buttonRole", "icon")
button.setIcon(line_icon("refresh", size=17))
button.setFixedSize(34, 34)
button.setToolTip("刷新")
button.setAccessibleName("刷新")
```

对应 QSS：

```qss
QPushButton[buttonRole="icon"] {
    width: 34px;
    height: 34px;
    min-width: 34px;
    max-width: 34px;
    min-height: 34px;
    max-height: 34px;
    padding: 0;
    background: #ffffff;
    border: 1px solid #d5e5ec;
    border-radius: 8px;
    color: #17394b;
}

QPushButton[buttonRole="icon"]:hover {
    background: #edf7fc;
    border-color: #b9d9e8;
}

QPushButton[buttonRole="icon"]:focus {
    background: #ffffff;
    border-color: #7db9dc;
}

QPushButton[buttonRole="icon"]:pressed {
    background: #dff0f8;
    border-color: #6aa9cc;
}

QPushButton[buttonRole="icon"]:disabled {
    background: #edf2f5;
    border-color: #d5e0e5;
    color: #93a5af;
}
```

图标按钮使用本地 Fluent regular 图标，推荐图标尺寸为 `16–17px`；必须
提供 tooltip 和可访问名称，并保留真实业务回调。它与同一按钮行中的文字
按钮保持 `34px` 外部高度和垂直基线一致。

## 卡片按钮

卡片内按钮采用比页头和表单按钮更紧凑的统一规则，以适应卡片有限的高度。
卡片按钮的业务含义仍使用 `buttonRole` 表达，不使用按钮文字、父级位置或
偶然的 `objectName` 匹配样式。

所有卡片按钮共同遵循以下规则：

- 文字字号为 `12px`。
- 卡片文字按钮的内边距为 `padding: 2px 4px`（上下 `2px`、左右 `4px`），圆角为 `4px`。
- 卡片 Primary、Secondary、浅蓝色和危险按钮统一使用 `padding: 2px 4px`。
- 不显示边框：`border: 0`。
- 不设置固定宽度，宽度由文字、图标和内边距自然撑开。
- 每种按钮都必须有明确的背景色；纯文字按钮例外使用透明背景，并在
  hover 时显示浅蓝色背景。

卡片按钮的语义和默认背景色如下：

| 类型 | `buttonRole` | 默认背景色 | 说明 |
| --- | --- | --- | --- |
| Primary | `primary` | `#1681b5` | 卡片内最主要的操作，文字使用白色 |
| Secondary 白色按钮 | `secondary` | `#ffffff` | 次要操作，文字使用 `#17394b` |
| 浅蓝色按钮 | `tertiary` | `#f4f9fc` | 低强调辅助操作，文字使用 `#234e67` |
| 危险按钮 | `danger` | `#fff7f6` | 删除、断开连接等破坏性操作，文字使用 `#a34c43` |
| 图标按钮 | `icon` | `#ffffff` | 仅包含图标的操作按钮 |

纯文字按钮使用透明背景（`background: transparent`），文字颜色沿用所在
语义；hover 背景统一使用浅蓝色 `#edf7fc`。卡片按钮的 hover、pressed、
focus 和 disabled 状态应沿用对应语义的颜色体系，不能通过增加边框改变
控件几何尺寸。

图标按钮不设置固定宽度或固定高度，图标尺寸为 `20px × 20px`，内边距为
`6px`，尺寸由图标和内边距自然计算；必须提供 tooltip、可访问名称，并保留
真实业务回调。

## 卡片普通标签

卡片普通标签用于表达卡片的分类、能力或其他非状态信息。当前只定义一种
普通标签，后续如有业务差异再增加新的卡片标签样式；不要把普通标签与
`statusRole` 状态标签混用。

普通标签统一遵循以下规则：

- 字体大小为 `11px`，字体颜色为 `#54768a`。
- 背景色为 `#edf5fa`。
- 内边距为上下 `3px`、左右 `6px`，即 `3px 6px`。
- 圆角为 `4px`，不设置边框：`border: 0`。
- 同一行标签之间的水平间距为 `8px`。
- 多行标签之间的垂直间距为 `6px`。

对应的共享 QSS 选择器示例：

```qss
QLabel[cardTagRole="default"] {
    background: #edf5fa;
    color: #54768a;
    border: 0;
    border-radius: 4px;
    padding: 3px 6px;
    font-size: 11px;
}
```

## 表单下拉选择框

所有表单下拉选择框统一使用 `FormComboBox`。下拉选择保留 Qt
`QComboBox` 的数据模型、键盘导航、当前值和信号行为；弹出列表使用共享的
无边框列表视图，不改写业务绑定。

```python
combo = FormComboBox()
combo.addItem('自动团队编排', None)
```

所有符合条件的表单下拉选择框统一使用 `FramePopupComboBox`（`FormComboBox`
的共享实现）。它继续保留 `QComboBox` 的当前值、数据模型和信号行为，但不调用
原生 `QComboBox.showPopup()`；短列表由项目自有的无边框 `QFrame(Qt.Popup)` 承载，
长列表使用带“筛选选项”输入框的项目自有弹出层。

最终视觉规则如下：

- 弹出容器背景为 `#ffffff`，使用 `1px solid #bfd5e1` 的可见边框和 `8px` 圆角；清除 Qt 默认外框和系统投影，避免弹出菜单与页面背景融合。
- 列表视图内边距为 `6px`，列表项最小高度为 `20px`。
- 列表项内边距为 `8px 12px`，默认、hover、selected 和 focus 状态均为
  `border: 0`，圆角统一为 `4px`，文字颜色统一为 `#17394b`。
- hover 和 selected 背景为 `#dff0f8`，不得使用与背景接近的文字颜色。
- 普通下拉菜单最大高度为 `420px`，超出内容使用滚动；选项超过 10 项时，使用带
  “筛选选项”输入框的统一弹出层。
- 条目文字水平左对齐、垂直居中，不能依赖平台默认委托对齐。
- 表单下拉必须清除旧的 `QComboBox QAbstractItemView` 外框、旧的列表项
  圆角和旧的 hover/selected 边框规则；不得通过更晚的覆盖规则掩盖旧样式。

专家目录“专家”tab 的排序下拉框在上述基础上使用紧凑规格：弹出菜单最大高度为
`340px`，列表视图内边距为 `4px 6px`，菜单文字为 `13px`，列表项上下内边距为
`4px`（左右为 `12px`），以减少短菜单的纵向占用；白色背景、可见边框、选中/悬停
颜色和无系统阴影规则保持一致。该菜单不调用原生 `QComboBox.showPopup()`，而是使用
项目自有的 `FramePopupComboBox` 使用无边框 `QFrame(Qt.Popup)` 承载 `QListView`；弹出层启用
`FramelessWindowHint` 和 `NoDropShadowWindowHint`，由 `QFrame` 统一绘制白色背景、
可见边框和 `8px` 圆角，避免 `QComboBoxPrivateContainer` 的直角底板与平台投影。

对应的共享弹出列表样式为：

## 状态标签

状态标签使用控件动态属性 `statusRole` 表达语义，不使用状态文字或父级位置匹配样式。标签统一遵循以下几何规则：

- 字体大小为 `12px`。
- 内边距为 `4px`，四角圆角为 `4px`。
- 不显示边框：`border: 0`。
- 字体颜色与背景色保持同色系，字体使用偏深色，背景使用偏浅色。

可用状态角色及颜色如下：

| `statusRole` | 用途 | 浅色背景 | 深色文字 |
| --- | --- | --- | --- |
| `primary` | 主要进行中状态 | `#eaf3ff` | `#2f6fb3` |
| `success` | 成功、已完成状态 | `#e9f8ef` | `#277a4b` |
| `danger` | 失败、取消或危险状态 | `#fff0ee` | `#a34c43` |
| `info` | 信息、排队或普通状态 | `#edf7fc` | `#236b91` |
| `warning` | 等待补充、部分完成或提醒状态 | `#fff7e6` | `#94651f` |

对应的共享 QSS 选择器示例：

```css
QLabel[statusRole="success"] {
    background: #e9f8ef;
    color: #277a4b;
    border: 0;
    border-radius: 4px;
    padding: 4px;
    font-size: 12px;
}
```

```qss
QListView {
    border: 0;
    background: #ffffff;
    padding: 6px;
    outline: 0;
}

QListView::item {
    min-height: 20px;
    padding: 8px 12px;
    border: 0;
    outline: 0;
    border-radius: 4px;
}

QListView::item:hover,
QListView::item:selected,
QListView::item:focus {
    background: #edf7fc;
    border: 0;
    outline: 0;
    border-radius: 4px;
}
```

Qt 的 `QComboBoxPrivateContainer` 弹出容器必须显式设置可见边框，并使用
`Qt.NoDropShadowWindowHint` 清除平台阴影；仅设置 `QListView` 的 QSS 不足以
清除平台样式绘制的外框或右下投影。

## 修改前的清理规则

应用新的语义样式前，必须移除或替换会竞争该契约的旧规则：

1. 清除按钮原有的对象名专属样式，以及按按钮文字或父级位置匹配的选择器。
2. 清除按钮自身的 `setStyleSheet()` 内联样式；若必须保留功能性样式，
   应迁移为统一的语义选择器。
3. 清除冲突的固定宽度、最小/最大宽度、固定高度、最小高度、padding、
   margin 和不兼容的 size policy。
4. 不要在旧规则后追加一个更晚的覆盖规则来掩盖冲突；最终只能保留一个
   明确的语义样式来源。
5. 保留已有的点击回调、信号连接、权限控制、可见性规则和业务语义。

## 验收标准

静态检查和运行时检查分开记录。运行时应在代表性的窄、宽窗口中完成
`processEvents()` 后验证：

- 控件实际高度为 `34px`，相邻页头控件上下边线对齐。
- 按钮宽度随文字自然变化，水平内边距为 `12px`。
- default、hover、focus、pressed、disabled 五种状态均可触发并符合
  颜色、边框和文字规范。
- focus 不改变控件几何尺寸或导致同一行其他控件移动。
- 检查旧对象名、内联 QSS 和尺寸覆盖没有重新赢得样式优先级。
