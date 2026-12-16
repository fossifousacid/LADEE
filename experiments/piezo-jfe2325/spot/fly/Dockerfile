# One image for both roles on Fly.io: the broker (the app's own Machine,
# see fly.toml) and the workers (Machines started by spot/fly/fleet.sh).
# Ubuntu 24.04 gives the same ngspice (42) the studies were developed on.
# Build context is the repository root:  docker build -f spot/fly/Dockerfile .
FROM ubuntu:24.04
RUN apt-get update \
 && apt-get install -y --no-install-recommends ngspice python3 python3-numpy ca-certificates tini \
 && rm -rf /var/lib/apt/lists/*
WORKDIR /pz
COPY circuit ./circuit
COPY models ./models
COPY sim ./sim
COPY spot ./spot
COPY v2 ./v2
COPY v3 ./v3
COPY v4 ./v4
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
ENTRYPOINT ["/usr/bin/tini", "--"]
# default role: broker. Workers override the command (fleet.sh).
CMD ["python3", "spot/fly/broker.py", "--port", "8080"]
