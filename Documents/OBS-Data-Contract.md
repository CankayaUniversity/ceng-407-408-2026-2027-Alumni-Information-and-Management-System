# OBS data contract for graduate and degree records

**CENG 407 · Draft v0.1 · 22 December 2026 · [Issue #3](https://github.com/CankayaUniversity/ceng-407-408-2026-2027-Alumni-Information-and-Management-System/issues/3)**

The alumni portal reads academic records from the university’s Student Information System (OBS). One person can hold multiple degrees. The portal therefore identifies the person and each degree separately, so a second graduation does not create a second alumni profile.

This draft defines the data the portal expects after conversion by the OBS adapter. The field names and status codes below are proposed for local testing. University IT has yet to confirm the source fields and access method. The [browser demo](../demo/README.md) uses fictional records and does not connect to OBS.

## 1. Data ownership

| Owner | Records | Import rule |
|---|---|---|
| OBS | Person identifier, name, academic status, degree records, graduation dates and academic units | Read through an authorized API, read-only view or scheduled file transfer. The portal never writes academic changes back to OBS. |
| Alumni portal | Card applications, photo versions, review decisions, shipment and return history, notifications | Preserve these records during every academic import. |
| Pending university decision | Authority to update phone numbers and email addresses | Collect contact details separately at first sign-in. Exclude them from this import until ownership is agreed. |

## 2. Record format

Each input record represents one person. The adapter preserves identifiers as strings, including leading zeros. Required strings must contain a value. Dates use `YYYY-MM-DD` and timestamps use UTC.

| Person field | Type | Required | Meaning |
|---|---|---|---|
| `person_id` | String | Yes | Stable OBS identifier shared by all degrees for this person. |
| `full_name` | String | Yes | Display name. Never used to merge records. |
| `academic_status` | String | Yes | `GRADUATED`, `CLEARANCE_PENDING` or `NOT_GRADUATED`. |
| `source_updated_at` | Timestamp | Yes | Latest source change to the person or any included degree. |
| `degrees` | Array | Yes | Completed degrees. A `GRADUATED` record must contain at least one. |

| Field in each degree | Type | Required | Meaning |
|---|---|---|---|
| `degree_id` | String | Yes | Stable OBS identifier for one award, unique within the person. |
| `student_number` | String | No | Historical student number for this program. Omit if unavailable. |
| `degree_level` | String | Yes | Award level, such as `BACHELOR` or `MASTER`. |
| `faculty_code` | String | Yes | Faculty or institute responsible for the program. |
| `department_code` | String | Yes | Academic unit used to restrict report and export access. |
| `graduation_date` | Date | Yes | Award date used for graduation reports. Card reports use the portal’s application date. |

## 3. Synthetic example

The following test record represents one graduate with two degrees. All identifiers and academic unit codes are fictional.

```json
{
  "person_id": "TEST-P-0042",
  "full_name": "Deniz Yıldırım",
  "academic_status": "GRADUATED",
  "source_updated_at": "2026-12-17T09:30:00Z",
  "degrees": [
    {
      "degree_id": "TEST-D-001",
      "student_number": "001234",
      "degree_level": "BACHELOR",
      "faculty_code": "TEST-ENG",
      "department_code": "TEST-CENG",
      "graduation_date": "2023-06-30"
    },
    {
      "degree_id": "TEST-D-002",
      "degree_level": "MASTER",
      "faculty_code": "TEST-GRAD",
      "department_code": "TEST-DATA",
      "graduation_date": "2026-06-30"
    }
  ]
}
```

## 4. Import and sign-in rules

1. **Validate before saving.** Reject the entire person record if a required value is missing, a date is invalid, a status is unknown or a degree key repeats. Record the batch ID, row number and reason without logging the full payload.
2. **Match by stable keys.** Find the graduate by `person_id` and each degree by `(person_id, degree_id)`. Insert new rows and update changed academic fields in one transaction per person. Keep the portal’s internal graduate ID so existing card applications remain linked.
3. **Handle repeated or late imports.** Skip an identical record. Ignore older versions. Flag conflicting values with the same timestamp for review. Never infer deletion from a missing row or an omitted degree.
4. **Check eligibility separately.** Match a verified identity to exactly one OBS person. Only a current `GRADUATED` result permits graduate sign-in. A missing match, multiple matches or pending clearance prevents a new session. A name or student number alone cannot establish identity.
5. **Handle outages.** If OBS is unavailable, keep the last successful import and mark the interrupted batch for retry. Show the last successful sync time on existing reports. If eligibility cannot be verified, ask the user to retry without opening a session or changing their stored status.

## 5. Database mapping and review

The following mapping is proposed for [the ER diagram in issue #13](https://github.com/CankayaUniversity/ceng-407-408-2026-2027-Alumni-Information-and-Management-System/issues/13). Physical table and column names await review with Mehmet Fatih Yılmaz.

| Source | Proposed portal mapping | Constraint |
|---|---|---|
| `person_id` | `Graduate.obs_person_id` | Unique across graduate profiles. |
| `full_name`, `academic_status`, `source_updated_at` | Corresponding fields on `Graduate` | One current academic version per person. |
| `degrees[].degree_id` | `Degree.obs_degree_id` | Unique together with `Degree.graduate_id`, which references `Graduate.id`. |
| Student number, level and graduation date | Corresponding fields on `Degree` | Preserve each award separately. |
| Faculty and department codes | Academic unit references on `Degree` | Filter authorized degree rows before counting or exporting. |

### Acceptance checks for the planned integration

| Test | Expected result |
|---|---|
| Import the example twice, with a card application created between runs. | One graduate, two degrees and the same card application remain. The second run inserts zero rows. |
| Correct the second graduation date and advance the source timestamp. Replay the older record. | Only the second date changes. The older record cannot undo the correction. |
| Run a report as a coordinator restricted to `TEST-CENG`. | The screen and export include only `TEST-D-001`. The other degree stays hidden. |
| Simulate an OBS timeout during sign-in. | No new session opens. The stored academic status remains unchanged. |

### Open decisions

- **University IT (S14)** — Confirm the authorized read method, stable identifiers, identity matching, status mappings and availability of a reliable source timestamp.
- **Alumni Office (S10)** — Choose whether each report counts distinct people or individual awards. The example yields one person and two awards before access filters.
- **Database review** — Confirm the keys, relationships and academic unit codes with Mehmet Fatih before closing issue #3.

These checks describe expected behavior. The current prototype cannot verify database persistence or live OBS access.

## Project references

- [Project scope v1.0](./Mezun_Bilgi_Sistemi_Proje_Kapsami.docx), sections 4, 9–11
- [Requirements traceability matrix](./Requirements_Traceability_Matrix.md), D1–D2, G1–G4, R1–R4, S10 and S14
- [Development and test environment](./Development-and-Test-Environment.md), planned OBS test adapter
