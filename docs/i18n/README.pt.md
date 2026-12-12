<p align="center">
  <img src="../../assets/banner-v4.png" alt="Athena: Inteligência Git e AST local-first" width="100%" />
</p>

<h1 align="center">Athena</h1>

<p align="center">
  <em>Seu git diff diz que é seguro. O Athena verifica os chamadores.</em>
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
  <a href="#como-funciona"><img alt="Visão geral dos recursos do Athena" src="../../assets/athena-pills-v2.svg" width="100%" /></a>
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

## Visão Geral

Athena é uma CLI e servidor MCP local-first que detecta mudanças incompatíveis de API antes que cheguem à branch principal. Ele mapeia cada chamador afetado, aplica correções determinísticas seguras quando a intenção é clara e verifica o resultado com seus compiladores e testes reais. Para mudanças semânticas, o Athena envia contexto limitado a um modelo de IA e reverte bit a bit se a verificação falhar.

Tudo roda na sua máquina. Sem uploads para a nuvem e sem bancos vetoriais.

**Principais recursos**

- **Detecção de breaking changes** em 14 linguagens com Python `ast` e Tree-sitter, com raio de impacto completo.
- **Seleção de testes afetados** ranqueados por símbolos alterados e seus chamadores.
- **Correções determinísticas** para refatorações mecânicas com zero edições falsas em replays reais.
- **Reparo assistido por IA** via Ollama local, qualquer endpoint OpenAI compatível ou `handoff` MCP sem chaves de API.
- **Verificação fail-closed** que só aprova quando compiladores e testes realmente executaram e passaram.
- **Rollback exato bit a bit** preservando quebras de linha, BOMs e alterações locais não commitadas.

## Instalação

Requer Python 3.13 ou superior e Git.

```bash
git clone https://github.com/aaryanrwt/athena.git
cd athena
pip install -e ".[ast]"
```

## Início Rápido

```bash
athena map .
athena graph . --query "auth"
athena check --staged
athena breaking-changes . --base main --target HEAD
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

1. **Mapear.** `athena map` e `athena graph` indexam exports e chamadas em `.athena/graph.json`.
2. **Detectar.** `athena breaking-changes` identifica símbolos removidos, novos parâmetros obrigatórios, imports Python obsoletos e referências em templates YAML/Jinja (`.yml`, `.yaml`, `.j2`, `.jinja`, `.jinja2`).
3. **Corrigir.** `athena fix` aplica apenas patches comprovadamente seguros; se um patch mecânico falhar na verificação, ele é revertido e enviado à IA.
4. **Verificar.** `athena verify-fix` executa ferramentas reais (`pytest`, `mypy`, `go test`, `cargo test`, `tsc`, `dotnet test`, `mvn test`) e falha fechado quando faltam ferramentas ou os testes estão desativados.

**Linguagens suportadas:** Python, TypeScript, JavaScript, Go, Rust, C#, Java, Kotlin, Swift, PHP, C, C++, Ruby e Scala.

## Reparo Assistido por IA

```bash
athena repair . --base main --target WORKING_TREE --provider handoff
athena repair . --base main --target WORKING_TREE --provider ollama --model <your-local-model> --apply
athena repair . --base main --target WORKING_TREE --provider openai-compat \
  --base-url <endpoint-url> --model <your-model> --apply
```

## Integração MCP e CI

O Athena expõe 18 ferramentas MCP, 6 recursos e 4 prompts via `stdio` ou HTTP local.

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

## Benchmarks

**Núcleo determinístico (sem IA)**

<p align="center">
  <img src="../../assets/benchmarks-core.svg" alt="Benchmarks do núcleo determinístico do Athena" width="100%" />
</p>

**Reparo assistido por IA (modelos de referência testados)**

<p align="center">
  <img src="../../assets/benchmarks-ai.svg" alt="Benchmarks de reparo por IA do Athena" width="100%" />
</p>

## Documentação

- [Referência CLI](../../docs/cli-examples.md)
- [Avaliação e Metodologia](../../docs/evaluation.md)
- [Integrações: CI, Docker, MCP, Provedores IA](../../docs/integrations.md)
- [Changelog](../../CHANGELOG.md)
- [Política de Segurança](../../SECURITY.md)
- [Guia de Contribuição](../../CONTRIBUTING.md)

## Histórico de Estrelas

<p align="center">
  <a href="https://github.com/aaryanrwt/athena/stargazers"><img alt="Athena Star History" src="../../assets/star-history.svg" width="100%" /></a>
</p>

## Licença

Licenciado sob a [Licença Apache 2.0](../../LICENSE). Mantido por Aaryan Rawat.
