FROM python:3.15-slim
WORKDIR /opt/riq
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --create-home riq && mkdir /state && chown riq /state
COPY backend ./backend
COPY ResilienceIQ.html .
ENV RIQ_HOME=/state PYTHONDONTWRITEBYTECODE=1
USER riq
EXPOSE 8765
CMD ["python", "-m", "uvicorn", "backend.api:factory", "--factory", "--host", "0.0.0.0", "--port", "8765"]
