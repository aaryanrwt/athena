<p align="center">
  <img src="https://raw.githubusercontent.com/aaryanrwt/athena/main/assets/banner-v4.png" alt="Athena: Inteligencia local de Git y AST" width="100%" />
</p>

<h1 align="center">Athena</h1>

<p align="center">
  <em>Evita que Claude Code y Cursor rompan llamadas en silencio o eliminen pruebas para simular un build verde.</em>
</p>

<p align="center">
  <a href="../../README.md">English</a> |
  <a href="README.zh-CN.md">简体中文</a> |
  <a href="README.hi.md">हिन्दी</a> |
  <strong>Español</strong> |
  <a href="README.fr.md">Français</a> |
  <a href="README.ar.md">العربية</a> |
  <a href="README.pt.md">Português</a> |
  <a href="README.ru.md">Русский</a> |
  <a href="README.ja.md">日本語</a> |
  <a href="README.de.md">Deutsch</a>
</p>

<p align="center">
  <a href="#cómo-funciona"><img alt="Athena resumen" src="https://raw.githubusercontent.com/aaryanrwt/athena/main/assets/athena-pills-v2.svg" width="100%" /></a>
</p>

<p align="center">
  <a href="https://pypi.org/project/athena-mcp/"><img alt="PyPI" src="https://img.shields.io/pypi/v/athena-mcp?style=flat-square&color=111827&label=pypi" /></a>
  <a href="https://pepy.tech/projects/athena-mcp"><img alt="PyPI Downloads" src="https://static.pepy.tech/personalized-badge/athena-mcp?period=total&units=INTERNATIONAL_SYSTEM&left_color=BLACK&right_color=GREEN&left_text=downloads" /></a>
  <a href="https://github.com/marketplace/actions/athena-breaking-change-audit"><img alt="GitHub Marketplace" src="https://img.shields.io/badge/marketplace-athena--action-111827?style=flat-square&logo=githubactions&logoColor=white" /></a>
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

## Demostración

<p align="center">
  <img src="https://raw.githubusercontent.com/aaryanrwt/athena/main/assets/athena-cli-demo.gif" alt="Demostración en vivo de Athena CLI de 50 segundos" width="100%" />
</p>

## Resumen

Renombras una función. Tu `git diff` tiene dos líneas. Tres archivos más allá, producción falla.

```diff
# shop/pricing.py (parece inofensivo en code review)
- def get_price(item: str, qty: int) -> float:
+ def fetch_price(item: str, qty: int) -> float:
```

```text
# shop/cart.py (nunca abierto, roto en ejecución)
ImportError: cannot import name 'get_price' from 'shop.pricing'
```

**Athena** es un servidor MCP y CLI local-first que actúa como barrera de seguridad para agentes de código (Claude Code, Cursor, Claude Desktop y VS Code). Rastrea cada llamada rota en 14 lenguajes, bloquea ediciones que debilitan pruebas, verifica con tus compiladores y tests reales y revierte bit a bit si algo falla. Todo corre en tu máquina sin subidas a la nube ni bases vectoriales.

- **Evita trampas en los tests:** Los guardias AST rechazan `assert` eliminados, pruebas smoke sin asserts (`def test_*`), llamadas `self.assert*` de `unittest` borradas y marcadores `skip`/`xfail`.
- **Detecta cada caller roto:** Rastreo estático AST en 14 lenguajes (0 fallos en 160 commits reales de `NVIDIA/SkillEvaluator` y 120 de OpenAI, Microsoft y Anthropic), más avisos de `**kwargs` y plantillas YAML/Jinja.
- **Ejecuta solo los tests relevantes:** Selección priorizada de pruebas (98.55% de recall top-20 en 156 commits de `NVIDIA/SkillEvaluator`).
- **Corrige solo lo demostrablemente seguro:** Codemods deterministas (0 ediciones falsas en 374 commits auditados) con reparación IA acotada para refactorizaciones semánticas.
- **Verificación fail-closed:** 0 falsos verdes en 13 toolchains reales; si faltan herramientas o se desactivan checks, nunca reporta verde.
- **Rollback 100% bit a bit:** Restaura cada archivo intacto si la verificación falla.

**Casos reales verificados:**
- **`openai/openai-agents-python@0d4a52b56`:** Eliminar `usage_delta` dejó **13 llamadas rotas en 4 archivos**. Athena las localizó todas, corrigió 13/13 llamadas AST, detectó el fallo restante en pruebas y revirtió cada byte.
- **`NVIDIA/SkillEvaluator` (160 commits consecutivos):** **0 crashes**, **99.56%** cobertura AST promedio, **0 ediciones falsas**, **98.55% (408/414)** recall top-20 y **5/6 (83.3%)** reparaciones IA verificadas en verde con **100%** rollback exacto. Ver [docs/evaluation.md](../evaluation.md).

## Diseñado para Agentes de Código IA

Conecta Athena a Claude Desktop, Cursor o Claude Code en 10 segundos con `uvx` (sin clonar repos ni claves API):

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

**Plugin de Claude Code:** instala el servidor MCP, el guardia `PreToolUse` para `git commit`/`git push` y la skill `/athena:athena-audit` en un paso ([detalles](../integrations.md#claude-code-plugin-one-command-install)):

```text
/plugin marketplace add aaryanrwt/athena
/plugin install athena@athena
```

```bash
# Generar configuración MCP para Cursor, Claude Desktop o VS Code
athena init-mcp cursor

# Servidor MCP estricto de solo lectura y confinado al workspace (sin escrituras en .athena/)
athena-mcp --toolsets git,graph,analysis,testing,evidence --read-only --allowed-root /path/to/workspace
```

## Instalación

Requiere Python 3.9+ (verificado de Python 3.9 a 3.15) y Git.

```bash
# Recomendado: instalar desde PyPI con gramáticas Tree-sitter para 14 lenguajes
pip install "athena-mcp[ast]"

# Instalación ligera (parser estructural en Python puro)
pip install athena-mcp

# Servidor MCP sin instalación vía uvx (requiere uv: https://docs.astral.sh/uv/)
uvx athena-mcp --allowed-root /path/to/your/repo
```

Ejecuta `athena doctor .` para comprobar tu entorno. Para desarrollo local desde código fuente: `git clone https://github.com/aaryanrwt/athena.git && cd athena && pip install -e ".[ast,dev]"`.

## Inicio Rápido

Ejecuta estos comandos desde la raíz de un repositorio Git tras [instalar el CLI](#instalación). Para probar el mapa del repositorio sin instalar el CLI aparte, ejecuta `uvx --from athena-mcp athena map .`.

```bash
athena map .
athena graph . --query "auth"

# Detectar breaking changes y generar mapa HTML estático de radio de impacto (modo oscuro, sin JS)
athena check --staged
athena check --staged --hard-only  # Ignorar avisos como nuevas excepciones de validación
athena breaking-changes . --base main --target HEAD --hard-only
athena report . --html --base main --target HEAD --output blast-radius.html

# Previsualizar parches seguros y seleccionar tests impactados
athena fix . --base main --target HEAD --format diff
athena affected-tests . --base main --target HEAD

# Verificar con compiladores y tests reales
athena verify-fix . --base main --target WORKING_TREE
```

## Cómo Funciona

```mermaid
flowchart LR
    Map["Mapa y Grafo"] --> Detect["Detectar Cambios"]
    Detect --> Fix["Corregir o Reparar"]
    Fix --> Verify["Verificar o Revertir"]
```

**14 lenguajes soportados:** Python, TypeScript, JavaScript, Go, Rust, C#, Java, Kotlin, Swift, PHP, C, C++, Ruby y Scala.

## Integración CI

```yaml
- uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
  with:
    fetch-depth: 0
- uses: aaryanrwt/athena@v1.4.4
```

## Documentación y Contribución

- [Referencia CLI](../cli-examples.md) · [Evaluación](../evaluation.md) · [Integraciones](../integrations.md) · [Changelog](../../CHANGELOG.md) · [Seguridad](../../SECURITY.md) · [Contribuir](../../CONTRIBUTING.md)

## Licencia

Bajo la [Licencia Apache 2.0](../../LICENSE). Mantenido por [Aaryan Rawat](https://github.com/aaryanrwt).
