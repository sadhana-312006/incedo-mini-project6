# F11 test run (docs/research/V2_DEVELOPMENT.md, F11), once, after the configuration was fixed on dev.
#   -Stage retrieval : StructRAG_review3 and the Review 3 term ablations (local); retrieval of the
#                      earlier systems is reused from mmlb_v3_cloud (same frozen evidence).
#   -Stage answers   : hosted model, prompt v3. Run mmlb_r3_cloud = text evidence; answers of the
#                      earlier systems are reused from mmlb_v3_cloud. With -Images, run
#                      mmlb_r3_cloud_images answers StructRAG (v2) and StructRAG_review3 with figure images.
param([ValidateSet("retrieval", "answers")][string]$Stage = "retrieval", [switch]$Images)
$ErrorActionPreference = "Continue"
Set-Location (Split-Path $PSScriptRoot -Parent)
$py = ".\venv\Scripts\python.exe"
$log = "data\bench\test_review3.log"
$env:PROMPT_OVERRIDE = "v3"
function Log($message) { "$(Get-Date -Format s) $message" | Tee-Object -FilePath $log -Append }

$old = "StructRAG,B0_bm25,B2_dense_rerank,B3_hybrid,A_no_adaptive,StructRAG_marginal"
$r3 = "StructRAG_review3,R3_no_relevance,R3_no_structural,R3_no_coherence,R3_no_modality,R3_no_utility," +
      "R3_no_complementarity,R3_no_redundancy,R3_no_cost,R3_no_adaptive_stop,R3_plus_sufficiency_stop"
$dataset = "benchmarks/mmlongbench_subset.json"

if ($Stage -eq "retrieval") {
    Log "mmlb_r3_cloud retrieval"
    & $py -m backend.experiments --env .env.benchmark run --dataset $dataset --name mmlb_r3_cloud `
        --systems "$old,$r3" --reuse-retrieval-from mmlb_v3_cloud --stages retrieval *>> $log
} elseif (-not $Images) {
    $env:GENERATION_SUPPORTS_IMAGES = "false"
    $common = @("-m", "backend.experiments", "--env", ".env.cloud", "run", "--dataset", $dataset, "--name", "mmlb_r3_cloud",
                "--systems", "$old,$r3", "--reuse-answers-from", "mmlb_v3_cloud", "--reuse-answers-systems", $old,
                "--answer-systems", "$old,StructRAG_review3")
    Log "mmlb_r3_cloud answers (text)"
    & $py @common --stages answers --no-report *>> $log
    Log "mmlb_r3_cloud resume check + report"
    & $py @common --stages answers *>> $log
} else {
    $env:GENERATION_SUPPORTS_IMAGES = "true"
    $common = @("-m", "backend.experiments", "--env", ".env.cloud", "run", "--dataset", $dataset,
                "--name", "mmlb_r3_cloud_images", "--systems", "StructRAG,StructRAG_review3",
                "--reuse-retrieval-from", "mmlb_r3_cloud", "--answer-systems", "StructRAG,StructRAG_review3")
    Log "mmlb_r3_cloud_images answers"
    & $py @common --stages answers --no-report *>> $log
    Log "mmlb_r3_cloud_images resume check + report"
    & $py @common --stages answers *>> $log
}
Log "done ($Stage)"
