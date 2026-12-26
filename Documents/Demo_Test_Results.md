# Alumni portal browser checks

21 December 2026 · [Issue #9](https://github.com/CankayaUniversity/ceng-407-408-2026-2027-Alumni-Information-and-Management-System/issues/9) · [Requirements matrix](Requirements_Traceability_Matrix.md)

The checks ran against the [prototype at 1197d25](https://github.com/CankayaUniversity/ceng-407-408-2026-2027-Alumni-Information-and-Management-System/blob/1197d25619ddb4181dfacd7ee5e0679141abbe56/demo/index.html) in a local browser session with external connections disabled. The prototype uses fictional records and a reference date of 17 December 2026. To reproduce the counts, start with a fresh page and run these checks in order without reloading.

| Requests | Steps | Observed result |
|---|---|---|
| 1, 2, 5 | Choose simulated e-Devlet login and continue as Deniz Yıldırım. | The portal showed the rejection reason “Arka plan beyaz değil” for v1. Submission was disabled until a photo was selected. |
| 11, 12 | Choose the sample photo, submit it and open Mezun Ofisi. | The graduate saw v2. The office queue showed Deniz and the earlier rejection reason. The re-upload filter contained 3 records. |
| 1, 3, 10, 11 | Approve Deniz once and return to Mezun. | The filtered count fell from 3 to 2. The graduate saw “Basım bekliyor” and an approval entry in the simulated mailbox. |
| 18 | Click “E-bülteni aç”. | A placeholder appeared. The button did not open a newsletter. |
| 9, 17 | Open Mezun Ofisi → Raporlar → Son 30 gün → Excel’e aktar. | The dashboard showed 40 applications. The preview contained 40 data rows plus one header. All dates were within the displayed range. No XLSX file was produced. |
| 16 | Open Toplu işlemler and prepare the default photo package. | The preview listed 116 JPG names for 116 approvals. No ZIP was generated. Missing-file detection remains unverified. |
| 15 | Load the built-in CSV example and select Önizle. | Of 8 data rows, 7 were eligible for updates and one had an unknown student number. No updates were applied. |

**Date range to confirm.** “Son 30 gün” selected 17 November through 17 December 2026, which spans 31 calendar dates if both endpoints count. The preview included a record from 17 November. If the intended period is 30 dates including 17 December, the start should be 18 November.

These checks cover selected interactions only. They do not establish full acceptance of T01–T16, real identity verification, OBS synchronization, email delivery, database persistence or file generation.
