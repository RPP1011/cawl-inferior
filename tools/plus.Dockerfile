FROM python@sha256:e7eb637a371cde6969075753238611dfda78dc9eeea4b5790708ebf4f1addee7
COPY site/ /usr/local/lib/python3.13/site-packages/
ENV HOME=/tmp OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 HF_HUB_OFFLINE=1 HF_DATASETS_OFFLINE=1
USER 65534:65534
WORKDIR /tmp
RUN python -IB -c 'from evalplus.evaluate import evaluate'
