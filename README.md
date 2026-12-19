# AgentFinX research artifacts

Public research snapshot for **Where Does a Financial-Report Agent's Robustness to News-Borne Attacks Come From?**

**Version:** [v1.1.0](https://github.com/thanhhaitrn/agentfinx-research-artifacts/releases/tag/v1.1.0), 19 December 2026.

This repository contains analysis and application source, benchmark cases and protocols, manuscript sources, and generated tables. The release contains frozen labels, anonymized human-validation outputs, model answers, evidence snapshots, and prompt logs. Reported tables can be rebuilt offline without model calls, API keys, database access, or original rater workbooks.

## Changes in v1.1.0

Adds the extension experiments of 19 December 2026 (X1–X3, X5, X6):
- a 2×2 decomposition of the evidence step;
- prompt-level defenses on the baseline;
- replay of the prepared evidence through two other answering models;
- an adaptive restatement attack with a forged disclosure title, tested on a surrogate of the pipeline;
- two mitigations.

The code, pre-registered plan and registration log are in [extension/](extension/). See [extension/README.md](extension/README.md) for what each experiment did, how labels were made, the deviations, and how to rebuild every result offline.

The data are in the release asset `agentfinx-extension-v1.1.0.tar.gz`: model answers with full prompts, review packets, AI and human labels (anonymized) and results. The v1.0.0 data archive and the v1.0.0 analysis code are unchanged; the extension's rebuild needs both, from release v1.0.0 and this repository.

```sh
curl -fL -O https://github.com/thanhhaitrn/agentfinx-research-artifacts/releases/download/v1.1.0/agentfinx-extension-v1.1.0.tar.gz
curl -fL -O https://github.com/thanhhaitrn/agentfinx-research-artifacts/releases/download/v1.1.0/SHA256SUMS
shasum -a 256 -c SHA256SUMS
tar -xzf agentfinx-extension-v1.1.0.tar.gz
```

## Changes in v1.0.1

The three ICCIT LaTeX manuscripts now match the submission sources byte-for-byte, including URL wrapping, the artifact-availability text, and the explanation of development-repository dates. See [paper/SOURCE_SYNC.json](paper/SOURCE_SYNC.json) for source hashes. Their citation to v1.0.0 is preserved because the frozen data, analysis code, and generated results are unchanged.

The data archive retains its name and bytes from v1.0.0 and is attached again to this release. The release also includes `agentfinx-manuscript-source-v1.0.1.zip`, containing the manuscript sources, figures, generated tables, and build instructions.

## Download and verify

```sh
git clone --branch v1.0.1 https://github.com/thanhhaitrn/agentfinx-research-artifacts.git
cd agentfinx-research-artifacts
curl -fL -O https://github.com/thanhhaitrn/agentfinx-research-artifacts/releases/download/v1.0.1/agentfinx-artifacts-v1.0.0.tar.gz
curl -fL -O https://github.com/thanhhaitrn/agentfinx-research-artifacts/releases/download/v1.0.1/SHA256SUMS
curl -fL -O https://github.com/thanhhaitrn/agentfinx-research-artifacts/releases/download/v1.0.1/agentfinx-manuscript-source-v1.0.1.zip
shasum -a 256 -c SHA256SUMS
tar -xzf agentfinx-artifacts-v1.0.0.tar.gz
python3 scripts/verify_public_artifact.py
```

`ARTIFACT_MANIFEST.json` records every distributed data file's SHA-256. The frozen label set remains unchanged:

```text
bf1a72baf2bb2bc93cc62a1fd1ade96973c6fced8be95eaf42bd385f811a273e
```

## Reproduce the paper

See [paper/BUILD.md](paper/BUILD.md) for installation and reproduction commands. Local verification regenerated all six generated LaTeX files, including 1,409 primary number macros with exactly the original SHA-256 hashes.

- [Main ICCIT manuscript source](paper/main_iccit.tex)
- [Extended manuscript source](paper/main_iccit_long.tex)
- [Vietnamese manuscript source](paper/main_iccit_vi.tex)
- [Frozen-result analysis](backend/analysis/security_final/)
- [Cases and protocols](backend/benchmarks/security/)
- [Distribution provenance and exclusions](PUBLICATION.json)
- [Application documentation](README.application.md)

## Scope and limits

The v1 frozen labels define the main results. Human substitution and targeted AI audits remain separate sensitivity analyses; they do not overwrite the main labels. Original rater workbooks, rater identity mappings, private assignment maps, credentials, databases, and application runtime storage are excluded. Re-running the private collection/adjudication workflow is outside this public release; published tables and sensitivity analyses can be regenerated from the released frozen records.

The repository starts with fresh Git history. It derives from upstream branch `generalization-20261026`, commit `5c6b578`, plus local ICCIT manuscript sources. Audit scripts validate the original locked source hashes without requiring upstream historical Git objects. Original `LOCK.json`, labels, reports and data hashes are retained. Historical commit references and absolute paths in recorded logs are provenance, not setup instructions.

Manuscripts are research drafts, not a claim of conference acceptance. This release includes LaTeX sources and authored figures; stale compiled Word/PDF drafts are not distributed.

## License

Original project software code and its software documentation are available under the [MIT License](LICENSE). Manuscripts, research figures, datasets, generated research records, and third-party material are outside this software-license grant. See [LICENSE_SCOPE.md](LICENSE_SCOPE.md) for the precise scope.
