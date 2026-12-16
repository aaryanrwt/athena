<p align="center">
  <img src="https://raw.githubusercontent.com/aaryanrwt/athena/main/assets/banner-v4.png" alt="Athena: Local-First Git- und AST-Intelligenz" width="100%" />
</p>

<h1 align="center">Athena</h1>

<p align="center">
  <em>Verhindere, dass Claude Code und Cursor stillschweigend Aufrufer brechen oder Tests löschen, um einen grünen Build vorzutäuschen.</em>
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
  <a href="README.ja.md">日本語</a> |
  <strong>Deutsch</strong>
</p>

<p align="center">
  <a href="#so-funktioniert-es"><img alt="Athena Übersicht" src="https://raw.githubusercontent.com/aaryanrwt/athena/main/assets/athena-pills-v2.svg" width="100%" /></a>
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

## Demo

<p align="center">
  <img src="https://raw.githubusercontent.com/aaryanrwt/athena/main/assets/athena-cli-demo.gif" alt="50-sekündige Live-Demo der Athena CLI" width="100%" />
</p>

## Überblick

Du benennst eine Funktion um. Dein `git diff` hat zwei Zeilen. Drei Dateien weiter bricht die Produktion.

```diff
# shop/pricing.py (sieht im Code-Review harmlos aus)
- def get_price(item: str, qty: int) -> float:
+ def fetch_price(item: str, qty: int) -> float:
```

```text
# shop/cart.py (nie geöffnet, stürzt zur Laufzeit ab)
ImportError: cannot import name 'get_price' from 'shop.pricing'
```

**Athena** ist ein Local-First MCP-Server und CLI-Guardrail für KI-Coding-Agenten (Claude Code, Cursor, Claude Desktop und VS Code). Es findet jeden kaputten Aufrufer über 14 Sprachen hinweg, blockiert geschwächte Tests, verifiziert gegen echte Compiler und Tests und setzt bei Fehlern 100% bitgenau zurück. Alles läuft lokal ohne Cloud-Uploads.

- **Stoppt Test-Trickserei:** AST-Guards lehnen gelöschte `assert`, entfernte 0-Assert-Smoke-Tests (`def test_*`), fehlende `unittest` `self.assert*`-Aufrufe und `skip`/`xfail`-Marker ab.
- **Erkennt jeden kaputten Aufrufer:** Statisches AST-Tracing in 14 Sprachen (0 Abstürze über 160 echte `NVIDIA/SkillEvaluator`-Commits und 120 OpenAI/Microsoft/Anthropic-Commits), plus Warnungen für `**kwargs` und YAML/Jinja.
- **Führt nur relevante Tests aus:** 98,55% (408/414) Top-20-Recall über 156 `NVIDIA/SkillEvaluator`-Commits.
- **Korrigiert nur beweisbar Sicheres:** Deterministische Codemods (0 falsche Auto-Edits in 374 Commits) und begrenzte KI-Reparatur.
- **Fail-Closed-Verifikation & 100% bitgenauer Rollback:** 0 falsche Grüns in 13 echten Toolchains.

**Verifizierte Praxisbeispiele:**
- **`openai/openai-agents-python@0d4a52b56`:** Das Entfernen von `usage_delta` hinterließ **13 kaputte Aufrufstellen in 4 Dateien**. Athena fand alle 13, behob 13/13 AST-Stellen, erkannte den verbleibenden Testfehler und setzte jedes Byte sauber zurück.
- **`NVIDIA/SkillEvaluator` (160 Commits):** **0 Abstürze**, **99,56%** AST-Abdeckung, **0 falsche Auto-Edits**, **98,55%** Top-20-Recall und **5/6 (83,3%)** erfolgreich verifizierte KI-Reparaturen mit **100%** exaktem Rollback. Siehe [docs/evaluation.md](../evaluation.md).

## Für KI-Coding-Agenten gemacht

In 10 Sekunden per `uvx` in Claude Desktop, Cursor oder Claude Code einbinden (kein Klonen, kein API-Key):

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

## Installation

Erfordert Python 3.9+ (getestet von 3.9 bis 3.15) und Git.

```bash
pip install "athena-mcp[ast]"
pip install athena-mcp
uvx athena-mcp --allowed-root /path/to/your/repo
```

## Schnellstart

```bash
athena map .
athena check --staged
athena breaking-changes . --base main --target HEAD --format html --output blast-radius.html
athena fix . --base main --target HEAD --format diff
athena affected-tests . --base main --target HEAD
athena verify-fix . --base main --target WORKING_TREE
```

## So funktioniert es

```mermaid
flowchart LR
    Map["Map & Graph"] --> Detect["Breaking Changes finden"]
    Detect --> Fix["Fix oder KI-Reparatur"]
    Fix --> Verify["Verifizieren oder Rollback"]
```

**14 unterstützte Sprachen:** Python, TypeScript, JavaScript, Go, Rust, C#, Java, Kotlin, Swift, PHP, C, C++, Ruby und Scala.

## CI-Integration

```yaml
- uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
  with:
    fetch-depth: 0
- uses: aaryanrwt/athena@v1.4.2
```

## Dokumentation & Lizenz

- [CLI-Referenz](../cli-examples.md) · [Evaluation](../evaluation.md) · [Integrationen](../integrations.md) · [Changelog](../../CHANGELOG.md) · [Sicherheit](../../SECURITY.md) · [Mitwirken](../../CONTRIBUTING.md)
- Unter [Apache 2.0 Lizenz](../../LICENSE). Betreut von [Aaryan Rawat](https://github.com/aaryanrwt).
