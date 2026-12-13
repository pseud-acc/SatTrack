# D-036 Licence: AGPL-3.0-only, with a contributor agreement signed through CLA Assistant Lite

**Status:** Accepted (owner, 13 Dec 2026) · **Date:** 2026-12-13 · **PRs:** this PR (roadmap 3.7)
**Component:** `LICENSE`, `NOTICE.md`, `THIRD_PARTY_NOTICES.md`, `CLA.md`, `CONTRIBUTING.md`,
`.github/workflows/cla.yml`, the `cla-signatures` branch, `pyproject.toml` (`license`), the About page's licence line
(`app/layouts/layout_pages.py`) · **Tier:** full (hard to reverse: a licence, once granted, can't be taken back for
the versions already published)

## Context
Until this PR the repo had no licence file, so the code was legally "all rights reserved" even though the README
and the site call SatTrack open source; `pyproject.toml` named MIT from an earlier version, which was not a real
grant. The owner wants the code open for anyone to read, run and improve, but wants to keep the option of offering
it under other terms later (for example a paid tier) without asking every past contributor again. The site is a
network service, so a licence that only covers distribution (GPL) would let a hosted fork keep its changes private.

## Options
| Option | For | Against | Fit with planned features |
|---|---|---|---|
| **AGPL-3.0-only + CLA (chosen)** | Hosted forks must share their changes (section 13); the CLA lets the owner relicense contributions | Some companies avoid AGPL code; a CLA adds one step for contributors | Keeps a later paid tier or commercial licence possible |
| MIT or Apache-2.0, no CLA | Simplest; most familiar to contributors | Anyone can run a closed hosted copy; no protection for the owner's work | A paid tier would compete with closed copies of itself |
| GPL-3.0 | Copyleft for distributed copies | No obligation on hosted copies, which is how SatTrack is used | As MIT for hosted forks |
| AGPL-3.0 with a DCO instead of a CLA | Lighter for contributors (a sign-off line per commit) | A DCO grants no right to relicense, so a paid tier would need every contributor's consent | Blocks relicensing |
| CLA through cla-assistant.io (hosted app) | No workflow in the repo | A third-party OAuth app with access to the repo; signatures stored outside it | Same agreement either way |

**Agreement text.**

| Template | For | Against |
|---|---|---|
| **Harmony HA-CLA-I v1.0, outbound Option Five (chosen)** | Says in words that the owner may license a contribution "under any license, including copyleft, permissive, commercial, or proprietary licenses", on condition the contribution also stays under the licence the project used on the day it was submitted (AGPL-3.0-only); written as a template for any project; the template is CC BY 3.0, so adapting it is allowed with credit | No support clause; its signature block expects name and address |
| Apache ICLA v2.2 | Widely known; has a support clause and third-party marking rule | Written for the ASF (its preamble ties use to the Foundation's nonprofit purpose); allows relicensing only implicitly through "sublicense"; no promise the contribution stays under the project licence; no reuse licence stated for the text |

## Decision
- **Code:** AGPL-3.0-only. `LICENSE` holds the unmodified text from https://www.gnu.org/licenses/agpl-3.0.txt
  (sha256 `0d96a4ff68ad6d4b6f1f30f713b18d5184912ba8dd389f86aa7710db079abcb0`). Notice "Copyright (C) 2026 Francis
  Obiora Nwobu", "SPDX-License-Identifier: AGPL-3.0-only" in the README's Licence section and `NOTICE.md`; no
  per-file headers (the repo has no header convention). `pyproject.toml`: `license = "AGPL-3.0-only"`.
- **Source offer (AGPL section 13):** the About page names the licence and links to the source of the exact commit
  the site is running (from `app/build_info.txt`, D-066), or to the repo when the build is unknown.
- **Documentation** written for SatTrack: CC BY 4.0. Third-party material (for example NASA images) keeps its own
  terms. Data keeps each publisher's terms; the code licence changes none of them.
- **Contributor agreement:** `CLA.md`, adapted from the Harmony Individual CLA v1.0 with Option Five, under CC BY
  3.0, with Francis Obiora Nwobu as "We". Changes from the template: Individual variant; copyright licence (not
  assignment); the mutual wording of sections 4 and 5 kept; signing and "material you did not write" instructions
  written for this project (the latter adapted from Apache ICLA v2.2 section 7); support clause 4A (Apache ICLA v2.2
  section 6); Media licence CC BY 4.0; governing law **England and Wales**.
- **Signing:** CLA Assistant Lite (`contributor-assistant/github-action`), pinned to v2.6.1's commit
  `ca4a40a7d1004f18d9960b404b97e5f30a505a08`. Signing comment: "I have read the CLA Document and I hereby sign the
  CLA". Signatures go to `signatures/version1/cla.json` on the unprotected orphan branch `cla-signatures`, so
  `main`'s protection is untouched. Allowlisted: `pseud-acc`, `dependabot[bot]`, `github-actions[bot]`. Permissions:
  none at workflow level; actions, contents, pull-requests and statuses write on the one job.
- **No company (entity) CLA for now:** an employee contributes with their employer's approval under section 3(c).
  **Revisit before any licence sale.**
- **The bot's record is the signature** (GitHub username, user ID, pull request number, time; no legal name or
  address). **Revisit before any licence sale.**
- **A lawyer reviews `CLA.md`, the governing-law clause and the signing method before any licence is sold.**

## Exceptions to the repo's rules (need the owner's go-ahead)
CLA Assistant Lite only works with two things the repo's rules currently forbid. The workflow is in this PR as a
proposal (CLAUDE.md: changes to `.github/workflows/` are proposed in the PR); it cannot run until both are settled:

1. **`pull_request_target`.** CLAUDE.md and `pr.yml` say workflows use `pull_request`, never `pull_request_target`.
   The action needs a write token on pull requests from forks to comment, set a status and commit a signature, which
   only `pull_request_target` (and `issue_comment`) give. It is safe here only because the job never checks out or
   runs pull request code; the workflow says so at the top. This PR adds that one named exception to CLAUDE.md.
   Alternatives if the owner declines: cla-assistant.io (a hosted app, no workflow), or a two-stage
   `pull_request` + `workflow_run` design (more code to own).
2. **The Actions allow-list.** The repo allows only selected actions (`actions/checkout`, `actions/setup-python`,
   `astral-sh/setup-uv`, `aws-actions/configure-aws-credentials`, the Pages and artifact actions) with SHA pinning
   required. `contributor-assistant/github-action@*` must be added in Settings → Actions before the workflow can run.
   Owner only; not done in this PR.

## Evidence
- AGPL text fetched from gnu.org on 13 Dec 2026; hash above.
- Harmony template: https://www.harmonyagreements.org/docs/ha-combined-v1 (v1.0, footer: CC BY 3.0). Apache ICLA
  v2.2: https://www.apache.org/licenses/icla.pdf.
- CLA Assistant Lite README (https://github.com/contributor-assistant/github-action): the signing comment, the
  inputs, the four permissions, "branch should not be protected". The repository is **archived**; v2.6.1
  (2024-09-26) is its final release. Tag SHA from `git ls-remote --tags` (a lightweight tag, so it is the commit).
- Actions settings read with `gh api repos/pseud-acc/SatTrack/actions/permissions/selected-actions` on 13 Dec 2026.
- Third-party licences: `vendor/cesium.lock`, Cesium 1.147.0's `LICENSE.md` and `ThirdParty.json`, `vendor/shell/`,
  PyPI metadata for every direct dependency (13 Dec 2026). Listed in `THIRD_PARTY_NOTICES.md`.
- Tests: `tests/app/test_pages.py` (the About page's licence line and source link, with and without a build stamp).

## Consequences
- Every outside pull request needs a signed CLA before it merges (CLAUDE.md rule). After merge the owner makes the
  CLA check required in the `protect-main` ruleset.
- If `CLA.md` changes in substance, bump `path-to-signatures` to `signatures/version2/cla.json` so everyone signs
  the new text.
- `THIRD_PARTY_NOTICES.md` is updated in any PR that adds, removes or upgrades a vendored or bundled component.
- The About page carries the source link; the deploy (`git archive`) already fills in the commit.

## Revisit when
- **Before any licence sale or paid tier:** a lawyer's review of `CLA.md`; whether a company (entity) CLA is
  needed; whether the bot's record is enough evidence of signature.
- **CLA Assistant Lite stops working** (it is archived and gets no fixes: a GitHub API change, a Node runtime
  deprecation, a security advisory): fork it into the owner's account and pin the fork, or move to cla-assistant.io.
- The owner declines the `pull_request_target` exception or the allow-list entry (see above).
- A contributor's employer asks to sign as a company.
- The project moves from an individual owner to a company: the CLA's "We" and the copyright line change, and past
  grants must be transferable (section 6.3 allows it, with the new owner bound by the agreement).

## Related
Roadmap 3.7 and the "Licensing & attribution checklist"; D-014 (self-hosted Cesium, whose licence files ship with
the build); D-041 (the one-line Cesium patch, noted in `THIRD_PARTY_NOTICES.md`); D-066 (build stamp used for the
source link); D-089 (version per visible PR).
