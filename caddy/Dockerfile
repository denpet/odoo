# Caddy serving the self-signed edenCA certificates from /certs (~/certs on the host).
# certs.sh creates/renews them on start and daily; see entrypoint.sh.
FROM caddy:2.10
RUN apk add --no-cache openssl
COPY --chmod=755 certs.sh entrypoint.sh /usr/local/bin/
ENTRYPOINT ["entrypoint.sh"]
CMD ["caddy", "run", "--config", "/etc/caddy/Caddyfile", "--adapter", "caddyfile"]
