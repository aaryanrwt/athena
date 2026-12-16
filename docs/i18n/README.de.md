<p align="center">
  <img src="../../assets/banner-v4.png" alt="Athena: Lokale Git- und AST-Intelligenz" width="100%" />
</p>

<h1 align="center">Athena</h1>

<p align="center">
  <em>Dein git diff sagt, es ist sicher. Athena prüft alle Aufrufer.</em>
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
  <a href="#funktionsweise"><img alt="Athena Funktionsübersicht" src="../../assets/athena-pills-v2.svg" width="100%" /></a>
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

## Überblick

Athena ist eine lokale CLI und ein MCP-Server, der inkompatible API-Änderungen erkennt, bevor sie den Main-Branch erreichen. Er erfasst jeden betroffenen Aufrufer, wendet sichere deterministische Fixes bei eindeutiger Absicht an und verifiziert das Ergebnis mit echten Compilern und Testsuiten. Bei semantischen Änderungen übergibt Athena begrenzten Kontext an ein KI-Modell und führt bei fehlgeschlagener Prüfung ein bitgenaues Rollback durch.

Alles läuft lokal auf deinem Rechner. Keine Cloud-Uploads und keine Vektordatenbanken.

**Kernfunktionen**

- **Erkennung von Breaking Changes** in 14 Sprachen per Python `ast` und Tree-sitter mit vollständigem Aufrufer-Radius.
- **Auswahl betroffener Tests**, priorisiert nach geänderten Symbolen und Aufrufern.
- **Deterministische Fixes** für mechanische Refactorings mit null Fehlbearbeitungen in realen Replays.
- **KI-gestützte Reparatur** über lokales Ollama, beliebige OpenAI-kompatible HTTP-Endpunkte oder schlüsselfreies MCP-`handoff`.
- **Fail-Closed-Verifikation**, die nur bei tatsächlich ausgeführten und bestandenen Checks Grün meldet.
- **Bitgenaues Rollback**, das Zeilenenden, BOMs und ungespeicherte lokale Arbeit bewahrt.

## Installation

Erfordert Python 3.9 oder neuer (geprüft mit Python 3.9 bis 3.15) und Git.

```bash
# Empfohlen: Installation von PyPI mit Tree-sitter-AST-Grammatiken für alle 14 Sprachen
pip install "athena-mcp[ast]"

# Schlanke Installation (strukturbasierter Fallback-Parser in reinem Python)
pip install athena-mcp

# MCP-Server ohne Installation über uvx (benötigt uv: https://docs.astral.sh/uv/)
uvx athena-mcp --allowed-root /path/to/your/repo
```

Mit `athena doctor .` prüfst du deine Umgebung. Für die lokale Entwicklung aus dem Quellcode: `git clone https://github.com/aaryanrwt/athena.git && cd athena && pip install -e ".[ast,dev]"`.

## Schnellstart

```bash
athena map .
athena graph . --query "auth"
athena check --staged
athena breaking-changes . --base main --target HEAD
athena fix . --base main --target HEAD --format diff
athena affected-tests . --base main --target HEAD
athena verify-fix . --base main --target WORKING_TREE
```

## Funktionsweise

```mermaid
flowchart LR
    Map["Karte und Graph"] --> Detect["Brüche erkennen"]
    Detect --> Fix["Fix oder KI-Reparatur"]
    Fix --> Verify["Prüfen oder Rollback"]
```

1. **Kartieren.** `athena map` und `athena graph` indexieren Exporte und Aufrufstellen in `.athena/graph.json`.
2. **Erkennen.** `athena breaking-changes` findet entfernte Symbole, neue Pflichtparameter, veraltete Python-Imports sowie YAML/Jinja-Template-Referenzen (`.yml`, `.yaml`, `.j2`, `.jinja`, `.jinja2`).
3. **Beheben.** `athena fix` wendet nur nachweislich sichere Patches an; schlägt ein mechanischer Fix fehl, wird er zurückgerollt und an die KI übergeben.
4. **Verifizieren.** `athena verify-fix` führt echte Toolchains (`pytest`, `mypy`, `go test`, `cargo test`, `tsc`, `dotnet test`, `mvn test`) aus und meldet niemals falsch-positiv Grün.

**Unterstützte Sprachen:** Python, TypeScript, JavaScript, Go, Rust, C#, Java, Kotlin, Swift, PHP, C, C++, Ruby und Scala.

## KI-gestützte Reparatur

```bash
athena repair . --base main --target WORKING_TREE --provider handoff
athena repair . --base main --target WORKING_TREE --provider ollama --model <your-local-model> --apply
athena repair . --base main --target WORKING_TREE --provider openai-compat \
  --base-url <endpoint-url> --model <your-model> --apply
```

## MCP- und CI-Integration

Binde Athena in 10 Sekunden mit `uvx` in Claude Desktop, Cursor oder Claude Code ein (ohne Klonen, ohne API-Schlüssel):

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

Athena stellt 18 MCP-Tools, 6 Ressourcen und 4 Workflow-Prompts über `stdio` oder lokales HTTP bereit.

```bash
# MCP-Konfiguration für Cursor, Claude Desktop oder VS Code erzeugen
athena init-mcp cursor

# Streng schreibgeschützter MCP-Server, auf den Arbeitsbereich beschränkt (keine Schreibzugriffe auf .athena/)
athena mcp --toolsets git,graph,analysis,testing,evidence --read-only --allowed-root /path/to/workspace
```

```yaml
- uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
  with:
    fetch-depth: 0
- uses: aaryanrwt/athena@v1.4.2
```

## Benchmarks

**Deterministischer Kern (ohne KI)**

<p align="center">
  <img src="../../assets/benchmarks-core.svg" alt="Athena Deterministische Kern-Benchmarks" width="100%" />
</p>

**KI-gestützte Reparatur (getestete Referenzmodelle)**

<p align="center">
  <img src="../../assets/benchmarks-ai.svg" alt="Athena KI-Reparatur-Benchmarks" width="100%" />
</p>

## Dokumentation

- [CLI-Referenz](../../docs/cli-examples.md)
- [Evaluierung und Methodik](../../docs/evaluation.md)
- [Integrationen: CI, Docker, MCP, KI-Anbieter](../../docs/integrations.md)
- [Changelog](../../CHANGELOG.md)
- [Sicherheitsrichtlinie](../../SECURITY.md)
- [Mitwirken](../../CONTRIBUTING.md)

## Star-Verlauf

<p align="center">
  <a href="https://github.com/aaryanrwt/athena/stargazers"><img alt="Athena Star History" src="../../assets/star-history.svg" width="100%" /></a>
</p>

## Lizenz

Veröffentlicht unter der [Apache 2.0 Lizenz](../../LICENSE). Betreut von Aaryan Rawat.
