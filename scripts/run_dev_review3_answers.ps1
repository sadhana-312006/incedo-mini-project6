# F11 answer check on the development split (hosted model, prompt v3; docs/research/V2_DEVELOPMENT.md, F11).
# Retrieval is reused from dev_review3. Two runs that differ only in GENERATION_SUPPORTS_IMAGES:
#   dev_review3_text    v2 rules and the chosen Review 3 configuration, text evidence only
#   dev_review3_images  the same, plus the figure images of the selected evidence
# The chosen configuration (rule fallback, see F11): gain threshold 0.0, sufficiency stop off.
$Chosen = "r3_t00_nostop"
$Json = '{\"selection\":\"marginal\",\"gain_version\":\"review3\",\"gain_threshold\":0.0,\"sufficiency_stop\":false}'
$ErrorActionPreference = "Continue"
Set-Location (Split-Path $PSScriptRoot -Parent)
$py = ".\venv\Scripts\python.exe"
$log = "data\bench\dev_review3_answers.log"
$env:PROMPT_OVERRIDE = "v3"
function Log($message) { "$(Get-Date -Format s) $message" | Tee-Object -FilePath $log -Append }

$variants = @("--variant", 'v2_rules={}', "--variant", ($Chosen + '=' + $Json))
foreach ($mode in "text", "images") {
    $env:GENERATION_SUPPORTS_IMAGES = $(if ($mode -eq "images") { "true" } else { "false" })
    $common = @("-m", "backend.experiments", "--env", ".env.cloud", "run", "--dataset", "benchmarks/mmlongbench_dev6.json",
                "--name", "dev_review3_$mode", "--systems", "none", "--reuse-retrieval-from", "dev_review3",
                "--answer-systems", "v2_rules,$Chosen") + $variants
    Log "dev_review3_$mode answers"
    & $py @common --stages answers --no-report *>> $log
    Log "dev_review3_$mode resume check + report"
    & $py @common --stages answers *>> $log
}
Log "done"
