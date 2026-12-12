<#
Install the skills (hwpx-editing, hwp5-reading) into an AI agent's skills directory (Windows).

Usage:
  ./install.ps1 <agent> [<agent> ...]   copy the skill into each agent's dir
  ./install.ps1 all                     install into every known agent
  ./install.ps1 -Link claude            symlink instead of copy (needs admin/Dev Mode)

Agents: claude  codex  cursor  gemini  openclaw
#>
param(
  [switch]$Link,
  [Parameter(ValueFromRemainingArguments = $true)]
  [string[]]$Agents
)

$ErrorActionPreference = "Stop"
$Skills    = @("hwpx-editing", "hwp5-reading")
$RepoDir   = Split-Path -Parent $MyInvocation.MyCommand.Path
$Src       = Join-Path $RepoDir "skills\hwpx-editing"

if (-not $Agents -or $Agents.Count -eq 0) {
  Write-Host "Nothing to do. Example:  ./install.ps1 claude"; exit 1
}
if ($Agents -contains "all") {
  $Agents = @("claude", "codex", "cursor", "gemini", "openclaw")
}
if (-not (Test-Path (Join-Path $Src "SKILL.md"))) {
  Write-Error "SKILL.md not found under $Src — run this from the repo root."; exit 1
}

function Dest-Base($agent) {
  switch ($agent) {
    "claude"   { Join-Path $HOME ".claude\skills" }
    "codex"    { Join-Path $HOME ".codex\skills" }
    "cursor"   { Join-Path (Get-Location) ".cursor\skills" }   # project-scoped
    "gemini"   { Join-Path $HOME ".gemini\skills" }
    "openclaw" { Join-Path $HOME ".openclaw\skills" }
    default    { throw "Unknown agent: $agent" }
  }
}

foreach ($agent in $Agents) {
  $base = Dest-Base $agent
  New-Item -ItemType Directory -Force -Path $base | Out-Null
  foreach ($SkillName in $Skills) {
    $src  = Join-Path $RepoDir "skills\$SkillName"
    $dest = Join-Path $base $SkillName
    if (Test-Path $dest) { Remove-Item -Recurse -Force $dest }
    if ($Link) {
      New-Item -ItemType SymbolicLink -Path $dest -Target $src | Out-Null
      Write-Host "linked  $agent  ->  $dest  ->  $src"
    } else {
      Copy-Item -Recurse -Force $src $dest
      Write-Host "copied  $agent  ->  $dest"
    }
  }
}

Write-Host ""
Write-Host "Done. Restart your agent (or start a new session)."
Write-Host "Claude Code: type /skills and look for 'hwpx-editing' and 'hwp5-reading'."
Write-Host "Python deps: pip install lxml olefile pillow"
Write-Host "Sanity check: python `"$Src\scripts\selftest.py`""
