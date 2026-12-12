<p align="center">
  <img src="../../assets/banner-v4.png" alt="Athena: 本地优先的 Git 与 AST 代码变更智能引擎" width="100%" />
</p>

<h1 align="center">Athena</h1>

<p align="center">
  <em>你的 git diff 说它很安全。Athena 会检查所有调用方。</em>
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
  <a href="#工作原理"><img alt="Athena 特性概览" src="../../assets/athena-pills-v2.svg" width="100%" /></a>
</p>

<p align="center">
  <a href="https://github.com/aaryanrwt/athena/actions/workflows/athena-audit.yml"><img alt="CI" src="../../assets/badges/ci.svg" /></a>
  <a href="https://github.com/aaryanrwt/athena/releases"><img alt="Release" src="../../assets/badges/release.svg" /></a>
  <a href="https://github.com/aaryanrwt/athena/stargazers"><img alt="GitHub Stars" src="../../assets/badges/stars.svg" /></a>
  <a href="https://github.com/aaryanrwt/athena/commits/main"><img alt="Last Commit" src="../../assets/badges/activity.svg" /></a>
  <a href="../../LICENSE"><img alt="License" src="../../assets/badges/license.svg" /></a>
  <br />
  <a href="https://m8ven.ai/mcp/aaryanrwt/athena?s=readme"><img alt="M8ven MCP Score" src="../../assets/badges/m8ven.svg" height="20" /></a>
  <a href="https://hub.xerj.org/contributors/aaryanrwt"><img alt="XERJ Corpus Hub contributor" src="../../assets/badges/xerj.svg" height="20" /></a>
</p>

## 概述

Athena 是一个本地优先的 CLI 工具和 MCP 服务器，用于在破坏性 API 变更合并到主分支之前将其检测出来。它会映射受变更影响的每一个调用方，在意图明确时应用安全的确定性修复，并通过真实的编译器和测试套件验证结果。对于静态规则无法解决的语义变更，Athena 会将受限的沙箱上下文交给 AI 模型或编程代理处理；一旦验证失败，便按字节精确回滚。

所有操作均在本地完成，无需上传云端，也不依赖向量数据库。

**核心能力**

- **跨 14 种语言的破坏性变更检测**：结合 Python `ast` 和 Tree-sitter，提供完整的调用方影响范围。
- **受影响测试选择**：按变更符号及其调用方对相关测试进行排序。
- **确定性修复**：针对机械重构（重命名、关键字参数变更、参数交换、`None` 保护、文档字符串同步），在真实仓库回放中实现零误改。
- **AI 辅助修复**：支持本地 Ollama 模型、任意 OpenAI 兼容 HTTP 端点或零密钥 MCP `handoff`。
- **失效关闭验证（Fail-Closed）**：仅当编译器和测试实际运行并通过时才报告成功。
- **按字节精确回滚**：完整保留换行符、BOM 以及其他未提交的修改。

## 目录

- [安装](#安装)
- [快速开始](#快速开始)
- [工作原理](#工作原理)
- [AI 辅助修复](#ai-辅助修复)
- [MCP 与 CI 集成](#mcp-与-ci-集成)
- [基准测试](#基准测试)
- [文档](#文档)
- [Star 历史](#star-历史)
- [许可证](#许可证)

## 安装

需要 Python 3.13 或更高版本以及 Git。

```bash
git clone https://github.com/aaryanrwt/athena.git
cd athena
pip install -e ".[ast]"
```

`[ast]` 扩展会安装全部 14 种语言的 Tree-sitter 语法解析器。若需轻量安装（使用结构化回退解析器），请运行 `pip install -e .`。使用 `athena doctor .` 检查本地环境。

## 快速开始

```bash
# 构建仓库代码图并查询符号
athena map .
athena graph . --query "auth"

# 检测破坏性变更及受影响的调用方
athena check --staged
athena breaking-changes . --base main --target HEAD

# 预览确定性修复并定位受影响的测试
athena fix . --base main --target HEAD --format diff
athena affected-tests . --base main --target HEAD

# 使用真实编译器、类型检查器和受影响测试进行验证
athena verify-fix . --base main --target WORKING_TREE
```

## 工作原理

```mermaid
flowchart LR
    Map["映射与代码图"] --> Detect["检测破坏性变更"]
    Detect --> Fix["确定性或 AI 修复"]
    Fix --> Verify["验证或精确回滚"]
```

1. **映射。** `athena map` 和 `athena graph` 将导出符号与调用点索引到本地图 `.athena/graph.json`。
2. **检测。** `athena breaking-changes` 识别删除的符号、新增必填参数、默认值更改和参数位置变动，并追踪所有受影响的调用方（包括已删除 Python 符号的残留导入）。动态调用路径（如 `getattr`、`eval`）以及非 Python YAML/Jinja 模板引用（`.yml`、`.yaml`、`.j2`、`.jinja`、`.jinja2`）会被标记为部分覆盖，而不是静默忽略。
3. **修复。** `athena fix` 仅在可证明安全时应用补丁（例如参数名、顺序、类型和默认值完全一致的一对一重命名）。涉及语义或签名变化的重构会交由人工审查或 AI 修复；若机械补丁验证失败，会自动回滚并将任务交给 AI，而不会返回 0 个任务。
4. **验证。** `athena verify-fix` 运行对应的工具链（如 `pytest`、`mypy`、`go test`、`cargo test`、`tsc`、`dotnet test`、`mvn test`），仅当检查实际运行并通过时才返回 `verified_pass`。工具链缺失或禁用检查（包括存在破坏性变更且仅运行语法检查时的 `--no-tests`）会按失败处理，若存在非 Python 模板引用则自动降低置信度。

**支持语言：** Python、TypeScript、JavaScript、Go、Rust、C#、Java、Kotlin、Swift、PHP、C、C++、Ruby、Scala。

| 命令 | 用途 |
| :--- | :--- |
| `athena map` / `athena graph` | 架构概览与代码图查询 |
| `athena breaking-changes` | 带调用方影响范围的 AST 差异审计 |
| `athena affected-tests` | 按相关性排序的受影响测试选择 |
| `athena fix` | 预览或应用安全的确定性补丁 |
| `athena repair` | 带回滚的闭环确定性与 AI 修复 |
| `athena verify-fix` | 编译器、类型检查器、测试与 AST 复审 |
| `athena check` / `athena semver-check` | 提交前与 CI 发布门禁（JSON、SARIF、HTML） |
| `athena doctor` | 运行环境与工具链诊断 |

全部 21 个子命令的完整参考见 [docs/cli-examples.md](../../docs/cli-examples.md)。

## AI 辅助修复

`athena repair` 仅向模型发送受影响的调用片段、完整定义 diff、只读候选上下文（来自测试导入与同目录文件）以及编译器或测试报错涉及的文件。编辑范围严格限制在仓库内白名单文件，防护语法错误与 AST 级测试断言削弱，并在保留更改前完成验证。

```bash
# 将受限上下文移交给任意 MCP 客户端（无需额外 API 密钥）
athena repair . --base main --target WORKING_TREE --provider handoff

# 通过 Ollama 使用任意本地模型
athena repair . --base main --target WORKING_TREE --provider ollama --model <your-local-model> --apply

# 使用任意 OpenAI 兼容 HTTP 接口
athena repair . --base main --target WORKING_TREE --provider openai-compat \
  --base-url <endpoint-url> --model <your-model> --apply
```

已实测验证的提供方：`handoff`、`ollama`、`openai-compat`（可通过 `--provider auto` 自动检测）。Athena 不绑定任何特定模型；实验性 CLI 适配器（`claude-code`、`codex`、`cursor`、`hermes`、`pi`）与直连 `anthropic` HTTP 欢迎社区贡献者协助实测（见 [CONTRIBUTING.md](../../CONTRIBUTING.md)）。

## MCP 与 CI 集成

Athena 通过 `stdio` 或本地回环 HTTP 提供 18 个 MCP 工具、6 个资源和 4 个工作流提示词。

```bash
# 生成客户端配置（cursor、claude-desktop、vscode）
athena init-mcp cursor

# 启动严格只读、工作区隔离的 MCP 服务器（零 .athena/ 磁盘写入）
athena mcp --toolsets git,graph,analysis,testing,evidence --read-only --allowed-root /path/to/workspace
```

GitHub Actions：

```yaml
- uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
  with:
    fetch-depth: 0
- uses: aaryanrwt/athena@v1.4.1
```

更多集成方式见 [docs/integrations.md](../../docs/integrations.md)。

## 基准测试

所有数据均测自真实开源提交历史，未经筛选或模拟。

**确定性核心（无 AI）**

<p align="center">
  <img src="../../assets/benchmarks-core.svg" alt="Athena 确定性核心基准测试" width="100%" />
</p>

**AI 辅助修复（测试中使用的参考模型，非强制默认）**

<p align="center">
  <img src="../../assets/benchmarks-ai.svg" alt="Athena AI 辅助修复基准测试" width="100%" />
</p>

在 `openai/openai-agents-python@0d4a52b56` 中，提升单任务调用方上限（`8 -> 12`）并保留截断前的错误位置后，模型清除了跨 4 个文件的全部 13/13 处 AST 损坏调用方，而失效关闭验证捕获了剩余的行为测试不匹配并按字节完整回滚。

## 文档

- [CLI 参考](../../docs/cli-examples.md)
- [评估与方法论](../../docs/evaluation.md)
- [集成指南：CI、Docker、MCP、AI 提供方](../../docs/integrations.md)
- [更新日志](../../CHANGELOG.md)
- [安全策略](../../SECURITY.md)
- [贡献指南](../../CONTRIBUTING.md)

## Star 历史

<p align="center">
  <a href="https://github.com/aaryanrwt/athena/stargazers"><img alt="Athena Star History" src="../../assets/star-history.svg" width="100%" /></a>
</p>

## 许可证

基于 [Apache 2.0 许可证](../../LICENSE) 发布。由 Aaryan Rawat 维护。
