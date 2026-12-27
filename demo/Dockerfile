FROM python:3.13-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 VAR_DIR=/var/mezun
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN useradd --system --uid 10001 mezun && mkdir -p /var/mezun \
 && DEBUG=0 TEST_PROVIDERS=1 SECRET_KEY=derleme python manage.py collectstatic --noinput \
 && chown -R mezun /var/mezun
USER mezun
EXPOSE 8000
CMD ["waitress-serve", "--listen=0.0.0.0:8000", "config.wsgi:application"]
