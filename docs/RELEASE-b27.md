# b27 — Runtime card examples: deployment receipt

## Source and observed production

- Release: `b27-a3c5297`
- Executable source: main commit `a3c52972796f1cefb91e90053f7e5d52edf98ac8`; current main included the existing อสม. redesign when this artifact was built.
- CodeBuild: `larntorha-images:0009ce67-a552-49eb-8d8a-eabe54553393`, SUCCEEDED.
- Initial completed verification: 3 December 2026, 17:39:20 (UTC+07).
- Read-only recheck: 3 December 2026, 20:14:24 (UTC+07); same release and task remained healthy.
- CloudFormation: `larntorha-app`, `UPDATE_COMPLETE`.
- ECS: `larntorha:32`, rollout COMPLETED, desired/running 1, pending 0; task `71e2bd99cd72414f9ffc0d49d9352b61`, RUNNING/HEALTHY, started 17:31:02 (UTC+07).
- Backend digest: `sha256:67a62a0d4982a7ea380dcb9d837ca98081a7739264820d355113ce52772e9736`.
- Frontend digest: `sha256:4a4bab890c16c4a534646a59495d54b9781e3417220398339d15ae7be11bd45e`.
- Both running digests matched the verified ECR build. Eight changed analyzer/catalog/policy files were read from the backend image and matched the source commit.

## Scope and checks

The approved application rollout used the existing git archive → S3 → CodeBuild → ImageTag pipeline. The change set modified only Service/TaskDefinition; the sole parameter change was ImageTag. The previous template was retained, and registered task definitions were compared by unique container/environment/secret names: only the two image URIs changed. No new IAM policy, AgentCore Runtime, Memory, voice configuration or keep-warm change was made.

AgentCore DEFAULT was v19/READY before and after the rollout and at the read-only recheck.

At both production checks:

| Path | HTTP result |
|---|---|
| `/login` | 200 |
| `/demo` | 307 → `/login` |
| `/call` | 307 → `/login` |
| `/` | 200 |
| `/register` | 200 |

The new task's startup-to-initial-verification log scan matched zero ERROR/Error/Traceback/Exception/ModuleNotFoundError events. This is an observed time window, not a promise that future requests cannot fail.

## Test results, without double counting

- Final synthetic model/backend/card run: 44/44 cases, comprising the 32 original contracts and 12 new held-out wordings. There were 40 successful real Bedrock requests and four backend-only flows. The earlier 4/4 smoke run overlaps these cases and is not added to the total.
- SC-027/028 deliberately injected TimeoutError to prove fallback behavior; those log messages were not failures of actual Bedrock requests. SC-025/026 tested no-answer/pending handling without model generation.
- Raw model risk matched the target on all 40 model cases. Raw/final evidence and family-summary checks passed the implemented quote/privacy validators.
- Full backend regression: 587 collected, 586 passed, 1 failed, 0 skipped. The accepted pre-existing exception remains `tests/test_dialects.py::test_every_example_is_caught_and_negations_are_not_red`: dialect input JSON is absent from a clean checkout. The test was not removed, skipped or weakened.
- Ruff and mypy (60 source files) passed.
- Frontend build/typecheck/lint and unit tests 101/101 passed.
- Selected local Chrome flows: 7 passed, 1 existing optional follow-up-fixture test skipped; that skipped flow is not claimed as passed.
- The selector worker's 16 tests were independently integrated/verified; they are not added again to the full-suite count.

The catalog contains all 32 contracts. Only 28 successful answered-call examples are eligible for few-shot selection; at most four bounded examples are supplied to an analysis request. The backend still controls merged status, card kind, recipients, consent and follow-up confirmation.

The evaluator used synthetic data, MemoryRepo and captured LINE payloads. It did not send real LINE messages or write test data to AWS databases. Teaching-case reuse is a wiring check; the 12 paraphrases are not independent clinical validation. No STT/TTS or real voice-call certification is implied.

## Failures encountered and resolved

1. The first source-archive byte assertion failed before upload/build because Windows core.autocrlf converted archive text. A command-local `git -c core.autocrlf=false archive` produced exact Linux source bytes; the archive comment/CRC, uploaded SHA256 and image source contents were verified afterward. No global Git setting was changed.
2. An immediate ExecuteChangeSet readback briefly remained AVAILABLE after the successful API response. The operation was read back and resumed, not executed a second time; the verifier now allows the asynchronous transition.
3. The first completed rollout was unnecessarily restored to b26 because the verifier compared container-array order. ECS had reordered Main/backend; name-keyed comparison proved there was no semantic configuration difference beyond images. The verifier was fixed outside the application repo and exercised against real old/new definitions and forbidden CPU/environment/secret/command mutations.
4. The b26 rollback was verified healthy before a second rollout of the same already-built b27 image. The final verified release is b27; no second build or application-code change was needed for that retry.
5. The later handoff encountered local DNS lookup failures for AWS names. Public DNS resolution and command/process-local address overrides preserved HTTPS hostname verification; no host DNS, hosts-file or shell configuration was changed. The read-only production recheck then passed.

## Rollback and subsequent documentation

Rollback target: `ImageTag=b26-e9b0c58`, using the same unchanged app template and previous values for other parameters. Source commit `e9b0c5816e7eead2a91f06c40a483bb572afafe9` is an ancestor of the deployed main source. Recheck current production and the daily rollout limit before any further change; this receipt is not permission for another deployment.

Subsequent receipt/PROGRESS edits are documentation only and do not require rebuilding or redeploying the application. See `docs/CARD-SCENARIOS.md` for the executable contract, example selection, evaluation command and limitations.
