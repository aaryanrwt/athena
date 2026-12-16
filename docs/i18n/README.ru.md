<p align="center">
  <img src="https://raw.githubusercontent.com/aaryanrwt/athena/main/assets/banner-v4.png" alt="Athena: Локальный анализ Git и AST" width="100%" />
</p>

<h1 align="center">Athena</h1>

<p align="center">
  <em>Не позволяйте Claude Code и Cursor незаметно ломать вызовы или удалять тесты ради «зелёного» билда.</em>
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
  <a href="#как-это-работает"><img alt="Обзор Athena" src="https://raw.githubusercontent.com/aaryanrwt/athena/main/assets/athena-pills-v2.svg" width="100%" /></a>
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

## Демо

<p align="center">
  <img src="https://raw.githubusercontent.com/aaryanrwt/athena/main/assets/athena-cli-demo.gif" alt="50-секундное демо Athena CLI" width="100%" />
</p>

## Обзор

Вы переименовали одну функцию. В `git diff` всего две строки. А через три файла падает продакшен.

```diff
# shop/pricing.py (выглядит безобидно на ревью)
- def get_price(item: str, qty: int) -> float:
+ def fetch_price(item: str, qty: int) -> float:
```

```text
# shop/cart.py (файл даже не открывали, падает в рантайме)
ImportError: cannot import name 'get_price' from 'shop.pricing'
```

**Athena** — локальный MCP-сервер и CLI-барьер безопасности для ИИ-агентов (Claude Code, Cursor, Claude Desktop, VS Code). Находит все сломанные вызовы на 14 языках, блокирует ослабление тестов, проверяет изменения реальными компиляторами и тестами и выполняет побитовый откат при сбое. Всё работает локально без загрузки кода в облако.

- **Защита от обхода тестов:** AST-проверки блокируют удаление `assert`, удаление smoke-тестов без assert (`def test_*`), удаление `unittest` `self.assert*` и добавление `skip`/`xfail`.
- **Поиск всех сломанных вызовов:** Статический AST-анализ по 14 языкам (0 сбоев на 160 коммитах `NVIDIA/SkillEvaluator` и 120 коммитах OpenAI, Microsoft и Anthropic), плюс предупреждения для `**kwargs` и YAML/Jinja.
- **Запуск только затронутых тестов:** 98.55% (408/414) top-20 recall на 156 коммитах `NVIDIA/SkillEvaluator`.
- **Только доказанно безопасные автоправки:** 0 ложных правок на 374 коммитах + ограниченный цикл ИИ-исправления.
- **Строгая проверка fail-closed и 100% побитовый откат:** 0 ложноположительных «зелёных» статусов на 13 языковых тулчейнах.

**Проверено на реальных репозиториях:**
- **`openai/openai-agents-python@0d4a52b56`:** Удаление `usage_delta` сломало **13 вызовов в 4 файлах**. Athena нашла все 13, исправила 13/13 AST-вызовов, поймала оставшийся сбой теста и чисто откатила изменения.
- **`NVIDIA/SkillEvaluator` (160 коммитов):** **0 сбоев**, **99.56%** среднее покрытие AST, **0 ложных автоправок**, **98.55%** top-20 recall и **5/6 (83.3%)** успешных ИИ-исправлений со **100%** точным откатом. См. [docs/evaluation.md](../evaluation.md).

## Для ИИ-агентов

Подключите к Claude Desktop, Cursor или Claude Code за 10 секунд через `uvx`:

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

## Установка

Требуется Python 3.9+ (проверено на 3.9–3.15) и Git.

```bash
pip install "athena-mcp[ast]"
pip install athena-mcp
uvx athena-mcp --allowed-root /path/to/your/repo
```

## Быстрый старт

```bash
athena map .
athena check --staged
athena breaking-changes . --base main --target HEAD --format html --output blast-radius.html
athena fix . --base main --target HEAD --format diff
athena affected-tests . --base main --target HEAD
athena verify-fix . --base main --target WORKING_TREE
```

## Как это работает

```mermaid
flowchart LR
    Map["Карта и граф"] --> Detect["Поиск поломок"]
    Detect --> Fix["Правка или ИИ-ремонт"]
    Fix --> Verify["Проверка или откат"]
```

**14 языков:** Python, TypeScript, JavaScript, Go, Rust, C#, Java, Kotlin, Swift, PHP, C, C++, Ruby и Scala.

## Интеграция с CI

```yaml
- uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
  with:
    fetch-depth: 0
- uses: aaryanrwt/athena@v1.4.2
```

## Документация и лицензия

- [Справка CLI](../cli-examples.md) · [Оценка](../evaluation.md) · [Интеграции](../integrations.md) · [Changelog](../../CHANGELOG.md) · [Безопасность](../../SECURITY.md) · [Участие](../../CONTRIBUTING.md)
- Лицензия [Apache 2.0](../../LICENSE). Мейнтейнер: [Aaryan Rawat](https://github.com/aaryanrwt).
