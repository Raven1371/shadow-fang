FROM python:3.12.11-slim

COPY build/wheelhouse /wheelhouse
RUN python -m pip install --no-cache-dir --no-index --find-links /wheelhouse shadow-fang==0.3.0.dev0 \
    && rm -rf /wheelhouse
RUN useradd --system --uid 65532 --home /var/lib/shadow-fang shadowfang \
    && mkdir -p /var/lib/shadow-fang/evidence \
    && chown -R shadowfang:shadowfang /var/lib/shadow-fang
USER 65532:65532
WORKDIR /var/lib/shadow-fang
EXPOSE 8080
CMD ["shadow-fang", "serve", "--host", "0.0.0.0", "--port", "8080"]
