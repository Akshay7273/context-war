FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PORT=8000
WORKDIR /srv
COPY pyproject.toml .
COPY app ./app
RUN python -m pip install --no-cache-dir . && useradd --create-home reviewer
USER reviewer
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=4s --start-period=6s --retries=3 CMD python -c "import os, urllib.request; urllib.request.urlopen('http://127.0.0.1:'+os.getenv('PORT','8000')+'/health',timeout=2).read()"
CMD ["sh","-c","exec python -m uvicorn app.main:app --host 0.0.0.0 --port \"$PORT\""]
