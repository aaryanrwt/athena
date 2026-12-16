<p align="center">
  <img src="https://raw.githubusercontent.com/aaryanrwt/athena/main/assets/banner-v4.png" alt="Athena: Intelligence Git et AST locale" width="100%" />
</p>

<h1 align="center">Athena</h1>

<p align="center">
  <em>Empêchez Claude Code et Cursor de casser silencieusement vos appelants ou de supprimer des tests pour simuler un build vert.</em>
</p>

<p align="center">
  <a href="../../README.md">English</a> |
  <a href="README.zh-CN.md">简体中文</a> |
  <a href="README.hi.md">हिन्दी</a> |
  <a href="README.es.md">Español</a> |
  <strong>Français</strong> |
  <a href="README.ar.md">العربية</a> |
  <a href="README.pt.md">Português</a> |
  <a href="README.ru.md">Русский</a> |
  <a href="README.ja.md">日本語</a> |
  <a href="README.de.md">Deutsch</a>
</p>

<p align="center">
  <a href="#fonctionnement"><img alt="Athena aperçu" src="https://raw.githubusercontent.com/aaryanrwt/athena/main/assets/athena-pills-v2.svg" width="100%" /></a>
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

## Démo

<p align="center">
  <img src="https://raw.githubusercontent.com/aaryanrwt/athena/main/assets/athena-cli-demo.gif" alt="Démo CLI Athena de 50 secondes" width="100%" />
</p>

## Aperçu

Vous renommez une fonction. Votre `git diff` fait deux lignes. Trois fichiers plus loin, la production casse.

```diff
# shop/pricing.py (semble anodin en revue de code)
- def get_price(item: str, qty: int) -> float:
+ def fetch_price(item: str, qty: int) -> float:
```

```text
# shop/cart.py (jamais ouvert, cassé à l'exécution)
ImportError: cannot import name 'get_price' from 'shop.pricing'
```

**Athena** est un serveur MCP et CLI local-first conçu comme garde-fou pour les agents de code IA (Claude Code, Cursor, Claude Desktop et VS Code). Il trace chaque appelant cassé sur 14 langages, bloque les modifications qui affaiblissent les tests, vérifie avec vos compilateurs et tests réels, et restaure chaque fichier bit à bit en cas d'échec. Tout tourne en local sans aucun envoi dans le cloud.

- **Bloque la triche sur les tests :** Les gardes AST rejettent les `assert` supprimés, les smoke tests sans assert (`def test_*`), les `self.assert*` supprimés et les marqueurs `skip`/`xfail`.
- **Détecte chaque appelant cassé :** Analyse AST statique sur 14 langages (0 crash sur 160 commits réels `NVIDIA/SkillEvaluator` et 120 commits OpenAI, Microsoft et Anthropic), plus alertes `**kwargs` et YAML/Jinja.
- **Exécute uniquement les tests impactés :** 98,55 % de rappel top-20 sur 156 commits `NVIDIA/SkillEvaluator`.
- **Corrige uniquement ce qui est prouvé sûr :** Codemods déterministes (0 fausse édition sur 374 commits audités) et réparation IA bornée.
- **Vérification fail-closed :** 0 faux vert sur 13 toolchains réels; tout check désactivé ou outil manquant échoue proprement.
- **Rollback 100 % bit à bit :** Restaure chaque octet à l'identique si la vérification échoue.

**Cas réels vérifiés :**
- **`openai/openai-agents-python@0d4a52b56` :** La suppression de `usage_delta` a laissé **13 appels cassés dans 4 fichiers**. Athena a identifié les 13, corrigé 13/13 sites AST, détecté l'échec comportemental restant et tout restauré proprement.
- **`NVIDIA/SkillEvaluator` (160 commits consécutifs) :** **0 crash**, **99,56 %** de couverture AST moyenne, **0 fausse édition**, **98,55 % (408/414)** de rappel top-20 et **5/6 (83,3 %)** réparations IA validées avec **100 %** de rollback exact. Voir [docs/evaluation.md](../evaluation.md).

## Conçu pour les Agents de Code IA

Connectez Athena à Claude Desktop, Cursor ou Claude Code en 10 secondes via `uvx` (sans clonage ni clé API) :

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
# Générer la config MCP pour Cursor, Claude Desktop, VS Code ou Claude Code
athena init-mcp claude-code --allowed-root /path/to/your/repo

# Lancer un serveur MCP strictement en lecture seule et confiné au workspace
athena-mcp --toolsets git,graph,analysis,testing,evidence --read-only --allowed-root /path/to/workspace
```

## Installation

Requiert Python 3.9+ (vérifié de Python 3.9 à 3.15) et Git.

```bash
# Recommandé : installer depuis PyPI avec les grammaires Tree-sitter pour 14 langages
pip install "athena-mcp[ast]"

# Installation légère
pip install athena-mcp

# Serveur MCP sans installation via uvx
uvx athena-mcp --allowed-root /path/to/your/repo
```

Exécutez `athena doctor .` pour vérifier votre environnement.

## Démarrage Rapide

```bash
athena map .
athena graph . --query "auth"

# Détecter les breaking changes et générer une carte HTML statique du rayon d'impact
athena check --staged
athena breaking-changes . --base main --target HEAD --format html --output blast-radius.html

# Prévisualiser les correctifs sûrs et trouver les tests impactés
athena fix . --base main --target HEAD --format diff
athena affected-tests . --base main --target HEAD

# Vérifier avec vos compilateurs et tests réels
athena verify-fix . --base main --target WORKING_TREE
```

## Fonctionnement

```mermaid
flowchart LR
    Map["Carte et Graphe"] --> Detect["Détecter les Ruptures"]
    Detect --> Fix["Corriger ou Réparer"]
    Fix --> Verify["Vérifier ou Restaurer"]
```

**14 langages pris en charge :** Python, TypeScript, JavaScript, Go, Rust, C#, Java, Kotlin, Swift, PHP, C, C++, Ruby et Scala.

## Intégration CI

```yaml
- uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
  with:
    fetch-depth: 0
- uses: aaryanrwt/athena@v1.4.2
```

## Documentation et Contribution

- [Référence CLI](../cli-examples.md) · [Évaluation](../evaluation.md) · [Intégrations](../integrations.md) · [Changelog](../../CHANGELOG.md) · [Sécurité](../../SECURITY.md) · [Contribuer](../../CONTRIBUTING.md)

## Licence

Publié sous [licence Apache 2.0](../../LICENSE). Maintenu par [Aaryan Rawat](https://github.com/aaryanrwt).
