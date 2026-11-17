# Test-subset answers with the hosted answer model and the prompt chosen on the development
# split (post-hoc generation fix). Retrieval is NOT re-run: the frozen mmlb_v2 records are reused.
# Usage:  powershell -File scripts\run_test_cloud.ps1 [-Prompt v3]
param([string]$Prompt = "v3")

$ErrorActionPreference = "Continue"
Set-Location (Split-Path $PSScriptRoot -Parent)
$py = ".\venv\Scripts\python.exe"
$dataset = "benchmarks/mmlongbench_subset.json"
$log = "data\bench\test_cloud.log"
$systems = "StructRAG,B3_hybrid,B2_dense_rerank"
# One prompt for every system, StructRAG and baselines alike.
$env:PROMPT_OVERRIDE = $Prompt

function Log($message) { "$(Get-Date -Format s) $message" | Tee-Object -FilePath $log -Append }
$common = @("-m", "backend.experiments", "--env", ".env.cloud", "run", "--dataset", $dataset, "--name", "mmlb_v2_cloud",
            "--systems", $systems, "--reuse-retrieval-from", "mmlb_v2", "--stages", "answers", "--answer-systems", $systems)

Log "mmlb_v2_cloud answers (prompt $Prompt, retrieval reused from mmlb_v2)"
& $py @common --no-report *>> $log
Log "mmlb_v2_cloud answers (resume check) + report"
& $py @common *>> $log
Log "done"
