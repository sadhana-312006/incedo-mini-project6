# F10 test run: the marginal-gain selector, the BM25-only baseline and answers for the plain
# top-k variant, on the test subset, answered by the hosted model with prompt 3 as in mmlb_v2_cloud.
#  - retrieval of StructRAG, B2, B3 and A_no_adaptive is reused from the frozen run mmlb_v2;
#  - retrieval of StructRAG_marginal and B0_bm25 is new (local);
#  - answers of StructRAG, B2 and B3 are reused from mmlb_v2_cloud (no new model calls);
#  - answers of StructRAG_marginal, B0_bm25 and A_no_adaptive are new (hosted model, 327 calls).
$ErrorActionPreference = "Continue"
Set-Location (Split-Path $PSScriptRoot -Parent)
$py = ".\venv\Scripts\python.exe"
$log = "data\bench\test_marginal.log"
$env:PROMPT_OVERRIDE = "v3"
function Log($message) { "$(Get-Date -Format s) $message" | Tee-Object -FilePath $log -Append }

$systems = "StructRAG,B2_dense_rerank,B3_hybrid,A_no_adaptive,StructRAG_marginal,B0_bm25"
$common = @("-m", "backend.experiments", "--env", ".env.cloud", "run", "--dataset", "benchmarks/mmlongbench_subset.json",
            "--name", "mmlb_v3_cloud", "--systems", $systems, "--reuse-retrieval-from", "mmlb_v2",
            "--reuse-answers-from", "mmlb_v2_cloud", "--reuse-answers-systems", "StructRAG,B2_dense_rerank,B3_hybrid",
            "--answer-systems", "StructRAG_marginal,A_no_adaptive,B0_bm25,StructRAG,B2_dense_rerank,B3_hybrid")
Log "mmlb_v3_cloud retrieval + answers"
& $py @common --stages retrieval,answers --no-report *>> $log
Log "mmlb_v3_cloud resume check + report"
& $py @common --stages retrieval,answers *>> $log
Log "done"
