"""Kurgusal demo verisi. Kayıtlar gerçek iş kurallarından geçirilir, yalnızca saat ileri sarılır."""
import random
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest import mock

from django.conf import settings
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from accounts.models import Assignment, Role, User
from cards import services
from cards.models import ManualTask, RejectionReason, Status
from catalogue.models import PortalSettings
from graduates.models import ContactInfo, Department, Faculty, Graduate
from graduates.obs import run_import
from notifications.models import EmailJob
from shipping import services as shipping
from shipping.geo import provinces
from testproviders.models import TestPerson

PORTRAITS = Path(__file__).resolve().parents[2] / "data" / "portreler"
UNITS = {
    ("TEST-ENG", "Mühendislik Fakültesi"): [
        ("TEST-CENG", "Bilgisayar Mühendisliği"), ("TEST-SENG", "Yazılım Mühendisliği"),
        ("TEST-IE", "Endüstri Mühendisliği"), ("TEST-EE", "Elektrik-Elektronik Mühendisliği"),
    ],
    ("TEST-ARCH", "Mimarlık Fakültesi"): [("TEST-ARC", "Mimarlık"), ("TEST-INAR", "İç Mimarlık")],
    ("TEST-LAW", "Hukuk Fakültesi"): [("TEST-LLB", "Hukuk")],
    ("TEST-IIBF", "İktisadi ve İdari Bilimler Fakültesi"): [("TEST-MAN", "İşletme"), ("TEST-PSIR", "Siyaset Bilimi")],
    ("TEST-ART", "Fen-Edebiyat Fakültesi"): [("TEST-PSY", "Psikoloji"), ("TEST-MATH", "Matematik")],
    ("TEST-GRAD", "Lisansüstü Eğitim Enstitüsü"): [("TEST-DATA", "Veri Bilimi")],
}
REASONS = [
    ("Arka plan beyaz değil", "Beyaz ve düz bir arka planın önünde çekilmiş fotoğraf yükleyin."),
    ("Yüz net görünmüyor", "Yüzünüzün önden, net ve gölgesiz göründüğü bir fotoğraf seçin."),
    ("Fotoğraf son 6 aya ait değil", "Son altı ay içinde çekilmiş bir fotoğraf yükleyin."),
    ("Çözünürlük düşük", "Daha yüksek çözünürlüklü bir dosya yükleyin."),
    ("Vesikalık formatında değil", "Omuzlardan yukarısını gösteren vesikalık bir fotoğraf yükleyin."),
]
WOMEN = "Elif Zeynep Merve Ayşe Büşra Ceren Derya Ece Gizem Hande İrem Melis Nazlı Pınar Selin Tuğçe Yasemin Aslı Burcu Damla".split()
MEN = "Ahmet Mehmet Can Emre Burak Kerem Onur Serkan Tolga Umut Volkan Yiğit Barış Cem Furkan Gökhan Hakan Kaan Murat Ozan".split()
SURNAMES = "Yılmaz Kaya Demir Çelik Şahin Yıldız Aydın Özdemir Arslan Doğan Kılıç Aslan Çetin Kara Koç Kurt Özkan Şimşek Polat Korkmaz Güneş Tekin Erdem Acar Bulut".split()
STREETS = ["Atatürk Cad.", "Cumhuriyet Cad.", "Lale Sok.", "Çınar Sok.", "Gül Sok.", "Barış Bulvarı"]
COMPANIES = ["Örnek Yazılım A.Ş.", "Deneme Mühendislik Ltd.", "Kurgu Danışmanlık", "Test Lojistik A.Ş."]


class Clock:
    """Servislerin gördüğü saati geçmişe alır."""

    def __init__(self):
        self.now = self.real = timezone.now()

    def at(self, moment):
        self.now = min(moment, self.real)
        return self.now


class Command(BaseCommand):
    help = "Boş veritabanına kurgusal demo verisi yükler."

    def handle(self, *args, **options):
        if not settings.TEST_PROVIDERS:
            raise CommandError("Demo verisi yalnızca test ortamında yüklenir.")
        if Graduate.objects.exists() or User.objects.exists():
            self.stdout.write("Veritabanında kayıt var, demo verisi yüklenmedi.")
            return
        self.rng, self.clock = random.Random(407), Clock()
        with transaction.atomic(), mock.patch("django.utils.timezone.now", lambda: self.clock.now):
            self.reference()
            self.staff()
            people = self.people()
            self.clock.at(self.clock.real - timedelta(days=1))
            run_import()
            self.clock.now = self.clock.real
            self.lifecycles(people)
            self.clock.now = self.clock.real
            old = EmailJob.objects.filter(created_at__lt=self.clock.real - timedelta(hours=30), status="PENDING")
            for job in old:
                job.status, job.attempts, job.sent_at = "SENT", 1, job.created_at + timedelta(minutes=1)
            EmailJob.objects.bulk_update(old, ["status", "attempts", "sent_at"])
        self.stdout.write(self.style.SUCCESS(f"{Graduate.objects.count()} kurgusal kişi yüklendi."))

    def reference(self):
        for (code, name), departments in UNITS.items():
            faculty = Faculty.objects.create(code=code, name=name)
            for dcode, dname in departments:
                Department.objects.create(code=dcode, name=dname, faculty=faculty)
        self.reasons = [RejectionReason.objects.create(text=t, advice=a) for t, a in REASONS]
        PortalSettings.load()

    def staff(self):
        today = timezone.localdate()
        engineering = Faculty.objects.get(code="TEST-ENG")
        ceng = Department.objects.get(code="TEST-CENG")
        rows = [
            ("test-yonetici", "Selin", "Aksoy", Role.MANAGER, {"all_units": True}, None),
            ("test-kart-1", "Murat", "Ergin", Role.CARD, {"all_units": True}, None),
            ("test-kart-2", "Derya", "Uçar", Role.CARD, {"faculty": engineering}, None),
            ("test-koordinator", "Hakan", "Sezer", Role.COORDINATOR, {"department": ceng}, None),
            ("test-eski", "Pınar", "Tunç", Role.CARD, {"all_units": True}, today - timedelta(days=10)),
        ]
        for code, first, last, role, scope, end in rows:
            user = User(username=code, external_id=code, first_name=first, last_name=last)
            user.set_unusable_password()
            user.save()
            Assignment.objects.create(user=user, role=role, starts_on=today - timedelta(days=400), ends_on=end, **scope)
        self.clerk = User.objects.get(username="test-kart-1")
        ManualTask.objects.create(text="Boş kart stoğunu say", created_by=self.clerk, assignee=self.clerk)

    # --- Test OBS kişileri ---

    def person(self, n, name, status, degrees, label="", featured=False, birth=None, national=None):
        stamp = (self.clock.real - timedelta(days=2)).isoformat()
        return TestPerson.objects.create(
            # Sıfırla başladığı için hiçbir zaman gerçek bir kimlik numarası olamaz.
            national_id=national or f"{n:011d}", birth_date=birth or date(1995, 1, 1) + timedelta(days=37 * n % 3000),
            label=label, featured=featured,
            payload={"person_id": f"TEST-P-{n:04d}", "full_name": name, "academic_status": status,
                     "source_updated_at": stamp, "degrees": degrees},
        )

    def degree(self, n, unit, day, level="BACHELOR", number=None, seq=1):
        faculty = next(f for (f, _), ds in UNITS.items() if any(c == unit for c, _ in ds))
        row = {"degree_id": f"TEST-D-{n:04d}-{seq}", "degree_level": level, "faculty_code": faculty,
               "department_code": unit, "graduation_date": day.isoformat()}
        row["student_number"] = number or f"2{day.year % 100:02d}{n:05d}"
        return row

    def people(self):
        born = date(2000, 5, 14)
        self.person(42, "Deniz Yıldırım", "GRADUATED", [
            {**self.degree(42, "TEST-CENG", date(2023, 6, 30), number="001234"), "degree_id": "TEST-D-001"},
            {**self.degree(42, "TEST-DATA", date(2026, 6, 30), "MASTER"), "degree_id": "TEST-D-002"},
        ], "Mezun, fotoğrafı reddedildi, iki diploması var", True, born)
        self.person(501, "Ada Kurtuluş", "GRADUATED", [self.degree(501, "TEST-SENG", date(2026, 6, 30))],
                    "Mezun, ilk giriş yapacak", True, born)
        self.person(502, "Efe Karaca", "CLEARANCE_PENDING", [], "İlişik kesmesi sürüyor, giremez", True, born)
        self.person(503, "Lara Tan", "NOT_GRADUATED", [], "Mezun değil, giremez", True, born)
        for n in (504, 505):
            self.person(n, "Eş Kayıt", "GRADUATED", [self.degree(n, "TEST-MAN", date(2024, 6, 30))],
                        "Aynı kimlikle iki kayıt, giremez", n == 504, born, "00000000504")
        self.person(506, "Nil Öztürk", "GRADUATED", [self.degree(506, "TEST-ARC", date(2025, 6, 30))],
                    "Mezun, kayıtlı e-postası yok", True, born)
        self.person(507, "Ege Sönmez", "GRADUATED", [self.degree(507, "TEST-PSY", date(2025, 6, 30))],
                    "Mezun, kartı iade geldi", True, born)

        units = [c for (f, _), ds in UNITS.items() if f != "TEST-GRAD" for c, _ in ds]
        weights = [6, 4, 3, 2, 3, 2, 4, 4, 2, 3, 1]
        people, faces = [], {"K": list(range(72)), "E": [i for i in range(72, 160) if i != 88]}
        self.rng.shuffle(faces["K"])
        self.rng.shuffle(faces["E"])
        used = set()
        for n in range(1001, 1141):
            sex = "K" if n % 2 and faces["K"] or not faces["E"] else "E"
            while True:
                name = f"{self.rng.choice(WOMEN if sex == 'K' else MEN)} {self.rng.choice(SURNAMES)}"
                if name not in used:
                    used.add(name)
                    break
            year = self.rng.choices([2023, 2024, 2025, 2026], [1, 2, 4, 6])[0]
            day = date(year, *self.rng.choice([(6, 30), (6, 30), (1, 31), (9, 15)]))
            unit = self.rng.choices(units, weights)[0]
            self.person(n, name, "GRADUATED", [self.degree(n, unit, day)])
            people.append((f"TEST-P-{n:04d}", day, faces[sex].pop()))
        return people

    # --- Kart süreçleri ---

    def upload(self, index):
        return SimpleUploadedFile("foto.jpg", (PORTRAITS / f"{index:03d}.jpg").read_bytes(), "image/jpeg")

    def contact(self, graduate, n, verified=True):
        now = timezone.now()
        ContactInfo.objects.create(
            graduate=graduate, phone=f"+90500{n:07d}", phone_verified_at=now if verified else None,
            email=f"mezun{n}@example.com", email_verified_at=now if verified else None,
        )

    def address(self, graduate, province=None, work=False, broken=False):
        province = province or self.rng.choices(
            ["Ankara", "İstanbul", "İzmir", "Antalya", "Bursa", "Eskişehir", "Konya"], [9, 6, 3, 2, 2, 1, 1]
        )[0]
        fields = {
            "province": "" if broken else province, "district": "" if broken else self.rng.choice(provinces()[province]),
            "line": f"Örnek Mah. {self.rng.choice(STREETS)} No: {self.rng.randint(1, 90)}",
        }
        if work:
            fields |= {"employer": self.rng.choice(COMPANIES), "recipient": graduate.full_name, "phone": "+903120000000"}
        shipping.save_address(graduate, "WORK" if work else "HOME", **fields)

    def step(self, moment, low=0.3, high=3.0):
        return self.clock.at(moment + timedelta(days=self.rng.uniform(low, high)))

    def lifecycles(self, people):
        real = self.clock.real
        graduates = {g.obs_person_id: g for g in Graduate.objects.prefetch_related("degrees")}
        stages = (["DELIVERED"] * 62 + ["SHIPPED"] * 6 + ["READY_FOR_PICKUP"] * 3 + ["PRINTED"] * 8 + ["PRINTING"] * 3
                  + ["READY_TO_PRINT"] * 7 + ["RETURNED"] * 3 + ["CORRECTION"] * 6 + ["RESUBMITTED"] * 4
                  + ["IN_REVIEW"] * 14 + ["DRAFT"] * 3 + ["NONE"] * 21)
        people = sorted(people, key=lambda p: p[1])
        for n, ((pid, graduated, face), stage) in enumerate(zip(people, stages, strict=True), 1):
            graduate = graduates[pid]
            if stage == "DELIVERED":
                first = datetime.combine(graduated, datetime.min.time(), timezone.get_current_timezone())
                span = max((real - timedelta(days=30) - first).days, 10)
                start = first + timedelta(days=self.rng.randint(5, min(span, 240)), hours=self.rng.randint(8, 18))
            else:
                waiting = {"IN_REVIEW": 6, "RESUBMITTED": 9, "CORRECTION": 12, "READY_TO_PRINT": 11}.get(stage, 18)
                start = real - timedelta(days=self.rng.uniform(waiting * 0.4, waiting))
            start = min(start, real - timedelta(hours=self.rng.uniform(3, 60)))
            self.clock.at(start - timedelta(hours=1))
            self.contact(graduate, n)
            if stage == "NONE":
                continue
            work = self.rng.random() < 0.15
            method = "PICKUP" if stage == "READY_FOR_PICKUP" or self.rng.random() < 0.08 and stage == "DELIVERED" else (
                "WORK" if work else "HOME"
            )
            if method != "PICKUP":
                self.address(graduate, work=work)
            self.clock.at(start)
            self.advance(graduate, method, stage, face)
        self.featured(graduates)

    def advance(self, graduate, method, stage, face):
        degree = graduate.degrees.first()
        if stage == "DRAFT":
            services.save_draft(graduate, degree, method)
            return
        app = services.submit(graduate, degree, method, self.upload(face))
        t = timezone.now()

        def decide(approved):
            app.refresh_from_db()
            services.decide(app.current_photo_id, self.clerk, approved, self.rng.choices(self.reasons, [6, 3, 2, 2, 1])[0])

        if stage == "IN_REVIEW":
            return
        reject_first = stage in ("CORRECTION", "RESUBMITTED") or self.rng.random() < 0.18
        short = (0.1, 0.8) if stage != "DELIVERED" else (0.5, 3)
        t = self.step(t, *short)
        if reject_first:
            decide(False)
            if stage == "CORRECTION":
                return
            t = self.step(t, *short)
            services.resubmit(app.pk, self.upload((face + 7) % 72 if face < 72 else 89 + (face % 60)))
            if stage == "RESUBMITTED":
                return
            t = self.step(t, *short)
        decide(True)
        if stage == "READY_TO_PRINT":
            return
        t = self.step(t, *short)
        services.start_printing(app.pk, self.clerk)
        if stage == "PRINTING":
            return
        t = self.step(t, *short)
        services.mark_printed(app.pk, self.clerk)
        if stage == "PRINTED":
            return
        t = self.step(t, *short)
        shipping.dispatch(app.pk, self.clerk)
        if stage in ("SHIPPED", "READY_FOR_PICKUP"):
            return
        t = self.step(t, 1, 3)
        if stage == "RETURNED" or stage == "DELIVERED" and method != "PICKUP" and self.rng.random() < 0.12:
            shipping.register_return(app.pk, self.clerk, self.rng.choice(["NOT_FOUND", "BAD_ADDRESS", "MOVED"]))
            if stage == "RETURNED":
                return
            t = self.step(t, 2, 5)
            shipping.dispatch(app.pk, self.clerk, self.rng.choice(["PAID", "PAID", "RECIPIENT"]))
            t = self.step(t, 1, 3)
        shipping.deliver(app.pk, self.clerk)

    def featured(self, graduates):
        real = self.clock.real
        deniz, ege = graduates["TEST-P-0042"], graduates["TEST-P-0507"]
        self.clock.at(real - timedelta(days=9))
        self.contact(deniz, 42)
        self.address(deniz, "Ankara")
        app = services.submit(deniz, deniz.degrees.get(obs_degree_id="TEST-D-001"), "HOME", self.upload(3))
        self.clock.at(real - timedelta(days=8))
        services.decide(app.photos.get().pk, self.clerk, False, self.reasons[0], "Duvar gri görünüyor.")
        self.clock.at(real - timedelta(days=16))
        self.contact(ege, 507)
        self.address(ege, "İzmir")
        self.clock.at(real - timedelta(days=15))
        app = services.submit(ege, ege.degrees.get(), "HOME", self.upload(100))
        for days, action in (
            (13, lambda: services.decide(app.photos.get().pk, self.clerk, True)),
            (12, lambda: services.start_printing(app.pk, self.clerk)), (11, lambda: services.mark_printed(app.pk, self.clerk)),
            (10, lambda: shipping.dispatch(app.pk, self.clerk, tracking_no="TEST-0001")),
            (4, lambda: shipping.register_return(app.pk, self.clerk, "MOVED")),
        ):
            self.clock.at(real - timedelta(days=days))
            action()
        # Basımdaki iki kartın ilini boşaltarak adres kontrolü örneği oluşturur.
        self.clock.now = real
        from cards.models import CardApplication

        for row in CardApplication.objects.filter(status=Status.PRINTED).exclude(delivery_method="PICKUP")[:2]:
            graduate = Graduate.objects.get(pk=row.graduate_id)
            kind = "WORK" if row.delivery_method == "WORK" else "HOME"
            shipping.save_address(graduate, kind, province="", district="")
