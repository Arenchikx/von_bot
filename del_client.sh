#!/bin/bash

if [ $# -eq 0 ]; then
    echo "Использование: $0 <имя_профиля1> [имя_профиля2 ...]"
    exit 1
fi

for PROFILE in "$@"; do
    echo "Удаляем профиль: $PROFILE"

    # Удаляем файлы
    rm -f /etc/openvpn/easy-rsa/pki/private/${PROFILE}.key
    rm -f /etc/openvpn/easy-rsa/pki/issued/${PROFILE}.crt
    rm -f /etc/openvpn/easy-rsa/pki/reqs/${PROFILE}.req
    rm -f /etc/openvpn/easy-rsa/pki/inline/${PROFILE}.inline

    # Удаляем строку из index.txt
    sed -i "/\/CN=${PROFILE}$/d" /etc/openvpn/easy-rsa/pki/index.txt

    echo "Профиль $PROFILE удалён."
done

echo "Готово!"
