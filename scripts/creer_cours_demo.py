"""Crée les deux petits cours originaux utilisés pour la démo.

- data/cours_soa.pdf : chargé au premier démarrage, avec ses questions.
- data/cours_docker.pdf : très court, à importer en direct devant le jury.

Lancement : python scripts/creer_cours_demo.py
"""
from pathlib import Path

import pymupdf

# Chaque page : (chapitre, titre de la page, paragraphes)
COURS_SOA = [
    ("1. Introduction à la SOA", "Pourquoi découper une application ?", [
        "Une application monolithique regroupe toutes ses fonctions dans un seul programme. Elle est simple à démarrer, mais chaque modification oblige à redéployer l'ensemble, et une panne dans un module peut arrêter toute l'application.",
        "L'architecture orientée services, ou SOA, découpe l'application en services. Un service est un programme autonome qui réalise une fonction métier précise, par exemple gérer les commandes ou calculer une facture.",
        "Les services communiquent par le réseau, à l'aide de messages dont le format est connu de tous. On peut donc remplacer un service sans toucher aux autres, tant que son interface ne change pas.",
    ]),
    ("1. Introduction à la SOA", "Les principes d'un bon service", [
        "Le couplage faible signifie qu'un service connaît le moins de choses possible sur les autres. Il dépend de leur interface, jamais de leur code ni de leur base de données.",
        "La forte cohésion signifie qu'un service regroupe des fonctions qui vont ensemble. Un service qui gère à la fois les stocks et les salaires a une mauvaise cohésion.",
        "La réutilisation permet à plusieurs applications d'appeler le même service. L'autonomie permet à chaque service d'être développé, testé et déployé séparément.",
    ]),
    ("2. Contrats et API REST", "Le contrat de service", [
        "Le contrat décrit ce qu'un service propose : ses opérations, les données attendues, les réponses et les erreurs possibles. Le client n'a besoin que du contrat pour utiliser le service.",
        "OpenAPI est un format standard pour décrire une API REST. Swagger UI lit cette description et affiche une page web où l'on peut essayer chaque opération.",
        "Un changement est compatible s'il ne casse pas les clients existants. Ajouter un champ facultatif est compatible. Supprimer un champ ou changer son type ne l'est pas : il faut alors publier une nouvelle version de l'API.",
    ]),
    ("2. Contrats et API REST", "Les méthodes et les codes HTTP", [
        "Une API REST manipule des ressources identifiées par une adresse. GET lit une ressource, POST en crée une, PUT la remplace entièrement et DELETE la supprime.",
        "Une opération est idempotente si la répéter plusieurs fois donne le même résultat que l'exécuter une seule fois. GET, PUT et DELETE sont idempotentes. POST ne l'est pas : deux appels peuvent créer deux ressources.",
        "Le code 201 indique qu'une ressource a été créée. Le code 404 indique qu'elle est introuvable. Les codes commençant par 4 signalent une erreur du client, ceux commençant par 5 une erreur du serveur.",
    ]),
    ("3. Communication asynchrone", "Messages et files d'attente", [
        "Dans un appel synchrone, le client attend la réponse du service. Si le service est lent ou arrêté, le client est bloqué. Dans un échange asynchrone, l'émetteur dépose un message et continue son travail.",
        "Un courtier de messages comme RabbitMQ reçoit les messages et les garde dans des files. Le consommateur les traite à son rythme, même s'il était arrêté au moment de l'envoi.",
        "Une file durable survit au redémarrage du courtier. Un message persistant est écrit sur le disque. Il faut les deux pour ne pas perdre de message quand le courtier redémarre.",
    ]),
    ("3. Communication asynchrone", "Événements et accusés de réception", [
        "Un événement annonce un fait déjà arrivé, par exemple « commande créée ». L'émetteur ne sait pas qui va réagir. On peut donc ajouter un nouveau consommateur sans modifier l'émetteur.",
        "Le consommateur envoie un accusé de réception quand il a terminé son traitement. S'il tombe en panne avant, le courtier redonne le message à un consommateur.",
        "Un même message peut donc être reçu deux fois. Le consommateur doit reconnaître les doublons, par exemple en gardant la liste des identifiants d'événements déjà traités.",
    ]),
    ("4. Données et passerelle", "Une base par service", [
        "Chaque service possède sa propre base de données et lui seul peut y accéder. Si deux services partageaient une table, changer cette table obligerait à modifier les deux services en même temps.",
        "Pour obtenir une donnée d'un autre service, on appelle son API ou on écoute ses événements. Certaines données sont donc copiées dans plusieurs bases.",
        "Ces copies ne sont pas mises à jour au même instant. On parle de cohérence à terme : après un court délai, toutes les bases contiennent la même information.",
    ]),
    ("4. Données et passerelle", "L'API Gateway", [
        "L'API Gateway est le point d'entrée unique de l'application. Elle reçoit les requêtes des clients et les transmet au bon service selon l'adresse demandée.",
        "Le client n'a pas besoin de connaître l'adresse de chaque service. On peut déplacer un service en changeant seulement la configuration de la passerelle.",
        "La passerelle peut aussi vérifier l'identité des clients, limiter le nombre de requêtes et chiffrer les échanges. Son défaut est d'être un point sensible : si elle s'arrête, aucun service n'est accessible.",
    ]),
]


COURS_DOCKER = [
    ("1. Images et conteneurs", "Images et conteneurs", [
        "Une image Docker est un modèle en lecture seule qui contient une application et tout ce dont elle a besoin : code, bibliothèques et réglages. Elle est construite à partir d'un fichier appelé Dockerfile.",
        "Un conteneur est une instance d'une image en cours d'exécution. On peut lancer plusieurs conteneurs à partir de la même image, et chacun est isolé des autres.",
        "Un conteneur démarre plus vite qu'une machine virtuelle, car il partage le noyau du système hôte au lieu de démarrer un système complet.",
    ]),
    ("2. Volumes et Compose", "Volumes et Docker Compose", [
        "Les fichiers écrits dans un conteneur disparaissent quand il est supprimé. Un volume garde les données en dehors du conteneur, par exemple les fichiers d'une base de données.",
        "Docker Compose décrit plusieurs conteneurs dans un seul fichier YAML. La commande docker compose up démarre toute l'application.",
        "Dans un même réseau Compose, un conteneur joint un autre conteneur par le nom de son service. Le nom remplace l'adresse IP, qui peut changer.",
    ]),
]


def page_html(chapter, title, paragraphs):
    text = "".join(f"<p>{paragraph}</p>" for paragraph in paragraphs)
    return f"<p class='chapter'>{chapter}</p><h1>{title}</h1>{text}"


CSS = "body {font-family: sans-serif; font-size: 14px; line-height: 1.5} .chapter {color: #555} h1 {font-size: 22px}"


def create(filename, title, pages):
    pdf = pymupdf.open()
    cover = pdf.new_page()
    cover.insert_htmlbox(pymupdf.Rect(60, 250, 535, 400), f"<h1>{title}</h1><p>Cours de démonstration</p>", css=CSS)
    toc = []
    for chapter, page_title, paragraphs in pages:
        page = pdf.new_page()
        page.insert_htmlbox(pymupdf.Rect(60, 60, 535, 760), page_html(chapter, page_title, paragraphs), css=CSS)
        if not toc or toc[-1][1] != chapter:
            toc.append([1, chapter, pdf.page_count])
    pdf.set_toc(toc)
    pdf.subset_fonts()
    target = Path(__file__).parent.parent / "data" / filename
    pdf.save(target, garbage=4, deflate=True)
    print(f"{target} : {pdf.page_count} pages")


create("cours_soa.pdf", "Introduction à la SOA", COURS_SOA)
create("cours_docker.pdf", "Introduction à Docker", COURS_DOCKER)
