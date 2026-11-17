# Generation-fix round on the development split with a hosted answer model (.env.cloud).
# Three variants share the frozen v2 retrieval settings and differ only in the prompt:
#   cloud_p2      prompt v2 (isolates the effect of the model)
#   cloud_p3      prompt v3 (no copyable example, fewer refusals)
#   cloud_p3plain prompt v3 with the plain evidence format
# Retrieval runs locally; only the answer step calls the hosted model. Resumable.
# Usage:  powershell -File scripts\run_dev_cloud.ps1 [-Limit <n>]   (-Limit 2 = smoke test)
param([int]$Limit = 0)

$ErrorActionPreference = "Continue"
Set-Location (Split-Path $PSScriptRoot -Parent)
$py = ".\venv\Scripts\python.exe"
$dataset = "benchmarks/mmlongbench_dev6.json"
$log = "data\bench\dev_cloud.log"
$name = if ($Limit -gt 0) { "dev_cloud_smoke" } else { "dev_cloud" }

if (Select-String -Path .env.cloud -Pattern '^LLM_API_KEY=PASTE_YOUR_KEY_HERE' -Quiet) {
    Write-Output "Put your API key in .env.cloud (LLM_API_KEY=...) first."; exit 1
}

function Log($message) { "$(Get-Date -Format s) $message" | Tee-Object -FilePath $log -Append }
# Backslash-escaped quotes: Windows PowerShell 5.1 strips bare quotes when calling native programs.
function Variant($label, $prompt) {
    $label + '={\"relevance_mode\":\"gate\",\"gate_threshold\":-8.0,\"evidence_packaging\":\"blocks\",\"structural_relevance\":\"regions\",\"region_weight\":0.25,\"block_chars\":1100,\"guaranteed_evidence\":3,\"max_evidence_items\":5,\"layout_queries\":true,\"prompt_version\":\"' + $prompt + '\"}'
}
$variants = @("--variant", (Variant "cloud_p2" "v2"), "--variant", (Variant "cloud_p3" "v3"), "--variant", (Variant "cloud_p3plain" "v3p"))
$common = @("-m", "backend.experiments", "--env", ".env.cloud", "run", "--dataset", $dataset, "--name", $name,
            "--systems", "none", "--answer-systems", "cloud_p2,cloud_p3,cloud_p3plain") + $variants
if ($Limit -gt 0) { $common += @("--limit", "$Limit") }

Log "$name retrieval + answers"
& $py @common --stages retrieval,answers *>> $log
# One more pass fills any answer that failed (rate limits).
Log "$name answers (resume check)"
& $py @common --stages answers *>> $log
Log "done"
