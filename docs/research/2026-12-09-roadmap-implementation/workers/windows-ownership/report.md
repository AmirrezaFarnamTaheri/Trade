# Windows key-file ownership repair

## Finding and change

**Verified source finding:** at baseline `a51d8a94`, `secret_store._protect` installed a protected DACL granting TokenUser full access but did not set the file owner. `_check_owner` correctly requires the owner to equal TokenUser. Windows' default TokenOwner may instead be a group SID. This mismatch can make a newly sealed file fail its own load-time guard; the parent-provided CI evidence reports this failure in three native tests. The exact owner SID from that failed runner was not captured here, so the elevated-token explanation is supported by API semantics rather than a fresh native reproduction.

The repair sets `O:<TokenUser>` and the existing protected single-user DACL in the same security descriptor, and includes `OWNER_SECURITY_INFORMATION` in the update. The seal path checks the resulting owner before encryption or ciphertext write. A failed security setup leaves the previous blob untouched and cleans the temporary file. The strict foreign-owner guard remains unchanged; no Administrators/SYSTEM exceptions or broader ACEs were added. DPAPI purpose binding and the ban on Python trade keys remain unchanged.

The native purpose-binding test copied ciphertext into a newly created file without normalizing its owner. It now applies the same protection before attempting the deliberately wrong-purpose read, so this test isolates DPAPI purpose binding even on an elevated runner. Native round-trip and DACL tests explicitly assert TokenUser ownership.

## Validation

Run from this worktree's `gym-core` directory using the shared environment and `PYTHONPATH=$PWD/src` so tests import the candidate source:

```bash
PYTHONPATH=$PWD/src /workspace/scratch/9001c67c5568/Trade/gym-core/.venv/bin/python -m pytest -q tests/test_secret_store.py tests/test_secret_store_contracts.py
/workspace/scratch/9001c67c5568/Trade/gym-core/.venv/bin/ruff check src/gym/adapters/secret_store.py tests/test_secret_store.py tests/test_secret_store_contracts.py
```

Results: **6 passed, 5 skipped**; lint passed. The six platform-independent cases exercise the Win32 descriptor/flags boundary, descriptor-conversion refusal, security-update refusal, failure before encryption at both security steps, preservation of an existing blob, cleanup, and refusal of a foreign-owned blob before decryption. Windows APIs are mocked in these cases. The five skipped tests are native DPAPI/ACL tests; they are not represented as a native pass.

The complete CI contract selection (`test_collector_startup.py`, `test_release_signing.py`, `test_executor_publication.py`, `test_secret_store.py`, `test_secret_store_contracts.py`, `test_research_jobs.py`) also passed locally: **14 passed, 11 skipped**. Native Windows and unavailable external-tool cases remained explicitly skipped. `git diff --check` passed.

**Remaining gate:** rerun PR #114's Windows launcher/vault/worker/publication and browser job on the integrated commit. Native DPAPI, actual ACL and elevated-runner behavior remain unverified in this Linux executor. Passing that job will still not qualify an installed host.

## Primary API references

- [Microsoft TOKEN_OWNER](https://learn.microsoft.com/en-us/windows/win32/api/winnt/ns-winnt-token_owner): default newly created object owner may be a user or group SID in the token.
- [Microsoft security descriptor string format](https://learn.microsoft.com/en-us/windows/win32/secauthz/security-descriptor-string-format): `O:` specifies the owner and `D:P` denotes a protected DACL.
- [Microsoft SetFileSecurityW](https://learn.microsoft.com/en-us/windows/win32/api/securitybaseapi/nf-securitybaseapi-setfilesecurityw): setting owner and DACL requires the corresponding access rights. This existing API is documented as obsolete in favor of `SetNamedSecurityInfo`; replacing the API is separate from this narrow regression fix.

No installed-host or financial authority claim is made. Rollback is the ordinary revert of this isolated commit; preserve failing CI evidence when doing so.
