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
| 免费功能 | `f"{软件目录}/主程序.py"` 中的免费函数 | @@FREE_LIST@@ |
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
  说明.txt            生成时的简短说明
  开发文档.md          本文档
```

### 1.2 加壳后的交付目录

```text
@@TITLE@@_dist/
  启动器.py            验授权、注入 runner、解密并启动主程序
  授权核心.py          授权窗口/状态/格式化的共享代码
  licensing/           协议、指纹、存储、token、featurekit
  配置.json            产品标识/公钥声明/主程序映射
  main.bin             主程序加密后的文件
  程序密钥.bin         主程序解密密钥
  mod/
    <代号>.bin         每个收费功能的加密文件
  授权/
    license.dat        机器绑定授权状态
  授权查看.pyw         查看授权、复制身份码、续期
```

### 1.3 文件职责

| 文件 | 作用 | 谁维护 |
|---|---|---|
| `主程序.py` | 免费功能、收费按钮、窗口、业务入口 | 开发者 |
| `context.py` | 保存壳注入的 runner；提供 `run_feature()` | 开发者/壳契约 |
| `src/func_<代号>.py` | 单个收费功能的实现，入口 `run()` | 开发者 |
| `说明.txt` | 生成器写的上手步骤 | 生成器 |
| `开发文档.md` | 本文档 | 生成器 |
| `启动器.py` | 验授权、解密主程序、加载功能 | 加壳工具生成 |
| `授权核心.py` | 激活/状态/功能列表等 UI | 加壳工具生成 |
| `licensing/` | 密码学、机器指纹、授权存储 | 加壳工具生成 |
| `配置.json` | 运行时映射，**不要手改** | 加壳工具生成 |
| `main.bin` / `mod/*.bin` | 加密数据 | 加壳工具生成 |
| `授权/license.dat` | 客户授权状态 | 客户激活时生成 |

---

## 2. 四个角色

| 角色 | 文件 | 职责 | 不负责什么 |
|---|---|---|---|
| 壳（启动器） | `启动器.py` | 验授权、注入 runner、解密主程序 | 不画业务界面 |
| 授权核心 | `授权核心.py` / `licensing/` | 激活窗口、功能状态、token 校验 | 不执行业务 |
| 契约 | `context.py` | 保存 runner，暴露 `run_feature` | 不读私钥/授权文件 |
| 业务 | `主程序.py` | 所有窗口、按钮、免费功能 | 不验签、不解密 |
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

### 4.3 `configure(runner)` / `reset()`

| 函数 | 谁调用 | 作用 |
|---|---|---|
| `configure(runner)` | 启动器在跑主程序前调用一次 | 注入 runner |
| `reset()` | 测试 | 清掉 runner |
| `run_feature()` | 业务 | 通过 runner 执行收费功能 |

业务代码**不要**自己调 `configure()`；只有测试才用。

### 4.4 `_runner`

模块级私有变量，默认 `None`。

- 不能在业务里直接读写；
- 由 `configure()` 写入；
- 测试时可临时注入假函数。

---

## 5. 文件与对象参考

### 5.1 `主程序.py`

#### 5.1.1 免费函数

```python
def free_balance():
    messagebox.showinfo("@@TITLE@@", "看余额：示例功能执行成功")
```

| 成员 | 说明 |
|---|---|
| `free_balance` | 免费功能，直接执行，不加载 `mod/*.bin` |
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
| 查看器 | 双击 `授权查看.pyw` | 功能/剩余天数/到期日 |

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
- 原始 `src/func_*.py`；
- 源码。

### 9.4 客户续期

1. 客户双击 `授权查看.pyw`；
2. 复制身份码；
3. 厂家重新签发；
4. 客户粘贴新授权码；
5. 重启主程序。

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
SHELL_INJECT=context.configure(feature_runner)
SHELL_BOOT=启动器.py
VIEWER=授权查看.pyw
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
- [ ] 续期后重启生效；
- [ ] 交付目录没有私钥/源码/原始 `func_*.py`。
