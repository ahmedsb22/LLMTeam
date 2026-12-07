# 14 — Guide en français

Ce guide couvre l'essentiel : ce que fait le projet, comment l'installer, comment le configurer et
comment le mettre en production. Les autres pages de `documentation/` sont en anglais (norme des
projets open source) ; celle-ci est le point d'entrée francophone.

---

## 1. Ce que fait LLMTeam

LLMTeam est une plateforme d'**agents IA multiples** construite sur **CrewAI**. Cinq spécialistes
collaborent pour produire un rapport de recherche sourcé :

| Agent | Rôle | Outils |
| --- | --- | --- |
| Planificateur | Découpe la question en sous-questions et requêtes | Base de connaissances, mémoire |
| Chercheur | Collecte des preuves sur le web public | Recherche web, HTTP, navigateur |
| Analyste | Déduplique, confronte les sources, note la confiance | Navigateur, Python, base de connaissances |
| Rédacteur | Écrit le rapport (sortie structurée) | Lecture/écriture de fichiers |
| Éditeur | Vérifie les citations, bloque ou corrige | Base de connaissances, fichiers |

Ce n'est pas un chatbot : c'est un **pipeline déterministe** autour d'un cœur probabiliste.

---

## 2. Les concepts d'IA appliqués ici

| Concept | Où c'est implémenté |
| --- | --- |
| Agents spécialisés + outils | `src/llmteam/crew/agents.py`, `tools/` |
| Orchestration par tâches (DAG) | `crew/tasks.py` avec `context=[...]` |
| Sorties structurées (schemas) | `output_pydantic` + `models.py` |
| Garde-fous déterministes | `guardrails.py` (injection, PII, secrets, citations) |
| RAG local (BM25) | `retrieval.py`, dossier `knowledge/` |
| Mémoire long terme | `memory.py` (SQLite, `remember`/`recall`) |
| Orchestration événementielle (Flow) | `crew/flow.py` (intake → recherche → contrôle → révision) |
| Évaluation reproductible | `eval/rubric.py`, `eval/harness.py` |
| Observabilité | logs JSON structurés, métriques Prometheus, `run.json` |
| Human-in-the-loop | `LLMTEAM_HUMAN_APPROVAL` + `human_input` |
| Automatisation navigateur | Playwright (`tools/browser.py`) |

---

## 3. Installation

Prérequis : Python 3.11 à 3.13. `uv` est recommandé mais `pip` fonctionne aussi.

```bash
git clone https://github.com/ahmedsb22/LLMTeam.git
cd LLMTeam

uv venv
uv pip install -e ".[dev]"

cp .env.example .env
# éditez .env : LLMTEAM_LLM_API_KEY=...
```

Tout reste **dans le dossier du dépôt** : environnement virtuel, navigateur Playwright, rapports,
captures d'écran. Rien n'est installé globalement sur la machine.

Vérification :

```bash
uv run llmteam doctor
uv run pytest -q
```

Pour l'automatisation navigateur :

```bash
uv pip install -e ".[browser]"
uv run llmteam browser install     # Chromium dans ./.playwright-browsers
uv run llmteam browser check
```

---

## 4. Configuration minimale

```dotenv
# Modèle (tout endpoint compatible OpenAI fonctionne)
LLMTEAM_LLM_MODEL=openai/gpt-4o-mini
LLMTEAM_LLM_API_KEY=sk-...

# Recherche web : duckduckgo ne demande aucune clé
LLMTEAM_SEARCH_PROVIDER=duckduckgo

# Sécurité et qualité
LLMTEAM_REQUIRE_CITATIONS=true
LLMTEAM_MIN_CITATION_COVERAGE=0.6
LLMTEAM_REDACT_PII=true
```

Options utiles :

- **100 % local** : `LLMTEAM_LLM_MODEL=ollama/llama3.1`, `LLMTEAM_LLM_BASE_URL=http://localhost:11434`,
  `LLMTEAM_SEARCH_PROVIDER=none`, `LLMTEAM_BROWSER_ENABLED=false`.
- **Souveraineté des données** : un endpoint hébergé dans l'UE, télémétrie désactivée
  (`LLMTEAM_TELEMETRY_ENABLED=false`, valeur par défaut).
- **Coûts maîtrisés** : `LLMTEAM_MAX_RPM`, `LLMTEAM_MAX_ITERATIONS`, `--depth fast`.

La référence complète des variables est dans [03-configuration.md](03-configuration.md).

---

## 5. Commandes

```bash
# Vérification gratuite (aucun appel au modèle)
uv run llmteam run "Observabilité des agents LLM" --dry-run

# Rapport réel
uv run llmteam run "Obligations de l'AI Act pour les fournisseurs de LLM" \
  --audience "responsables conformité" --language fr --depth standard -o rapport.md

# Pipeline complet avec porte qualité et publication
uv run llmteam flow "État de l'observabilité des agents"

# Consultation
uv run llmteam runs
uv run llmteam show <run_id>

# Service HTTP
uv run llmteam serve --port 8000

# Évaluation de la qualité
uv run llmteam eval --threshold 7
```

Codes de sortie : `0` succès · `1` échec d'exécution · `2` erreur de configuration ·
`3` rejet par un garde-fou.

---

## 6. Automatisation navigateur : pourquoi Playwright

La question revient souvent : « pourquoi pas PyAutoGUI ou PyWinAuto ? »

| Critère | Playwright | PyAutoGUI | PyWinAuto |
| --- | --- | --- | --- |
| Mode sans écran (headless) | ✅ | ❌ | ❌ |
| Docker / CI | ✅ | ❌ (Xvfb fragile) | ❌ |
| Multiplateforme | ✅ | ⚠️ | ❌ Windows uniquement |
| Sélecteurs stables (CSS, texte, rôle) | ✅ | ❌ coordonnées écran | ⚠️ |
| Sessions parallèles | ✅ | ❌ un seul curseur | ❌ un seul bureau |
| Diagnostic | ✅ trace, DOM, console | ❌ | ⚠️ |

PyAutoGUI et PyWinAuto pilotent la **souris et le clavier du système** : ils exigent une session
Windows déverrouillée, ne fonctionnent ni en conteneur ni en CI, et ne sont pas testables côté
serveur. Ils sont donc volontairement **absents** des dépendances. Si vous devez automatiser une
application de bureau Windows ancienne, ajoutez un adaptateur optionnel, désactivé par défaut, et
gardez-le hors de l'image serveur (voir
[05-browser-automation.md](05-browser-automation.md#8-when-you-really-need-desktop-gui-automation)).

Exemple de recette navigateur :

```python
from llmteam.tools.browser import run_automation_plan

plan = [
    {"action": "goto", "url": "https://example.org/recherche"},
    {"action": "fill", "selector": "#q", "value": "crewai"},
    {"action": "click", "selector": "button[type=submit]"},
    {"action": "wait_for", "selector": "main"},
    {"action": "extract", "selector": "main", "max_chars": 4000},
]
resultat = run_automation_plan(plan)
print(resultat.ok, resultat.data.get("text", "")[:300])
```

---

## 7. Architecture

```mermaid
flowchart TB
    U["Opérateur"] --> CLI["CLI llmteam"]
    U --> API["API FastAPI"]

    CLI --> CORE["Noyau d'orchestration"]
    API --> CORE

    CORE --> CREW["Crew : 5 agents, 5 tâches"]
    CORE --> FLOW["Flow : intake, contrôle, révision, publication"]
    CORE --> DB[("SQLite : runs, notes")]
    CORE --> FS[("runs/ artifacts/ workspace/")]

    CREW --> OUTILS["Outils"]
    OUTILS --> WEB["Web public"]
    OUTILS --> NAV["Chromium headless"]
    OUTILS --> KB[("knowledge/")]

    CREW --> LLM["Fournisseur LLM"]
```

Le détail (diagrammes de séquence, états, modèle de données) est dans
[01-architecture.md](01-architecture.md).

---

## 8. Garde-fous : ce qui empêche un mauvais rapport de sortir

1. **Entrée** : détection d'injection de prompt, taille maximale, secrets refusés, PII masquées.
2. **Outils** : protection SSRF (adresses privées, loopback, métadonnées cloud), bac à sable
   fichiers, liste blanche de domaines en option.
3. **Sortie** : schéma pydantic obligatoire, minimum de deux sources, couverture de citations
   ≥ 60 %, recherche de secrets dans le rapport.
4. **Révision** : un agent éditeur rend un verdict (`approved`, note sur 10, corrections).
5. **Publication** : un Flow peut relancer une seule fois, puis écrire `runs/<id>/final.md`.

Un rapport sans sources ne sort pas. C'est un choix produit, pas un réglage cosmétique.

---

## 9. API HTTP

```bash
curl -s -X POST http://localhost:8000/v1/runs \
  -H "Authorization: Bearer $LLMTEAM_KEY" \
  -H "Content-Type: application/json" \
  -d '{"topic":"Obligations de l AI Act pour les fournisseurs de LLM","language":"fr"}'

curl -s http://localhost:8000/v1/runs/<run_id> -H "Authorization: Bearer $LLMTEAM_KEY"
```

Points d'entrée : `/healthz`, `/readyz`, `/metrics`, `/v1/tools`, `/v1/runs`, `/v1/runs/{id}`.
Détails et exemples complets : [07-api-reference.md](07-api-reference.md).

---

## 10. Mise en production

```bash
cp .env.example .env      # clés, tokens API, domaine autorisés
docker compose up --build
```

Liste de contrôle avant d'exposer le service :

- [ ] `LLMTEAM_API_KEYS` défini, TLS terminé devant l'API.
- [ ] `LLMTEAM_ALLOW_CODE_EXECUTION=false` (valeur par défaut).
- [ ] `LLMTEAM_BROWSER_ALLOWED_DOMAINS` restreint aux sites nécessaires.
- [ ] `LLMTEAM_TELEMETRY_ENABLED=false` sauf accord contractuel.
- [ ] Volumes persistants pour `runs/` et `artifacts/`.
- [ ] `llmteam eval` dans la CI.
- [ ] Journaux exportés avec une durée de conservation définie.

Le modèle économique, la montée en charge et la feuille de route sont dans
[11-commercialization.md](11-commercialization.md). La sécurité et la conformité (RGPD, AI Act)
sont traitées dans [10-security-and-compliance.md](10-security-and-compliance.md).

---

## 11. Questions fréquentes

**Est-ce que le projet fonctionne sans clé API ?**
Oui pour tout ce qui est vérification : `--dry-run` construit le crew sans appeler le modèle, et la
suite de tests (107 tests) ne fait aucun appel réseau. Pour produire un rapport, il faut un modèle :
OpenAI, OpenRouter, Groq, vLLM ou Ollama.

**Combien coûte un rapport ?**
De l'ordre de 0,01 à 0,04 $ avec `gpt-4o-mini`, 0,15 à 0,35 $ avec `gpt-4o`. Le champ
`estimated_cost_usd` de chaque run donne l'ordre de grandeur.

**Puis-je ajouter mes propres documents ?**
Oui : déposez des fichiers `.md` ou `.txt` dans `knowledge/`. L'outil `search_knowledge` les indexe
(BM25) et les agents les citent.

**Puis-je changer d'agent ou ajouter un outil ?**
Oui. Un agent : `ROLES` et `TOOLSETS` dans `crew/agents.py` plus une tâche. Un outil : une fonction
pure dans `tools/` puis un adaptateur dans `tools/registry.py`. Voir
[04-agents-and-tools.md](04-agents-and-tools.md).

**Où sont stockés les rapports ?**
`runs/<run_id>/report.md` et `run.json` ; la base SQLite `runs/llmteam.sqlite3` contient les
enregistrements. Rien ne sort de la machine sauf les appels au fournisseur de modèle et au web.

**Le projet est-il prêt à être commercialisé ?**
Le socle l'est : API authentifiée, quotas, conteneur, métriques, tests, documentation, analyse de
sécurité. Les briques manquantes pour un contrat B2B (multi-tenant, SSO, file d'attente durable)
sont listées honnêtement dans [11-commercialization.md](11-commercialization.md#2-what-is-deliberately-missing-and-what-to-charge-for).
