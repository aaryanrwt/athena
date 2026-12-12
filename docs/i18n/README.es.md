<p align="center">
  <img src="../../assets/banner-v4.png" alt="Athena: Inteligencia Git y AST local-first" width="100%" />
</p>

<h1 align="center">Athena</h1>

<p align="center">
  <em>Tu git diff dice que es seguro. Athena comprueba a los llamadores.</em>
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
  <a href="#cómo-funciona"><img alt="Resumen de capacidades de Athena" src="../../assets/athena-pills-v2.svg" width="100%" /></a>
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

## Descripción general

Athena es una CLI y un servidor MCP local-first que detecta cambios incompatibles de API antes de que lleguen a tu rama principal. Mapea cada llamador afectado, aplica correcciones deterministas seguras cuando la intención es inequívoca y verifica el resultado con tus compiladores y pruebas reales. Para cambios semánticos que las reglas estáticas no pueden resolver, Athena entrega un contexto acotado y aislado a un modelo de IA y revierte bit a bit si la verificación falla.

Todo se ejecuta en tu máquina. Sin subidas a la nube y sin bases de datos vectoriales.

**Capacidades clave**

- **Detección de cambios incompatibles** en 14 lenguajes usando Python `ast` y Tree-sitter, con el radio de impacto completo.
- **Selección de pruebas afectadas** ordenadas por símbolos modificados y sus llamadores.
- **Correcciones deterministas** para refactorizaciones mecánicas (renombrados, cambios de argumentos con nombre, intercambios de parámetros, guardas `None`, sincronización de docstrings) con cero ediciones falsas en pruebas reales.
- **Reparación asistida por IA** mediante modelos locales de Ollama, cualquier endpoint HTTP compatible con OpenAI o `handoff` MCP sin claves API.
- **Verificación fail-closed** que solo informa éxito cuando los compiladores y pruebas se ejecutaron y pasaron realmente.
- **Reversión bit a bit** que preserva saltos de línea, BOM y trabajo local no confirmado.

## Índice

- [Instalación](#instalación)
- [Inicio rápido](#inicio-rápido)
- [Cómo funciona](#cómo-funciona)
- [Reparación asistida por IA](#reparación-asistida-por-ia)
- [Integración MCP y CI](#integración-mcp-y-ci)
- [Benchmarks](#benchmarks)
- [Documentación](#documentación)
- [Historial de estrellas](#historial-de-estrellas)
- [Licencia](#licencia)

## Instalación

Requiere Python 3.13 o superior y Git.

```bash
git clone https://github.com/aaryanrwt/athena.git
cd athena
pip install -e ".[ast]"
```

El extra `[ast]` instala las gramáticas de Tree-sitter para los 14 lenguajes. Usa `pip install -e .` para una instalación ligera y ejecuta `athena doctor .` para comprobar tu entorno.

## Inicio rápido

```bash
# Mapear el repositorio y consultar el grafo de código
athena map .
athena graph . --query "auth"

# Detectar cambios incompatibles y llamadores afectados
athena check --staged
athena breaking-changes . --base main --target HEAD

# Previsualizar correcciones deterministas y buscar pruebas afectadas
athena fix . --base main --target HEAD --format diff
athena affected-tests . --base main --target HEAD

# Verificar con compiladores, comprobadores de tipos y pruebas afectadas
athena verify-fix . --base main --target WORKING_TREE
```

## Cómo funciona

```mermaid
flowchart LR
    Map["Mapa y Grafo"] --> Detect["Detectar Rupturas"]
    Detect --> Fix["Corregir o Reparar"]
    Fix --> Verify["Verificar o Revertir"]
```

1. **Mapear.** `athena map` y `athena graph` indexan exportaciones y puntos de llamada en `.athena/graph.json`.
2. **Detectar.** `athena breaking-changes` identifica símbolos eliminados, nuevos parámetros obligatorios y cambios de firma, trazando llamadores, importaciones obsoletas de Python y referencias en plantillas YAML/Jinja (`.yml`, `.yaml`, `.j2`, `.jinja`, `.jinja2`).
3. **Corregir.** `athena fix` aplica parches solo cuando son demostrablemente seguros. Si un parche mecánico falla la verificación, se revierte y pasa el problema a la IA en lugar de terminar con cero tareas.
4. **Verificar.** `athena verify-fix` ejecuta las herramientas reales (`pytest`, `mypy`, `go test`, `cargo test`, `tsc`, `dotnet test`, `mvn test`) y falla cerrado si faltan herramientas o si se desactivan las pruebas.

**Lenguajes compatibles:** Python, TypeScript, JavaScript, Go, Rust, C#, Java, Kotlin, Swift, PHP, C, C++, Ruby y Scala.

| Comando | Propósito |
| :--- | :--- |
| `athena map` / `athena graph` | Visión arquitectónica y consultas de grafo |
| `athena breaking-changes` | Auditoría AST con radio de impacto |
| `athena affected-tests` | Selección priorizada de pruebas afectadas |
| `athena fix` | Previsualizar o aplicar parches deterministas seguros |
| `athena repair` | Reparación en bucle cerrado con reversión |
| `athena verify-fix` | Compilador, tipado, pruebas y reauditoría AST |
| `athena check` / `athena semver-check` | Controles pre-commit y CI (JSON, SARIF, HTML) |
| `athena doctor` | Diagnóstico de entorno y herramientas |

La referencia completa de los 21 subcomandos está en [docs/cli-examples.md](../../docs/cli-examples.md).

## Reparación asistida por IA

```bash
# Entregar contexto acotado a cualquier cliente MCP activo (sin claves API extra)
athena repair . --base main --target WORKING_TREE --provider handoff

# Cualquier modelo local mediante Ollama
athena repair . --base main --target WORKING_TREE --provider ollama --model <your-local-model> --apply

# Cualquier endpoint HTTP compatible con OpenAI
athena repair . --base main --target WORKING_TREE --provider openai-compat \
  --base-url <endpoint-url> --model <your-model> --apply
```

Proveedores verificados en vivo: `handoff`, `ollama` y `openai-compat`. Athena no impone ningún modelo específico. Consulta [CONTRIBUTING.md](../../CONTRIBUTING.md) para ayudar a verificar adaptadores CLI experimentales.

## Integración MCP y CI

Athena expone 18 herramientas MCP, 6 recursos y 4 prompts de flujo de trabajo sobre `stdio` o HTTP local.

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

Consulta [docs/integrations.md](../../docs/integrations.md) para Docker, pre-commit y aceleración Rust opcional.

## Benchmarks

Todos los resultados se miden sobre historial real de commits open-source.

**Núcleo determinista (sin IA)**

<p align="center">
  <img src="../../assets/benchmarks-core.svg" alt="Benchmarks del núcleo determinista de Athena" width="100%" />
</p>

**Reparación asistida por IA (modelos de referencia probados)**

<p align="center">
  <img src="../../assets/benchmarks-ai.svg" alt="Benchmarks de reparación asistida por IA de Athena" width="100%" />
</p>

## Documentación

- [Referencia CLI](../../docs/cli-examples.md)
- [Evaluación y metodología](../../docs/evaluation.md)
- [Integraciones: CI, Docker, MCP, Proveedores IA](../../docs/integrations.md)
- [Registro de cambios](../../CHANGELOG.md)
- [Política de seguridad](../../SECURITY.md)
- [Guía de contribución](../../CONTRIBUTING.md)

## Historial de estrellas

<p align="center">
  <a href="https://github.com/aaryanrwt/athena/stargazers"><img alt="Athena Star History" src="../../assets/star-history.svg" width="100%" /></a>
</p>

## Licencia

Publicado bajo la [Licencia Apache 2.0](../../LICENSE). Mantenido por Aaryan Rawat.
