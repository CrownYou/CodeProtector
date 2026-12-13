# @@TITLE@@ 开发文档（Python / 一机一码加壳）

> 本文档由「一机一码授权工具」的「生成 Python 测试代码」自动生成。
>
> 目标读者：
>
> 1. **人**：照着文档就能继续开发、调试、加壳、发证；
> 2. **AI Agent**：能快速找到文件、接口契约、命令和禁止事项。
>
> 建议先读第 0、3、4、5、12 节，再动手改代码。

---

## 0. AI Agent 快速契约

| 项目 | 规则（Python f-string，不是固定文件名） | 本示例程序中的实际值 |
|---|---|---|
| 业务入口 | `f"{软件目录}/主程序.py"` 里的 `def main()` | `@@TITLE@@/主程序.py` |
| 运行器契约 | `f"{软件目录}/context.py"`，必须和主程序同目录 | `@@TITLE@@/context.py` |
| 收费功能 | `f"src/func_{代号}.py"`，入口 `def run()` | @@PAID_PATHS@@ |
| 功能代号 | `f"{功能文件名.removeprefix('func_').removesuffix('.py')}"` | @@FEATURE_CODES@@ |
| 免费功能 | `f"src/free_<序号>.py"`，入口 `def run()` | @@FREE_LIST@@ |
| 是否 import 启动器 | **禁止** | 没有 |
| 是否读授权文件 | **禁止** | 没有 |
| 是否自己调 `context.configure` | **禁止**（测试除外） | 没有 |
| 是否把私钥写进程序 | **禁止** | 没有 |

> 表中的 `f"{...}"` 是 **Python f-string 形式的规则模板**，不是要原样抄写的固定文件名。
>
> `功能文件名` = `func_<代号>.py`；`软件目录` = 本项目的目录名。
>
> 换一个项目时，把 `{软件目录}`、`{代号}` 换成自己的值即可。
>
> 例如本示例的软件目录是 `@@TITLE@@`，所以业务入口规则展开为：
> `@@TITLE@@/主程序.py`；
> 功能 `export` 的规则展开为：
> `src/func_export.py`。

### 0.1 机器可直接执行的检查

```powershell
# 1. 主程序入口是否存在
Select-String -Path "主程序.py" -Pattern "def main"

# 2. 收费功能入口是否存在
Get-ChildItem "src\func_*.py" |
  Select-String -Pattern "def run"

# 3. 是否错误地 import 启动器/授权核心
Select-String -Path "主程序.py","src\func_*.py" -Pattern "import 启动器|import 授权核心"

# 4. 语法检查
python -m py_compile 主程序.py context.py src\func_*.py
```

### 0.2 固定事实

- 免费功能：@@FREE_LIST@@
- 收费功能：@@PAID_LIST@@
- 收费功能数量：@@FEATURE_COUNT@@ 个
- 功能代号发布后不能改名、不能复用；老授权里记录的是代号。

---

## 1. 目录结构

### 1.1 源码目录（开发时）

```text
@@TITLE@@/
  主程序.py           业务入口，def main()
  context.py          壳注入运行器的契约文件
  src/
@@FEATURE_TREE@@
@@FREE_TREE@@
  lib/
    UI.py             免费/收费功能共用的界面渲染
  说明.txt            生成时的简短说明
  开发文档.md          本文档
```

### 1.2 加壳后的交付目录

```text
@@TITLE@@_dist/
  启动器.py            验授权、注入 runner、解密并启动主程序
  授权核心.py          授权窗口/状态/格式化的共享代码
  licensing/           协议、指纹、存储、token、featurekit
  配置.json            产品标识/公钥声明/主程序映射/功能清单
  功能清单.json        客户端显示名和说明（加壳时从源码生成）
  main.bin             主程序加密后的文件
  程序密钥.bin         主程序解密密钥
  src/
    free_*.py          免费功能，单独文件，明文
    辅助模块.py         主程序/功能依赖的模块，明文
  lib/UI.py            免费功能/收费功能共用的界面
  data/、图片等        依赖文件，按相对路径复制
  mod/
    <代号>.bin         每个收费功能的加密文件
  授权/
    license.dat        机器绑定授权状态
  授权查看.pyw         查看授权、复制身份码、续期
```

### 1.3 文件职责

| 文件 | 作用 | 谁维护 |
|---|---|---|
| `主程序.py` | 按钮、窗口、业务入口；导入 `free_*` 和 `func_*` | 开发者 |
| `context.py` | 保存壳注入的 runner；提供 `run_feature()` | 开发者/壳契约 |
| `src/free_<序号>.py` | 单个免费功能，入口 `run()`，明文发布 | 开发者 |
| `src/func_<代号>.py` | 单个收费功能的实现，入口 `run()` | 开发者 |
| `src/其他模块.py` | 辅助模块，随依赖复制进 dist | 开发者 |
| `lib/UI.py` | 免费/收费功能共用的界面渲染 | 开发者 |
| `说明.txt` | 生成器写的上手步骤 | 生成器 |
| `开发文档.md` | 本文档 | 生成器 |
| `启动器.py` | 验授权、解密主程序、加载功能 | 加壳工具生成 |
| `授权核心.py` | 激活/状态/功能列表等 UI | 加壳工具生成 |
| `功能清单.json` | 客户看到的显示名、说明、分组 | 加壳工具从源码生成 |
| `licensing/` | 密码学、机器指纹、授权存储 | 加壳工具生成 |
| `配置.json` | 运行时映射，**不要手改** | 加壳工具生成 |
| `main.bin` / `mod/*.bin` | 加密数据 | 加壳工具生成 |
| `授权/license.dat` | 客户授权状态 | 客户激活时生成 |

---

## 1.1 目录规范

### 1.1.1 推荐结构

```text
我的软件/
  主程序.py            业务入口，def main()
  context.py           壳注入契约
  requirements.txt     第三方依赖清单
  src/
    free_*.py          免费功能，单独文件
    func_*.py          收费功能，单独文件
    ui.py              自己写的共享界面代码
    helpers.py         自己写的辅助模块
    ui/                或做成包
      __init__.py
      window.py
  assets/              图片、图标等
  data/                JSON、SQLite 等数据文件
```

### 1.1.2 不推荐放源码的目录

| 目录 | 常规用途 | 是否放业务源码 |
|---|---|---|
| `bin/` | 可执行文件、构建产物 | 不推荐 |
| `obj/` | 编译中间文件 | 不推荐 |
| `build/` | 构建输出 | 不推荐 |
| `dist/` | 打包产物 | 不推荐 |
| `__pycache__/` | Python 缓存 | 不推荐 |
| `.venv/`、`venv/` | 虚拟环境 | 不推荐 |

### 2.3 `src/` 和 `lib/` 的区别

- `src/`：项目自己的源代码，最推荐；
- `lib/`：第三方库或公共库，也可以放共享模块，但不是 Python 的标准源码目录；
- 自己写的 UI 更推荐 `src/ui.py` 或 `src/ui/`。

> 本示例生成器把共享 UI 放在 `lib/UI.py`，**仅用于演示“依赖文件夹是否会被打包”**，不是必须遵循的目录规范。正式项目建议放到 `src/UI.py` 或 `src/ui/`。

---

## 2. 四个角色

| 角色 | 文件 | 职责 | 不负责什么 |
|---|---|---|---|
| 壳（启动器） | `启动器.py` | 验授权、注入 runner、解密主程序 | 不画业务界面 |
| 授权核心 | `授权核心.py` / `licensing/` | 激活窗口、功能状态、token 校验 | 不执行业务 |
| 契约 | `context.py` | 保存 runner，暴露 `run_feature` | 不读私钥/授权文件 |
| 业务 | `主程序.py` | 窗口、按钮、调用免费功能和收费功能 | 不验签、不解密 |
| 免费功能 | `src/free_<序号>.py` | 免费逻辑，入口 `run()` | 不检查授权 |
| 收费功能 | `src/func_<代号>.py` | 真正的收费逻辑，入口 `run()` | 不检查授权 |

---

## 3. 启动流程

### 3.1 未加壳开发时

```text
python 主程序.py
  → main()
  → 创建 Tk 窗口
  → 免费按钮可用
  → 收费按钮调用 run_feature()
  → context._runner 为 None → RuntimeError
```

这说明：**收费功能必须通过启动器运行**，直接运行主程序只能测免费界面。

如果想只调界面，可以临时注入假 runner：

```python
import context
context.configure(lambda code, *args, **kwargs: print("fake:", code))
```

发布前删除这段临时代码。

### 3.2 加壳后的完整流程

```text
客户双击 启动器.py
  → 读取 配置.json，用内置公钥验产品声明
  → 读取 授权/license.dat，校验产品/机器/到期
  → 未激活：激活窗口 / 免费体验
  → 构造 feature_runner(code)
  → context.configure(feature_runner) 注入一次
  → 解密 main.bin，调用主程序 main()
  → 客户点收费按钮
  → 业务调用 run_feature("代号")
  → runner 检查该代号是否授权
      ├─ 有：解密 mod/<代号>.bin，执行其 run()
      └─ 无：抛 FeatureUnavailable
  → 业务捕获异常，提示用户
```

### 3.3 壳只负责“门”和“钥匙”

壳不创建菜单、不画业务窗口、不理解业务数据。菜单、按钮、业务流程全部在 `主程序.py`。

---

## 4. `context.py` 接口详解

业务代码只应依赖 `context.py`，不要 `import 启动器` 或 `import 授权核心`。

### 4.1 `run_feature(code, *args, **kwargs)`

执行一个收费功能。

- `code`：功能代号，例如 `export`；
- 必须和 `src/func_export.py` 的文件名、授权里的代号一致；
- 返回值就是功能模块 `run()` 的返回值；
- 未授权/过期时抛 `FeatureUnavailable`；
- 如果没有通过启动器运行（`_runner is None`），抛 `RuntimeError`。

示例：

```python
from context import FeatureUnavailable, run_feature

def paid_export():
    try:
        return run_feature("export")
    except FeatureUnavailable as error:
        messagebox.showwarning("该功能未授权", str(error))
```

### 4.2 `FeatureUnavailable`

```python
class FeatureUnavailable(Exception):
    def __init__(self, code, reason):
        ...
        self.code = code
        self.reason = reason
```

| 属性 | 类型 | 含义 |
|---|---|---|
| `code` | `str` | 功能代号 |
| `reason` | `str` | 给用户看的原因（未开通/已过期/整份到期） |
| `str(error)` | `str` | `原因（代号）` 格式 |

只捕获 `FeatureUnavailable`，不要吞掉后伪造成功。

### 4.3 `configure(runner, status_provider=None, license_dialog_provider=None)` / `reset()`

| 函数 | 谁调用 | 作用 |
|---|---|---|
| `configure(runner, status_provider=None, license_dialog_provider=None)` | 启动器在跑主程序前调用一次 | 注入 runner、授权状态接口和授权窗口接口 |
| `reset()` | 测试 | 清掉 runner 和状态接口 |
| `run_feature()` | 业务 | 通过 runner 执行收费功能 |

业务代码**不要**自己调 `configure()`；只有测试才用。

### 4.4 `_runner`

模块级私有变量，默认 `None`。

- 不能在业务里直接读写；
- 由 `configure()` 写入；
- 测试时可临时注入假函数。

### 4.5 授权状态 / 剩余时间接口

业务程序**不关闭**时，也可以随时查询授权是否还有效。每次调用都会让壳重新校验，不使用启动时的缓存。

#### 函数签名

| 接口 | 返回类型 | 返回值示例 | 中文含义 |
|---|---|---|---|
| `license_status()` | `dict` | `{"ok": True, "message": "授权有效", "entitlement": ...}` | 完整授权状态快照，含是否有效、授权对象、剩余天数和回拨状态 |
| `is_activated(feature: str \| None = None)` | `bool` | `True` / `False` | 整份授权当前有效，或指定功能当前仍可用 |
| `remaining_seconds(feature: str \| None = None)` | `int \| None` | `604800`、`0`、`None` | 剩余秒数；`0` 表示到期/未开通，`None` 表示开发模式 |
| `remaining_text(feature: str \| None = None)` | `str` | `"剩余 7 天"`、`"授权已到期"`、`"开发模式（不限时）"` | 可直接显示在界面上的中文剩余时间 |
| `clock_warning()` | `str` | `""`、`"检测到第 1 次异常回拨；..."` | 只返回异常回拨警告；正常时为空字符串 |
| `rollback_strikes()` | `int` | `0`、`1`、`2`、`3` | 累计异常回拨次数；第三次会触发封禁 |
| `is_revoked()` | `bool` | `True` / `False` | 是否已因第三次异常回拨被封禁 |

`feature` 不传时表示**整份授权**；传入功能代号时表示**该功能**。

#### `license_status()`

返回完整状态字典，常用字段：

```python
{
    "ok": True,                 # bool，整份授权是否有效
    "message": "授权有效",       # str，给用户看的说明
    "entitlement": <Entitlement>, # 授权对象；未激活时为 None
    "kind": "paid",             # "paid" 或 "trial"
    "is_trial": False,          # bool
    "days_left": 7,             # int
    "permanent": False,         # bool
    "now": 1790000000.0,        # 壳计算的有效时间（UTC 秒）
    "clock_warning": "",        # str，前两次异常回拨的警告
    "rollback_strikes": 0,      # int，累计异常回拨次数
    "revoked": False,           # bool，第三次异常后为 True
    "summary": "正式授权，剩余 7 天"  # str
}
```

未激活时示例：

```python
{
    "ok": False,
    "message": "尚未激活",
    "entitlement": None,
    "activated": False
}
```

开发模式示例：

```python
{
    "ok": True,
    "dev": True,
    "message": "开发模式",
    "entitlement": None
}
```

`license_status()` 返回的是“当前这一刻”的状态；不要缓存结果后长期使用。

#### `is_activated(feature=None)`

```python
if not is_activated():
    print("整份授权无效")          # 整份授权不可用

if not is_activated("export"):
    print("export 功能未开通或已到期")  # 指定收费功能不可用
```

返回 `True` 的条件：

- 整份授权有效；
- 如果传了 `feature`，该功能仍在有效期内；
- 开发模式直接返回 `True`。

#### `remaining_seconds(feature=None)`

```python
seconds = remaining_seconds("report")
if seconds is None:
    text = "开发模式"
elif seconds <= 0:
    text = "授权已到期"
else:
    text = "剩余 %d 秒" % seconds
```

| 返回值 | 含义 |
|---|---|
| `604800` | 还剩 7 天 |
| `0` | 已到期、未激活或功能未开通 |
| `None` | 开发模式，不受授权时间限制 |

#### `remaining_text(feature=None)`

适合直接放到标签、状态栏：

```python
from context import remaining_text

# 返回可直接显示的中文文字
label.configure(text=remaining_text("export"))
```

| 返回值示例 | 场景 |
|---|---|
| `"剩余 7 天"` | 正常有效 |
| `"授权已到期"` | `0` 秒 |
| `"开发模式（不限时）"` | 开发模式 |

#### `clock_warning()` / `rollback_strikes()` / `is_revoked()`

只读取异常回拨相关状态，不包含“正式授权，剩余 N 天”这类普通状态文字：

```python
from context import clock_warning, is_revoked, rollback_strikes

# 只取异常回拨警告，不包含普通授权状态
warning = clock_warning()
if warning:
    warning_label.configure(text=warning)   # 显示回拨警告

# 累计异常次数：0 / 1 / 2 / 3
if rollback_strikes() >= 2:
    hint.configure(text="再发生一次异常回拨将停止收费授权")

# 第三次异常后为 True，收费功能应停用，免费功能保留
if is_revoked():
    paid_button.configure(state="disabled")
```

| 接口 | 说明 |
|---|---|
| `clock_warning()` | 只返回回拨警告；正常时返回 `""` |
| `rollback_strikes()` | 累计异常回拨次数，第三次为 `3` |
| `is_revoked()` | 第三次异常回拨后为 `True`，收费功能应停用；免费功能保留 |

#### 完整用法

```python
from context import (clock_warning, is_activated, is_revoked,
                     remaining_seconds, remaining_text)

# 指定收费功能当前是否可用
if not is_activated("export"):
    messagebox.showwarning("功能不可用", "授权已到期")
else:
    # 显示剩余天数和回拨警告
    status_label.configure(text=remaining_text("export"))
    warning_label.configure(text=clock_warning())
    # 第三次异常回拨后封禁收费功能
    if is_revoked():
        status_label.configure(text="授权已封禁")
```

示例程序的功能窗口会每秒调用这些接口；期限到了自动关闭窗口。业务代码也可以在自己的 `after()` / 定时器里使用同样的方式。

### 4.6 在业务程序里打开授权窗口

不用再让客户双击 `授权查看.pyw`。业务程序可以直接调用：

```python
from context import show_license_dialog

changed = show_license_dialog(parent)
```

- `parent`：Tkinter 的窗口/Toplevel，或 PyQt/PySide 的 `QWidget`；
- 返回值：`True` 表示本次发生了激活/续期；
- 客户关闭窗口但没有激活时返回 `False`；
- 窗口里仍然可以查看功能、复制身份码、粘贴新授权码。

#### Tkinter 主程序

```python
import tkinter as tk
from context import show_license_dialog

root = tk.Tk()

def open_license():
    if show_license_dialog(root):
        refresh_license_ui()      # 激活后刷新自己的状态显示

tk.Button(root, text="授权状态", command=open_license).pack()
root.mainloop()
```

生成的示例程序已经在标题下面放了「授权状态」按钮。

#### PyQt / PySide 主程序

直接传当前窗口（`QMainWindow` / `QWidget`）即可，不需要把 Tk 窗口塞进 Qt：

```python
from PySide6.QtWidgets import QMainWindow, QPushButton
from context import show_license_dialog


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        button = QPushButton("授权状态", self)
        button.clicked.connect(self.open_license)

    def open_license(self):
        changed = show_license_dialog(self)
        if changed:
            self.refresh_license_ui()
```

支持：

```text
PyQt5 / PyQt6
PySide2 / PySide6
```

程序会自动识别父窗口属于哪个 Qt 绑定，使用对应的 Qt 对话框；不会创建 Tk 根窗口。

#### 注意事项

- 必须在**主线程**调用，和普通窗口一样；
- 业务程序必须通过启动器运行，`context` 才注入了授权窗口接口；
- 直接 `python 主程序.py` 时调用会提示“授权窗口接口不可用”，这是正常的；
- 如果业务程序使用 wxPython/其他 GUI，当前没有原生适配，仍可保留 `授权查看.pyw` 作为独立入口。

### 4.7 功能名称写在功能源码里

功能文件顶部写：

```python
FEATURE_TITLE = "导出 Excel"
FEATURE_DESCRIPTION = "把当前账本导出为 .xlsx"
FEATURE_GROUP = "数据"
```

- `FEATURE_TITLE` 或 `FEATURE_NAME`：客户看到的名称；
- `FEATURE_DESCRIPTION`：一句话说明，可空；
- `FEATURE_GROUP`：可选分组；
- 也支持 `FEATURE_INFO = {"name": "...", "description": "...", "group": "..."}`；
- 只读模块顶层的字面量，不 import、不执行功能代码。

加壳时自动读取，生成 `功能清单.json`，客户端查看器显示：

```text
导出 Excel
把当前账本导出为 .xlsx
代号 export
```

没有写元数据的老功能，按以下顺序兜底：

```text
手动别名 → 源码名称 → 常见代号预设 → 代号美化
```

手动别名优先；源码名是默认值，没有手动别名时才使用。改了代码里的名字，下次扫描会更新默认名，但已有手动别名会继续保留。

---

## 5. 文件与对象参考

### 5.1 `主程序.py` 与免费功能文件

#### 5.1.1 免费功能

免费功能单独放在 `src/free_<序号>.py`，例如：

```python
# src/free_1.py
from tkinter import messagebox

def run():
    messagebox.showinfo("@@TITLE@@", "看余额：免费功能执行成功")
```

主程序里自动生成：

```python
from free_1 import run as free_1

tk.Button(body, text="看余额", command=free_1)
```

| 成员 | 说明 |
|---|---|
| `src/free_1.py` | 免费功能文件，明文发布 |
| `run()` | 免费功能入口；主程序用别名导入 |
| `messagebox.showinfo` | 弹出信息框；父窗口可省略 |

免费功能不要写成 `func_*.py`，也不要走 `run_feature`。

#### 5.1.2 收费包装函数

生成器生成类似：

```python
def paid_export():
    try:
        return run_feature("export")
    except FeatureUnavailable as error:
        messagebox.showwarning("该功能未授权", str(error))
```

| 部分 | 作用 |
|---|---|
| `paid_export` | 按钮命令；名字可以改，代号不能错 |
| `run_feature("export")` | 请求壳执行功能 |
| `try/except FeatureUnavailable` | 授权失败时提示，不崩溃 |
| `return` | 把功能返回值交给调用方 |

一个收费按钮对应一个 `paid_<代号>()`，故意保持简单。

#### 5.1.3 `main()`

```python
def main():
    root = tk.Tk()
    root.title("@@TITLE@@")
    root.minsize(360, 0)
    root.resizable(True, True)
    ...
    root.mainloop()
```

| 对象/属性/方法 | 作用 |
|---|---|
| `tk.Tk()` | 创建根窗口/Tk 事件循环 |
| `root.title(...)` | 窗口标题 |
| `root.minsize(...)` | 最小尺寸 |
| `root.resizable(True, True)` | 允许横纵缩放 |
| `tk.Label` | 标题文字 |
| `Label.pack()` | 布局 |
| `tk.Frame` | 按钮容器 |
| `tk.Button` | 按钮 |
| `Button.command` | 点击回调 |
| `Button.width` | 按钮宽度 |
| `root.mainloop()` | 进入事件循环 |
| `root.destroy()` | 关闭窗口 |

按钮对象只保存 `text` 和 `command`；业务状态应放在函数/类里，不要依赖按钮对象。

### 5.2 `context.py` 对象

| 对象/函数 | 类型 | 作用 |
|---|---|---|
| `_runner` | `callable` 或 `None` | 壳注入的运行器 |
| `FeatureUnavailable` | `Exception` 子类 | 未授权异常 |
| `FeatureUnavailable.code` | `str` | 功能代号 |
| `FeatureUnavailable.reason` | `str` | 失败原因 |
| `FeatureUnavailable.__init__` | `method` | 保存 code/reason，并生成异常消息 |
| `configure` | `function` | 注入 runner |
| `reset` | `function` | 清空 runner |
| `run_feature` | `function` | 调用 runner；未注入则 RuntimeError |

### 5.3 `src/func_<代号>.py` 对象

```python
def run(*_args, **_kwargs):
    messagebox.showinfo(...)
    return True
```

| 成员 | 说明 |
|---|---|
| `run` | 功能入口；默认无参调用 |
| `*_args` / `**_kwargs` | 允许业务传入参数，示例忽略 |
| 返回值 | 交给 `run_feature` 的调用方 |

功能模块是独立文件，加壳后加密成 `mod/<代号>.bin`；文件里不要再检查授权。

---

## 6. 功能清单

### 6.1 免费功能

| 按钮 | 实现 | 是否加密 | 是否要授权 |
|---|---|---|---|
@@FREE@@

### 6.2 收费功能

| 按钮 | 代号 | 文件 |
|---|---|---|
@@PAID@@

> `core` 是启动器的免费基础功能，不是 `func_*.py`，不要创建 `src/func_core.py`。

---

## 7. 新增一个收费功能

以新增代号 `invoice` 为例。

### 7.1 新建文件

`src/func_invoice.py`：

```python
# -*- coding: utf-8 -*-
"""发票功能。"""
from tkinter import messagebox

def run(*_args, **_kwargs):
    messagebox.showinfo("发票", "发票模块执行成功")
    return True
```

### 7.2 主程序加包装函数

```python
def paid_invoice():
    try:
        return run_feature("invoice")
    except FeatureUnavailable as error:
        messagebox.showwarning("该功能未授权", str(error))
```

### 7.3 加按钮

```python
tk.Button(
    body, text="发票（收费）", width=24, command=paid_invoice
).pack(pady=3)
```

### 7.4 本地测试

```powershell
python -m py_compile 主程序.py src\func_invoice.py
python 主程序.py
```

未加壳时点按钮会提示“程序没有通过启动器运行”，这是正常的；要测授权流程必须加壳后用启动器。

### 7.5 加壳

1. 「设置」→「给 Python 加壳」；
2. 「① Python 加壳」选 `主程序.py`；
3. 扫描，确认出现 `invoice -> src/func_invoice.py`；
4. 加壳；
5. 发证勾选 `invoice`；
6. 客户激活后按钮可用。

### 7.6 改名规则

发布后不要改：

- `src/func_invoice.py` 文件名；
- `run_feature("invoice")` 的代号；
- 授权里的代号。

老授权记录的是代号；改名会导致老授权失效或串到别的功能。

---

## 8. 测试方法

### 8.1 测试矩阵

| 场景 | 操作 | 预期 |
|---|---|---|
| 语法检查 | `py_compile` | 通过 |
| 直接运行 | `python 主程序.py` | 免费功能可用；收费提示没有通过启动器 |
| 开发模式 | `python 启动器.py --dev` | 全部功能放行 |
| 未激活 | 启动器 → 免费体验 | 免费可用；收费提示未授权 |
| 部分授权 | 发证只勾部分代号 | 对应按钮可用 |
| 全部授权 | 勾全部功能 | 全部收费按钮可用 |
| 功能到期 | 1 天授权，隔天启动 | 临期/到期提示，按钮失败 |
| 新增功能 | 建文件、加按钮、扫描、发证 | 新按钮工作 |
| 查看器 | 双击 `授权查看.pyw` | 功能/剩余天数/到期日，显示中文名和说明 |
| 业务内授权窗口 | Tk 或 PyQt/PySide 点「授权状态」 | 当前业务程序内弹出，不另开查看器 |
| 功能名称 | 加壳扫描 | 表格自动填出 `FEATURE_TITLE`，客户查看器显示中文名 |

### 8.2 未加壳调试

```powershell
python 启动器.py --dev
```

`--dev` 不检查授权，直接跑源码，全部功能放行；发布前不要带 `--dev`。

### 8.3 只调界面

```python
import context
context.configure(lambda code, *args, **kwargs: print("fake:", code))
```

放在临时测试脚本里，不要提交到正式主程序。

### 8.4 测试授权失败

1. 未激活启动，选免费体验；
2. 点收费按钮 → 提示“该功能未授权”；
3. 激活后重试 → 成功；
4. 只勾选部分功能，确认未勾选按钮仍失败。

---

## 9. 加壳、发证和交付

### 9.1 加壳

1. 工具「⑥ 设置」→「给 Python 加壳」；
2. 「① Python 加壳」选 `主程序.py`；
3. 产品名称填 `@@TITLE@@`；
4. 第一次点「生成新密钥」，之后选已有私钥；
5. 输出目录默认 `@@TITLE@@_dist`；
6. 扫描收费功能；
7. 开始加壳。

### 9.2 发证

1. 运行 `启动器.py`（或打包后的启动器）；
2. 复制身份码；
3. 「② 发证」选产品 `@@TITLE@@`；
4. 勾选功能、填天数（0 = 永久）；
5. 签发；
6. 客户粘贴授权码。

### 9.3 交付内容

只交付 `@@TITLE@@_dist` 目录，不要交付：

- 私钥；
- Python 厂家工具；
- 发证数据库；
- 原始 `src/func_*.py` 中未选中的收费代码（当前会作为明文依赖复制，构建日志会提示；不想发布就移出源码目录）；
- 源码。

### 9.3.1 会打包和不会打包的目录/文件

#### 会进入 dist

| 路径/文件 | 说明 |
|---|---|
| `src/free_*.py` | 免费功能，单独文件，明文 |
| `src/其他辅助模块.py` | 主程序/功能 import 的辅助模块，明文 |
| `src/func_*.py` 中**未选中**的文件 | 作为明文依赖复制，构建日志会逐条提示 |
| `lib/UI.py` | 免费/收费功能共用的界面渲染 |
| 程序根目录、`src/`、`lib/` 下的数据文件 | 图片、JSON、数据库、配置等按相对路径复制 |
| `requirements.txt` | 第三方依赖清单，原样复制 |
| `context.py` | 壳注入契约 |
| `licensing/` | 授权库副本 |
| `主程序.py` | 加密成 `main.bin` |
| 选中的 `src/func_*.py` | 加密成 `mod/<代号>.bin`，原文件不复制 |
| 启动器/授权核心/查看器/配置 | 加壳工具生成 |

其他普通目录（例如 `assets/`、`data/`、`plugins/`）默认也会按相对路径复制。

#### 不会进入 dist

| 路径/文件 | 原因 |
|---|---|
| `bin/`、`obj/` | 构建输出目录，打包时明确跳过 |
| `dist/`、`build/` | 构建输出目录 |
| `__pycache__/`、`*.pyc`、`*.pyo` | Python 缓存 |
| `.git/`、`.idea/`、`.venv/`、`venv/`、`node_modules/` | 开发环境/依赖目录 |
| `主程序.py` 源文件 | 已加密成 `main.bin` |
| 选中的 `src/func_*.py` 源文件 | 已加密成 `mod/*.bin` |
| `*_private.pem`、`*.p12`、`*.pfx` | 私钥/证书，禁止进入客户包 |
| 输出目录自身 | 避免递归复制 |
| 未安装的第三方 pip 包 | 只复制 `requirements.txt`，客户环境仍需安装 |
| Python 解释器 | 不随包复制 |

> `bin/UI.py` **不会被打包**。共享模块请放在 `lib/`、`src/` 或项目根目录。

### 9.4 客户续期

1. 客户在业务程序里点「授权状态」，或双击 `授权查看.pyw`；
2. 复制身份码；
3. 厂家重新签发；
4. 客户粘贴新授权码并激活；
5. 业务程序按返回值刷新功能状态，无需重启。

---

## 10. 常见错误与排查

| 现象 | 原因 | 解决 |
|---|---|---|
| `RuntimeError: 程序没有通过启动器运行` | 直接运行主程序，`context._runner` 为空 | 用启动器运行；调试用 `--dev` |
| `FeatureUnavailable: 这份授权里没有 xxx` | 授权没勾选或代号写错 | 发证勾选；核对文件名/代号 |
| `FeatureUnavailable: 功能已到期` | 功能单独到期 | 续期 |
| 按钮没反应 | 代号错、异常被吞、日志不可见 | 看异常；核对 `func_*.py` 文件名 |
| 扫描不到功能 | 文件名不是 `src/func_<代号>.py` | 改名或手动添加 |
| 加壳后启动报配置错误 | `配置.json` 被改/产品不一致 | 重新加壳，不要手改 |
| `--dev` 模式能用，正式不能用 | 未激活/功能未勾选 | 激活并确认授权 |
| 查看器 `core` 不显示 | core 是免费基础功能，已隐藏 | 正常 |
| 主程序直接运行收费按钮报错 | 未注入 runner | 正常；用启动器 |

### 10.1 排查顺序

1. `py_compile`；
2. `--dev` 跑全部功能；
3. 扫描是否识别 `src/func_*.py`；
4. 输出 `mod/` 是否有对应 `.bin`；
5. 发证是否勾选；
6. 查看器是否显示已开通；
7. 看启动器日志/异常。

---

## 11. 设计原因与安全边界

### 11.1 为什么用注入 runner

- 业务代码不需要知道授权/解密细节；
- 壳只在启动时注入一次，避免循环 import；
- 测试时可以替换假 runner；
- 收费逻辑集中在 `src/func_*.py`，主程序只做调度。

### 11.2 为什么功能要单独文件

- 每个 `func_<代号>.py` 单独加密成 `mod/<代号>.bin`；
- 授权里带每个功能的到期时间，可以单独卖/续；
- 主程序不包含收费实现，逆向主程序看不到收费逻辑。

### 11.3 安全边界

- Python 启动器是明文，公钥写死在壳里；
- 能挡普通用户，但不是不可破解的强保护；
- 编译成 exe/在线授权才是更强方案；
- 不要向客户承诺“绝对安全”。

---

## 12. AI Agent 操作手册

### 12.1 修改前必须确认

1. 主程序入口必须是 `def main()`；
2. 收费文件必须是 `src/func_<代号>.py`；
3. 功能入口必须是 `def run()`；
4. 业务代码只通过 `context.run_feature()` 调收费功能；
5. 不 import 启动器/授权核心；
6. 不读授权文件/不使用私钥。

### 12.2 新增功能标准步骤

```text
1. 创建 src/func_<代号>.py
2. 写 def run(*_args, **_kwargs)
3. 主程序写 paid_<代号>() 包装
4. 主程序加 Button，command=paid_<代号>
5. py_compile
6. python 启动器.py --dev 测试
7. 加壳工具扫描，确认 src/func_<代号>.py 出现
8. 加壳
9. 发证勾选 <代号>
10. 激活测试
```

### 12.3 不要修改

| 文件 | 原因 |
|---|---|
| `启动器.py` / `授权核心.py` | 壳代码，工具生成 |
| `licensing/` | 协议/加密实现 |
| `配置.json` | 加壳工具生成，手改会校验失败 |
| `main.bin` / `mod/*.bin` | 加密数据 |
| `授权/license.dat` | 客户授权状态 |

### 12.4 机器可读契约

```text
ENTRY=主程序.py:def main()
CONTEXT=context.py
FEATURE_FILE=src/func_<code>.py
FEATURE_ENTRY=def run(*args, **kwargs)
FEATURE_CODE=<code>
FEATURE_CALL=run_feature("<code>")
SHELL_INJECT=context.configure(feature_runner, shell_status, core.show_license_dialog)
SHELL_BOOT=启动器.py
VIEWER=授权查看.pyw
VIEWER_IN_APP=context.show_license_dialog(parent)
FEATURE_META=FEATURE_TITLE / FEATURE_DESCRIPTION / FEATURE_GROUP
FEATURE_CATALOG=功能清单.json
PACKED_MAIN=main.bin
PACKED_FEATURE=mod/<code>.bin
```

---

## 13. 验收清单

- [ ] `python -m py_compile` 通过；
- [ ] `python 主程序.py` 免费功能可用；
- [ ] 收费按钮未通过启动器时提示正确；
- [ ] `python 启动器.py --dev` 全部功能可用；
- [ ] 加壳后 `mod/` 有每个功能 `.bin`；
- [ ] 未激活收费按钮提示未授权；
- [ ] 激活后对应按钮可用；
- [ ] 未勾选功能仍失败；
- [ ] `授权查看.pyw` 显示功能和剩余天数；
- [ ] 查看器显示 `FEATURE_TITLE` 里的中文名和说明，而不是只有代号；
- [ ] 业务程序内「授权状态」能弹出授权窗口；
- [ ] PyQt/PySide 业务程序传 `self` 能弹出 Qt 版授权窗口；
- [ ] 续期后主程序内的授权窗口和功能按钮能立即刷新；
- [ ] 交付目录没有私钥/源码；确认未选中的 `func_*.py` 不是收费代码（它们会作为明文依赖复制）；
