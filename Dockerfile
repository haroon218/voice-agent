FROM python:3.13-slim-bookworm AS build
RUN apt-get update && apt-get install -y --no-install-recommends git cmake g++ make ca-certificates
WORKDIR /app
COPY scripts/build_native.sh scripts/
COPY patches patches
RUN scripts/build_native.sh

FROM python:3.13-slim-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends curl libgomp1 && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
COPY --from=build /app/bin bin
COPY --from=build /app/lib lib
VOLUME ["/app/models", "/app/data"]
CMD ["sh", "-c", "scripts/llm.sh & until curl -sf localhost:8090/health; do sleep 1; done; exec python -m voiceagent.server"]
