# Acceptance scenario review: T01–T16

26 December 2026 · [Issue #11](https://github.com/CankayaUniversity/ceng-407-408-2026-2027-Alumni-Information-and-Management-System/issues/11) · [Requirements matrix](Requirements_Traceability_Matrix.md) · [Browser checks of 21 December](Demo_Test_Results.md)

This review maps the 16 acceptance scenarios of the [project scope v1.0](Mezun_Bilgi_Sistemi_Proje_Kapsami.docx), section 11, to a requirement, a sample input and an expected result. It then marks which scenarios were run on the prototype.

**The prototype is still being developed.** The results belong to `demo/index.html` as it was on 26 December 2026 (unchanged since commit [1197d25](https://github.com/CankayaUniversity/ceng-407-408-2026-2027-Alumni-Information-and-Management-System/blob/1197d25619ddb4181dfacd7ee5e0679141abbe56/demo/index.html)). The team will improve it until the presentation on 28 December. Repeat the affected checks after each change.

## 1. Summary

| Status | Scenarios | Count |
| --- | --- | --- |
| **Run:** the visible workflow was completed with sample data | T11 | 1 |
| **Partly run:** only some of the expected results can be seen in the prototype | T01, T03, T04, T05, T06, T08, T10, T12, T13, T15, T16 | 11 |
| **Not run:** the prototype does not contain the required function | T02, T07, T09, T14 | 4 |

No scenario is fully accepted. The prototype has no server, database, mail service or file creation, so these parts must be tested on the CENG 408 implementation.

## 2. Scenario mapping

The sample input is the data for the full test. Section 3 lists the data that was used on the prototype.

| Scenario | Requirement | Sample input | Expected result | Status |
| --- | --- | --- | --- | --- |
| T01 | G1, G4 | Three test identities: a graduate, a student with pending clearance and a graduate during an OBS outage | Only the eligible graduate gets a session. The first sign-in asks for a phone number and an email address. | Partly run |
| T02 | G2, G3 | A graduate without a student number or access to the old phone, and a new test number | The record is found, ownership is verified and the new number is saved. A used code is rejected. | Not run |
| T03 | R1, R2 | Report for 1 January 2025 – 17 December 2026 from an office account and a coordinator account | The screen and the file contain the same records. The coordinator sees only the assigned department. | Partly run |
| T04 | K1 | An application without a photo, sent from the interface and directly to the server | The button is disabled and the server creates no application | Partly run |
| T05 | K2 | Rejected version 1, new version 2, and two staff members who decide on different versions | Only version 2 can be approved. The ZIP file does not contain version 1. | Partly run |
| T06 | K3 | Status changes while the mail service is stopped | One job is kept for each transition. The "printed" message is not sent twice. | Partly run |
| T07 | K4 | Card preference "No", followed by a profile update | The benefits message is prepared only once | Not run |
| T08 | K5, K6 | Shipments between 31 December and 1 January, with addresses in Ankara and İzmir and one without a province | No record is lost at the year boundary. The incomplete address goes to the check list. | Partly run |
| T09 | R2, K6 | A file request with another department code, and an old file opened by a former staff member | No protected content is returned | Not run |
| T10 | M1–M3 | A rejected application without a correction during the agreed period | The reason and the timeline are visible. One reminder is created. | Partly run |
| T11 | A1–A3 | One application waiting for review, and a rejected graduate who uploads a new photo | One decision moves the application to the print queue. The new upload appears in the queue count and in the filter. | Run |
| T12 | A4 | An Excel file with 100 rows, different statuses and delivery types, and invalid rows | Valid rows are imported with their status. Every invalid row is listed. | Partly run |
| T13 | A5 | A shipped card that is returned, an address correction and a paid reshipment | The return appears in the list and in the dashboard. The fee option stays in the shipping history. | Partly run |
| T14 | A6 | 70 approved applications, then the same package with one photo file removed | First 70 photos and a manifest, then 69 photos and a report that names the missing record | Not run |
| T15 | R3, R4, A7 | One date range used for the dashboard and for the export | Dashboard counts, including local and non-local shipments, equal the rows in the file | Partly run |
| T16 | M4 | A graduate who selects a workplace address | The shipping list shows the employer and the recipient in the correct class | Partly run |

## 3. Results of the completed checks

The checks of 26 December were run by a script that used the prototype's own buttons and fields in Microsoft Edge. Each scenario started with a fresh page. T01, T04, T05, T10, T11, T12 and T15 also use observations from the [checks of 21 December](Demo_Test_Results.md).

| Scenario | Input used on the prototype | Observed result | Not covered |
| --- | --- | --- | --- |
| T01 | Simulated e-Devlet sign-in as Deniz Yıldırım | The graduate page opened without a student number | Ineligible person, OBS outage, contact details at the first sign-in |
| T03 | 1 January 2025 – 17 December 2026, all faculties, then Mühendislik only | 141 applications and 141 export rows. For Mühendislik, 23 and 23, with no row from another faculty. | Coordinator account, department filter, real file |
| T04 | Rejected application without a selected photo | The button was disabled. It became active after a photo was selected. | Direct request to a server |
| T05 | Version 2 uploaded and approved for Deniz | The review showed both versions and one decision. The package list grew from 115 to 116 names and contained only `201911034_v2.jpg` for Deniz. | Two reviewers at the same time, ZIP file |
| T06 | One card marked as printed | One "Kartınız basıldı" message was recorded, and the action was no longer offered | Mail failure and retry |
| T08 | Dispatch dates in December 2025, January 2026 and both months | 3 + 1 = 4 shipments, so no record was lost between the months. Local and non-local counts matched the province table. | The sample data has no shipment on 31 December or 1 January and no incomplete address |
| T10 | Rejected application of Deniz, and all waiting reminders | The reason was visible. 14 graduates received one reminder each. A second reminder was not possible. | Automatic schedule. Reminders are sent by hand. |
| T11 | One waiting application approved, then a new photo from Deniz | The print queue grew from 10 to 11 after one decision. The re-upload filter and the task list grew from 2 to 3. | Separate approval by two people (question S2) |
| T12 | 100 CSV rows: 40 valid, 56 with a status that does not fit and 4 with an unknown number | All 100 rows were listed, 60 of them with a reason. 40 records were updated. | Excel file, delivery type for each row, new profiles |
| T13 | Card of Onur Sezer returned with "Adres eksik veya hatalı", then sent again at the recipient's cost | Returns grew from 9 to 10, and a task was created. The return reason and "Alıcı ödemeli yeniden gönderildi" stayed in the list. | Address correction by staff |
| T15 | Four filters: two years, one faculty, 15 December 2025 – 15 January 2026, and 2026 | Application, delivery, status, local, non-local and office pickup counts equalled the export rows in all four cases | Real file. Reports use the application date and shipping uses the dispatch date. |
| T16 | Deniz selects a workplace in Ankara. The home address is in İzmir. | The address type "İş" was exported. **The expected result was not met:** see problem 2. | Employer and recipient fields do not exist in the list |

### Evidence

**T12:** preview of the 100-row import. The button offers 40 valid records.

![Import preview with 40 valid records](test-evidence/t12-import-100-rows.png)

**T13:** the returned card of Onur Sezer with its reason and fee option (marked with a red frame for this document).

![Shipping screen with the list of returned cards](test-evidence/t13-return-history.png)

**T15:** report for 1 January 2025 – 17 December 2026.

![Report screen with 141 applications](test-evidence/t15-two-year-report.png)

**T16:** a workplace in Ankara is shown as "Şehir dışı".

![Application list with the wrong shipping class](test-evidence/t16-workplace-class.png)

## 4. Scenarios that were not run

| Scenario | Missing function |
| --- | --- |
| T02 | There is no recovery form and no verification code. The alternative sign-in only shows an explanation. |
| T07 | The graduate has no option to decline the card |
| T09 | There are no user accounts, departments or stored files |
| T14 | The package shows file names only. Both counts come from the same list, so a missing photo cannot be detected. |

## 5. Problems found in the prototype

| No. | Scenario | Problem | Suggested correction |
| --- | --- | --- | --- |
| 1 | T15 | "Son 30 gün" selects 17 November – 17 December, which is 31 days with both dates included | Start on 18 November, or confirm the definition with the office |
| 2 | T16, T08 | A workplace shipment uses the province of the home address. A workplace in Ankara was counted as "Şehir dışı", and the export showed İzmir. | Use the province of the selected delivery address for the class, the list and the export |
| 3 | T12 | The same student number twice in one file is applied twice and creates two messages | Mark the second row as a duplicate |
| 4 | T12 | An unknown status such as "İptal" is not reported. The row receives the default status "Basıldı". | Use the default only for an empty status, and report unknown text as an error |
| 5 | T13, T08 | A second shipment replaces the first dispatch date, so the first shipment disappears from the count of its period | Keep every shipment as a separate record |

## 6. Suggested checks for the demonstration

T11, T10, T13 and T15 can be shown from start to finish with sample data. T12 can be shown with the sample file. Problem 2 should be corrected before a workplace delivery is shown.
