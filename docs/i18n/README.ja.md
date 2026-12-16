<p align="center">
  <img src="https://raw.githubusercontent.com/aaryanrwt/athena/main/assets/banner-v4.png" alt="Athena: ローカルファースト Git & AST インテリジェンス" width="100%" />
</p>

<h1 align="center">Athena</h1>

<p align="center">
  <em>Claude Code や Cursor が呼び出し元を静かに壊したり、テストを削除してグリーンビルドを偽装するのを防ぎます。</em>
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
  <a href="#仕組み"><img alt="Athena 概要" src="https://raw.githubusercontent.com/aaryanrwt/athena/main/assets/athena-pills-v2.svg" width="100%" /></a>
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

## デモ

<p align="center">
  <img src="https://raw.githubusercontent.com/aaryanrwt/athena/main/assets/athena-cli-demo.gif" alt="Athena CLI 50秒ライブデモ" width="100%" />
</p>

## 概要

関数を1つリネームしただけ。`git diff` は2行。しかし3ファイル先で本番環境が壊れます。

```diff
# shop/pricing.py (レビューでは無害に見える)
- def get_price(item: str, qty: int) -> float:
+ def fetch_price(item: str, qty: int) -> float:
```

```text
# shop/cart.py (開いておらず実行時に失敗)
ImportError: cannot import name 'get_price' from 'shop.pricing'
```

**Athena** は、AI コーディングエージェント（Claude Code、Cursor、Claude Desktop、VS Code）向けのローカルファースト MCP サーバー＆CLI ガードレールです。14言語にわたる破損呼び出し元を特定し、テストの弱体化をブロックし、実際のコンパイラとテストで検証し、失敗時は100%ビット単位でロールバックします。クラウドへのアップロードは一切ありません。

- **テスト改ざんを防止:** AST ガードが `assert` の削除、0-assert スモークテスト（`def test_*`）の削除、`unittest` の `self.assert*` 減少、`skip`/`xfail` 注入を拒否。
- **破損呼び出し元を網羅検出:** 14言語の静的 AST 追跡（`NVIDIA/SkillEvaluator` 160コミットおよび OpenAI/Microsoft/Anthropic 120コミットで 0 クラッシュ）、`**kwargs` や YAML/Jinja 参照も警告。
- **影響テストのみ実行:** `NVIDIA/SkillEvaluator` の 156 コミットで Top-20 再現率 98.55% (408/414)。
- **安全が証明できる変更のみ自動修正:** 374 コミットで誤修正 0。複雑な修正は有界 AI リペアで対応。
- **フェイルクローズ検証＆100% ビット完全ロールバック:** 13 言語の実ツールチェーンで偽陽性グリーン 0。

**実リポジトリでの検証結果:**
- **`openai/openai-agents-python@0d4a52b56`:** `usage_delta` 削除による 4 ファイル **13 箇所の破損呼び出し**をすべて検出・13/13 AST 修正し、残存テスト失敗を検知して完全ロールバック。
- **`NVIDIA/SkillEvaluator`（連続 160 コミット）:** **0 クラッシュ**、平均 AST カバレッジ **99.56%**、誤自動修正 **0**、Top-20 テスト再現率 **98.55%**、クリーンベースライン AI リペア **5/6 (83.3%)** 合格。詳細は [docs/evaluation.md](../evaluation.md)。

## AI コーディングエージェント向け設定

`uvx` で 10 秒セットアップ（クローン不要・API キー不要）：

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

```bash
athena init-mcp claude-code --allowed-root /path/to/your/repo
athena-mcp --toolsets git,graph,analysis,testing,evidence --read-only --allowed-root /path/to/workspace
```

## インストール

Python 3.9 以上（3.9〜3.15 検証済み）と Git が必要です。

```bash
pip install "athena-mcp[ast]"
pip install athena-mcp
uvx athena-mcp --allowed-root /path/to/your/repo
```

## クイックスタート

```bash
athena map .
athena check --staged
athena breaking-changes . --base main --target HEAD --format html --output blast-radius.html
athena fix . --base main --target HEAD --format diff
athena affected-tests . --base main --target HEAD
athena verify-fix . --base main --target WORKING_TREE
```

## 仕組み

```mermaid
flowchart LR
    Map["マップ＆グラフ"] --> Detect["破壊的変更を検出"]
    Detect --> Fix["修正 / AI リペア"]
    Fix --> Verify["検証 / ロールバック"]
```

**対応14言語:** Python, TypeScript, JavaScript, Go, Rust, C#, Java, Kotlin, Swift, PHP, C, C++, Ruby, Scala。

## CI 連携

```yaml
- uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
  with:
    fetch-depth: 0
- uses: aaryanrwt/athena@v1.4.2
```

## ドキュメント＆ライセンス

- [CLI リファレンス](../cli-examples.md) · [評価](../evaluation.md) · [統合ガイド](../integrations.md) · [変更履歴](../../CHANGELOG.md) · [セキュリティ](../../SECURITY.md) · [コントリビュート](../../CONTRIBUTING.md)
- [Apache 2.0 ライセンス](../../LICENSE) · メンテナー: [Aaryan Rawat](https://github.com/aaryanrwt)
