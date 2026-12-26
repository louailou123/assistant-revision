# Assistant de révision

Projet SOA de type LLM : quatre microservices, une API Gateway, RabbitMQ et un modèle de langage local.

## Sommaire

1. [Présentation et objectif](#1-présentation-et-objectif)
2. [Architecture](#2-architecture)
3. [Services](#3-services)
4. [Événements RabbitMQ](#4-événements-rabbitmq)
5. [Diagramme de séquence](#5-diagramme-de-séquence)
6. [Modèle de données](#6-modèle-de-données)
7. [Structure des dossiers](#7-structure-des-dossiers)
8. [Installation et lancement](#8-installation-et-lancement)
9. [Choix techniques](#9-choix-techniques)
10. [Scénario de démo de 10 minutes](#10-scénario-de-démo-de-10-minutes)
11. [Limites et extensions](#11-limites-et-extensions)

## 1. Présentation et objectif

L'étudiant importe ses cours en PDF. L'application :

- génère des QCM à partir du cours, avec un modèle local ;
- corrige les réponses et indique la page source de chaque question ;
- repère les chapitres faibles ;
- planifie les révisions avec la méthode de Leitner.

Ce n'est pas un chatbot qui répond aux questions sur le cours. C'est un outil d'entraînement et de suivi de la progression.

| Consigne du projet | Réponse |
|---|---|
| 3 à 4 services indépendants, chacun avec sa base | 4 services, un fichier SQLite par service |
| API REST documentées avec Swagger/OpenAPI | une page Swagger par service |
| Une API Gateway comme seul point d'entrée | Nginx, port 8080 |
| Démarrage en une commande | `docker compose up` |
| Un client simple | une page web |
| Le modèle LLM dans son propre service | seul le LLM Service parle à Ollama |

## 2. Architecture

```mermaid
flowchart TB
    U[Navigateur] -->|HTTP| G["Nginx :8080<br/>API Gateway et page web"]

    G -->|REST| D["Document Service<br/>:8001"]
    G -->|REST| L["LLM Service<br/>:8002"]
    G -->|REST| Q["Quiz Service<br/>:8003"]
    G -->|REST| P["Planning Service<br/>:8004"]

    D --- DB1[(documents.db)]
    L --- DB2[(llm.db)]
    Q --- DB3[(quiz.db)]
    P --- DB4[(planning.db)]
    L -->|HTTP| O["Ollama<br/>qwen2.5:3b"]

    D -.->|DocumentImported| R{{RabbitMQ}}
    R -.->|DocumentImported| L
    L -.->|QuestionsGenerated| R
    R -.->|QuestionsGenerated| Q
    Q -.->|QuizCompleted| R
    R -.->|QuizCompleted| P
```

- Traits pleins : appels HTTP. Traits pointillés : événements asynchrones.
- Aucun service n'appelle un autre service et aucun ne lit la base d'un autre. Ils ne partagent que des événements.
- Seul le port 8080 est ouvert aux clients. L'interface de RabbitMQ est accessible seulement depuis le PC, pour la démo.

## 3. Services

Les adresses ci-dessous passent par la gateway. Exemple : `http://localhost:8080/api/quiz/quizzes`. Chaque service a aussi une route `GET /health`.

### Document Service

Importe les PDF avec PyMuPDF, crée un extrait par page, trouve le chapitre de chaque page et détecte la langue. Les chapitres viennent du sommaire intégré au PDF, sinon des titres « Chapitre N » du texte, sinon de blocs de 5 pages.

Port interne : 8001. Base : `documents.db`. Préfixe : `/api/document`.

| Méthode | Route | Rôle |
|---|---|---|
| POST | `/documents` | importer un PDF |
| GET | `/documents` | lister les cours |
| GET | `/documents/{id}` | détail d'un cours |
| GET | `/documents/{id}/extracts?page=6` | extraits, ou une seule page |
| GET | `/documents/{id}/file` | PDF d'origine, pour ouvrir la page source |

### LLM Service

Seul service qui parle à Ollama. Génère les QCM en arrière-plan, vérifie leur format et leur langue, et réessaie jusqu'à 3 fois.

Port interne : 8002. Base : `llm.db`. Préfixe : `/api/llm`.

| Méthode | Route | Rôle |
|---|---|---|
| GET | `/jobs` | avancement de chaque génération |
| GET | `/jobs/{id}` | détail par page : état, essais, durée, erreur |
| POST | `/jobs/{id}/retry` | relancer les pages en échec |
| GET | `/model` | état du modèle (téléchargement, chargement, prêt) |
| GET | `/stats` | temps moyen par question et RAM du modèle |

### Quiz Service

Garde la banque de questions, crée les sessions, corrige et calcule les scores.

Port interne : 8003. Base : `quiz.db`. Préfixe : `/api/quiz`.

| Méthode | Route | Rôle |
|---|---|---|
| GET | `/questions?document_id=1` | questions, sans la bonne réponse |
| POST | `/quizzes` | créer un quiz par document, ou avec une liste de questions |
| GET | `/quizzes` | historique des scores |
| GET | `/quizzes/{id}` | quiz en cours, ou corrigé s'il est soumis |
| POST | `/quizzes/{id}/submit` | envoyer les réponses et recevoir la correction |

### Planning Service

Range chaque question dans une boîte de Leitner, calcule les points faibles et les dates de révision.

Port interne : 8004. Base : `planning.db`. Préfixe : `/api/planning`.

| Méthode | Route | Rôle |
|---|---|---|
| GET | `/due?day=2026-12-30` | questions à revoir aujourd'hui, ou à une autre date |
| GET | `/schedule` | planning par jour |
| GET | `/weak-points` | chapitres sous 60 % de réussite, avec les pages à relire |
| GET | `/progress` | réussite de tous les chapitres |
| GET | `/cards` | boîte et prochaine date de chaque question |

## 4. Événements RabbitMQ

| Événement | Producteur | Consommateur | File | Effet |
|---|---|---|---|---|
| `DocumentImported` | Document | LLM | `llm.document-imported` | lance la génération |
| `QuestionsGenerated` | LLM | Quiz | `quiz.questions-generated` | ajoute les questions à la banque |
| `QuizCompleted` | Quiz | Planning | `planning.quiz-completed` | met à jour les boîtes et les dates |

Tous passent par l'exchange `events`, de type `direct` : le nom de l'événement sert de clé de routage. Ils ont la même enveloppe :

```json
{
  "event_id": "08f886d3-cfae-4b64-86b0-fc4579d33245",
  "event_type": "QuizCompleted",
  "occurred_at": "2026-12-26T14:30:00+00:00",
  "data": {}
}
```

<details>
<summary>Contenu de <code>data</code> pour DocumentImported</summary>

```json
{
  "document_id": 2,
  "title": "Introduction à Docker",
  "language": "fr",
  "extracts": [
    {"extract_id": 9, "page": 2, "chapter": "1. Images et conteneurs", "text": "Une image Docker est..."}
  ]
}
```
</details>

<details>
<summary>Contenu de <code>data</code> pour QuestionsGenerated (un événement par page)</summary>

```json
{
  "document_id": 2,
  "document_title": "Introduction à Docker",
  "language": "fr",
  "extract_id": 9,
  "page": 2,
  "chapter": "1. Images et conteneurs",
  "questions": [
    {
      "question": "Quel est un avantage des conteneurs ?",
      "choices": ["Démarrer plus vite", "Choix B", "Choix C", "Choix D"],
      "correct_index": 0
    }
  ]
}
```
</details>

<details>
<summary>Contenu de <code>data</code> pour QuizCompleted</summary>

```json
{
  "quiz_id": 12,
  "answers": [
    {
      "question_id": 45,
      "document_id": 2,
      "document_title": "Introduction à Docker",
      "chapter": "1. Images et conteneurs",
      "page": 2,
      "correct": false
    }
  ]
}
```
</details>

### Pourquoi aucun événement ne se perd

1. **Files créées avant les services.** RabbitMQ crée lui-même l'exchange et les files durables au démarrage ([definitions.json](rabbitmq/definitions.json)). Un événement a toujours une file où attendre.
2. **Messages persistants.** Ils sont écrits sur le disque et survivent à un redémarrage.
3. **Démarrage ordonné.** Les services attendent que RabbitMQ soit prêt, puis se reconnectent seuls après une coupure.
4. **Table `outbox`.** Le producteur enregistre l'événement dans sa base, dans la même transaction que les données. Il le marque « envoyé » après la confirmation de RabbitMQ.
5. **Accusé de réception tardif.** Le consommateur confirme un message après l'avoir enregistré dans sa base.
6. **Pas de doublon.** Un message peut arriver deux fois. La table `processed_events` garde les `event_id` déjà traités.
7. **File d'erreurs.** Un message mal formé est rangé dans `events.errors`.

## 5. Diagramme de séquence

```mermaid
sequenceDiagram
    actor E as Étudiant
    participant G as Page web et gateway
    participant D as Document
    participant L as LLM
    participant Q as Quiz
    participant P as Planning

    rect rgba(90, 140, 190, 0.12)
    Note over E,L: Import du PDF
    E->>G: Choisit un PDF
    G->>D: POST /documents
    D->>D: Découpe, chapitres, langue
    D-->>G: 201, cours importé
    D-)L: DocumentImported
    loop Une page à la fois
        L->>L: Ollama génère 2 questions, vérification
        L-)Q: QuestionsGenerated
    end
    G->>L: GET /jobs (toutes les 3 s)
    L-->>G: Avancement
    end

    rect rgba(190, 140, 90, 0.12)
    Note over E,P: Quiz
    E->>G: Commence un quiz
    G->>Q: POST /quizzes (document_id)
    Q-->>G: Questions sans les bonnes réponses
    E->>G: Répond
    G->>Q: POST /quizzes/{id}/submit
    Q-->>G: Score, correction, pages sources
    Q-)P: QuizCompleted
    P->>P: Boîtes de Leitner et dates
    end

    rect rgba(90, 170, 120, 0.12)
    Note over E,P: Révision
    G->>P: GET /due
    P-->>G: question_ids à revoir
    E->>G: Réviser maintenant
    G->>Q: POST /quizzes (question_ids)
    Q-->>G: Questions à revoir
    end
```

C'est la page web qui fait le lien entre le planning et le quiz : elle lit `GET /due`, puis envoie les identifiants à `POST /quizzes`.

## 6. Modèle de données

**documents.db**

| Table | Colonnes principales |
|---|---|
| `documents` | id, title, filename, sha256, language, page_count, created_at |
| `extracts` | id, document_id, page, chapter, text |

**llm.db**

| Table | Colonnes principales |
|---|---|
| `jobs` | id, document_id, document_title, language, created_at |
| `job_extracts` | id, job_id, extract_id, page, chapter, text, status, attempts, question_count, seconds, model, error |

**quiz.db**

| Table | Colonnes principales |
|---|---|
| `questions` | id, document_id, document_title, page, chapter, question, choices, correct_index |
| `quizzes` | id, created_at, submitted_at, score |
| `quiz_questions` | quiz_id, question_id, position, chosen_index, is_correct |

**planning.db**

| Table | Colonnes principales |
|---|---|
| `cards` | question_id, document_id, document_title, chapter, page, box, due_date, last_correct, answer_count |

S'ajoutent deux tables techniques :

- `outbox` (id, event_type, body, sent_at) dans les services qui publient : Document, LLM et Quiz ;
- `processed_events` (event_id) dans les services qui reçoivent : LLM, Quiz et Planning.

Certaines données, comme le titre du document, sont copiées dans plusieurs bases. C'est voulu : chaque service peut travailler même si les autres sont arrêtés.

## 7. Structure des dossiers

```text
.
├── docker-compose.yml          tous les conteneurs
├── .env.example                réglages facultatifs
├── requirements-dev.txt        dépendances pour lancer les tests
├── data/
│   ├── cours_soa.pdf           cours chargé au premier démarrage
│   ├── cours_docker.pdf        petit cours à importer en direct
│   └── demo/                   questions prêtes et historique simulé
├── gateway/
│   ├── nginx.conf              routes de l'API Gateway
│   └── web/                    page web (HTML, CSS, JavaScript)
├── rabbitmq/                   exchange, files et utilisateur
├── scripts/
│   ├── creer_cours_demo.py     crée les deux PDF de démo
│   └── reinitialiser_demo.ps1  remet la démo à zéro
├── docs/generer_plan.py        crée la page du plan initial
├── Plan_Assistant_de_revision.pdf
└── services/
    ├── document-service/       app/pdf.py : lecture du PDF
    ├── llm-service/            app/generator.py, app/worker.py, app/ollama.py
    ├── quiz-service/           app/schemas.py : bonne réponse protégée
    └── planning-service/       app/leitner.py : calcul des dates
```

Chaque service a la même organisation : `app/main.py` (routes), `app/db.py` (base), `app/events.py` (RabbitMQ), `tests/`, `Dockerfile` et `requirements.txt`.

## 8. Installation et lancement

**Prérequis :** Docker Desktop, 8 Go de RAM, environ 10 Go de disque libre. Internet est nécessaire au premier lancement seulement.

```bash
docker compose up
```

Au premier lancement, Docker télécharge les images, puis le LLM Service télécharge le modèle (environ 2 Go). La page « Cours » affiche l'avancement. Les quiz de démo sont utilisables sans attendre.

| Adresse | Contenu |
|---|---|
| http://localhost:8080 | page web |
| http://localhost:8080/api/document/docs | Swagger du Document Service |
| http://localhost:8080/api/llm/docs | Swagger du LLM Service |
| http://localhost:8080/api/quiz/docs | Swagger du Quiz Service |
| http://localhost:8080/api/planning/docs | Swagger du Planning Service |
| http://localhost:15672 | RabbitMQ (identifiant et mot de passe : `soa`) |

### Réglages

Copier `.env.example` en `.env`, modifier, puis relancer `docker compose up -d`.

| Variable | Défaut | Rôle |
|---|---|---|
| `OLLAMA_MODEL` | `qwen2.5:3b` | modèle utilisé ; `qwen2.5:1.5b` si la RAM manque |
| `MAX_EXTRACTS` | `10` | nombre maximal de pages utilisées par cours |
| `TIMEZONE` | `Africa/Algiers` | fuseau horaire pour les dates de révision |
| `LOAD_DEMO` | `true` | charge la démo ; à choisir avant le premier lancement |

### Arrêter et remettre à zéro

```bash
docker compose down
```

Pour effacer les données et retrouver la démo de départ, sous Windows :

```powershell
powershell -ExecutionPolicy Bypass -File scripts/reinitialiser_demo.ps1
```

Ne pas utiliser `docker compose down -v` : cette commande efface aussi le modèle téléchargé.

### Lancer les tests

Les 90 tests automatiques n'ont besoin ni de Docker ni d'Ollama. Sous Windows, avec Python 3.12 :

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements-dev.txt
cd services\quiz-service
..\..\.venv\Scripts\python -m pytest
```

Faire de même dans les trois autres dossiers de `services`.

## 9. Choix techniques

| Choix | Pourquoi |
|---|---|
| **Python et FastAPI** | code court, page Swagger générée automatiquement |
| **SQLite** | un fichier par service, aucun serveur de base de données à lancer, donc moins de RAM |
| **RabbitMQ** | la génération est lente : l'import répond tout de suite et le travail continue en arrière-plan |
| **Texte dans `DocumentImported`** | le LLM Service n'a pas besoin d'appeler le Document Service. En contrepartie, le message est plus gros |
| **Nginx** | gateway légère, qui sert aussi la page web |
| **qwen2.5:3b** | modèle de 3 milliards de paramètres, utilisable sans GPU et correct en français |
| **Ollama 0.9.5** | version figée pour que la démo ne change pas ; le téléchargement de la 0.9.6 restait bloqué sur le PC de test |
| **JSON imposé par un schéma** | Ollama force la structure de la réponse, puis le service vérifie le contenu et la langue |
| **Choix mélangés par le service** | la bonne réponse n'est pas toujours à la même place |
| **Une génération à la fois** | un seul thread lit la table `job_extracts`, qui sert de file d'attente et permet de reprendre après une panne |
| **Page web sans bibliothèque** | peu de code, et aucun besoin d'Internet pendant la démo |

### Méthode de Leitner

| Boîte | 1 | 2 | 3 | 4 | 5 |
|---|---|---|---|---|---|
| Prochaine révision après | 1 jour | 2 jours | 4 jours | 7 jours | 15 jours |

- Une nouvelle question part de la boîte 1.
- Bonne réponse à la date prévue ou après : elle monte d'une boîte.
- Bonne réponse en avance : rien ne change.
- Mauvaise réponse : retour en boîte 1.

Un chapitre est faible si moins de 60 % de ses questions sont justes à la dernière réponse.

### Mesures

PC de test : Intel Core i7-8565U, 8 Go de RAM, sans GPU.

| | `qwen2.5:3b` | `qwen2.5:1.5b` |
|---|---|---|
| RAM du modèle | 2,2 Go | 1,3 Go |
| Temps moyen par question | 37 s (16 questions) | environ 18 s (12 questions) |
| Qualité | bonne, quelques erreurs | plus faible |

- Le temps varie beaucoup avec la mémoire libre : de 33 s à 300 s par page de 2 questions avec le modèle 3B. Sur le cours de cloud, avec peu de mémoire libre : 56 s par question, soit 20 minutes pour 10 pages.
- Les quatre services, RabbitMQ et Nginx utilisent ensemble 300 à 400 Mo.
- Avec les images et le modèle déjà téléchargés, l'application démarre en moins d'une minute.

## 10. Scénario de démo de 10 minutes

**Avant l'oral**

1. Redémarrer le PC. Ouvrir seulement Docker Desktop et un navigateur.
2. Lancer `scripts/reinitialiser_demo.ps1` 10 minutes avant : les révisions du jour seront prêtes et le modèle chargé.
3. Vérifier que la page « Cours » n'affiche plus de message sur le modèle.

| Temps | Action | Ce qu'il faut expliquer |
|---|---|---|
| 0:00 | Montrer le [diagramme d'architecture](#2-architecture) | 4 services, 4 bases, une gateway, des événements |
| 1:30 | Cours : importer `data/cours_docker.pdf` | réponse immédiate, `DocumentImported`, génération en arrière-plan |
| 2:30 | Ouvrir RabbitMQ, onglet Queues | files durables, un consommateur par file |
| 3:30 | Progression : boîtes de Leitner et point faible | calcul par chapitre, pages à relire |
| 4:30 | Cliquer sur « Réviser maintenant » et répondre, avec une erreur volontaire | `GET /due` puis `POST /quizzes`, bonne réponse absente du navigateur |
| 6:00 | Correction : ouvrir une page source | chaque question garde son document et sa page |
| 7:00 | Retour à Progression | `QuizCompleted` a déplacé les fiches |
| 8:00 | Cours : montrer les questions du cours Docker, lancer un quiz | questions du modèle, relecture critique |
| 9:00 | Ouvrir un Swagger, conclure sur les limites | API documentées, extensions |

**Si le modèle est lent :** rester sur le cours SOA, dont les 16 questions sont déjà prêtes. Elles ont été générées par le modèle, puis relues et en grande partie réécrites à la main. L'historique de réponses est simulé.

**Pour montrer la résistance aux pannes** (facultatif) : arrêter le Planning Service, soumettre un quiz, puis le relancer. La progression se met à jour à son retour.

```bash
docker compose stop planning-service
docker compose start planning-service
```

## 11. Limites et extensions

### Limites

- **Exactitude des questions.** Le service vérifie le format et la langue, pas le fond. Sur un cours de cloud de 12 pages, 15 questions sur 20 étaient utilisables, 3 ambiguës et 2 fausses. Une relecture reste nécessaire.
- **Vitesse.** Sans GPU, il faut compter une à cinq minutes par page selon la mémoire libre.
- **PDF scannés.** Ils sont refusés, car il n'y a pas de reconnaissance de texte.
- **Images et schémas.** Seul le texte est utilisé.
- **Chapitres.** Une page n'a qu'un chapitre : celui qui y occupe le plus de place. Une question peut donc porter le nom du chapitre voisin.
- **Longues pages.** Seuls les 3 000 premiers caractères d'une page servent à la génération.
- **Un seul étudiant.** Il n'y a pas de connexion.
- **Sécurité.** Les identifiants de RabbitMQ sont dans le dépôt : ils conviennent à une démo locale, pas à une mise en ligne.

### Ce qui n'a pas été testé

- D'autres mises en page : un seul vrai cours a été testé (12 pages, en français).
- Un PDF de plus de 12 pages avec le vrai modèle.
- Un cours dans une autre langue que le français ou l'anglais, par exemple l'arabe.
- L'installation complète sur un autre PC, avec tous les téléchargements à la suite.

### Extensions possibles

- Relire et corriger une question depuis la page web, ou signaler une question fausse.
- Ajouter des comptes étudiants et une authentification dans la gateway.
- Reconnaître le texte des PDF scannés (OCR).
- Demander au modèle une explication pour chaque mauvaise réponse.
- Envoyer un rappel par e-mail les jours de révision.
- Exporter les questions vers Anki.
