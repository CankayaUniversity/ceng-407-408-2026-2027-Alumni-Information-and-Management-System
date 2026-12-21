# Development and test environment

The CENG 407 alumni portal runs entirely in a browser. A teammate can reproduce the card review and reporting workflows using the [demo](../demo/index.html) without a university account, a server or an internet connection once the file is downloaded.

## Run the current prototype

1. Download the repository as a ZIP and extract it, or use an existing checkout of `main`.
2. Open `demo/index.html` **from the extracted folder** in Chrome with JavaScript enabled. Opening the file on GitHub shows the source code.
3. Wait for the graduate and Alumni Office sign-in options. Keep both roles in **the same tab** so the staff view sees the graduate's changes.

There is no installation step, environment file or service startup command. The page generates the records, builds the office task list and renders the current view in that order.

| Setting | Current value |
| --- | --- |
| Test data | 140 generated applications and one fixed graduate, Deniz Yıldırım |
| Random seed | `407` |
| Reference date | 17 December 2026, independent of the computer clock |
| Storage | In memory for the current tab. Reloading discards changes. |
| Test identity | Select the simulated sign-in. No credentials are needed. |

Use the built-in sample photo and fictional records. To repeat the full walkthrough with default filters, close the tab and reopen the file. **Demoyu sıfırla** on the home screen restores the sample records during a session.

## Verify the setup

Run these checks in sequence. The interface labels are in Turkish.

| Step | Action | Expected result |
| --- | --- | --- |
| 1. Sign in | Select **e-Devlet ile giriş yap (simülasyon)**, then **Deniz Yıldırım olarak devam et**. | The graduate sees a rejected photo and the reason for rejection. |
| 2. Resubmit | Select **Örnek fotoğraf kullan**, then **Yeni fotoğrafı gönder**. | The application moves to **Yeniden yüklendi**. |
| 3. Review | Switch to **Mezun Ofisi → Başvurular → Yeniden yüklendi**. Find Deniz Yıldırım, select **Onayla**, then return to **Mezun**. | The card status reads **Basım bekliyor**. |
| 4. Check reporting | Open **Mezun Ofisi → Raporlar**. Keep all faculties and 1 January through 17 December 2026. Select **Excel’e aktar**. | The preview contains 94 applications plus one header row. The demo displays semicolon-separated text for copying into a spreadsheet. |
| 5. Reset | Select the portal name to return home, choose **Demoyu sıfırla**, then open **Mezun**. | The original rejected application is available for another run. |

The report counts applications by application date. The default date range excludes some of the 141 sample records. If the count differs, check the date range and faculty filter first.

## Planned Docker Compose environment

The [project scope](./Mezun_Bilgi_Sistemi_Proje_Kapsami.docx) describes the intended backend. The current repository has no Compose file or Django application. The following service names and startup sequence are a proposed design for local integration tests.

| Component | Current prototype | Planned local integration test |
| --- | --- | --- |
| Django 5.2 LTS (`web`) | JavaScript handles both roles and application state. | Serve the graduate and staff views, apply access rules and update records. |
| PostgreSQL 18 (`db`) | The page generates a fresh in-memory dataset. | Store synthetic graduates, degrees, card applications, photo versions and delivery events in a dedicated test database. |
| Test identity provider (`test-idp`) | A simulated sign-in selects a fixed graduate. | Return a fictional identity to Django. Django checks eligibility separately against test OBS records. No live e-Devlet login is needed. |
| OBS test adapter | The sign-in flow simulates a successful match. | Supply local records for eligible, ineligible and missing graduates. Simulate an OBS outage without contacting the university. |
| Background process (`worker`) and Mailpit (`mailpit`) | The page displays simulated notifications. | The worker sends test notifications to Mailpit over local SMTP. Testers inspect the captured messages in Mailpit without sending mail to graduates. |

### Proposed startup order

1. Select the test configuration. Point Django at `db`, select `test-idp` and the local OBS adapter, and configure outgoing mail to use `mailpit`. Keep live integrations disabled.
2. Start PostgreSQL, Mailpit and the test identity provider. Wait for the services to accept connections.
3. Run Django migrations against the test database. Load synthetic records that match the test identities, including a rejected application for the review workflow.
4. Start Django and the background worker. Repeat the review flow and check that the database retains the decision after a page reload and Mailpit captures the expected notification.

The database and mailbox checks apply only to the planned environment. The current browser demo can verify the visible workflow, but it cannot establish persistence, server-side authorization or email delivery.

