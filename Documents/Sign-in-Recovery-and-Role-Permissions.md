# Sign-in, account recovery and role permissions

[Issue #10](https://github.com/CankayaUniversity/ceng-407-408-2026-2027-Alumni-Information-and-Management-System/issues/10) · CENG 407 · 22 December 2026

The [browser demo](../demo/README.md) simulates a successful sign-in as Deniz Yıldırım. **e-Devlet kullanamıyorum** explains the fallback, **Bilgilerim** edits a signed-in profile and **Ofis paneline gir** opens a shared office view. The demo has no coordinator account, recovery challenge or server-side access checks. **Excel’e aktar** previews rows for copying.

The flows below describe the planned [local test environment](./Development-and-Test-Environment.md#planned-docker-compose-environment). Use fictional identities, the test identity provider and the local Student Information System (OBS) adapter. The [project scope](./Mezun_Bilgi_Sistemi_Proje_Kapsami.docx), sections 2, 4 and 11, defines the roles and acceptance criteria.

## Graduate sign-in (G1, G2, G4)

Neither route requires a student number, old university password or access to the old phone. For **G1**, the test provider returns a verified identity. For **G2**, a Turkish national ID number, date of birth and graduation year locate a candidate. The applicant must then follow a link sent to the previously verified email address.

```mermaid
flowchart TD
    A["Mezun girişi"] --> B["Test e-Devlet"]
    A --> C["G2 identity lookup"]
    C -->|No unique match| N["Stop lookup"]
    C -->|One candidate| E["Verify email link"]
    E -->|No channel| R["Office review only"]
    B --> V{"Identity verified?"}
    E --> V
    V -->|No| X["No session"]
    V -->|Yes| D["Check test OBS"]
    D -->|Unavailable| U["Retry later without a session"]
    D -->|Check failed| Y["Deny sign-in"]
    D -->|One eligible person| F{"First sign-in?"}
    F -->|Yes| G["Require both phone and email"]
    G -->|Both supplied| H["Open own graduate profile"]
    F -->|No| H
```

The [OBS data contract](./OBS-Data-Contract.md#4-import-and-sign-in-rules) requires **one matching person** with current status `GRADUATED`. Multiple degrees for that person are valid. Reject missing or ambiguous matches, `CLEARANCE_PENDING`, `NOT_GRADUATED` and unknown statuses. Keep first-time users on the contact form until both fields are complete.

**If OBS times out**, show “Mezuniyet durumu doğrulanamadı. Lütfen daha sonra tekrar deneyin.” Keep the stored status unchanged. A previous import cannot authorize a new session or phone change. Existing authorized reports can show the last successful sync time.

## Recovery when the phone is missing or has changed (G2, G3)

The proposed **Sisteme giremiyorum** form uses the same identity and eligibility checks as sign-in. A code sent to a new number proves control of that phone only. Verify account ownership first.

```mermaid
flowchart TD
    A["Sisteme giremiyorum"] --> B["Test e-Devlet or G2 email link"]
    B -->|No usable channel| C["Refer to the Alumni Office for review"]
    B -->|Failed| X["Leave phone unchanged"]
    B -->|Verified| D["Check the same person with test OBS"]
    D -->|Unavailable| U["Retry later without changing the phone"]
    D -->|Check failed| X
    D -->|One eligible person| E["Send a test code to the new number"]
    E --> F{"Valid unused code?"}
    F -->|No| X
    F -->|Yes| G["Consume code and save verified number"]
    G -->|Saved| H["Return to sign-in"]
    G -->|Save failed| J["Keep old contact and request a fresh code"]
```

Office review alone grants no access. After review, restart verification with an approved channel. Limit repeated failed attempts. Bind each code to the person, new number and recovery request. Reject incorrect, expired or reused codes. If saving fails, keep the previous contact and request a fresh code. Recovery never opens a session.

Use a test contact store until the Alumni Office and IT agree which system owns phone and email updates. The academic import excludes contact details. Live identity matching and OBS access remain open under [S14](./Requirements_Traceability_Matrix.md#2-unresolved-decisions).

## Record access by role (R1–R4, A6, K6)

For coordinators and staff, the proposed test provider identifies a named account. The server checks its active role and current assignments on each request. A role selected in the browser grants no permission. Deny access if identity, role or required assignment cannot be verified.

| Role | On-screen records and actions | Permitted files |
|---|---|---|
| Graduate | Own profile, degrees, card application, photos, decisions and delivery details. May update own contact details and submit a photo. | No alumni list, report or bulk download. |
| Department head or coordinator | Read graduate records and reports for currently assigned departments only. No card decisions or role changes. | CSV and XLSX reports for the same departments and fields. No photo packages or shipping lists. |
| Alumni Office manager | Reports, dashboard, imports and role administration within the office’s authorized faculties. | CSV and XLSX reports limited to those faculties and the selected filters. |
| Card and shipping staff | Only assigned cases and the fields needed for review, printing, dispatch or returns. | Approved photo ZIP and manifest or shipping list only for the corresponding assigned work. No general alumni export. |

### Apply the same scope to screens and files

1. **Restrict rows first.** Check each degree’s `department_code` or `faculty_code` against the current assignment before joining details, counting, grouping or paging. A shared `person_id` never grants access to another degree. Exclude records whose required scope cannot be established.
2. **Narrow the result.** Apply the same inclusive date range, faculty, department, card status and delivery filters to the screen and export. Use graduation dates for degree reports and application dates for card reports. “All” means all authorized rows. Reject an explicitly unauthorized department or direct record request without returning data.
3. **Check downloads again.** For a background export, retain the requester, filters and selected record IDs. Recheck permissions when generating the file and on every download. If any row is no longer authorized, block the file and require a fresh export. An old link cannot restore an expired assignment.

## Acceptance checks for the planned system

These are expected results for synthetic tests. The browser demo cannot run the full checks.

| Scenario | Test action | Expected result |
|---|---|---|
| T01 | Sign in with a verified graduate, then repeat with pending clearance, a non-graduate and an OBS timeout. | Only the graduate can proceed after completing both first-login fields. A timeout offers retry and preserves stored status. |
| T02 | Find a candidate without a student number. Try the lookup alone, then verify ownership and a new phone without the old phone. Replay the code. | Lookup alone grants no access. The verified number is saved once. Replay fails. |
| T03, T15 | Run a 2025–2026 degree report with one 2025 record in department A and one 2026 record in B. Compare a manager authorized for both with an A-only coordinator. | The manager sees two rows and the coordinator sees only A. Dashboard totals, screen IDs and CSV/XLSX rows agree for each account. |
| R2 | Use the [two-degree OBS example](./OBS-Data-Contract.md#3-synthetic-example) for 2023–2026 as a `TEST-CENG` coordinator. | Only `TEST-D-001` appears on screen and in both exports. `TEST-D-002` contributes nothing to totals. |
| T09 | Request department B directly as the A-only coordinator. End a staff assignment and reopen its previous photo package link. | Neither request returns protected rows, counts or file contents. |
