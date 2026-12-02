# WeasyPrint as a tiny local HTTP service, for machines where Pango is not installed (Windows dev).
# Production renders in-process: the backend image installs Pango itself.
FROM python:3.11-slim
RUN apt-get update \
    && apt-get install -y --no-install-recommends libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz-subset0 fonts-dejavu-core fonts-liberation \
    && rm -rf /var/lib/apt/lists/* \n    && pip install --no-cache-dir "weasyprint>=66"
COPY server.py /server.py
RUN useradd --create-home app
USER app
EXPOSE 8090
CMD ["python", "/server.py"]
