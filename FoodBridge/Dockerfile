FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app.py serve.py schema.sql ./
COPY frontend/ ./frontend/
USER 10001
EXPOSE 18092
CMD ["python","serve.py"]
