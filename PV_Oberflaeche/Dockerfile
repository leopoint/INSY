FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
ENV PV_DB=/app/daten/pv.db
EXPOSE 8000
CMD ["python", "start.py"]
