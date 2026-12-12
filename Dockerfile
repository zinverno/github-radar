# Reviewed linux/amd64 manifests; update pins only with native/security acceptance.
FROM node:24.24.0-bookworm-slim@sha256:115c0283a4266dd3efe6c0cd3841738842d8fd66fb8b4fd2eebbaee2ff7d27b8 AS node
FROM ghcr.io/astral-sh/uv:0.13.6@sha256:af22a52f5eafef3d78e551599d405c02df61919d18028f0cea8eda93bc9986d0 AS uv
FROM python:3.12.16-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64 AS native
COPY deploy/install_docker_native.sh /tmp/install-native.sh
RUN bash /tmp/install-native.sh && rm /tmp/install-native.sh

FROM native AS build
COPY --from=node /usr/local/bin/node /usr/local/bin/node
COPY --from=node /usr/local/lib/node_modules/npm /usr/local/lib/node_modules/npm
RUN ln -s ../lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm
COPY --from=uv /uv /usr/local/bin/uv
ENV UV_PYTHON_DOWNLOADS=never
WORKDIR /app
COPY pyproject.toml uv.lock ./
COPY src/ src/
COPY deploy/build.sh deploy/build_frontend.py deploy/
COPY web/package.json web/package-lock.json web/index.html web/vite.config.ts web/tsconfig.json web/
COPY web/src/ web/src/
# No ARG or secret mounts: builds must run without application credentials.
RUN bash deploy/build.sh

FROM native AS runtime-files
COPY deploy/minimize_runtime.sh /tmp/minimize-runtime.sh
RUN bash /tmp/minimize-runtime.sh && rm /tmp/minimize-runtime.sh
WORKDIR /app
COPY --from=build /app/.venv .venv/
COPY --from=build /app/src src/
COPY --from=build /app/web/dist web/dist/
COPY tests/docker_runtime.py /checks/docker_runtime.py
RUN useradd --uid 10001 --user-group --no-create-home --shell /usr/sbin/nologin radar \
    && find / -xdev -type f -perm /6000 -exec chmod a-s {} +
# Materialize trimmed filesystem so purged packages are not in older layers.
FROM scratch AS runtime
COPY --from=runtime-files / /
ENV PATH=/app/.venv/bin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
    LANG=C.UTF-8 \
    TZ=UTC \
    PYTHONPATH=/app/src \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DEPLOYMENT_MODE=public
WORKDIR /app
USER 10001:10001
# Fail closed if native provenance is not VERIFIED in this image.
RUN .venv/bin/python -m github_radar.native
EXPOSE 10000
# Health is /api/v1/health; readiness is /api/v1/capabilities (distinct).
CMD ["/app/.venv/bin/python", "-m", "github_radar.public_server"]
