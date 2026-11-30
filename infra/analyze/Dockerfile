# The any-stock search worker (src/analyze/job.py lambda_handler) as a Lambda container. The API Lambda invokes
# it for /analyze jobs and lazy spike weeks: the API image has no torch, and a Lambda freezes background threads
# once it has answered, so the job can't run inside the API. Build context = repo root:
#   docker buildx build --platform linux/arm64 --provenance=false -f infra/analyze/Dockerfile -t indicatorlab-analyze .
FROM public.ecr.aws/lambda/python:3.12

ENV PIP_NO_CACHE_DIR=1 \
    HF_HOME=/opt/hf

COPY requirements-analyze.txt ${LAMBDA_TASK_ROOT}/
RUN pip install --index-url https://download.pytorch.org/whl/cpu "torch>=2.4" \
 && pip install -r ${LAMBDA_TASK_ROOT}/requirements-analyze.txt

# FinBERT at the revision pinned in config.yaml, baked in so no run ever downloads the model.
COPY config.yaml ${LAMBDA_TASK_ROOT}/
RUN python -c "import yaml; from huggingface_hub import snapshot_download; \
s = yaml.safe_load(open('${LAMBDA_TASK_ROOT}/config.yaml'))['sentiment']; \
snapshot_download(s['model'], revision=str(s['revision']))"

# Lambda's code directory is read-only: logs, yfinance's cache and library scratch go to /tmp.
ENV HF_HUB_OFFLINE=1 \
    TRANSFORMERS_OFFLINE=1 \
    REDDIT_LOG_DIR=/tmp/logs \
    HOME=/tmp

COPY config/ ${LAMBDA_TASK_ROOT}/config/
COPY src/ ${LAMBDA_TASK_ROOT}/src/

CMD ["src.analyze.job.lambda_handler"]
