"""Check a TLS service and pin its IPv4 for nftables."""
import ipaddress
import json
import re
import socket
import ssl
import sys


def check_target(name, pinned=None, excluded=()):
    name = name.lower().removesuffix('.')
    if len(name) > 253 or not re.fullmatch(
        r'(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}', name, re.ASCII
    ):
        raise ValueError('Укажите DNS-имя сервиса без https://, порта и пути.')
    if pinned:
        addresses = [ipaddress.IPv4Address(pinned)]
    else:
        records = socket.getaddrinfo(name + '.', 443, socket.AF_INET, socket.SOCK_STREAM)
        addresses = sorted({ipaddress.IPv4Address(record[4][0]) for record in records})
    address = next((str(ip) for ip in addresses if ip.is_global and not ip.is_multicast), None)
    if not address or address in excluded:
        raise ValueError('Для TLS нужен отдельный публичный IPv4.')
    context = ssl.create_default_context()
    context.minimum_version = ssl.TLSVersion.TLSv1_3
    context.set_alpn_protocols(['h2'])
    with socket.create_connection((address, 443), timeout=8) as tcp:
        with context.wrap_socket(tcp, server_hostname=name) as tls:
            if tls.selected_alpn_protocol() != 'h2':
                raise ValueError('Сервис не согласовал HTTP/2.')
    return {'xray_server_name': name, 'xray_target_ip': address}


def check_active(config):
    active = config['active']
    overrides = config['overrides']
    if not isinstance(overrides, dict) or set(overrides) - {'client', 'backbone'}:
        raise ValueError('Недопустимые параметры xray_tls_overrides.')
    shared = config['shared']
    checked = {}
    for scope in active:
        target = overrides.get(scope, shared)
        if not isinstance(target, dict) or set(target) != {'xray_server_name', 'xray_target_ip'}:
            raise ValueError(f'Некорректные параметры TLS для {scope}.')
        name, ip = target['xray_server_name'], target['xray_target_ip']
        if not isinstance(name, str) or not isinstance(ip, str) or (scope in overrides and not ip):
            raise ValueError(f'Проверьте имя и IPv4 для {scope}.')
        if (name, ip) not in checked:
            checked[name, ip] = check_target(name, ip, config['excluded'])
    if any(scope not in overrides for scope in active) and not shared['xray_target_ip']:
        cache = checked[shared['xray_server_name'], '']
        if overrides:
            cache['xray_tls_overrides'] = overrides
        return cache
    return {}


def configure(name, settings, scope='both'):
    import yaml
    from .state import atomic_write

    if settings.exists():
        config = yaml.safe_load(settings.read_text()) or {}
        if not isinstance(config, dict):
            raise ValueError('Ожидается словарь настроек в local/transports.yml.')
        if {'xray_server_name', 'xray_target_ip', 'xray_tls_overrides'} & config.keys():
            raise ValueError('Для автоматической настройки уберите ручные параметры TLS из local/transports.yml.')
    target = check_target(name)
    settings.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = settings.with_name('tls.json')
    if scope != 'both':
        saved = json.loads(path.read_text()) if path.exists() else {}
        saved.setdefault('xray_tls_overrides', {})[scope] = target
        target = saved
    return atomic_write(path, (json.dumps(target, indent=2, sort_keys=True) + '\n').encode())


if __name__ == '__main__':
    # Executed via stdin on Jump with only the Python standard library.
    try:
        if sys.argv[1] == '--active':
            print(json.dumps(check_active(json.loads(sys.argv[2]))))
        else:
            print(json.dumps(check_target(sys.argv[1])))
    except (ValueError, OSError) as error:
        sys.exit(f'Ошибка проверки TLS на Jump: {error}. Проверьте DNS и доступность сервиса или задайте другой через ./gateway tls.')
