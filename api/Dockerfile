FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY api.py shield.py AI_REPORT.json start.py setup_demo.py startup_check.py siwe_auth.py ./
COPY lab/ ./lab/
COPY public/ ./public/
USER 10001:10001
ENV SKAY_CONFIG=/app/config/config.json PYTHONDONTWRITEBYTECODE=1 SKAY_DOCS=0 SKAY_LAB_UI=0
EXPOSE 8000
CMD ["python","start.py"]
