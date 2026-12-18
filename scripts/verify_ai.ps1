param(
    [string]$Model = "qwen2.5:3b-instruct-q4_K_M",
    [switch]$SkipEvaluation
)

$ErrorActionPreference = "Stop"
$projectRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot "..")).Path
$backendPath = Join-Path $projectRoot "backend"

Write-Host "[1/5] Vérification d'Ollama"
if (-not (Get-Command ollama -ErrorAction SilentlyContinue)) {
    throw "Ollama est introuvable. Installez-le uniquement sur la machine prévue pour le modèle."
}

& ollama show $Model | Out-Null
if ($LASTEXITCODE -ne 0) {
    throw "Le modèle $Model est absent. Exécutez : ollama pull $Model"
}

Write-Host "[2/5] Vérification des dépendances Python"
Push-Location $backendPath
try {
    python -c "import fastapi, ollama, pydantic, sqlalchemy; print('Dépendances Python : OK')"
    if ($LASTEXITCODE -ne 0) { throw "Dépendances Python incomplètes." }

    Write-Host "[3/5] Santé du service LLM"
    python -c "import json; from app.services.llm_service import check_ollama_health; print(json.dumps(check_ollama_health(), ensure_ascii=False, indent=2))"
    if ($LASTEXITCODE -ne 0) { throw "Le contrôle de santé Ollama a échoué." }

    Write-Host "[4/5] Tests automatisés"
    python -m pytest -q
    if ($LASTEXITCODE -ne 0) { throw "Les tests backend ont échoué." }

    if (-not $SkipEvaluation) {
        Write-Host "[5/5] Évaluation réelle des 20 cas"
        python scripts/evaluate.py --dataset ..\evaluation\test_cases.json
        if ($LASTEXITCODE -ne 0) { throw "L'évaluation contient des erreurs." }
    } else {
        Write-Host "[5/5] Évaluation ignorée à la demande"
    }
}
finally {
    Pop-Location
}

Write-Host "Validation IA terminée. Consultez evaluation\results.md." -ForegroundColor Green
