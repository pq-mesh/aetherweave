# Stage 1: Compile & test production-grade Rust native cryptographic core
FROM rust:1.83-slim AS rust-builder
WORKDIR /build/rust_core
COPY rust_core/Cargo.toml ./Cargo.toml
COPY rust_core/src ./src
RUN cargo test --release && cargo build --release

# Stage 2: Minimal Python runtime with native Rust C-ABI shared library
FROM python:3.12-slim
WORKDIR /app
COPY . /app
COPY --from=rust-builder /build/rust_core/target/release/libaetherweave_core.so /app/rust_core/target/release/libaetherweave_core.so

EXPOSE 19001 19002 19003 19004 19005 18888

CMD ["python", "aetherweave_mcp.py"]
