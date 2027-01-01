FROM python:3.10-slim-bookworm
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PIP_NO_CACHE_DIR=1
COPY requirements.txt /tmp/requirements.txt
# Allow slow package transfers and retry interrupted wheels during the build.
RUN export PIP_DEFAULT_TIMEOUT=180 PIP_RETRIES=5 PIP_DISABLE_PIP_VERSION_CHECK=1 \
 && python -m pip install --no-cache-dir --upgrade pip==26.3 \
 && export PIP_RESUME_RETRIES=5 \
 && python -m pip install --index-url https://download.pytorch.org/whl/cpu --no-deps torch==2.7.0+cpu \
 && python -m pip install -r /tmp/requirements.txt && pip check \
 && python -c "import torch, sentence_transformers; assert torch.version.cuda is None"
RUN useradd -m -u 10001 ft17 && mkdir -p /home/ft17/.local/share/ft17-pilot \
 && touch /home/ft17/.local/share/ft17-pilot/.initialised \
 && chown -R ft17:ft17 /home/ft17/.local
ENV HOME=/home/ft17 HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 LANGSMITH_TRACING=false
WORKDIR /srv/backend
COPY src/ /srv/
COPY start.py /srv/backend/start.py
COPY --chown=ft17:ft17 model-cache/ /home/ft17/.cache/huggingface/hub/
USER ft17
RUN python -c "import engineering.api; from providers.local_embeddings import LocalEmbeddings; LocalEmbeddings(offline=True).encode(['check'])"
CMD ["python", "start.py"]
