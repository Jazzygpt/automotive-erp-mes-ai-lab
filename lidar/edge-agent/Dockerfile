# Build the Rust agent, then add it to the step 1 image (zebline-lidar)
FROM rust:1-slim-bookworm AS build
WORKDIR /src
COPY Cargo.toml Cargo.lock ./
COPY src ./src
RUN cargo test --release --locked && cargo build --release --locked

FROM zebline-lidar
RUN apt-get update \
 && apt-get install -y --no-install-recommends mosquitto python3-paho-mqtt \
 && rm -rf /var/lib/apt/lists/*
COPY --from=build /src/target/release/edge-agent /usr/local/bin/
COPY pretend_mes.py delivery_test.py /opt/edge/
WORKDIR /tmp
ENTRYPOINT ["python3", "/opt/edge/delivery_test.py"]
