"""Uçtan uca akış, gerçek tarayıcıda. Bilgisayarda kurulu Edge kullanılır."""
import os

import pytest
from django.core.management import call_command

os.environ.setdefault("DJANGO_ALLOW_ASYNC_UNSAFE", "true")
playwright = pytest.importorskip("playwright.sync_api")
pytestmark = [pytest.mark.tarayici, pytest.mark.django_db(transaction=True)]
PHOTO = "testproviders/data/portreler/{:03d}.jpg"


@pytest.fixture
def browser():
    with playwright.sync_playwright() as p:
        try:
            instance = p.chromium.launch(channel=os.environ.get("TARAYICI", "msedge"))
        except playwright.Error:
            pytest.skip("Edge bulunamadı")
        yield instance
        instance.close()


def test_full_card_story(live_server, browser):
    call_command("seed_demo", verbosity=0)
    problems = []

    def person(name, staff=False):
        page = browser.new_context(locale="tr-TR").new_page()
        page.set_default_timeout(10_000)
        page.on("pageerror", lambda e: problems.append(str(e)))
        page.on("console", lambda m: problems.append(m.text) if m.type == "error" else None)
        page.goto(f"{live_server.url}/giris/")
        page.get_by_role("button", name="Kurum hesabıyla" if staff else "e-Devlet ile").click()
        page.get_by_role("button", name=name).click()
        return page

    # Mezun ilk kez girer, iletişim ve adresini tamamlar.
    ada = person("Ada Kurtuluş")
    ada.get_by_label("Cep telefonu").fill("0532 123 45 67")
    ada.get_by_label("E-posta").fill("ada@example.com")
    ada.get_by_role("button", name="Kaydet", exact=True).click()
    ada.goto(f"{live_server.url}/portal/adresler/?don=kart")
    ada.locator("#id_HOME-province").fill("İzmir")
    ada.locator("#id_HOME-province").blur()
    ada.locator("datalist#id_HOME-province-ilceler option[value=Konak]").wait_for(state="attached")
    ada.locator("#id_HOME-district").fill("Konak")
    ada.locator("#id_HOME-line").fill("Örnek Sok. No: 1")
    ada.get_by_role("button", name="Ev adresini kaydet").click()

    # T04: fotoğraf seçilmeden düğme kapalıdır.
    send = ada.get_by_role("button", name="Başvuruyu gönder")
    playwright.expect(send).to_be_disabled()
    ada.locator("input[type=file]").set_input_files(PHOTO.format(5))
    send.click()
    playwright.expect(ada.get_by_text("Başvurunuz alındı")).to_be_visible()

    # Personel reddeder, mezun gerekçeyi görüp yeni fotoğraf yükler.
    murat = person("Murat Ergin", staff=True)

    def open_ada():
        murat.goto(f"{live_server.url}/ofis/basvurular/?ara=Ada")
        murat.get_by_role("link", name="Ada Kurtuluş").click()

    open_ada()
    murat.get_by_label("Ret gerekçesi").select_option(label="Arka plan beyaz değil")
    murat.get_by_role("button", name="Reddet ve mezuna bildir").click()
    ada.reload()
    playwright.expect(ada.get_by_text("Beyaz ve düz bir arka planın")).to_be_visible()
    ada.locator("input[type=file]").set_input_files(PHOTO.format(6))
    ada.get_by_role("button", name="Yeni fotoğrafı gönder").click()

    # Toplu onay: seçim yokken düğme kapalıdır.
    murat.goto(f"{live_server.url}/ofis/kuyruk/?tur=RESUBMITTED")
    approve = murat.get_by_role("button", name="Seçilenleri onayla")
    playwright.expect(approve).to_be_disabled()
    murat.get_by_label("Ada Kurtuluş seç").check()
    approve.click()
    playwright.expect(murat.get_by_text("1 kayıt işlendi.")).to_be_visible()

    # Basım, gönderim, iade ve ücretli yeniden gönderim.
    open_ada()
    murat.get_by_role("button", name="Basıma al").click()
    murat.get_by_role("button", name="Basıldı olarak işaretle").click()
    murat.get_by_role("button", name="Kargoya ver", exact=True).click()
    murat.get_by_label("İade nedeni").select_option(label="Alıcı taşınmış")
    murat.get_by_role("button", name="İade geldi").click()
    murat.get_by_label("Ücret seçeneği").select_option(label="Ücretli")
    murat.get_by_role("button", name="Yeniden kargoya ver").click()
    playwright.expect(murat.get_by_text("2. gönderim").first).to_be_visible()
    ada.reload()
    playwright.expect(ada.get_by_text("İade: Alıcı taşınmış")).to_be_visible()

    # T15: paneldeki sayı, açılan listenin sayısıyla aynıdır. Dosya gerçekten iner.
    selin = person("Selin Aksoy", staff=True)
    tile = selin.locator("a.tile", has_text="Şehir dışı gönderim")
    number = tile.locator("b").inner_text()
    tile.click()
    playwright.expect(selin.get_by_role("heading", name=f"Gönderimler: {number} kayıt")).to_be_visible()
    with selin.expect_download() as download:
        selin.get_by_role("button", name="Excel indir").click()
    assert download.value.suggested_filename.endswith(".xlsx")
    assert problems == []
