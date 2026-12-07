FROM python:3.12-slim-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends git ca-certificates make g++ curl wget && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY scripts/install-stockfish.sh scripts/
RUN bash scripts/install-stockfish.sh
ENV STOCKFISH_PATH=/app/vendor/stockfish/src/stockfish PYTHONUNBUFFERED=1 REQUIRE_STOCKFISH=1
COPY nemesis.py test_nemesis.py benchmark.py ./
RUN python -m unittest -v test_nemesis
ENTRYPOINT ["python","nemesis.py"]
