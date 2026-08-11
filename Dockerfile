FROM python:3.12.11-slim

COPY build/wheelhouse /wheelhouse
RUN python -m pip install --no-cache-dir --no-index --find-links /wheelhouse shadow-fang==0.3.0.dev0 \
    && rm -rf /wheelhouse
COPY alembic.ini /opt/shadow-fang/alembic.ini
COPY migrations /opt/shadow-fang/migrations
RUN useradd --system --uid 65532 --home /var/lib/shadow-fang shadowfang \
    && mkdir -p /var/lib/shadow-fang/evidence \
    && chown -R shadowfang:shadowfang /var/lib/shadow-fang \
    && chmod 0700 /var/lib/shadow-fang/evidence
USER 65532:65532
WORKDIR /opt/shadow-fang
EXPOSE 8080
CMD ["shadow-fang", "serve", "--host", "0.0.0.0", "--port", "8080"]
