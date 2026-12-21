# Alumni Information and Management System — Requirements Traceability Matrix

[Issue #9](https://github.com/CankayaUniversity/ceng-407-408-2026-2027-Alumni-Information-and-Management-System/issues/9) · CENG 407 · Team target 22 December 2026

All **18 stakeholder requests** map to requirement IDs with priorities. Request 13 combines two priorities. Five codes (**D1, D2, G5, M5 and M6**) have no explicit acceptance scenario in the scope document. Proposed checks below cover those gaps and the parts of other requests that existing scenarios omit.

## 1. Requirements mapping

The request numbers follow section 5 of the [project scope, v1.0](https://github.com/CankayaUniversity/ceng-407-408-2026-2027-Alumni-Information-and-Management-System/blob/1197d25619ddb4181dfacd7ee5e0679141abbe56/Documents/Mezun_Bilgi_Sistemi_Proje_Kapsami.docx). Section 4 supplies priorities, section 10 lists open decisions and section 11 defines T01–T16. The outcomes below describe what a reviewer should verify. A T number points to a related scenario. A **+** marks an additional check proposed in this review. These are acceptance targets, not test results.

Demo status reflects a source review of the [prototype](https://github.com/CankayaUniversity/ceng-407-408-2026-2027-Alumni-Information-and-Management-System/blob/1197d25619ddb4181dfacd7ee5e0679141abbe56/demo/index.html) and its [README](https://github.com/CankayaUniversity/ceng-407-408-2026-2027-Alumni-Information-and-Management-System/blob/1197d25619ddb4181dfacd7ee5e0679141abbe56/demo/README.md) at [1197d25](https://github.com/CankayaUniversity/ceng-407-408-2026-2027-Alumni-Information-and-Management-System/tree/1197d25619ddb4181dfacd7ee5e0679141abbe56/demo). **Implemented** means the core interaction exists with sample data. **Partial** means some required steps are missing. **Simulated** means the interface imitates an external operation or output. **Outside demo** means the requested capability cannot be exercised. Section 3 identifies the limits for each request.

| # | Stakeholder request | Requirement IDs | Priority | Measurable outcome | Scenario | Demo |
|---|---|---|---|---|---|---|
| 1 | Track a card application | M1 | High | After each status change, the graduate sees the current state and a dated entry for every completed step in order. | T10 + | Partial |
| 2 | Explain approval or rejection | M2 | High | For each decision, the graduate sees the reason selected by staff and any added note. A rejected applicant can submit a replacement from the same screen. | T10 + | Partial |
| 3 | Automate email and reminders | M3, K3 | High | Each transition creates one email job, even after a retry. A pending correction triggers a reminder after the agreed delay. Reminders stop after correction or at the agreed limit. | T06, T10 + | Simulated |
| 4 | Maintain an independent alumni database | D1, D2 | High | A saved card application survives a restart and remains in the portal database after the same OBS batch runs twice. The second run creates zero duplicate alumni records. OBS remains the academic source. | + | Outside demo |
| 5 | Sign in without old university credentials | G1, G2 | High | An eligible test identity matches one graduate without a student number or old password. First login requires phone and email. The alternative lookup verifies ownership and rejects a mismatched identity. | T01, T02 + | Simulated |
| 6 | Find the portal directly | G5 | Medium | The dedicated URL opens sign-in without navigating OBS. After indexing, searching for “Çankaya Üniversitesi mezun bilgi sistemi” returns a direct link to that page. Confirm S1 first. | + | Partial |
| 7 | Recover access after a phone change | G3 | High | With no access to the old number, the graduate proves ownership and verifies the new number. The designated system saves it and rejects reuse of the same code. | T02 | Outside demo |
| 8 | Show partner benefits | M5, K4 | Medium | A staff update changes the displayed partner, benefit, city and validity period. Declining a card creates one benefits message. Editing the profile creates no duplicate. | T07 + | Partial |
| 9 | Report on a selected period | R1, R4 | High | For a period spanning two years, the screen, CSV and XLSX contain the same authorized records, including both boundary dates and excluding records outside the selected dates, faculty and department. | T03, T15 + | Partial |
| 10 | Remove duplicate approval | A1 | High | One staff decision approves the profile and photo and moves the application to the print queue. A bulk decision moves every selected application once and leaves unselected records unchanged. | T11 + | Implemented |
| 11 | Identify replacement photos | A2, K2 | High | Replacing rejected v1 with v2 creates one review task, increments the re-upload count by one and exposes both versions in the filtered record. Only v2 can be approved or packaged. | T05, T11 | Partial |
| 12 | Manage staff work from the dashboard | A3 | High | Each queue count matches its linked list. Assigning a task shows the owner. Completing it reduces the open count by one and removes it from the open list. | T11 + | Partial |
| 13 | Count local and non-local shipments and deliver to workplaces | A7, K5, M4 | High (A7, K5), Medium (M4) | For one local, one non-local and one incomplete address, show one shipment per category and route the incomplete address to review. The workplace row includes employer and recipient. Report and shipping totals agree for the same period. | T08, T15, T16 + | Partial |
| 14 | Record returns and reshipping fees | A5 | Medium | A return appears in the list and dashboard with its date and reason. After address correction, each permitted fee choice is retained in the new shipment history. | T13 + | Partial |
| 15 | Import profiles with different statuses | A4 | Medium | Preview 100 spreadsheet rows, including invalid rows. Each valid profile retains its selected status and delivery type. Imported rows plus reported errors total 100. | T12 | Partial |
| 16 | Download all approved photos | A6, K6 | High | Freeze a selection of 70 approvals across a year boundary. The ZIP contains 70 current photos named by ID and version plus a CSV manifest. With one source file removed, deliver 69 photos and identify the missing ID and cause. | T08, T09, T14 + | Simulated |
| 17 | Analyze and export alumni data | R1, R2, R3, R4 | High | For the same authorized filters, reconcile status, rejection, printing, shipping and return counts with the export. Recompute mean application-to-print time and yearly totals from the rows. A coordinator receives zero records from other departments. | T03, T09, T15 + | Partial |
| 18 | Open the alumni newsletter | M6 | Low | Set the URL to A, then B in the staff panel. After each save the graduate home button opens the latest URL. | + | Partial |

## 2. Unresolved decisions

These 14 items await confirmation from the Alumni Office or university IT. Demo defaults do not establish policy.

| ID | Request # | Affected codes | Decision or input needed |
|---|---|---|---|
| S1 | 4, 6 | G5, D1 | Did the meeting note concern search visibility (SEO) or a restriction on SQL databases? Confirm before finalizing the database choice. |
| S2 | 10 | A1 | Can one reviewer approve both profile and photo, or must different staff members decide? |
| S3 | 2 | M2 | Which rejection reasons are allowed, and who approves the text shown to graduates? |
| S4 | 3 | M3 | How many days should pass before a reminder, and how many reminders may be sent? |
| S5 | 13 | M4 | Which workplace fields are mandatory? Will the office offer campus pickup? |
| S6 | 14 | A5 | Who pays for reshipping, and when is it free, prepaid or payable by the recipient? |
| S7 | 15 | A4 | Which columns must the Excel template contain? Which status, address or delivery rules differ for non-local records? |
| S8 | 16 | A6 | Which period and expected list can the office provide to reproduce the 70-to-50 discrepancy? |
| S9 | 13 | K5, A7 | Does local delivery follow Ankara provincial boundaries or the carrier’s service area? |
| S10 | 9, 17 | R1, R3 | Does a graduate with two degrees count as one person or two graduation records? |
| S11 | 17 | R3 | Which five indicators should the dashboard prioritize? |
| S12 | 8 | M5, K4 | Who maintains the partner catalogue, and can the office supply the current list? |
| S13 | 18 | M6 | Which platform manages subscriptions, and which URL should the button open? |
| S14 | 4, 5 | G1, D2 | Which OBS access method will IT authorize, and when can it confirm access and e-Devlet integration rights? |

Section 9 also leaves the authoritative source for phone and email changes undecided. This affects the recovery check for request 7.

## 3. Features outside the current demo

The prototype keeps fictional records in browser memory. Refreshing resets the session. The following limits apply to the reviewed version, independently of the release phases in section 7 of the scope.

| Request # | What the demo shows | What remains outside the demo |
|---|---|---|
| 1, 2 | **Kartım** shows progress, rejection details, replacement upload and dated messages. | A full dated history of every stage on the graduate screen, configurable approval reasons and optional staff explanations. |
| 3 | **Bildirimler** logs messages and offers manual reminders after 7 days for rejection or 14 days for pickup. | Scheduled delivery, a real mail service, durable retries and enforcement of an agreed reminder policy. |
| 4, 5 | The sign-in dialog uses a sample graduate. **Genel bakış** displays sample OBS sync figures. | Persistent storage, repeatable OBS imports, live identity checks and the separate identity-based lookup. |
| 6, 7 | The local page opens directly. A signed-in user can edit a phone number in **Bilgilerim**. | A published, indexed university address and a recovery flow with ownership checks and a single-use code. |
| 8 | Staff can manage fictional offers in **Anlaşmalı kurumlar**. | Validity periods and the end-to-end one-time message triggered by declining a card. |
| 9, 17 | **Raporlar** filters applications by date and faculty and previews rows for copying. | Department authorization, all combined export filters, downloadable workbooks, background exports and yearly comparisons. The displayed review duration measures photo review, not time to printing. |
| 10, 11 | **Başvurular** supports single and bulk approval, a re-upload filter and photo versions. | Concurrent reviewer protection and archive checks that exclude superseded versions. The single-decision policy still needs S2 approval. |
| 12 | **Genel bakış** shows assignable tasks and open counts. | Dedicated queues for incomplete addresses and failed email delivery. |
| 13, 14 | **Gönderim** groups shipments by province, records returns and offers free reshipping, recipient-paid shipping or office pickup. | Incomplete-address review, employer and recipient fields in shipping output, and a separate prepaid option. Reporting uses application dates while shipping uses dispatch dates. Reconcile the same population before comparing totals. |
| 15 | **Toplu işlemler** previews delimited text and updates existing records by student number. | Creating profiles from an XLSX template and importing a delivery type for each row. |
| 16 | **Fotoğraf paketi** previews filenames. Both displayed counts come from the same selection length. | Actual ZIP creation, CSV manifest and independent file checks. The preview cannot detect a missing photo. |
| 18 | The newsletter button displays a placeholder message. | A working destination and an editable URL in the staff panel. |

**Project boundaries.** Section 8 excludes payment collection, automated carrier and printer integration, newsletter publishing and changes to OBS source code. Recording a fee choice and linking to a newsletter remain in scope. Live OBS writes and e-Devlet access depend on institutional authorization.
