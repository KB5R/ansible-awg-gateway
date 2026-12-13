"""Check one operator-selected TLS service and pin its IPv4 for nftables."""
import ipaddress
import json
import re
import socket
import ssl

from .state import atomic_write


def check_target(name):
    name = name.lower().removesuffix('.')
    if len(name) > 253 or not re.fullmatch(
        r'(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}', name, re.ASCII
    ):
        raise ValueError('Укажите DNS-имя сервиса без https://, порта и пути.')
    records = socket.getaddrinfo(name + '.', 443, socket.AF_INET, socket.SOCK_STREAM)
    addresses = sorted({ipaddress.IPv4Address(record[4][0]) for record in records})
    address = next((str(ip) for ip in addresses if ip.is_global and not ip.is_multicast), None)
    if not address:
        raise ValueError('У сервиса нет публичного IPv4.')
    context = ssl.create_default_context()
    context.minimum_version = ssl.TLSVersion.TLSv1_3
    context.set_alpn_protocols(['h2'])
    with socket.create_connection((address, 443), timeout=8) as tcp:
        with context.wrap_socket(tcp, server_hostname=name) as tls:
            if tls.selected_alpn_protocol() != 'h2':
                raise ValueError('Сервис не согласовал HTTP/2.')
    return {'xray_server_name': name, 'xray_target_ip': address}


def configure(name, settings):
    import yaml

    if settings.exists():
        config = yaml.safe_load(settings.read_text()) or {}
        if not isinstance(config, dict):
            raise ValueError('Ожидается словарь настроек в local/transports.yml.')
        if {'xray_server_name', 'xray_target_ip'} & config.keys():
            raise ValueError('Для автоматической настройки уберите оба ручных параметра TLS из local/transports.yml.')
    target = check_target(name)
    settings.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = settings.with_name('tls.json')
    return atomic_write(path, (json.dumps(target, indent=2) + '\n').encode())
