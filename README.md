# Orbit 的 Python Responses API 实验

小明买了一些苹果，又吃掉和送出几个。聊到第 5 轮，模型还记得小明的名字、买的水果和手里还剩几个吗？用两种方式分别问同样的五个问题，比较模型回复和实际用量。

## 1  准备独立项目

在 WSL 中进入本目录，在 PyCharm 打开包含 `pyproject.toml` 的文件夹。项目使用 uv 和 Python 3.13。之前给 Orbit 前端、后端建的仓库与服务不参与这次练习。无需启动 Docker、MySQL 或 Next.js。

在 WSL 或 PyCharm 的 WSL 终端运行以下命令。若当前激活了其他项目的虚拟环境，可先用 `deactivate` 退出它。

```bash
uv sync --frozen
uv run python -m unittest discover -s tests -v
cp -n .env.example .env
chmod 600 .env
```

uv 会在本项目生成 .venv。如果在 PyCharm 中选择解释器，使用本项目的 .venv/bin/python。测试只用内存模拟传输，不需要 API Key。第一次安装依赖需要网络。

## 2  只在本机设置密钥

1. 登录 [OpenAI Platform](https://platform.openai.com/)。在 [API 账单](https://platform.openai.com/account/billing) 确认用于实验的组织和账户余额。API 与 ChatGPT 分开计费。
2. 按任务要求购买最低额度。官网在 2026 年 12 月 28 日列出的预付费最低购买额是 5 美元。页面默认金额可能更高。确认前关闭 Use auto-reload，并检查一次性付款金额。付款和验证由账号本人操作。
3. 在 [API Keys](https://platform.openai.com/api-keys) 为自己的项目创建新密钥。若平台要求验证，请按页面完成。只在本机 PyCharm 打开 .env，将密钥粘贴在 OPENAI_API_KEY= 右侧，保存并关闭这个标签页。不要修改 .env.example。
4. 执行 `uv run lab.py check`。此命令只做本地格式检查。不要在终端打印密钥、截图密钥页面或把密钥发送给其他人。

本程序只从根目录 .env 读取密钥。忽略列表已覆盖 .env、.venv、results 和 screenshots。如果密钥已泄露，请先在平台撤销并新建，再清理泄露的副本和提交记录。

## 3  运行实验

第一次先运行这条。它只调用一次 Responses API。

```bash
uv run lab.py hello
```

确认出现模型文字、状态和 token 用量，再执行下面一条。两个命令总计规划 17 次调用。请求中只含固定的练习内容。不要把个人或业务数据换进去。

```bash
uv run lab.py all
```

| 单独运行 | 请求数 | 要看什么 |
| --- | ---: | --- |
| `uv run lab.py hello` | 1 | 发送一句问候，读取 response.output_text |
| `uv run lab.py manual` | 5 | 每轮将前面的用户提问、模型回答与新问题放入 input，store=False |
| `uv run lab.py chain` | 5 | 首轮建立响应，之后引用上一条返回的 id，store=True |
| `uv run lab.py compare` | 6 | 三组 A/B 实验，每组只改变一个字段 |

每次收到可用的响应就保存在 results/session.json。恢复时程序跳过已记录的轮次。不要在两个终端同时运行。超时或进程中断时，服务端可能已经完成调用，重试前先看平台用量。要从头重做，请将 results 改名保存到仓库外，再运行上面的命令。重做会产生新的费用。

### 小明买苹果的五轮对话

两个命令 `uv run lab.py manual` 和 `uv run lab.py chain` 共用 experiments.py 中的 QUESTIONS。请把下面的参考答案和你实际看到的回复分开记录。

| 轮次 | 本轮发生了什么 | 参考答案 |
| --- | --- | --- |
| 1 | 小明买了 5 个苹果 | 苹果 |
| 2 | 又买了 3 个 | 5 + 3 = 8 个 |
| 3 | 吃了 2 个 | 8 − 2 = 6 个 |
| 4 | 送给妹妹 2 个 | 6 − 2 = 4 个 |
| 5 | 回忆姓名、水果和剩余数量 | 小明，苹果，还剩 4 个 |

### 换题后如何继续

这个版本会核对两组长对话的题目和请求设置。如果程序提示无法匹配，先关闭打开的报表，运行 `uv run lab.py repair`。如果只有一组需要处理，也可以运行 `uv run lab.py repair manual` 或 `uv run lab.py repair chain`。

程序会在 `results/backups/` 下按时间备份原记录和用量表，把旧报告及受影响的对话截图一并归档，然后更新当前记录。归档只处理与当前设置不符或缺少原题记录的长对话，保留 Hello World 和参数对照。这个命令不调用 API。再次运行实际对话会按新请求计费。只跑过 Hello World 时无需归档。

如果自行改变 Hello World 或字段对照问题，请手动将原 results 和截图移到项目目录外保存，再开始新实验。这两个组不进行题目变更检查。

### 比较结果时要注意什么

- **手动管理历史**。本练习只传纯文本，关闭推理且不用工具。若扩展成工具调用或推理对话，请按官方指南保留所需的输出项，单独拼接正文会丢掉工具调用等信息。
- **引用上轮 ID**。链式对话需要上轮响应仍可取用。本实验显式保存这些练习响应。上一轮的 instructions 不会自动继承，因此每轮重新传入。历史上下文仍会计费。store=False 只控制响应存储，不能据此推定平台完全没有保留日志。
- **对照实验**。instructions 规定中文或英文。max_output_tokens 设为 32 和 256，观察是否完整列出 1 到 60。小上限可能触发 incomplete。text.format 分别设为普通文本和严格 JSON Schema，检查卫星名和整数包数。未在一次请求里混改三个字段。
