# Efface les cours, questions et réponses, puis relance avec les données de démo.
# Le modèle déjà téléchargé est conservé (ne pas utiliser « docker compose down -v »).
Set-Location "$PSScriptRoot\.."
docker compose down
docker volume rm -f assistant-revision_document-data assistant-revision_llm-data `
    assistant-revision_quiz-data assistant-revision_planning-data assistant-revision_rabbitmq-data
docker compose up -d --wait
Write-Host "Demo prete : http://localhost:8080"
