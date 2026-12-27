"""Uygulamayı ve arka plan sürecini tek pencerede çalıştırır. baslat.bat bu dosyayı çağırır."""
import argparse
import importlib.util
import os
import shutil
import socket
import subprocess
import sys
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MODULES = ["django", "openpyxl", "PIL", "whitenoise", "waitress", "psycopg"]


def manage(*args):
    subprocess.run([sys.executable, "manage.py", *args], cwd=ROOT, check=True)


def port_in_use(port):
    with socket.socket() as s:
        return s.connect_ex(("127.0.0.1", port)) == 0


def reset():
    print("Yerel demo veritabanı ve yüklenen fotoğraflar silinip yeniden kurulacak.")
    if input("Devam etmek için E yazın: ").strip().lower() != "e":
        return False
    for path in (ROOT / "var").glob("mezun.sqlite3*"):
        path.unlink()
    shutil.rmtree(ROOT / "var" / "dosyalar", ignore_errors=True)
    return True


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--sifirla", action="store_true", help="Demo verisini baştan kurar.")
    parser.add_argument("--tarayici-acma", action="store_true")
    parser.add_argument("--port", type=int, default=8000)
    options = parser.parse_args()
    os.environ["PYTHONUTF8"] = "1"
    os.environ.setdefault("SITE_URL", f"http://localhost:{options.port}")
    if port_in_use(options.port):
        sys.exit(f"{options.port} numaralı bağlantı noktası kullanımda. Uygulama zaten açıksa önce onu kapatın.")
    if any(importlib.util.find_spec(m) is None for m in MODULES):
        print("Gerekli paketler kuruluyor...")
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-r", "requirements.txt"], cwd=ROOT, check=True)
    if options.sifirla and not reset():
        return
    manage("migrate", "-v", "0")
    manage("seed_demo")
    if options.sifirla:
        return
    worker = subprocess.Popen([sys.executable, "manage.py", "run_worker"], cwd=ROOT)
    try:
        print(f"\nUygulama: http://localhost:{options.port}\nKapatmak için Ctrl+C tuşlarına basın veya pencereyi kapatın.\n")
        if not options.tarayici_acma:
            webbrowser.open(f"http://localhost:{options.port}")
        sys.path.insert(0, str(ROOT))
        os.chdir(ROOT)
        from waitress import serve

        from config.wsgi import application

        serve(application, listen=f"127.0.0.1:{options.port}")
    finally:
        worker.terminate()


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, subprocess.CalledProcessError) as exc:
        sys.exit("Kurulum tamamlanamadı. Yukarıdaki iletiyi kontrol edin." if exc.args else 0)
