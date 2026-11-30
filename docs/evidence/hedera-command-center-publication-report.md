# MONITUS — FIRAS-06 Genuine Command Center HCS Publication Report

## Scope and authorization
- **Formal joint ratification confirmation**: Received in conversation from both authorized project owners (CHAHD and FIRAS) for `docs/HEDERA_EVIDENCE_CONTRACT.md` (contract document remains `PROPOSED`; ratification recorded factually in this report, not by modifying the contract).
- **Publication authorization**: Explicitly authorized by the authorized project and Hedera account owner for **at most one** genuine assessment-specific HCS message, subject to immediate pre-submission gates passing. No other blockchain write authorized.
- **Authorized scope**: testnet operator `0.0.10621505`, existing topic `0.0.11662667`, source commit `067ac0be495856e34ca6265a4151c4aa99155955`, incident `INC-62910CA8065DE496CA113941`, payload SHA-256 `5ec620d017e42d3f39e7b2e64740ec8dd8b15480b723f4a1d848710476a66617`, envelope SHA-256 `69901a966aceb8746703c51bff47b67671206ef3371db03742fe1b80f757e2bf`, durable store `/home/firas/2 FIRAS/ISIMM/Projects/MONITUS/.worktrees/hedera-hcs/data/hedera/evidence-command-center.json`.

## Exact approved source
- **Approved source branch/commit**: `integration/monitus-final-candidate @ 067ac0be495856e34ca6265a4151c4aa99155955`
- **Execution branch/worktree**: `handoff/firas-final-proof` at `/home/firas/2 FIRAS/ISIMM/Projects/MONITUS/.worktrees/firas-final-proof`
- **Remote candidate HEAD (preflight/publish check)**: `067ac0be495856e34ca6265a4151c4aa99155955`

## Immediate pre-submission safety checks (actual)
- HEAD exact: `067ac0be495856e34ca6265a4151c4aa99155955`; worktree clean; remote candidate consistent.
- Reference values reproduced: snapshot `417925330aced3810ee5c7772e954dabd3da02b90138a506436e6160f35c50ac`, incident `INC-62910CA8065DE496CA113941`, payload `5ec620d017e42d3f39e7b2e64740ec8dd8b15480b723f4a1d848710476a66617`, envelope `69901a966aceb8746703c51bff47b67671206ef3371db03742fe1b80f757e2bf`.
- Guarded dry-run: `mode=dry_run`, `published=false`, `status=not_published`, `guard=expected_hashes_match`.
- SDK/interpreter: `/home/firas/2 FIRAS/ISIMM/Projects/MONITUS/.worktrees/hedera-hcs/.venv/bin/python` (Python 3.13.7), `hiero-sdk-python 0.3.0`; ECDSA key parsed; derived public key matched `029d298e91d833266473f55c3be669ccbbc50cb4f37a5206b6fd67ea6546119fb9`.
- Account/topic: `0.0.10621505` exists, not deleted, balance `999.41120246 HBAR`; `0.0.11662667` exists, not deleted, submit key ECDSA compatible; network `testnet`.
- No active publisher process detected.
- Public Mirror Node duplicate inspection: `https://testnet.mirrornode.hedera.com/api/v1/topics/0.0.11662667/messages?limit=100&order=asc`, HTTP 200, 1 page, seq `[1]` historical only, exact target matches `0`, classification **A**.
- Local durable store before publish: absent; no unresolved target attempt found.

## Genuine publication outcome
- **New submission operations**: 1 (guarded `publish --allow-testnet-publish`, executed once after gates passed).
- **Newly confirmed target messages**: 1 (sequence 2, independently verified).
- **Transaction ID**: `0.0.10621505@1796070315.251350641`
- **Mirror transaction ID**: `0.0.10621505-1796070315-251350641`
- **Topic ID**: `0.0.11662667`
- **Sequence number**: `2`
- **Consensus timestamp**: `1796070323.221649126`
- **Authoritative transaction result**: `SUCCESS` (`CONSENSUSSUBMITMESSAGE`) per Mirror Node transaction lookup during independent verification.
- **Submitted envelope SHA-256**: `69901a966aceb8746703c51bff47b67671206ef3371db03742fe1b80f757e2bf`
- **Retrieved envelope SHA-256**: `69901a966aceb8746703c51bff47b67671206ef3371db03742fe1b80f757e2bf`
- **Independently verified payload SHA-256**: `5ec620d017e42d3f39e7b2e64740ec8dd8b15480b723f4a1d848710476a66617`
- **Verification status/provenance**: `verified` / `live_reverification`
- **Verification timestamp**: `2026-11-30T20:26:24Z` (verification command result; jury demo reverified at `2026-11-30T20:26:54Z`)

## Public Mirror Node URLs
- Message: `https://testnet.mirrornode.hedera.com/api/v1/topics/0.0.11662667/messages/2`
- Message by timestamp: `https://testnet.mirrornode.hedera.com/api/v1/topics/0.0.11662667/messages?timestamp=1796070323.221649126`
- Transaction: `https://testnet.mirrornode.hedera.com/api/v1/transactions/0.0.10621505-1796070315-251350641`

## Portable proof export
- **Path**: `docs/evidence/hedera-command-center-proof.json`
- **Schema**: `monitus.hedera.testnet.proof.v1`
- **Proof file SHA-256**: `391eae8008ea3fd5cae0e5c31582c993125d30b32f65c8a9261785f567f35a01`
- **Export result**: exported after independent verification; exporter refused unsafe/unverified export by design. No overwrite of existing verified proof performed.
- **Security review**: no private keys, `.env` contents, seed phrases, tokens, passwords, absolute `/home/firas` paths, or patient-level data found in proof; contains only intended synthetic assessment and public verification metadata.

## Fresh-process credential-free reverification
- **Command**: `PYTHONPATH="$PWD" "/home/firas/2 FIRAS/ISIMM/Projects/MONITUS/.worktrees/hedera-hcs/.venv/bin/python" scripts/hedera_jury_demo.py --proof docs/evidence/hedera-command-center-proof.json`
- **Result**: proof loaded; local integrity true; live verification `verified=true`, provenance `live_reverification`; transaction lookup `SUCCESS/CONSENSUSSUBMITMESSAGE`; message bytes matched expected envelope; exact assessment match (`regional_outbreak`, `2024-03-18`, `INC-62910CA8065DE496CA113941`, payload/envelope hashes).
- **Credentials**: no signing credentials used; no `.env` loaded by command.

## Genuine tamper demonstration
- **Modified field**: `explanation`
- **Original value**: `Regional signal involving 2 hospitals on 2024-03-18, with persistence: 2 regional-signal days in trailing 3-day window. Requires review. NOT a confirmed outbreak.`
- **Modified value**: original + ` [SYNTHETIC JURY TAMPER DEMO - NOT PUBLISHED]`
- **Original canonical hash**: `5ec620d017e42d3f39e7b2e64740ec8dd8b15480b723f4a1d848710476a66617`
- **Anchored Hedera hash**: `5ec620d017e42d3f39e7b2e64740ec8dd8b15480b723f4a1d848710476a66617`
- **Modified canonical hash**: `a4b1737adf001a8e83491a14b57747488df4ceab999a2608dbfec936dfdf151f`
- **Original comparison**: `MATCH`
- **Modified comparison**: `MISMATCH`
- **Original proof preservation**: proof file unchanged, original evidence unchanged.
- **Additional blockchain writes during tamper**: `0`

## Historical proof preservation
- `docs/evidence/hedera-testnet-proof.json` byte SHA-256 remains `34910c1377a4290c5ff9c00f9293eac6492f084f48190a680e3bfcb72b74ad23` (unchanged).

## Final regression results
- Targeted proof/export/discovery: `31 tests, OK` (command: `PYTHONPATH="$PWD" .../.venv/bin/python -m unittest tests.test_hedera_proof_export tests.test_hedera_proof_discovery`).
- Hedera regression: `Ran 194 tests in 0.484s, OK (skipped=1)`.
- Full regression: `Ran 486 tests in 31.257s, OK (skipped=1)`.
- No opt-in real-Hedera write test executed.

## Limitations
- Hedera proves integrity, ordering, and timestamp of the anchored synthetic assessment hash; it does not prove clinical accuracy or that an outbreak occurred.
- This report records explicit owner ratification/authorization as provided in conversation; it does not modify the PROPOSED contract document.
- No graphical dashboard acceptance was executed by FIRAS in this session; CHAHD owns final dashboard acceptance after integrating the proof.
