$ErrorActionPreference = "Continue"
Set-Location (Split-Path $PSScriptRoot -Parent)
$variant = 'v2_prompt3={\"relevance_mode\":\"gate\",\"gate_threshold\":-8.0,\"evidence_packaging\":\"blocks\",\"structural_relevance\":\"regions\",\"region_weight\":0.25,\"block_chars\":1100,\"guaranteed_evidence\":3,\"max_evidence_items\":5,\"layout_queries\":true,\"prompt_version\":\"v3\"}'
"$(Get-Date -Format s) dev_prompt v3 answers (qwen2.5:3b)" | Out-File -Append -Encoding utf8 data\bench\dev_v3.log
& .\venv\Scripts\python.exe -m backend.experiments --env .env.benchmark run --dataset benchmarks/mmlongbench_dev6.json --name dev_prompt --stages retrieval,answers --systems none --answer-systems v2_prompt3 --variant $variant *>> data\bench\dev_v3.log
"$(Get-Date -Format s) done" | Out-File -Append -Encoding utf8 data\bench\dev_v3.log
