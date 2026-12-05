# 前台双 UI 内核与主题切换（daisyUI / FlyonUI）

脚手架前台支持两套 UI 内核，通过环境变量统一配置，用于构建不同主题、不同观感的业务系统，避免各系统界面雷同。

## 环境变量

| 变量 | 取值 | 默认 | 说明 |
| --- | --- | --- | --- |
| `FRONTEND_UI` | `daisyui` / `flyonui` | `daisyui` | 前台 UI 内核 |
| `FRONTEND_THEME` | 见下表 | 内核默认主题 | 主题预设，必须属于所选内核 |

非法取值或跨内核组合（如 `FRONTEND_UI=daisyui` + `FRONTEND_THEME=shadcn`）启动即报 `ImproperlyConfigured` 并列出合法值。配置范式与后台 `ADMIN_UI` 一致。

## 主题预设

| 内核 | FRONTEND_THEME | 风格特征 |
| --- | --- | --- |
| daisyui | `light`（默认） | 冷白底、蓝色 primary |
| daisyui | `dark` | 深色兜底 |
| daisyui | `corporate` | 商务蓝低饱和、小圆角、平面边框感、紧凑 |
| daisyui | `warm` | 琥珀陶土 primary + 暖白底 + 墨绿 accent、大圆角软阴影、宽松（自定义主题） |
| flyonui | `shadcn`（默认） | zinc 中性灰近黑 primary、1px 边框主导、紧凑 |
| flyonui | `luxury` | 深黑底 + 金色 primary、衬线字体 premium 质感 |
| flyonui | `soft` | 粉紫 pastel、大圆角大软阴影、圆体字 |
| flyonui | `light` / `dark` | 兜底 |

主题注册名三者同一字符串：CSS `@plugin ... themes` 注册名 = `FRONTEND_THEME` 合法值 = `<html data-theme>` 值，无映射表。名单唯一数据源为 `utils/frontend_theme.py` 的 `FRONTEND_THEME_PRESETS`，与 CSS 产物的一致性由 `tests/test_frontend_theme.py` 的产物选择器守护测试保证。

## 机制

### 构建：双入口双产物

两插件都定义 `.btn`、`.card` 等同名语义类，不能编译进同一文件，因此各自独立入口与产物：

| 入口 | 产物 | 内核 |
| --- | --- | --- |
| `static/css/base.css` | `static/css/dist/base.css` | daisyUI |
| `static/css/flyonui.css` | `static/css/dist/flyonui.css` | FlyonUI |

- 公共兜底样式（裸控件、`.form-error`）与消息提示进出动画（`.toast-card`）在 `static/css/_shared.css`，两入口共同 import，全部使用语义色。
- `make css`（`npm run build`）一次编译两套产物；`make css-watch` 用 `concurrently` 双 watch（跨平台，Windows 用 `npm run dev:win`）。
- `flyonui.js`（dropdown 等交互组件运行时）由 build 脚本从 `node_modules/flyonui/flyonui.js` 复制到 `static/js/dist/flyonui.js`（与 echarts 同款做法，含存在性断言）。
- Docker 镜像构建期固化 CSS，两套产物均已预编译并整目录 COPY；运行时改 `.env` 只切换引用，不重编译。

### 运行时：settings 驱动

`config/settings/base.py` 调用 `utils/frontend_theme.py`（纯函数，import 期不读 env）生成：

- `FRONTEND_CSS`：当前内核产物路径，`templates/base.html` 以 `{% static FRONTEND_CSS %}` 引用；
- `FRONTEND_JS`：当前内核附加 JS（flyonui 为 `js/dist/flyonui.js`），defer 注入；
- `FRONTEND_FORM_CLASSES`：表单控件类串，业务 forms 在 `__init__` 期读取；
- `FRONTEND_TABS_CLASS`：tabs 容器变体类（daisyui `tabs-box` / flyonui `tabs-bordered`）；
- `FRONTEND_ALERT_BASE_CLASS`：消息提示 Toast 基类（daisyui 实心 `alert` / flyonui 浅色 `alert alert-soft`），`alert-{info,success,warning,error}` 后缀两内核共享；
- `<html data-theme="{{ FRONTEND_THEME }}">` 激活主题。

`utils.context_processors.frontend_ui` 将上述变量注入所有模板。

### 模板：内核覆盖层

```
TEMPLATES["DIRS"] = [templates/ui/<FRONTEND_UI>, templates]
```

- 默认层（`templates/`、各 app 模板）保持内核无关：只用两库同构的共享语义类子集。
- 差异组件放覆盖层 `templates/ui/flyonui/includes/`（当前为 navbar、pagination），同名模板优先命中覆盖层。`templates/ui/daisyui/` 预留。
- FlyonUI 缺失但默认层在用的类（`btn-ghost`、表格行 `hover`、`footer-vertical/horizontal`）已在 `static/css/flyonui.css` 以 `@utility` 兼容层按 FlyonUI 等价实现补齐。

## 业务开发约定

1. **只用共享语义子集**：`btn / btn-primary / btn-outline / btn-sm / btn-xs`、`card / card-body / card-title / card-actions`、`alert alert-{error,success,warning,info}`、`badge`、`input / select / textarea`、`table`、`tabs / tab / tab-active`（容器变体用 `{{ FRONTEND_TABS_CLASS }}`）、`menu`、`link link-hover`、`avatar`、`divider`、`navbar`、`footer-title`，颜色一律语义色（`base-100/200/300`、`base-content`、`primary`、`error` 等），不写死 gray/red 等调色板类。文件控件类取 `settings.FRONTEND_FORM_CLASSES["file_input"]`（daisyUI 为 `file-input`，FlyonUI 复用 `input`）。
2. **内核差异组件进覆盖层**：需要某内核独有组件（如 FlyonUI JS dropdown）时，在 `templates/ui/<kernel>/` 放同名覆盖版，保持链接、context 契约与默认层一致；不要在业务模板里写 `{% if FRONTEND_UI == ... %}` 分支。
3. **表单控件类**：统一取 `settings.FRONTEND_FORM_CLASSES`，不写死类常量；不使用 daisyUI v4 遗留类（`input-bordered`、`form-control`、`label-text`、`tabs-boxed` 等，v5 已失效）。
4. **htmx 局部刷新**：FlyonUI 交互组件（dropdown 等）依赖 JS 初始化；htmx swap 新内容后需调用 `window.HSStaticMethods.autoInit()`（daisyUI 内核无此需求，调用前判断 `window.HSStaticMethods` 存在）。
5. **确认弹窗**：`includes/confirm_modal.html` 为自定义遮罩 + `hidden/flex` 契约（`common.js` 驱动），两内核通用，不接 FlyonUI modal JS。
6. **消息提示**：统一由 `includes/messages.html` 的右上角 Toast 浮层承载（`layouts/frontend.html` 末尾引入，脱离文档流，`pt-20` 避开 sticky 导航栏），服务端 Django messages 自动渲染，自右侧滑入展示 3 秒后渐隐；异步场景调用 `window.showToast(text, level)`（level 取 `success/error/warning/info`），不另建提示条或弹窗。基类一律取 `FRONTEND_ALERT_BASE_CLASS`，级别后缀与图标用 `message.tags|toast_level` 归一，不在模板写内核分支。条目宽度随文案自适应（`min-w-48` 保底、`max-w-sm` 处换行，不截断），模板与 `common.js` 的条目类名由 `test_toast_item_classes_stay_in_sync_between_template_and_js` 守护一致。文案统一「动作结果 + 必要下一步」，如「个人资料已保存」「密码修改成功，请使用新密码重新登录」，长标题用 `Truncator(...).chars(24)` 截断后再入库提示。

## 页面布局约定

1. **全宽布局**：`layouts/frontend.html` 的 main / footer 与 navbar 内层均布满视口宽度，仅保留 `px-4 lg:px-6` 边距，不使用 `max-w-*` 居中容器；messages 为 `fixed` 右上角浮层，不占文档流。页面内部按需自控内容宽度（如窄表单 `max-w-xl mx-auto`）。
2. **前台不放管理型入口**：前台导航与页面只面向普通用户；文件管理、审计日志等管理能力统一由 Django Admin 后台承载。前台 navbar 中间导航仅"首页"，右侧为铃铛消息预览（未读角标 + 最近消息，条目跳个人中心）与用户下拉（个人中心 / 消息通知 / 后台管理（staff 可见）/ 退出登录）。
3. **个人中心 Tab 扩展**：`apps.accounts/views.py` 的 `PROFILE_TABS` 注册表声明 `{id, label, template}`；业务模块（通知 / 订单 / 审核 / 收藏等）扩展时追加条目并提供模板片段，数据在 `profile_view` 组装，`profile.html` 骨架（左 3 : 右 7 分栏、Alpine 切换、hash 保持）不变。头像更新走 `accounts:avatar` JSON 即时上传端点，页面头像与 navbar 头像通过 `[data-avatar-box]` 约定局部刷新。消息通知无独立前台页面：铃铛面板条目跳 `个人中心?nid=<pk>#tab=notifications`，由服务端"打开即已读"并展开该条；Tab 内展开未读消息经 fetch 调 `notifications:mark_read`（`X-Requested-With: fetch` 返回 JSON），并同步更新 `[data-unread-badge]` 角标。

## 新增主题步骤

1. 在对应 CSS 入口的 `@plugin ... { themes: ... }` 注册主题名；自定义主题用 `@plugin "daisyui/theme"` / `@plugin "flyonui/theme"` 块定义变量（参考 `base.css` 的 `warm`）。
2. 在 `utils/frontend_theme.py` 的 `FRONTEND_THEME_PRESETS` 对应内核下登记同名条目与风格说明。
3. 如需差异化字体，在入口文件写 `[data-theme="<name>"] { --font-sans: ... }` 系统字体回退栈。
4. `make css && make test`（产物选择器守护测试会校验名单一致）。

**字体策略**：使用系统字体回退栈，不依赖 Google Fonts 等外部 CDN（大陆网络环境）；差异靠字重、字距、圆角、密度表达。自托管 @fontsource 字体列为后续可选项。

## 排除项

- `apps/licensing/templates/licensing/{activation,blocked}.html`：授权激活/拦截页使用独立内联样式，需在任意内核配置下保持中性可读，故不参与内核切换。
- 后台（Django Admin）由 `ADMIN_UI` 独立控制，与前台内核互不影响。

## 已知代价

两入口的 `@source` 均扫描全部模板（含对方内核覆盖层），对方内核的少量工具类会互入产物，仅增加少许体积，无功能影响。

## 种子数据

本批为纯基础设施改造（构建链、装配层、模板样式），未新增或修改业务模型、字典与业务流程，`seeds/` 无需变更。

## 验证

```bash
make format && make lint && make check && make test && make css
# 切换内核目检：
FRONTEND_UI=flyonui FRONTEND_THEME=luxury make run
```

测试见 `tests/test_frontend_theme.py`：校验参数化、双内核装配断言、context 注入、表单控件类接线、2 内核渲染冒烟矩阵（含覆盖层生效断言）、CSS 产物主题选择器守护。