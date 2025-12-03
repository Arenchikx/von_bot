FROM debian:12-slim

ENV DEBIAN_FRONTEND=noninteractive

RUN apt-get update && apt-get install -y \
    openvpn \
    easy-rsa \
    python3 \
    python3-pip \
    iproute2 \
    iptables \
    && rm -rf /var/lib/apt/lists/*

RUN pip3 install --break-system-packages pyTelegramBotAPI

WORKDIR /root

# Скрипты и боты
COPY vpn_bot.py /root/vpn_bot.py
COPY vpn_admin_bot.py /root/vpn_admin_bot.py
COPY add_client.sh /root/add_client.sh
COPY del_client.sh /root/del_client.sh

# на всякий, но основной скрипт лежит в volume ./openvpn
COPY check_subscription.py /etc/openvpn/check_subscription.py

RUN chmod +x /root/add_client.sh /root/del_client.sh /etc/openvpn/check_subscription.py

# Папка для данных
RUN mkdir -p /data/clients /data/logs
ENV VPN_DATA_DIR=/data

EXPOSE 443/udp

# ВАЖНО: cd в /etc/openvpn, чтобы относительные пути ca.crt, crl.pem и т.п. работали
CMD bash -c "\
  cd /etc/openvpn && \
  openvpn --config server.conf & \
  cd /root && \
  python3 /root/vpn_bot.py & \
  python3 /root/vpn_admin_bot.py & \
  wait \
"
