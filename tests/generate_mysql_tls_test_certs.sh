#!/usr/bin/env bash
set -euo pipefail

cert_dir="${1:?usage: generate_mysql_tls_test_certs.sh OUTPUT_DIR}"
mkdir -p "$cert_dir"

openssl req -x509 -newkey rsa:2048 -nodes \
  -keyout "$cert_dir/ca-key.pem" -out "$cert_dir/ca.pem" \
  -days 2 -sha256 -subj "/CN=Ephemeral Stock Site TLS Test CA" \
  -addext "basicConstraints=critical,CA:TRUE" \
  -addext "keyUsage=critical,keyCertSign,cRLSign"
openssl genrsa -out "$cert_dir/server-key.pem" 2048
openssl req -new -key "$cert_dir/server-key.pem" \
  -out "$cert_dir/server.csr" -subj "/CN=db"
cat > "$cert_dir/server-ext.cnf" <<'EOF'
basicConstraints=CA:FALSE
keyUsage=digitalSignature,keyEncipherment
extendedKeyUsage=serverAuth
subjectAltName=DNS:db
EOF
openssl x509 -req -in "$cert_dir/server.csr" \
  -CA "$cert_dir/ca.pem" -CAkey "$cert_dir/ca-key.pem" -CAcreateserial \
  -out "$cert_dir/server-cert.pem" -days 2 -sha256 \
  -extfile "$cert_dir/server-ext.cnf"
openssl req -x509 -newkey rsa:2048 -nodes \
  -keyout "$cert_dir/wrong-ca-key.pem" -out "$cert_dir/wrong-ca.pem" \
  -days 2 -sha256 -subj "/CN=Untrusted Stock Site Test CA" \
  -addext "basicConstraints=critical,CA:TRUE" \
  -addext "keyUsage=critical,keyCertSign,cRLSign"

# The ephemeral key is readable by the MySQL container's unprivileged account.
chmod 0644 "$cert_dir/server-key.pem"
