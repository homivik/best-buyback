# Microsoft's Playwright image ships Python plus a Chromium that matches this Playwright version.
FROM mcr.microsoft.com/playwright/python:v1.60.0-noble

WORKDIR /app
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
COPY requirements.txt .
RUN pip install -r requirements.txt playwright==1.60.0

COPY app ./app
COPY static ./static

# Render sets PORT; default for local `docker run -p 8790:8790`.
ENV PORT=8790
EXPOSE 8790
CMD ["sh", "-c", "exec uvicorn app.server:app --host 0.0.0.0 --port ${PORT} --proxy-headers --forwarded-allow-ips='*'"]
