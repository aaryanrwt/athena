<p align="center">
  <img src="https://raw.githubusercontent.com/aaryanrwt/athena/main/assets/banner-v4.png" alt="Athena: 本地优先的 Git 与 AST 代码变更智能引擎" width="100%" />
</p>

<h1 align="center">Athena</h1>

<p align="center">
  <em>防止 Claude Code 和 Cursor 在你未察觉的情况下破坏调用方，或通过删除测试来伪造绿色构建。</em>
</p>

<p align="center">
  <a href="../../README.md">English</a> |
  <strong>简体中文</strong> |
  <a href="README.hi.md">हिन्दी</a> |
  <a href="README.es.md">Español</a> |
  <a href="README.fr.md">Français</a> |
  <a href="README.ar.md">العربية</a> |
  <a href="README.pt.md">Português</a> |
  <a href="README.ru.md">Русский</a> |
  <a href="README.ja.md">日本語</a> |
  <a href="README.de.md">Deutsch</a>
</p>

<p align="center">
  <a href="#工作原理"><img alt="Athena 特性概览" src="https://raw.githubusercontent.com/aaryanrwt/athena/main/assets/athena-pills-v2.svg" width="100%" /></a>
</p>

<p align="center">
  <a href="https://pypi.org/project/athena-mcp/"><img alt="PyPI" src="https://img.shields.io/pypi/v/athena-mcp?style=flat-square&color=111827&label=pypi" /></a>
  <a href="https://github.com/aaryanrwt/athena/actions/workflows/athena-audit.yml"><img alt="CI" src="https://raw.githubusercontent.com/aaryanrwt/athena/main/assets/badges/ci.svg" /></a>
  <a href="https://github.com/aaryanrwt/athena/releases"><img alt="Release" src="https://raw.githubusercontent.com/aaryanrwt/athena/main/assets/badges/release.svg" /></a>
  <a href="https://github.com/aaryanrwt/athena/stargazers"><img alt="GitHub Stars" src="https://raw.githubusercontent.com/aaryanrwt/athena/main/assets/badges/stars.svg" /></a>
  <a href="https://github.com/aaryanrwt/athena/commits/main"><img alt="Last Commit" src="https://raw.githubusercontent.com/aaryanrwt/athena/main/assets/badges/activity.svg" /></a>
  <a href="../../LICENSE"><img alt="License" src="https://raw.githubusercontent.com/aaryanrwt/athena/main/assets/badges/license.svg" /></a>
  <br />
  <a href="https://m8ven.ai/mcp/aaryanrwt/athena?s=readme"><img alt="M8ven MCP Score" src="https://raw.githubusercontent.com/aaryanrwt/athena/main/assets/badges/m8ven.svg" height="20" /></a>
  <a href="https://hub.xerj.org/contributors/aaryanrwt"><img alt="XERJ Corpus Hub contributor" src="https://raw.githubusercontent.com/aaryanrwt/athena/main/assets/badges/xerj.svg" height="20" /></a>
  <a href="https://glama.ai/mcp/servers/aaryanrwt/athena"><img alt="Glama MCP Score" src="https://glama.ai/mcp/servers/aaryanrwt/athena/badges/score.svg" height="20" /></a>
</p>

## 演示

<p align="center">
  <img src="https://raw.githubusercontent.com/aaryanrwt/athena/main/assets/athena-cli-demo.gif" alt="Athena CLI 50 秒实机演示" width="100%" />
</p>

## 概述

你只重命名了一个函数，`git diff` 只有两行，但三个文件之外的生产代码已经崩溃。

```diff
# shop/pricing.py (代码审查看起来毫无问题)
- def get_price(item: str, qty: int) -> float:
+ def fetch_price(item: str, qty: int) -> float:
```

```text
# shop/cart.py (从未打开，运行时崩溃)
ImportError: cannot import name 'get_price' from 'shop.pricing'
```

**Athena** 是一款本地优先的 CLI 与 MCP 服务器，专为 AI 编程助手（Claude Code、Cursor、Claude Desktop、VS Code）打造安全护栏。它跨越 14 种语言追踪所有受损调用方，拦截削弱测试的修改，使用真实编译器和测试套件进行严格验证，失败时逐字节回滚。全程本地运行，零云端上传，无需向量数据库。

- **阻止 AI 助手作弊通过测试：** AST 级断言护栏会拦截删除 `assert`、删除零断言冒烟测试（`def test_*`）、删减 `unittest` `self.assert*` 调用以及注入 `skip`/`xfail` 标记的行为。
- **捕获所有受损调用方：** 跨 14 种语言进行静态 AST 调用方追踪（在 160 个真实 `NVIDIA/SkillEvaluator` 提交与 120 个 OpenAI/Microsoft/Anthropic 提交上实现 0 崩溃），并预警 `**kwargs` 透传与 YAML/Jinja 模板引用。
- **只运行真正受影响的测试：** 基于变更符号和调用方排序（在 156 个 `NVIDIA/SkillEvaluator` 测试修改提交上实现 98.55% Top-20 召回率）。
- **仅自动修复可证明安全的变更：** 对安全重命名与关键字参数迁移执行确定性修改（374 个审计提交上 0 次误改），语义重构交由受限 AI 修复循环处理。
- **绝不信任虚假绿灯：** 在 13 种真实语言工具链上严格失败关闭（0 次假绿；工具链缺失或禁用检查绝不放行）。
- **失败时 100% 逐字节回滚：** 完整保留换行符、BOM 与脏工作区状态。

**真实开源仓库实测：**
- **`openai/openai-agents-python@0d4a52b56`：** 移除 `usage_delta` 导致 4 个文件共 **13 处调用点损坏**。Athena 精确定位全部 13 处并修复了 13/13 个 AST 调用点，通过 `verify-fix` 拦截了剩余行为测试失败并完整回滚。
- **`NVIDIA/SkillEvaluator`（连续 160 个提交）：** **0 崩溃**、**99.56%** 平均 AST 解析覆盖率、**0 次误改**、**98.55% (408/414)** Top-20 测试召回率，干净基线闭环 AI 修复通过率达 **5/6 (83.3%)**，失败回滚 100% 逐字节一致。详见 [docs/evaluation.md](../evaluation.md)。

## 为 AI 编程助手而生

通过 `uvx` 在 10 秒内接入 Claude Desktop、Cursor 或 Claude Code（无需克隆仓库，无需 API 密钥）：

```json
{
  "mcpServers": {
    "athena": {
      "command": "uvx",
      "args": ["athena-mcp", "--allowed-root", "/path/to/your/repo"]
    }
  }
}
```

- **工作区隔离的 MCP 服务器：** 提供 18 个工具、6 个资源和 4 个工作流提示，支持 `stdio` 和本地回环 HTTP，配备 `--allowed-root` 路径沙箱与真正的零写入 `--read-only` 模式。
- **有界语义修复：** `athena repair` 仅向当前 MCP 客户端（`--provider handoff`）、本地 Ollama 或任意 OpenAI 兼容端点提供包含完整函数上下文的切片和定义 diff。

```bash
# 自动生成 Cursor、Claude Desktop、VS Code 或 Claude Code 配置
athena init-mcp claude-code --allowed-root /path/to/your/repo

# 以严格只读 + 路径沙箱模式运行 MCP 服务器
athena-mcp --toolsets git,graph,analysis,testing,evidence --read-only --allowed-root /path/to/workspace
```

## 为什么不只用现有工具？

| 为什么不只用... | 缺失的部分 | Athena 带来的能力 |
| :--- | :--- | :--- |
| **运行完整测试套件？** | 只能抓到已有测试覆盖的破坏，未测调用方依然会坏，且耗时漫长。 | 静态映射全部调用方（无论是否有测试），仅运行受影响的测试。 |
| **依赖 `mypy` / `pyright` / `tsc`？** | 仅支持单一语言，忽略动态代码与 YAML/Jinja 引用，无法自动选测、修复或回滚。 | 将类型检查器作为 14 语言“检测 -> 修复 -> 验证”闭环的一环。 |
| **使用 `griffe` 或 `ast-grep`？** | 不会追踪全仓调用方或在修复后执行真实编译与测试验证。 | 从 Git diff 自动检测破坏、生成补丁并执行失败关闭验证。 |
| **直接让 AI 助手修复？** | 助手会漏掉未打开的文件，有时会削弱测试来伪造通过。 | 有界上下文、AST 断言护栏、真实编译/测试验证与逐字节回滚。 |

## 安装

需要 Python 3.9 及以上版本（已在 Python 3.9 至 3.15 全面验证）和 Git。

```bash
# 推荐：从 PyPI 安装并包含 14 种语言的 Tree-sitter 语法解析器
pip install "athena-mcp[ast]"

# 轻量安装（纯 Python 结构化回退解析器）
pip install athena-mcp

# 通过 uvx 零安装启动 MCP 服务器
uvx athena-mcp --allowed-root /path/to/your/repo
```

运行 `athena doctor .` 检查环境。源码开发安装：`git clone https://github.com/aaryanrwt/athena.git && cd athena && pip install -e ".[ast,dev]"`。

## 快速开始

```bash
athena map .
athena graph . --query "auth"

# 检测破坏性变更并生成静态 HTML 影响范围图
athena check --staged
athena breaking-changes . --base main --target HEAD --format html --output blast-radius.html

# 预览确定性安全补丁并筛选受影响测试
athena fix . --base main --target HEAD --format diff
athena affected-tests . --base main --target HEAD

# 使用真实编译器与测试验证修复
athena verify-fix . --base main --target WORKING_TREE
```

## 工作原理

```mermaid
flowchart LR
    Map["映射与代码图"] --> Detect["检测破坏性变更"]
    Detect --> Fix["安全修复或 AI 修复"]
    Fix --> Verify["严格验证或回滚"]
```

**支持 14 种语言：** Python、TypeScript、JavaScript、Go、Rust、C#、Java、Kotlin、Swift、PHP、C、C++、Ruby、Scala。完整 21 个子命令请见 [docs/cli-examples.md](../cli-examples.md)。

## CI 集成

```yaml
- uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
  with:
    fetch-depth: 0
- uses: aaryanrwt/athena@v1.4.2
```

Docker、pre-commit 钩子、可选 Rust 加速及常见排查请见 [docs/integrations.md](../integrations.md)。

## 文档与贡献

- [CLI 参考](../cli-examples.md) · [评测与方法论](../evaluation.md) · [集成指南](../integrations.md) · [更新日志](../../CHANGELOG.md) · [安全策略](../../SECURITY.md) · [贡献指南](../../CONTRIBUTING.md)

## 许可证

采用 [Apache 2.0 许可证](../../LICENSE) 发布。由 [Aaryan Rawat](https://github.com/aaryanrwt) 维护。
