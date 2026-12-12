<p align="center">
  <img src="../../assets/banner-v4.png" alt="Athena: Локальный движок Git и AST анализа" width="100%" />
</p>

<h1 align="center">Athena</h1>

<p align="center">
  <em>Ваш git diff говорит, что всё безопасно. Athena проверяет все места вызова.</em>
</p>

<p align="center">
  <a href="../../README.md">English</a> |
  <a href="README.zh-CN.md">简体中文</a> |
  <a href="README.hi.md">हिन्दी</a> |
  <a href="README.es.md">Español</a> |
  <a href="README.fr.md">Français</a> |
  <a href="README.ar.md">العربية</a> |
  <a href="README.pt.md">Português</a> |
  <strong>Русский</strong> |
  <a href="README.ja.md">日本語</a> |
  <a href="README.de.md">Deutsch</a>
</p>

<p align="center">
  <a href="#как-это-работает"><img alt="Обзор возможностей Athena" src="../../assets/athena-pills-v2.svg" width="100%" /></a>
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

## Обзор

Athena — это локальный CLI-инструмент и MCP-сервер, который обнаруживает ломающие изменения API до их попадания в основную ветку. Он находит все затронутые места вызова, применяет безопасные детерминированные исправления там, где намерение однозначно, и проверяет результат реальными компиляторами и тестами. Для семантических изменений Athena передаёт ограниченный контекст ИИ-модели и выполняет побайтовый откат при провале проверки.

Всё выполняется локально на вашей машине. Никаких загрузок в облако и никаких векторных баз данных.

**Основные возможности**

- **Обнаружение ломающих изменений** в 14 языках через Python `ast` и Tree-sitter с полным радиусом влияния.
- **Выбор затронутых тестов**, ранжированных по изменённым символам и вызывающему коду.
- **Детерминированные исправления** для механического рефакторинга с нулём ложных правок на реальных репозиториях.
- **Исправление с помощью ИИ** через локальные модели Ollama, любой OpenAI-совместимый HTTP endpoint или MCP `handoff` без API-ключей.
- **Проверка fail-closed**, подтверждающая успех только после реального запуска компиляторов и тестов.
- **Побайтовый откат** с сохранением переводов строк, BOM и несохранённых локальных правок.

## Установка

Требуется Python 3.13 или выше и Git.

```bash
git clone https://github.com/aaryanrwt/athena.git
cd athena
pip install -e ".[ast]"
```

## Быстрый старт

```bash
athena map .
athena graph . --query "auth"
athena check --staged
athena breaking-changes . --base main --target HEAD
athena fix . --base main --target HEAD --format diff
athena affected-tests . --base main --target HEAD
athena verify-fix . --base main --target WORKING_TREE
```

## Как это работает

```mermaid
flowchart LR
    Map["Карта и Граф"] --> Detect["Поиск поломок"]
    Detect --> Fix["Правка или ИИ"]
    Fix --> Verify["Проверка или Откат"]
```

1. **Карта.** `athena map` и `athena graph` индексируют экспорты и вызовы в `.athena/graph.json`.
2. **Обнаружение.** `athena breaking-changes` находит удалённые символы, новые обязательные параметры, устаревшие Python-импорты и ссылки в шаблонах YAML/Jinja (`.yml`, `.yaml`, `.j2`, `.jinja`, `.jinja2`).
3. **Исправление.** `athena fix` применяет только доказуемо безопасные патчи; если механический патч не проходит проверку, изменения откатываются и задача передаётся ИИ.
4. **Проверка.** `athena verify-fix` запускает реальные инструменты (`pytest`, `mypy`, `go test`, `cargo test`, `tsc`, `dotnet test`, `mvn test`) и никогда не выдаёт ложный зелёный статус.

**Поддерживаемые языки:** Python, TypeScript, JavaScript, Go, Rust, C#, Java, Kotlin, Swift, PHP, C, C++, Ruby и Scala.

## Исправление с помощью ИИ

```bash
athena repair . --base main --target WORKING_TREE --provider handoff
athena repair . --base main --target WORKING_TREE --provider ollama --model <your-local-model> --apply
athena repair . --base main --target WORKING_TREE --provider openai-compat \
  --base-url <endpoint-url> --model <your-model> --apply
```

## Интеграция с MCP и CI

Athena предоставляет 18 MCP-инструментов, 6 ресурсов и 4 рабочих промпта по `stdio` или локальному HTTP.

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

## Бенчмарки

**Детерминированное ядро (без ИИ)**

<p align="center">
  <img src="../../assets/benchmarks-core.svg" alt="Бенчмарки детерминированного ядра Athena" width="100%" />
</p>

**Исправление с помощью ИИ (протестированные модели)**

<p align="center">
  <img src="../../assets/benchmarks-ai.svg" alt="Бенчмарки ИИ-исправлений Athena" width="100%" />
</p>

## Документация

- [Справочник CLI](../../docs/cli-examples.md)
- [Оценка и методология](../../docs/evaluation.md)
- [Интеграции: CI, Docker, MCP, провайдеры ИИ](../../docs/integrations.md)
- [История изменений](../../CHANGELOG.md)
- [Политика безопасности](../../SECURITY.md)
- [Участие в разработке](../../CONTRIBUTING.md)

## История звёзд

<p align="center">
  <a href="https://github.com/aaryanrwt/athena/stargazers"><img alt="Athena Star History" src="../../assets/star-history.svg" width="100%" /></a>
</p>

## Лицензия

Распространяется под [лицензией Apache 2.0](../../LICENSE). Поддерживается Aaryan Rawat.
