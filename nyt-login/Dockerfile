FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
RUN pip install --no-cache-dir fastapi==0.115.6 uvicorn==0.34.0 httpx==0.28.1 cryptography==44.0.0
COPY app.py find_js.py buddy_js.py buddy_kan.py buddy_figur.py guide.html nulstil.py ./
COPY ikoner/ ./ikoner/
COPY buddy/ ./buddy/
COPY oensk/ ./oensk/
EXPOSE 8080
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8080", "--proxy-headers", "--forwarded-allow-ips", "*"]
