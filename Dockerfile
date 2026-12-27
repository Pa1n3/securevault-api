FROM python:3.13-slim

WORKDIR /srv

# Installed before copying the code, so code changes do not reinstall everything
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app

# Run as a normal user, so a flaw in the app does not give root in the container
RUN useradd --system vault && mkdir uploads && chown vault uploads
USER vault

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
