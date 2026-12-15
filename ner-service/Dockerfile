FROM python:3.13-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app.py .

# Run as an unprivileged user (port 8500 needs no root rights).
RUN useradd --system --no-create-home --shell /usr/sbin/nologin app
USER app

EXPOSE 8500

CMD ["python", "app.py"]
