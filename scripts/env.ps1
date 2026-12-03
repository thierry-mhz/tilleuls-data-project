# Charge les réglages du fichier .env dans le terminal PowerShell courant (dbt en a besoin).
# Usage (le point + espace au début est IMPORTANT) :   . .\scripts\env.ps1
Get-Content (Join-Path $PSScriptRoot '..\.env') | ForEach-Object {
    if ($_ -match '^\s*([^#=\s]+)\s*=\s*(.*)$') {
        [Environment]::SetEnvironmentVariable($matches[1], $matches[2].Trim(), 'Process')
    }
}
Write-Host "Variables chargées pour la base :" $env:PGDATABASE "sur" $env:PGHOST
