# Checker image for study-001 phase 2. Network is used only at build time; runs use --network none.
FROM python@sha256:a0f57064cbdcd6285fa45f51237ab0b35ea8ebaed06a1f5973e89e19dfb86704
RUN pip install --no-cache-dir ruff==0.17.5 mypy==2.4.1 pylint==4.1.4 \
 && pip freeze > /opt/checker-freeze.txt \
 && useradd -m -u 10001 runner \
 && printf '[MAIN]\n' > /opt/empty-pylintrc
USER runner
WORKDIR /work
