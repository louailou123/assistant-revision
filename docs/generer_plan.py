import sys, pathlib
cols=[("LLM Service",":8002","llm.db",150),("Document Service",":8001","documents.db",300),("Quiz Service",":8003","quiz.db",450),("Planning Service",":8004","planning.db",600)]
s=''
def box(x,y,w,h,cls="b"): return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="4" class="{cls}"/>'
def t(x,y,txt,cls="",a="middle"): return f'<text x="{x}" y="{y}" text-anchor="{a}" class="{cls}">{txt}</text>'
def ar(x1,y1,x2,y2,cls="l"): return f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" class="{cls}" marker-end="url(#{cls})"/>'
s+=box(150,8,130,40)+t(215,33,"Navigateur","h")
s+=ar(280,28,358,28)+t(319,22,"HTTP","s")
s+=box(360,8,220,40,"g")+t(470,25,"Nginx :8080","h")+t(470,40,"API Gateway + page web","s")
s+='<path d="M470 48V72M215 72H665" class="p"/>'+t(480,66,"REST","s","start")
for n,p,d,x in cols:
    c=x+65
    s+=ar(c,72,c,94)+box(x,96,130,84)+t(c,116,n,"h")+t(c,131,p,"s")
    s+=box(x+18,142,94,26,"d")+t(c,159,d,"s")
s+=box(0,118,100,40,"g")+t(50,135,"Ollama","h")+t(50,150,"qwen2.5:3b","s")+ar(150,138,102,138)
s+=box(150,262,580,34,"r")+t(440,284,"RabbitMQ","h")
E="e"
s+=ar(265,260,265,182,E)+t(261,218,"DocumentImported","ev","end")
s+=ar(165,180,165,260,E)+t(169,242,"QuestionsGenerated","ev","start")
s+=ar(365,180,365,260,E)+t(369,222,"DocumentImported","ev","start")
s+=ar(465,260,465,182,E)+t(469,205,"QuestionsGenerated","ev","start")
s+=ar(565,180,565,260,E)+t(561,242,"QuizCompleted","ev","end")
s+=ar(665,260,665,182,E)+t(669,222,"QuizCompleted","ev","start")
svg=f'''<svg viewBox="-2 0 740 300"><defs>
<marker id="l" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" orient="auto"><path d="M0 0L8 4L0 8z" fill="#444"/></marker>
<marker id="e" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" orient="auto"><path d="M0 0L8 4L0 8z" fill="#b04a12"/></marker></defs>{s}</svg>'''
def table(head,rows,w):
    cg=''.join(f'<col style="width:{x}%">' for x in w)
    return f'<table><colgroup>{cg}</colgroup><thead><tr>'+''.join(f'<th>{h}</th>' for h in head)+'</tr></thead><tbody>'+''.join('<tr>'+''.join(f'<td>{c}</td>' for c in r)+'</tr>' for r in rows)+'</tbody></table>'
c=lambda x:'<br>'.join(f'<code>{i}</code>' for i in x)
html=f'''<!doctype html><html lang="fr"><meta charset="utf-8"><title>Assistant de révision : architecture et plan</title><style>
@page{{size:A4;margin:18mm 17mm}}
body{{font:10.5pt/1.45 "Segoe UI",Arial,sans-serif;color:#1c1c1c;margin:0}}
h1{{font-size:21pt;line-height:1.2;margin:0 0 3pt}} .sub{{color:#555;margin:0 0 14pt}}
h2{{font-size:14pt;margin:18pt 0 6pt;break-after:avoid}} p{{margin:0 0 7pt}}
table{{width:100%;border-collapse:collapse;table-layout:fixed;font-size:9.5pt;margin:4pt 0 8pt}}
th{{text-align:left;border-bottom:1.2pt solid #333;padding:4pt 6pt 4pt 0}} td{{vertical-align:top;border-bottom:.5pt solid #ccc;padding:5pt 6pt 5pt 0}}
tr,li,figure{{break-inside:avoid}} thead{{display:table-header-group}} pre{{font:8.6pt/1.4 Consolas,monospace;background:#f5f5f5;padding:7pt 9pt;margin:4pt 0 8pt;break-inside:avoid}} code{{font:8.8pt Consolas,monospace}}
figure{{margin:4pt 0 8pt}} figcaption{{font-size:9pt;color:#555;margin-top:4pt}} ol,ul{{margin:0;padding-left:17pt}} li{{margin-bottom:4pt}}
svg{{width:100%;display:block;font-family:"Segoe UI",Arial}} text{{font-size:10px;fill:#1c1c1c}} .h{{font-size:12px;font-weight:600}} .s{{font-size:10px;fill:#444}} .ev{{font-size:9px;fill:#93400f}}
rect{{stroke:#444;fill:#fff}} .g{{fill:#e8eef5}} .d{{fill:#f3f3f3;stroke:#999}} .r{{fill:#fbe9dd;stroke:#b04a12}} .l,.p{{stroke:#444;fill:none}} .e{{stroke:#b04a12}}
</style><body>
<h1>Assistant de révision</h1><p class="sub">Projet SOA, type LLM. Architecture et plan de réalisation, version 2 validée le 26 décembre 2026.</p>
<h2 style="margin-top:0">1. Objectif</h2>
<p>L'étudiant importe ses cours en PDF. L'application génère des QCM, corrige ses réponses, repère ses points faibles et planifie ses révisions.</p>
<p>Ce n'est pas un chatbot qui répond aux questions sur le cours, comme le projet du groupe I. C'est un outil d'entraînement et de suivi de la progression. La génération de quiz par chapitre figure toutefois parmi les extensions possibles du groupe I : le sujet est à faire confirmer par le professeur.</p>
<h2>2. Respect des consignes</h2>
{table(["Consigne","Réponse du projet"],[
["3 à 4 services indépendants, chacun avec sa base","4 services, chacun avec son propre fichier SQLite"],
["API REST documentées avec Swagger/OpenAPI","Une page Swagger par service, par exemple <code>/api/quiz/docs</code>"],
["Une API Gateway comme seul point d'entrée","Nginx, sur le port 8080"],
["Démarrage en une commande",'<code>docker compose up</code>'],
["Un client simple","Une page web : import, quiz, correction, progression"],
["Le modèle LLM dans son propre service","Seul le LLM Service parle à Ollama (qwen2.5:3b)"]],[45,55])}
<h2>3. Architecture</h2>
<figure>{svg}<figcaption>Traits gris : appels HTTP. Flèches orange : événements RabbitMQ. Aucun service ne lit la base d'un autre.</figcaption></figure>
<p>Seul le port 8080 est ouvert aux clients. L'interface d'administration de RabbitMQ sera accessible uniquement depuis le PC, pour montrer les événements pendant la démo.</p>
<h2>4. Services</h2>
{table(["Service","Rôle","Endpoints principaux","Données"],[
["<b>Document</b>","Importe les PDF avec PyMuPDF, découpe le texte et détecte la langue",c(["POST /documents","GET /documents","GET /documents/{id}/extracts"]),"Documents, extraits"],
["<b>LLM</b>","Génère les QCM en JSON, vérifie le format et la langue, réessaie si besoin",c(["GET /jobs","GET /jobs/{id}","POST /jobs/{id}/retry","GET /stats"]),"Tâches, état et durée de chaque extrait"],
["<b>Quiz</b>","Banque de questions, sessions, correction et scores",c(["GET /questions","POST /quizzes","POST /quizzes/{id}/submit","GET /quizzes/{id}"]),"Questions, sessions, réponses"],
["<b>Planning</b>","Points faibles et dates de révision",c(["GET /weak-points","GET /schedule","GET /due"]),"Cartes Leitner, résultats par chapitre"]],[13,29,36,22])}
<h2>5. Événements RabbitMQ</h2>
{table(["Événement","Producteur","Consommateur","Effet"],[
["<code>DocumentImported</code>","Document","LLM","Lance la génération des questions"],
["<code>QuestionsGenerated</code>","LLM","Quiz","Enregistre les questions"],
["<code>QuizCompleted</code>","Quiz","Planning","Met à jour les points faibles et les dates"]],[27,15,18,40])}
<p><b>Contenu de <code>QuizCompleted</code> :</b> une ligne par réponse, avec la question, le document, le chapitre et le résultat. Le Planning Service n'a donc rien à demander aux autres services.</p>
<pre>{{
  "event_id": "8c1f…",
  "event_type": "QuizCompleted",
  "occurred_at": "2026-12-26T14:30:00Z",
  "data": {{
    "quiz_id": 12,
    "answers": [
      {{"question_id": 45, "document_id": 3, "document_title": "Cours SOA",
       "chapter": "2. Les services", "page": 14, "correct": false}}
    ]
  }}
}}</pre>
<p><b>Aucun événement perdu :</b></p><ul>
<li>L'exchange, les files et leurs liaisons sont durables et créés par RabbitMQ à son démarrage, avant tout service. Un événement a donc toujours une file où attendre, même si son consommateur est arrêté.</li>
<li>Les messages sont persistants : ils sont écrits sur disque et survivent à un redémarrage de RabbitMQ.</li>
<li>Les services attendent que RabbitMQ soit prêt (<code>healthcheck</code> et <code>depends_on</code>), puis se reconnectent seuls en cas de coupure.</li>
<li>Avant l'envoi, chaque événement est enregistré dans la base du producteur (table <code>outbox</code>), dans la même transaction que les données. Il n'est marqué « envoyé » qu'après la confirmation de RabbitMQ.</li>
<li>Le consommateur confirme un message seulement après l'avoir enregistré dans sa base. Un message impossible à traiter va dans une file d'erreurs au lieu de disparaître.</li></ul>
<h2>6. Des révisions au quiz</h2>
<p>La page web fait le lien entre les deux services, qui ne s'appellent jamais directement.</p><ol>
<li>La page appelle <code>GET /api/planning/due</code>. Le Planning Service renvoie les identifiants des questions à revoir aujourd'hui : <code>{{"question_ids": [45, 51, 60]}}</code>. Si la liste est vide, la page affiche « Rien à réviser aujourd'hui ».</li>
<li>L'étudiant clique sur « Réviser ». La page envoie ces identifiants (10 au maximum) à <code>POST /api/quiz/quizzes</code>.</li>
<li>Le Quiz Service crée la session et renvoie les questions et les choix, <b>sans la bonne réponse</b>.</li>
<li>La page envoie les réponses à <code>POST /api/quiz/quizzes/{{id}}/submit</code>. Le Quiz Service corrige, puis renvoie le score, les bonnes réponses et les pages sources. Une session ne peut être soumise qu'une fois.</li>
<li>Le Quiz Service publie <code>QuizCompleted</code>. Le Planning Service change les boîtes et calcule les prochaines dates.</li></ol>
<p>Un quiz normal suit le même chemin à partir de l'étape 2, avec un document et un nombre de questions au lieu des identifiants. Une question entre dans le planning à sa première réponse.</p>
<h2>7. Choix techniques</h2><ol>
<li><b>Transmission des extraits :</b> <code>DocumentImported</code> contient directement le texte. Un appel REST du LLM Service vers le Document Service allégerait le message, mais rendrait les deux services dépendants.</li>
<li><b>SQLite plutôt que PostgreSQL :</b> un fichier par service et aucun serveur de base de données, donc moins de RAM utilisée.</li>
<li><b>Découpage :</b> un extrait par page, pour garder une source exacte. Le chapitre vient du sommaire du PDF ; sans sommaire, les pages sont regroupées par 5.</li>
<li><b>Génération :</b> 2 questions par extrait et 10 extraits au maximum par import (réglable), répartis dans le cours. Chaque extrait a droit à 3 essais si le JSON ou la langue est incorrect.</li>
<li><b>Langue :</b> le Document Service détecte la langue du cours et la transmet dans <code>DocumentImported</code>. Le LLM Service l'impose dans la consigne, puis vérifie la langue des questions reçues.</li>
<li><b>Modèle configurable :</b> <code>OLLAMA_MODEL</code> dans <code>.env</code>, avec <code>qwen2.5:3b</code> par défaut et <code>qwen2.5:1.5b</code> en secours si la RAM manque.</li>
<li><b>Tâche de fond :</b> le LLM Service enregistre la tâche, puis traite les extraits un par un : il n'y a jamais deux générations en même temps. La page affiche l'avancement, par exemple « 4/10 », et les questions arrivent au fur et à mesure.</li>
<li><b>Leitner :</b> chaque question est dans une boîte de 1 à 5, revue après 1, 2, 4, 7 ou 15 jours. Une bonne réponse à la date prévue la fait monter ; une erreur la ramène en boîte 1.</li>
<li><b>Bonne réponse protégée :</b> aucune route ne la renvoie avant la soumission, y compris <code>GET /questions</code> et <code>GET /jobs</code>.</li>
<li><b>Point faible :</b> un chapitre avec moins de 60 % de réussite.</li>
<li><b>Doublons :</b> chaque événement a un identifiant. Un message reçu deux fois n'est traité qu'une fois.</li>
<li><b>Un seul étudiant, sans connexion :</b> c'est plus simple à expliquer. L'authentification est une extension possible.</li>
<li><b>Démo de secours :</b> un document et ses questions sont chargés au démarrage. Le quiz fonctionne même si Ollama est lent ou absent.</li></ol>
<h2>8. Plan de réalisation</h2><p>Chaque étape est testée, puis enregistrée dans un commit Git.</p>
{table(["Étape","Travail"],[
["1","Git, structure des dossiers, RabbitMQ et Nginx"],["2","Document Service"],["3","LLM Service, avec un faux Ollama pour les tests, puis le vrai modèle. Mesure de la RAM et du temps par question"],["4","Quiz Service"],["5","Planning Service"],["6","Page web : import, quiz, correction, progression"],["7","Données de démo"],["8",'<code>docker compose up</code>, scénario complet et corrections'],["9","README en français, avec la liste de ce qui n'a pas pu être testé"]],[10,90])}
<h2>9. Points d'attention</h2><ul>
<li><b>Mémoire :</b> le PC a 8 Go de RAM et le modèle devrait en occuper 2 à 2,5 Go. Il faudra fermer les autres applications et peut-être augmenter la mémoire de Docker.</li>
<li><b>Lenteur du modèle :</b> la durée de chaque génération est enregistrée et le temps moyen par question est visible dans <code>GET /stats</code>. La RAM et le temps mesurés sur ce PC seront notés dans le README. Les questions de secours évitent d'en dépendre pendant la démo.</li>
<li><b>PDF de démo :</b> un cours est à placer dans <code>data/</code>. À défaut, un petit PDF original sur la SOA sera écrit pour le projet.</li></ul>
</body></html>'''
# Espaces insécables avant la ponctuation française
head,body=html.split('<body>')
for x in (' ;',' :',' %',' »'): body=body.replace(x,'\u00a0'+x[1:])
body=body.replace('« ','«\u00a0').replace('Nginx\u00a0:8080','Nginx :8080')
pathlib.Path(sys.argv[1]).write_text(head+'<body>'+body,encoding='utf-8')
