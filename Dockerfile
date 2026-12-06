FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
ENV YARNCONE_DB=/data/yarncone.db
RUN mkdir -p /data
EXPOSE 13611
CMD ["uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "13611"]
