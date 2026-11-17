# F11: Review 3 selection score grid on the development split (retrieval only, local).
# References in the same run: the frozen v2 rules and the F10 marginal selector (docs/research/V2_DEVELOPMENT.md, F11).
$ErrorActionPreference = "Continue"
Set-Location (Split-Path $PSScriptRoot -Parent)
$py = ".\venv\Scripts\python.exe"
$log = "data\bench\dev_review3.log"
function Log($message) { "$(Get-Date -Format s) $message" | Tee-Object -FilePath $log -Append }

# Backslash-escaped quotes: Windows PowerShell 5.1 strips bare quotes when calling native programs.
$variants = @("--variant", 'v2_rules={}',
              "--variant", 'f10_t01={\"selection\":\"marginal\",\"gain_threshold\":0.1}')
foreach ($t in "0.0", "0.25", "0.5", "0.75") {
    foreach ($stop in "true", "false") {
        $name = "r3_t" + $t.Replace(".", "") + "_" + $(if ($stop -eq "true") { "stop" } else { "nostop" })
        $variants += @("--variant", ($name + '={\"selection\":\"marginal\",\"gain_version\":\"review3\",\"gain_threshold\":' + $t + ',\"sufficiency_stop\":' + $stop + '}'))
    }
}
Log "dev_review3 retrieval grid"
& $py -m backend.experiments --env .env.benchmark run --dataset benchmarks/mmlongbench_dev6.json --name dev_review3 `
    --stages retrieval --systems none @variants *>> $log
Log "done"
