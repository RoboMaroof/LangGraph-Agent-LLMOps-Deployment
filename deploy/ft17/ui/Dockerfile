FROM python:3.10-slim-bookworm
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
# Allow slow package transfers and retry interrupted wheels during the build.
RUN export PIP_DEFAULT_TIMEOUT=180 PIP_RETRIES=5 PIP_DISABLE_PIP_VERSION_CHECK=1 \
 && python -m pip install --no-cache-dir --upgrade pip==26.3 \
 && export PIP_RESUME_RETRIES=5 \
 && python -m pip install --no-cache-dir streamlit==1.45.1 requests==2.32.5 && pip check && useradd -m -u 10001 ft17
WORKDIR /srv
COPY src/engineering.py src/assistant_view.py ./
USER ft17
CMD ["python", "-m", "streamlit", "run", "engineering.py", "--server.address", "127.0.0.1", "--server.port", "8501", "--server.headless", "true", "--browser.gatherUsageStats", "false"]
