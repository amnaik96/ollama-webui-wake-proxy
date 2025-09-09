FROM python:3.11-slim

WORKDIR /app

# Install uv and deps
RUN pip install uv \
 && uv pip install --system flask wakeonlan requests

COPY wakecheck.py /app

CMD ["python", "wakecheck.py"]
