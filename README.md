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

## 4  截图与飞书报告

运行完后可用下列命令回看并截图。回看只读取本地记录，不会重新调用模型。截图前先关闭 .env、密钥页和含个人信息的窗口。确保截到问题、模型回答及用量，长对话需展示完整五轮。

```bash
uv run lab.py show hello
uv run lab.py show manual
uv run lab.py show chain
uv run lab.py show compare
```

参数对照截图可单独粘贴进飞书。如果终端边缘看不清数字，运行 `uv run lab.py report` 后检查报告中 max_output_tokens 的对照结论。程序会比较原始回答和 1 到 60 的目标序列。返回 completed 只说明生成结束，不代表内容一定正确。

在 WSL 执行下列命令，打开截图文件夹。

```bash
mkdir -p screenshots
explorer.exe screenshots
```

用 Windows 的 Win + Shift + S 分别保存三张实际运行截图，命名为 hello.png、manual.png 和 chain.png，放进上面打开的文件夹。检查没有个人信息后，再运行以下命令。

```bash
uv run lab.py report
explorer.exe results
```

- results/Orbit-Responses.docx 可直接导入飞书。程序按已有记录填写回复、用量、费用、参数对比，插入同名截图。没运行的项目会保留待填写提示。无截图时也可以先生成，之后手动粘贴到飞书。
- 每次 report 都会重建同名 Word 文件。个人补充请写在另存的副本或飞书文档里。检查第 4 页的错误记录，补充自己实际做了什么、复测是否成功。不要把下文的常见错误当作亲身经历。
- results/usage.csv 是可在 Excel 中打开的逐轮用量表。results/session.json 保存完整 ID 和问答，仅供本机续跑。不要把整个 results 目录提交到 GitHub。
- 飞书里补上个人 GitHub 仓库链接。核对自己实际试过的项目、仅参考官网的内容、截图清晰度和访问权限，最后将飞书文档和 GitHub 仓库两个链接一起贴到任务评论。

## 5  如何看懂代码

先读 experiments.py。request_for 组装每一轮的参数，ask 发送请求。lab.py 中的 collect 读取 response.output_text、response.usage 和 response.id。accounting.py 计算费用。report.py 只负责生成文档，不调用 API。

下面是首次请求的核心写法，便于逐行理解。直接使用上面的 hello 命令即可，单独再执行此代码会多调用一次。

```python
from dotenv import dotenv_values
from openai import OpenAI

key = dotenv_values(".env", interpolate=False)["OPENAI_API_KEY"]
with OpenAI(api_key=key, base_url="https://api.openai.com/v1", max_retries=0) as client:
    reply = client.responses.create(
        model="gpt-6-luna",
        input="请用一句中文向 Orbit 团队问好，并保留英文 Hello World。",
        reasoning={"effort": "none"},
        max_output_tokens=160,
        service_tier="default",
        store=False,
    )
    print(reply.output_text)
```

## 6  从 usage 算费用

按 2026 年 12 月 28 日核对的 GPT-6 Luna 标准短文本费率，每百万 token 以美元计。以下只计算文本请求，不含工具、税费或其他附加项。最终以平台账单为准。

| 类别 | 数量 | 每百万 token 美元 |
| --- | --- | ---: |
| 普通输入 | input_tokens 减缓存读与写 | 0.10 |
| 缓存读取 | input_tokens_details.cached_tokens | 0.01 |
| 30 分钟缓存写入 | cache_write_tokens_details.ttl_30m_tokens | 0.125 |
| 12 小时缓存写入 | cache_write_tokens_details.ttl_12h_tokens | 0.25 |
| 输出 | output_tokens，已含 reasoning_tokens | 0.50 |

将每一行的数量乘以单价，求和后除以一百万。写入明细在 input_tokens_details 下，各档相加等于 cache_write_tokens，不重复收费。未给出缓存读写数时按零计，未拆分写入时按默认 30 分钟估计。单次输入超过 272,000 token 时整次输入和缓存单价翻倍，输出单价乘以 1.5。没有 usage 或不是已知模型和标准档时显示破折号。

## 7  常见问题

以下是排查建议，不能直接当作本人的实测结果。

| 现象 | 建议 |
| --- | --- |
| 找不到本地密钥 | 查看 .env 是否和 lab.py 同级，Windows 有时会追加 .txt。只核对文件名和字段名。 |
| HTTP 401 | 确认密钥未撤销、组织和项目正确。修改后重跑 hello。 |
| HTTP 403 或 404 | 检查项目和模型权限。若只在 ID 组失败，核对上轮响应是否可读。 |
| HTTP 429 | 区分余额或预算不足与短时限流。前者查账单和限额，后者等待后重试。 |
| HTTP 400 | 核对参数及模型支持。推理投入非 none 时不要传 temperature 或 top_p。 |
| incomplete | 查看 incomplete_details.reason。若为 max_output_tokens，说明输出预算已用完。 |
| 无法写入报表 | 在 Excel 或 Word 中关闭同名文件再运行。 |

## 8  提交到自己的 GitHub

在 GitHub 上用个人账户新建一个空仓库，例如 orbit-responses，先不勾选自动添加 README。确保处于本练习独立目录，且目录上级并非另一个 Git 仓库。以下命令用于第一次提交。

```bash
git init -b main
git check-ignore .env results/session.json screenshots/hello.png
git add .gitignore .env.example .python-version pyproject.toml uv.lock README.md
git add experiments.py accounting.py lab.py report.py tests/test_lab.py tests/test_repair.py
git diff --cached --name-only
```

确认暂存列表里只有上面列出的项目文件，然后在下方将 YOUR_USERNAME 换成自己的 GitHub 用户名。如果仓库名不同，也换成自己创建的名字。

```bash
git commit -m "Add Python Responses API conversation and usage experiments"
git remote add origin https://github.com/YOUR_USERNAME/orbit-responses.git
git push -u origin main
```

## 官方资料

- [Python 快速开始](https://developers.openai.com/api/docs/quickstart) · [Responses API 字段参考](https://developers.openai.com/api/reference/python/resources/responses/methods/create)
- [对话状态](https://developers.openai.com/api/docs/guides/conversation-state) · [结构化输出](https://developers.openai.com/api/docs/guides/structured-outputs) · [推理指南](https://developers.openai.com/api/docs/guides/reasoning)
- [GPT-6 Luna](https://developers.openai.com/api/docs/models/gpt-6-luna) · [计价](https://developers.openai.com/api/docs/pricing) · [缓存计价](https://developers.openai.com/api/docs/guides/prompt-caching)
- [数据留存](https://developers.openai.com/api/docs/guides/your-data) · [API 错误码](https://developers.openai.com/api/docs/guides/error-codes) · [密钥安全](https://help.openai.com/en/articles/5112595-best-practices-for-api-key-safety) · [预付费](https://help.openai.com/en/articles/8264644-setting-up-and-managing-prepaid-api-billing)
