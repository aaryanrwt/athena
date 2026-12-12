<p align="center">
  <img src="../../assets/banner-v4.png" alt="Athena : Intelligence Git et AST locale" width="100%" />
</p>

<h1 align="center">Athena</h1>

<p align="center">
  <em>Votre git diff dit que c'est sûr. Athena vérifie les appelants.</em>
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
  <a href="#fonctionnement"><img alt="Aperçu des fonctionnalités d'Athena" src="../../assets/athena-pills-v2.svg" width="100%" /></a>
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

## Présentation

Athena est une CLI et un serveur MCP local-first qui détecte les changements d'API cassants avant leur fusion dans votre branche principale. Il cartographie chaque appelant impacté, applique des correctifs déterministes sûrs lorsque l'intention est sans ambiguïté et vérifie le résultat avec vos vrais compilateurs et tests. Pour les changements sémantiques, Athena transmet un contexte borné à un modèle d'IA et restaure chaque octet à l'identique si la vérification échoue.

Tout s'exécute sur votre machine. Aucun envoi dans le cloud et aucune base vectorielle.

**Capacités clés**

- **Détection de ruptures d'API** sur 14 langages via Python `ast` et Tree-sitter, avec rayon d'impact complet.
- **Sélection des tests impactés** classés par symboles modifiés et appelants.
- **Correctifs déterministes** pour les refactorings mécaniques (renommages, arguments nommés, échanges de paramètres, gardes `None`, docstrings) sans aucune fausse édition sur les rejeux réels.
- **Réparation assistée par IA** via Ollama en local, tout endpoint HTTP compatible OpenAI ou `handoff` MCP sans clé API.
- **Vérification fail-closed** qui ne signale un succès que si les compilateurs et tests ont réellement été exécutés et réussis.
- **Rollback exact au bit près** préservant fins de ligne, BOM et modifications non commitées.

## Sommaire

- [Installation](#installation)
- [Démarrage rapide](#démarrage-rapide)
- [Fonctionnement](#fonctionnement)
- [Réparation assistée par IA](#réparation-assistée-par-ia)
- [Intégration MCP et CI](#intégration-mcp-et-ci)
- [Benchmarks](#benchmarks)
- [Documentation](#documentation)
- [Historique des étoiles](#historique-des-étoiles)
- [Licence](#licence)

## Installation

Nécessite Python 3.13 ou ultérieur et Git.

```bash
git clone https://github.com/aaryanrwt/athena.git
cd athena
pip install -e ".[ast]"
```

L'option `[ast]` installe les grammaires Tree-sitter pour les 14 langages. Utilisez `pip install -e .` pour une installation légère et `athena doctor .` pour vérifier votre environnement.

## Démarrage rapide

```bash
athena map .
athena graph . --query "auth"
athena check --staged
athena breaking-changes . --base main --target HEAD
athena fix . --base main --target HEAD --format diff
athena affected-tests . --base main --target HEAD
athena verify-fix . --base main --target WORKING_TREE
```

## Fonctionnement

```mermaid
flowchart LR
    Map["Carte et Graphe"] --> Detect["Détecter les Ruptures"]
    Detect --> Fix["Corriger ou Réparer"]
    Fix --> Verify["Vérifier ou Restaurer"]
```

1. **Cartographier.** `athena map` et `athena graph` indexent exports et appels dans `.athena/graph.json`.
2. **Détecter.** `athena breaking-changes` repère symboles supprimés, nouveaux paramètres requis, imports Python obsolètes et références dans les modèles YAML/Jinja (`.yml`, `.yaml`, `.j2`, `.jinja`, `.jinja2`).
3. **Corriger.** `athena fix` n'applique que les correctifs prouvés sûrs. Si un correctif mécanique échoue à la vérification, Athena annule et transmet la tâche à l'IA.
4. **Vérifier.** `athena verify-fix` exécute vos vrais outils (`pytest`, `mypy`, `go test`, `cargo test`, `tsc`, `dotnet test`, `mvn test`) et échoue par défaut si des vérifications manquent ou sont désactivées.

**Langages pris en charge :** Python, TypeScript, JavaScript, Go, Rust, C#, Java, Kotlin, Swift, PHP, C, C++, Ruby et Scala.

| Commande | Rôle |
| :--- | :--- |
| `athena map` / `athena graph` | Vue d'architecture et requêtes de graphe |
| `athena breaking-changes` | Audit AST avec rayon d'impact |
| `athena affected-tests` | Sélection priorisée des tests impactés |
| `athena fix` | Prévisualiser ou appliquer les correctifs sûrs |
| `athena repair` | Réparation en boucle fermée avec rollback |
| `athena verify-fix` | Compilateur, typage, tests et ré-audit AST |
| `athena check` / `athena semver-check` | Portes pre-commit et CI (JSON, SARIF, HTML) |
| `athena doctor` | Diagnostic environnement et outils |

Référence complète des 21 sous-commandes : [docs/cli-examples.md](../../docs/cli-examples.md).

## Réparation assistée par IA

```bash
athena repair . --base main --target WORKING_TREE --provider handoff
athena repair . --base main --target WORKING_TREE --provider ollama --model <your-local-model> --apply
athena repair . --base main --target WORKING_TREE --provider openai-compat \
  --base-url <endpoint-url> --model <your-model> --apply
```

Fournisseurs vérifiés en conditions réelles : `handoff`, `ollama` et `openai-compat`. Voir [CONTRIBUTING.md](../../CONTRIBUTING.md) pour contribuer à la vérification des adaptateurs CLI expérimentaux.

## Intégration MCP et CI

Athena expose 18 outils MCP, 6 ressources et 4 prompts sur `stdio` ou HTTP local.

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

Voir [docs/integrations.md](../../docs/integrations.md) pour Docker, pre-commit et l'accélération Rust optionnelle.

## Benchmarks

Tous les résultats proviennent d'historiques réels de dépôts open-source.

**Cœur déterministe (sans IA)**

<p align="center">
  <img src="../../assets/benchmarks-core.svg" alt="Benchmarks du cœur déterministe Athena" width="100%" />
</p>

**Réparation assistée par IA (modèles de référence testés)**

<p align="center">
  <img src="../../assets/benchmarks-ai.svg" alt="Benchmarks de réparation IA Athena" width="100%" />
</p>

## Documentation

- [Référence CLI](../../docs/cli-examples.md)
- [Évaluation et méthodologie](../../docs/evaluation.md)
- [Intégrations : CI, Docker, MCP, Fournisseurs IA](../../docs/integrations.md)
- [Journal des modifications](../../CHANGELOG.md)
- [Politique de sécurité](../../SECURITY.md)
- [Guide de contribution](../../CONTRIBUTING.md)

## Historique des étoiles

<p align="center">
  <a href="https://github.com/aaryanrwt/athena/stargazers"><img alt="Athena Star History" src="../../assets/star-history.svg" width="100%" /></a>
</p>

## Licence

Distribué sous [licence Apache 2.0](../../LICENSE). Maintenu par Aaryan Rawat.
