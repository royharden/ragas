# Ragas lexical contrast audit

This offline study compares Ragas ExactMatch and StringPresence on four
synthetic cases. The substring case shows why a literal match alone cannot
establish an assertion or factual correctness. The runner calls the installed
Ragas collections metrics directly.

| Case | ExactMatch | StringPresence |
| --- | ---: | ---: |
| Equal strings | 1 | 1 |
| Different strings | 0 | 0 |
| Reference appears in a negated response | 0 | 1 |
| Case differs | 0 | 0 |

[Sample report](report.json) · [Synthetic input](cases.jsonl)

## Setup and run

Run these commands in PowerShell from the fork root. The study uses CPython 3.12.

~~~powershell
$upstream = (git rev-parse --show-toplevel)
Set-Location (Join-Path $upstream "studies/ragas-lexical-audit")
$pin = "298b68274234c060deacab3cf5fb52aa3a20e885"
uv venv --python 3.12 .venv
uv pip install --python .venv/Scripts/python.exe -r requirements-lock.txt
New-Item -ItemType Directory -Force .provision | Out-Null
$archive = Join-Path (Get-Location).Path ".provision/ragas.zip"
git -C $upstream archive --format=zip --output=$archive $pin
$priorVersion = $env:SETUPTOOLS_SCM_PRETEND_VERSION_FOR_RAGAS
try {
  $env:SETUPTOOLS_SCM_PRETEND_VERSION_FOR_RAGAS = "0.4.4.dev8+g298b68274"
  uv pip install --python .venv/Scripts/python.exe --no-deps $archive
} finally {
  $env:SETUPTOOLS_SCM_PRETEND_VERSION_FOR_RAGAS = $priorVersion
}
.venv/Scripts/python.exe offline.py test
.venv/Scripts/python.exe offline.py run cases.jsonl report.json
~~~

Installation may use package indexes. The test and scoring commands use no
model, credentials, or network. The Python boundary disables telemetry, clears
inherited application settings and denies socket operations. The HTTP denial
tests use loopback addresses and start no listener.

Input is JSONL with unique nonblank IDs and string fields for the reference
and response. Reports sort rows by ID and record the upstream pin, scores and
metric limitation. Invalid input leaves an existing report intact.

## Upstream and dependencies

[Ragas source commit](https://github.com/vibrantlabsai/ragas/commit/298b68274234c060deacab3cf5fb52aa3a20e885)
provides the two metrics. The local source build reports version
`0.4.4.dev8+g298b68274`. The dependency lock records the compatible package
versions used by the original study. Ragas upstream source and its
attribution are covered by the [Apache-2.0 license](../../LICENSE).
