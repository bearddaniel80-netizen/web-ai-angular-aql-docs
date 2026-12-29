# syntax=docker/dockerfile:1
FROM postgres:17 AS certs
WORKDIR /out
RUN openssl req -x509 -newkey rsa:2048 -nodes -days 825 \
      -subj /CN=postgres -addext "subjectAltName=DNS:postgres" \
      -keyout server.key -out server.crt \
 && printf 'local all all trust\nhostssl all all all scram-sha-256\n' > pg_hba.conf \
 && chmod 600 server.key && chmod 644 server.crt pg_hba.conf

FROM postgres:17
COPY --from=certs --chown=postgres:postgres /out/ /etc/pg-ssl/

# share the public certificate with FastAPI on every start, then run Postgres as usual
COPY --chmod=755 <<'EOF' /usr/local/bin/publish-ca.sh
#!/bin/sh
set -e
cp /etc/pg-ssl/server.crt /ca/server.crt
chmod 644 /ca/server.crt
exec docker-entrypoint.sh "$@"
EOF

ENTRYPOINT ["publish-ca.sh"]
CMD ["postgres", "-c", "ssl=on", \
     "-c", "ssl_cert_file=/etc/pg-ssl/server.crt", \
     "-c", "ssl_key_file=/etc/pg-ssl/server.key", \
     "-c", "hba_file=/etc/pg-ssl/pg_hba.conf"]