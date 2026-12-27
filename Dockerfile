FROM python:3.12-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 OPENBLAS_NUM_THREADS=1 \
    TRACE_ENCODER=/opt/minilm HOME=/tmp
WORKDIR /app
COPY requirements.txt .
RUN python -m pip install --no-cache-dir -r requirements.txt && python -m pip check
COPY tracepilot/__init__.py tracepilot/encoder.py tracepilot/privacy.py tracepilot/
RUN python -c "from tracepilot.encoder import download; download()"
COPY tracepilot/ tracepilot/
COPY examples/ examples/
COPY benchmarks/ benchmarks/
USER 10001:10001
EXPOSE 8062
CMD ["python", "-m", "tracepilot", "serve", "--host", "0.0.0.0"]
