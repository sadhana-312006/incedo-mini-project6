# F10: marginal-gain selection grid on the development split (retrieval only, local).
# The frozen v2 rules run in the same run as the reference (docs/research/V2_DEVELOPMENT.md, F10).
$ErrorActionPreference = "Continue"
Set-Location (Split-Path $PSScriptRoot -Parent)
$py = ".\venv\Scripts\python.exe"
$log = "data\bench\dev_marginal.log"
function Log($message) { "$(Get-Date -Format s) $message" | Tee-Object -FilePath $log -Append }

# Backslash-escaped quotes: Windows PowerShell 5.1 strips bare quotes when calling native programs.
$variants = @("--variant", 'v2_rules={}')
foreach ($t in "0.0", "0.1", "0.2", "0.3", "0.4") {
    foreach ($link in "true", "false") {
        $name = "m_t" + $t.Replace(".", "") + "_" + $(if ($link -eq "true") { "link" } else { "nolink" })
        $variants += @("--variant", ($name + '={\"selection\":\"marginal\",\"gain_threshold\":' + $t + ',\"link_evidence\":' + $link + '}'))
    }
}
Log "dev_marginal retrieval grid"
& $py -m backend.experiments --env .env.benchmark run --dataset benchmarks/mmlongbench_dev6.json --name dev_marginal `
    --stages retrieval --systems none @variants *>> $log
Log "done"
