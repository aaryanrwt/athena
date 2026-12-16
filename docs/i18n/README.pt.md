<p align="center">
  <img src="https://raw.githubusercontent.com/aaryanrwt/athena/main/assets/banner-v4.png" alt="Athena: Inteligência local de Git e AST" width="100%" />
</p>

<h1 align="center">Athena</h1>

<p align="center">
  <em>Impeça o Claude Code e o Cursor de quebrar chamadas silenciosamente ou apagar testes para simular um build verde.</em>
</p>

<p align="center">
  <a href="../../README.md">English</a> |
  <a href="README.zh-CN.md">简体中文</a> |
  <a href="README.hi.md">हिन्दी</a> |
  <a href="README.es.md">Español</a> |
  <a href="README.fr.md">Français</a> |
  <a href="README.ar.md">العربية</a> |
  <strong>Português</strong> |
  <a href="README.ru.md">Русский</a> |
  <a href="README.ja.md">日本語</a> |
  <a href="README.de.md">Deutsch</a>
</p>

<p align="center">
  <a href="#como-funciona"><img alt="Athena resumo" src="https://raw.githubusercontent.com/aaryanrwt/athena/main/assets/athena-pills-v2.svg" width="100%" /></a>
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

## Demonstração

<p align="center">
  <img src="https://raw.githubusercontent.com/aaryanrwt/athena/main/assets/athena-cli-demo.gif" alt="Demonstração ao vivo de 50 segundos do Athena CLI" width="100%" />
</p>

## Visão Geral

Você renomeia uma função. Seu `git diff` tem duas linhas. Três arquivos adiante, a produção quebra.

```diff
# shop/pricing.py (parece inofensivo no code review)
- def get_price(item: str, qty: int) -> float:
+ def fetch_price(item: str, qty: int) -> float:
```

```text
# shop/cart.py (nunca aberto, quebrado em runtime)
ImportError: cannot import name 'get_price' from 'shop.pricing'
```

**Athena** é um servidor MCP e CLI local-first que atua como guarda-corpo para agentes de código IA (Claude Code, Cursor, Claude Desktop e VS Code). Ele rastreia cada chamador quebrado em 14 linguagens, bloqueia edições que enfraquecem testes, verifica com compiladores e testes reais e faz rollback bit a bit em caso de falha. Tudo roda localmente, sem uploads para a nuvem.

- **Bloqueia trapaças em testes:** Guardas AST rejeitam `assert` removidos, smoke tests sem assert (`def test_*`), chamadas `self.assert*` do `unittest` removidas e marcadores `skip`/`xfail`.
- **Detecta todos os chamadores quebrados:** Rastreamento AST em 14 linguagens (0 falhas em 160 commits reais do `NVIDIA/SkillEvaluator` e 120 da OpenAI, Microsoft e Anthropic), além de avisos para `**kwargs` e YAML/Jinja.
- **Executa apenas os testes impactados:** 98,55% (408/414) de recall top-20 em 156 commits do `NVIDIA/SkillEvaluator`.
- **Corrige apenas o comprovadamente seguro:** Codemods determinísticos (0 edições falsas em 374 commits auditados) e reparo IA limitado.
- **Verificação fail-closed e rollback 100% bit a bit:** 0 falsos verdes em 13 toolchains reais.

**Casos reais verificados:**
- **`openai/openai-agents-python@0d4a52b56`:** Remover `usage_delta` deixou **13 chamadas quebradas em 4 arquivos**. O Athena encontrou todas, corrigiu 13/13 locais AST, pegou a falha restante nos testes e reverteu tudo perfeitamente.
- **`NVIDIA/SkillEvaluator` (160 commits):** **0 crashes**, **99,56%** cobertura AST, **0 edições falsas**, **98,55%** recall top-20 e **5/6 (83,3%)** reparos IA validados com **100%** rollback exato. Veja [docs/evaluation.md](../evaluation.md).

## Feito para Agentes de Código IA

Conecte ao Claude Desktop, Cursor ou Claude Code em 10 segundos com `uvx`:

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

## Instalação

Requer Python 3.9+ (verificado de 3.9 a 3.15) e Git.

```bash
pip install "athena-mcp[ast]"
pip install athena-mcp
uvx athena-mcp --allowed-root /path/to/your/repo
```

## Início Rápido

```bash
athena map .
athena check --staged
athena breaking-changes . --base main --target HEAD --format html --output blast-radius.html
athena fix . --base main --target HEAD --format diff
athena affected-tests . --base main --target HEAD
athena verify-fix . --base main --target WORKING_TREE
```

## Como Funciona

```mermaid
flowchart LR
    Map["Mapa e Grafo"] --> Detect["Detectar Quebras"]
    Detect --> Fix["Corrigir ou Reparar"]
    Fix --> Verify["Verificar ou Reverter"]
```

**14 linguagens suportadas:** Python, TypeScript, JavaScript, Go, Rust, C#, Java, Kotlin, Swift, PHP, C, C++, Ruby e Scala.

## Integração CI

```yaml
- uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
  with:
    fetch-depth: 0
- uses: aaryanrwt/athena@v1.4.2
```

## Documentação e Licença

- [Referência CLI](../cli-examples.md) · [Avaliação](../evaluation.md) · [Integrações](../integrations.md) · [Changelog](../../CHANGELOG.md) · [Segurança](../../SECURITY.md) · [Contribuir](../../CONTRIBUTING.md)
- Sob [Licença Apache 2.0](../../LICENSE). Mantido por [Aaryan Rawat](https://github.com/aaryanrwt).
