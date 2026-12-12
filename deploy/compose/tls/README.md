Disposable local TLS for Compose rehearsal only.

Generate (do not commit server.key):
  openssl req -x509 -newkey rsa:2048 -nodes -keyout server.key -out server.crt \
    -days 365 -subj "/CN=db" -addext "subjectAltName=DNS:db,IP:127.0.0.1"
  cp server.crt root.crt
  chmod 644 server.key   # postgres container entrypoint chowns to postgres

Never reuse in production.
