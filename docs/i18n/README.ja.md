<p align="center">
  <img src="../../assets/banner-v4.png" alt="Athena: ローカルファーストの Git・AST インテリジェンス" width="100%" />
</p>

<h1 align="center">Athena</h1>

<p align="center">
  <em>git diff は安全だと言う。Athena は呼び出し元をすべて確認する。</em>
</p>

<p align="center">
  <a href="../../README.md">English</a> |
  <a href="README.zh-CN.md">简体中文</a> |
  <a href="README.hi.md">हिन्दी</a> |
  <a href="README.es.md">Español</a> |
  <a href="README.fr.md">Français</a> |
  <a href="README.ar.md">العربية</a> |
  <a href="README.pt.md">Português</a> |
  <a href="README.ru.md">Русский</a> |
  <strong>日本語</strong> |
  <a href="README.de.md">Deutsch</a>
</p>

<p align="center">
  <a href="#仕組み"><img alt="Athena 機能概要" src="../../assets/athena-pills-v2.svg" width="100%" /></a>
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

## 概要

Athena は、破壊的な API 変更がメインブランチにマージされる前に検出するローカルファーストの CLI および MCP サーバーです。影響を受けるすべての呼び出し元を特定し、意図が明確な箇所には安全な決定論的修正を適用し、実際のコンパイラとテストスイートで検証します。静的ルールでは解決できない意味的な変更については、制限されたサンドボックス文脈を AI モデルに渡し、検証に失敗した場合はバイト単位で完全にロールバックします。

すべて手元のマシン上で完結します。クラウドアップロードもベクトルデータベースも不要です。

**主な機能**

- **14 言語対応の破壊的変更検出**: Python `ast` と Tree-sitter により呼び出し元の影響範囲を正確に特定。
- **影響テストの優先選択**: 変更されたシンボルと呼び出し元から関連テストをランク付け。
- **決定論的修正**: 機械的なリファクタリングを安全に適用し、実リポジトリ検証で誤修正ゼロを達成。
- **AI 支援修復**: ローカル Ollama、OpenAI 互換 HTTP エンドポイント、または API キー不要の MCP `handoff` に対応。
- **フェイルクローズド検証**: コンパイラとテストが実際に実行され通過した場合のみ成功と判定。
- **ビット完全ロールバック**: 改行コード、BOM、未コミットの作業内容を損なわず復元。

## インストール

Python 3.13 以降と Git が必要です。

```bash
git clone https://github.com/aaryanrwt/athena.git
cd athena
pip install -e ".[ast]"
```

## クイックスタート

```bash
athena map .
athena graph . --query "auth"
athena check --staged
athena breaking-changes . --base main --target HEAD
athena fix . --base main --target HEAD --format diff
athena affected-tests . --base main --target HEAD
athena verify-fix . --base main --target WORKING_TREE
```

## 仕組み

```mermaid
flowchart LR
    Map["マップとグラフ"] --> Detect["破壊的変更を検出"]
    Detect --> Fix["修正または AI 修復"]
    Fix --> Verify["検証またはロールバック"]
```

1. **マップ。** `athena map` と `athena graph` がエクスポートと呼び出し箇所を `.athena/graph.json` に索引化します。
2. **検出。** `athena breaking-changes` が削除シンボル、新規必須引数、古い Python インポート、YAML/Jinja テンプレート参照（`.yml`, `.yaml`, `.j2`, `.jinja`, `.jinja2`）を検出します。
3. **修正。** `athena fix` は安全と証明できるパッチのみ適用します。機械修正が検証に失敗した場合はロールバックして AI に引き継ぎます。
4. **検証。** `athena verify-fix` が実際のツールチェーン（`pytest`, `mypy`, `go test`, `cargo test`, `tsc`, `dotnet test`, `mvn test`）を実行し、偽のグリーンを一切出しません。

**対応言語:** Python, TypeScript, JavaScript, Go, Rust, C#, Java, Kotlin, Swift, PHP, C, C++, Ruby, Scala。

## AI 支援修復

```bash
athena repair . --base main --target WORKING_TREE --provider handoff
athena repair . --base main --target WORKING_TREE --provider ollama --model <your-local-model> --apply
athena repair . --base main --target WORKING_TREE --provider openai-compat \
  --base-url <endpoint-url> --model <your-model> --apply
```

## MCP・CI 連携

Athena は `stdio` またはローカル HTTP で 18 個の MCP ツール、6 個のリソース、4 個のワークフロープロンプトを提供します。

```bash
athena init-mcp cursor
athena mcp --toolsets git,graph,analysis,testing,evidence --read-only --allowed-root /path/to/workspace
```

```yaml
- uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
  with:
    fetch-depth: 0
- uses: aaryanrwt/athena@v1.4.1
```

## ベンチマーク

**決定論的コア（AI なし）**

<p align="center">
  <img src="../../assets/benchmarks-core.svg" alt="Athena 決定論的コアベンチマーク" width="100%" />
</p>

**AI 支援修復（検証で使用した参考モデル）**

<p align="center">
  <img src="../../assets/benchmarks-ai.svg" alt="Athena AI 支援修復ベンチマーク" width="100%" />
</p>

## ドキュメント

- [CLI リファレンス](../../docs/cli-examples.md)
- [評価と手法](../../docs/evaluation.md)
- [連携ガイド: CI, Docker, MCP, AI プロバイダー](../../docs/integrations.md)
- [変更履歴](../../CHANGELOG.md)
- [セキュリティポリシー](../../SECURITY.md)
- [コントリビューションガイド](../../CONTRIBUTING.md)

## Star 推移

<p align="center">
  <a href="https://github.com/aaryanrwt/athena/stargazers"><img alt="Athena Star History" src="../../assets/star-history.svg" width="100%" /></a>
</p>

## ライセンス

[Apache 2.0 ライセンス](../../LICENSE) の下で公開されています。メンテナー: Aaryan Rawat。
