param([int]$Niveau = 0)
$modeles = @{
  1 = @("qwen2.5-coder:1.5b")
  2 = @("qwen2.5-coder:3b")
  3 = @("qwen2.5-coder:7b")
  4 = @("qwen2.5-coder:7b", "qwen3-vl:4b")
}
if (-not $modeles.ContainsKey($Niveau)) {
  Write-Host "1 Petit : i3/Ryzen 3, 8 Go RAM, sans carte graphique"
  Write-Host "2 Moyen : i5/Ryzen 5, 8 Go RAM, sans carte graphique"
  Write-Host "3 Bien  : i7/Ryzen 7, 16 Go RAM, 2 Go VRAM"
  Write-Host "4 Grand : i7/Ryzen 7, 16 Go RAM, 6 à 8 Go VRAM (avec images)"
  $Niveau = [int](Read-Host "Ton niveau (1-4)")
  if (-not $modeles.ContainsKey($Niveau)) { exit 1 }
}
$ollama = "$env:LOCALAPPDATA\Programs\Ollama\ollama.exe"
if (Get-Command ollama -ErrorAction SilentlyContinue) { $ollama = "ollama" }
elseif (-not (Test-Path $ollama)) {
  winget install -e --id Ollama.Ollama --accept-source-agreements --accept-package-agreements
}
if (-not (Get-Command py, python -ErrorAction SilentlyContinue | Where-Object Source -notlike "*WindowsApps*")) {
  winget install -e --id Python.Python.3.13 --accept-source-agreements --accept-package-agreements
}
try { Invoke-RestMethod http://127.0.0.1:11434/api/tags | Out-Null }
catch { Start-Process $ollama serve -WindowStyle Hidden; Start-Sleep 8 }
$echec = $false
foreach ($m in $modeles[$Niveau]) { & $ollama pull $m; if ($LASTEXITCODE) { $echec = $true } }
if ($echec) { Write-Host "Un téléchargement a échoué. Relance « Installer les modèles IA »." }
else { Write-Host "Terminé." }
Read-Host "Appuie sur Entrée pour fermer"
