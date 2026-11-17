# F11 chain after the free-tier daily quota resets (500 requests/day for gemini-3.5-flash-lite):
#  1. wait until -NotBefore, and for the test retrieval run to finish;
#  2. finish the development answer check (resumes dev_review3_images);
#  3. apply the pre-registered images rule: keep images if the chosen configuration's development
#     accuracy with images >= without images;
#  4. test answers once: text (mmlb_r3_cloud), plus images (mmlb_r3_cloud_images) if images are kept.
param([Parameter(Mandatory)][datetime]$NotBefore)
$ErrorActionPreference = "Continue"
Set-Location (Split-Path $PSScriptRoot -Parent)
$py = ".\venv\Scripts\python.exe"
$log = "data\bench\review3_chain.log"
function Log($message) { "$(Get-Date -Format s) $message" | Tee-Object -FilePath $log -Append }

Log "waiting until $NotBefore"
while ((Get-Date) -lt $NotBefore) { Start-Sleep 300 }
while (-not (Select-String -Path data\bench\test_review3.log -Pattern "done \(retrieval\)" -Quiet)) { Start-Sleep 60 }

Log "dev answer check (resume)"
& powershell -NoProfile -ExecutionPolicy Bypass -File scripts\run_dev_review3_answers.ps1

$code = @'
import json, sys
def acc(path, system):
    scores = [json.loads(l)["score"] for l in open(path, encoding="utf-8")
              if json.loads(l).get("status") == "ok" and json.loads(l)["system"] == system]
    return len(scores), sum(scores) / len(scores)
nt, text = acc("data/experiments/dev_review3_text/answers.jsonl", "r3_t00_nostop")
ni, images = acc("data/experiments/dev_review3_images/answers.jsonl", "r3_t00_nostop")
print(f"text {text:.3f} (n={nt}) images {images:.3f} (n={ni})")
print("KEEP" if ni == nt == 57 and images >= text else ("INCOMPLETE" if ni < 57 else "DROP"))
'@
$code | Out-File -Encoding utf8 data\bench\review3_rule.py
$decision = & $py data\bench\review3_rule.py
Log "images rule: $($decision -join ' | ')"

Log "test answers (text)"
& powershell -NoProfile -ExecutionPolicy Bypass -File scripts\run_test_review3.ps1 -Stage answers
if ($decision[-1] -eq "KEEP") {
    Log "test answers (images)"
    & powershell -NoProfile -ExecutionPolicy Bypass -File scripts\run_test_review3.ps1 -Stage answers -Images
}
Log "chain done"
