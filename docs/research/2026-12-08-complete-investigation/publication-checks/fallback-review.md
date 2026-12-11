# Fallback reconstruction review

**Status: no material design or instruction issue found.** This was a bounded read-only review of `package-and-verify.py` and `HOW-TO-APPLY.md`, plus direct Git-object comparisons. No original artifact, Git worktree, project execution or remote resource was changed by this review.

## Code history coverage

The supplied binary-capable patch is byte-for-byte identical to `git diff --binary --full-index 3459570ee606ccaf9a794bd7588503891012242f 3ffad5a060a6a8b62f13c30b3d04fdda9f98f78a`. That range contains exactly the two prior code commits:

- `4f42313eb19f699fca4246da575013a29a2e5413` — accounting, evidence, execution and research repairs.
- `3ffad5a060a6a8b62f13c30b3d04fdda9f98f78a` — the additional defined-zero-Sharpe assertions.

The alternative mailbox contains both commit envelopes. Instructions correctly say to use the patch or the mailbox, not both. The mailbox preserves messages and authors; a receiving environment may create different commit identities, while tree content is the relevant reconstruction claim.

## Report restoration and ignored archives

The ZIP construction includes `docs/README.md` and every file below the complete-investigation directory. Each archived payload is checked against its source SHA256. The instructions overlay `repository/` into a clean checkout, stage all code changes, and explicitly force-add the publication directory and docs index. That force-add is necessary for ignored evidence ZIPs and is present in both instructions and verifier.

The verifier starts a temporary index at the audited base, applies the full code patch, force-adds the report paths, and compares `git write-tree` with the actual committed HEAD tree. It therefore checks the complete combined result rather than just counting reports. It stages the worktree files, but prior ZIP-member hash verification binds those exact bytes to the supplied ZIP. Any additional committed change omitted from the patch/report inventory would cause tree equality to fail.

## Claim and execution boundaries

Neither file claims a new remote CI pass or rerun. They retain the prior accepted test receipts and their original scope. Financial authority and the 8 February 2027 evaluation checkpoint remain explicitly unchanged.

At review time the publication HEAD was still the repair head because the root was staging the report commit. This reviewer did not execute packaging or reconstruction. After committing the final report tree, root must run the prepared verifier and preserve its successful `fallback-verification.json`. The script requires a clean publication tree, so running it prematurely fails instead of producing an acceptance receipt.

**Recommendation:** proceed with the report commit and prepared reconstruction verification, then describe only the observed GitHub outcome. No material fix to these two files is required by this review.
