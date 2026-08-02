FROM python:3.12.11-slim
WORKDIR /app
COPY . /app
RUN python -m pip install --no-cache-dir --requirement requirements.lock
RUN useradd --system --home /var/lib/shadow-fang shadowfang && mkdir -p /var/lib/shadow-fang/evidence && chown -R shadowfang:shadowfang /var/lib/shadow-fang
USER shadowfang
EXPOSE 8080
CMD ["shadow-fang", "serve", "--host", "0.0.0.0", "--port", "8080"]
