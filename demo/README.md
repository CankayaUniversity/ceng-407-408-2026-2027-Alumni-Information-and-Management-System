# Alumni portal prototype

This CENG 407 prototype demonstrates how a graduate can replace a rejected card photo and how the Alumni Office can review it. The interface is in Turkish. This is a student project, not a university service.

## Run locally

Download the repository and open `demo/index.html` in a browser. No installation, server, network connection or credentials are required. Use the built-in sample photo and fictional records.

## Try the review workflow

1. Select **e-Devlet ile giriş yap (simülasyon)**, then **Deniz Yıldırım olarak devam et**.
2. Read the rejection reason. Select **Örnek fotoğraf kullan** and **Yeni fotoğrafı gönder**.
3. Switch to **Mezun Ofisi**. Open **Başvurular** and select **Yeniden yüklendi**. Find Deniz Yıldırım and select **Onayla**.
4. Return to **Mezun**. The card should now show **Basım bekliyor**.
5. Open **Mezun Ofisi → Raporlar**. Choose a date range and select **Excel’e aktar** to preview the rows for copying into a spreadsheet.

Refresh the page to start over. The demo generates 141 fictional applications with seed 407 and uses 17 December 2026 as its reference date. Changes stay in memory for the current page session.

## Prototype limits

Role switching, OBS checks, e-Devlet sign-in, shipping and email notifications are simulations. There is no live backend or database connection. Bulk updates accept CSV data. The report preview does not create an XLSX file.

## Portraits

The original demo credits the [SFHQ dataset](https://github.com/SelfishGene/SFHQ-dataset) for the embedded synthetic portraits. The MIT license notice is included in the HTML file.
