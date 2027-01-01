FROM python@sha256:e7eb637a371cde6969075753238611dfda78dc9eeea4b5790708ebf4f1addee7
COPY numpy-2.2.6-*.whl /tmp/
RUN python -Im pip install --no-index --no-cache-dir --no-deps /tmp/*.whl
ENV OPENBLAS_NUM_THREADS=1
USER 65534:65534
