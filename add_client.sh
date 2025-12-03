#!/bin/bash
set -e

CLIENT="$1"

if [[ -z "$CLIENT" ]]; then
    echo "ERROR: no client name"
    exit 1
fi

# USER_ID — всё до первого "_"
USER_ID=$(echo "$CLIENT" | cut -d'_' -f1)

BASE_DIR="${VPN_DATA_DIR:-/data}"
USER_DIR="$BASE_DIR/clients/$USER_ID"

mkdir -p "$USER_DIR"

cd /etc/openvpn/easy-rsa || exit 1

# Проверяем, есть ли уже клиент с таким CN
if grep -q "/CN=${CLIENT}$" pki/index.txt; then
    echo "Client $CLIENT already exists"
    exit 1
fi

# Настройки EasyRSA для автоматического создания
export EASYRSA_BATCH=1
export EASYRSA_CERT_EXPIRE=3650

# Создаём клиентский сертификат
./easyrsa build-client-full "$CLIENT" nopass

# Формируем .ovpn файл
TEMPLATE="/etc/openvpn/client-template.txt"
OVPN="${USER_DIR}/${CLIENT}.ovpn"

cp "$TEMPLATE" "$OVPN"

{
    echo "<ca>"
    cat "pki/ca.crt"
    echo "</ca>"

    echo "<cert>"
    awk '/BEGIN/,/END CERTIFICATE/' "pki/issued/$CLIENT.crt"
    echo "</cert>"

    echo "<key>"
    cat "pki/private/$CLIENT.key"
    echo "</key>"

    if grep -qs "^tls-crypt" /etc/openvpn/server.conf; then
        echo "<tls-crypt>"
        cat /etc/openvpn/tls-crypt.key
        echo "</tls-crypt>"
    else
        echo "key-direction 1"
        echo "<tls-auth>"
        cat /etc/openvpn/tls-auth.key
        echo "</tls-auth>"
    fi
} >> "$OVPN"

echo "Client $CLIENT created successfully"
echo "Config: $OVPN"
EOF
