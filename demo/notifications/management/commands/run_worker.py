import logging
import time

from django.core.management.base import BaseCommand
from django.db import close_old_connections

from notifications.worker import run_once

log = logging.getLogger("mezun.worker")


class Command(BaseCommand):
    help = "E-postaları, hatırlatmaları ve büyük dosyaları arka planda işler."

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true", help="Bir tur çalışıp çıkar.")
        parser.add_argument("--interval", type=float, default=5)

    def handle(self, *args, once, interval, **options):
        while True:
            close_old_connections()
            try:
                result = run_once()
                if any(result.values()):
                    log.info("İşlendi: %s", result)
            except Exception:
                log.exception("Worker turu tamamlanamadı")
                if once:
                    raise
            if once:
                return
            time.sleep(interval)
