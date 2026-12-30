FROM ghcr.io/foundry-rs/foundry:v1.5.1 AS foundry
FROM python:3.12-slim-bookworm
COPY --from=foundry /usr/local/bin/anvil /usr/local/bin/anvil
WORKDIR /app
COPY gateway.py test_gateway.py ./
RUN python -m unittest -v test_gateway && anvil --version
USER 65532:65532
ENV PYTHONUNBUFFERED=1 PORT=8080
EXPOSE 8080
ENTRYPOINT ["python", "gateway.py"]
