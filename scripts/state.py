#!/usr/bin/env python3
"""Atomic local AWG registry and Qt-compatible profile export.

Keys never appear in argv. The calling role holds the deployment lock while
applying the returned state to the server. Requires cryptography and qrcode.
"""
import argparse
import base64
import ipaddress
import json
import os
from pathlib import Path
import re
import secrets
import struct
import tempfile
import uuid
import zlib
from urllib.parse import parse_qsl, urlsplit

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey


def keypair():
    key = X25519PrivateKey.generate()
    private = key.private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw,
                                serialization.NoEncryption())
    public = key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return {'private': base64.b64encode(private).decode(), 'public': base64.b64encode(public).decode()}


def atomic_write(path, data):
    path = Path(path)
    if path.exists() and path.read_bytes() == data:
        os.chmod(path, 0o600)
        return False
    fd, temporary = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        return True
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def amnezia_url(config):
    raw = config.encode('utf-8')
    packed = struct.pack('>I', len(raw)) + zlib.compress(raw, 8)
    return 'vpn://' + base64.urlsafe_b64encode(packed).decode().rstrip('=')


def xray_qr_payload(uri):
    """Amnezia's QR reader recognizes Xray JSON before it tries text-key import."""
    endpoint = urlsplit(uri.strip())
    options = dict(parse_qsl(endpoint.query, strict_parsing=True))
    if (endpoint.scheme != 'vless' or not endpoint.hostname or not endpoint.port
            or not endpoint.username or options.get('type') != 'tcp'
            or options.get('security') != 'reality'):
        raise ValueError('Expected a VLESS TCP REALITY profile')
    user = {'id': str(uuid.UUID(endpoint.username)), 'encryption': options['encryption'],
            'flow': options['flow']}
    destination = {'address': endpoint.hostname, 'port': endpoint.port, 'users': [user]}
    reality = {'serverName': options['sni'], 'fingerprint': options['fp'],
               'publicKey': options['pbk'], 'shortId': options['sid']}
    config = {
        'inbounds': [{'listen': '127.0.0.1', 'port': 10808, 'protocol': 'socks',
                      'settings': {'udp': True}}],
        'outbounds': [{'protocol': 'vless', 'settings': {'vnext': [destination]},
                       'streamSettings': {'network': 'tcp', 'security': 'reality',
                                          'realitySettings': reality}}],
    }
    return json.dumps(config, separators=(',', ':'))


def reality_identity():
    keys = keypair()
    return {
        **{field: value.translate(str.maketrans('+/', '-_')).rstrip('=')
           for field, value in keys.items()},
        'short_id': secrets.token_hex(8),
    }


def allocate(state, name, transport=None, backbone=None):
    if not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9_-]{0,47}', name):
        raise ValueError('Client name must use 1-48 letters, digits, hyphens or underscores')
    if name in state['clients']:
        if state['clients'][name].get('revoked', False):
            raise ValueError('Client revocation is pending; finish client_remove first')
        if transport and state['clients'][name].get('transport', 'awg') != transport:
            raise ValueError('This name already belongs to another transport')
        if backbone and state['clients'][name].get('backbone') != backbone:
            raise ValueError('Use route to change the backbone of an existing profile')
        return False
    if transport == 'xray':
        if 'xray' not in state:
            raise ValueError('Install Xray before adding clients')
        state['clients'][name] = {'transport': 'xray', 'id': str(uuid.uuid4()), 'backbone': backbone or 'awg'}
        return True
    network = ipaddress.ip_network(state['client_subnet'])
    occupied = {c['address'] for c in state['clients'].values() if 'address' in c}
    occupied.update(state['reserved'])
    for address in network.hosts():
        if str(address) not in occupied:
            state['clients'][name] = dict(keypair(), address=str(address), backbone=backbone or 'awg')
            return True
    raise ValueError('Client address pool exhausted')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('operation', choices=['init', 'read', 'add', 'revoke', 'remove', 'route', 'routes', 'export'])
    parser.add_argument('--state')
    parser.add_argument('--name')
    parser.add_argument('--conf')
    parser.add_argument('--transport', choices=['awg', 'xray'])
    parser.add_argument('--backbone', choices=['awg', 'xray'])
    parser.add_argument('--legacy-backbone', choices=['awg', 'xray'], default='awg')
    parser.add_argument('--enable-xray', action='store_true')
    args = parser.parse_args()
    if args.operation == 'export':
        import qrcode
        path = Path(args.conf)
        config = path.read_text()
        is_xray = path.suffix == '.url'
        changed = False
        # Native .conf QR is accepted by the standalone AWG apps.
        import io
        if is_xray:
            image = qrcode.make(xray_qr_payload(config), error_correction=qrcode.constants.ERROR_CORRECT_L)
        else:
            image = qrcode.make(config)
        output = io.BytesIO()
        image.save(output, format='PNG')
        if not is_xray:
            changed = atomic_write(path.with_suffix('.url'), (amnezia_url(config) + '\n').encode())
        changed = atomic_write(path.with_suffix('.png'), output.getvalue()) or changed
        print(json.dumps({'changed': changed}))
        return
    path = Path(args.state)
    if args.operation == 'routes':
        routes = {'awg': [], 'xray': []}
        if path.exists():
            for client in json.loads(path.read_text())['clients'].values():
                if client.get('revoked') or client.get('transport', 'awg') != 'awg':
                    continue
                address = str(ipaddress.IPv4Address(client['address']))
                routes[client.get('backbone', args.legacy_backbone)].append(address)
        print(json.dumps(routes))
        return
    changed = False
    if args.operation == 'init':
        import sys
        settings = json.load(sys.stdin)
        client_net = ipaddress.ip_network(settings['client_subnet'])
        backbone_net = ipaddress.ip_network(settings['backbone_subnet'])
        if client_net.version != 4 or backbone_net.version != 4 or client_net.overlaps(backbone_net):
            raise ValueError('Expected disjoint IPv4 networks')
        if any(ipaddress.ip_address(a) not in client_net for a in settings['reserved']):
            raise ValueError('Reserved client addresses must belong to client subnet')
        if path.exists():
            state = json.loads(path.read_text())
            for field in ('client_subnet', 'backbone_subnet', 'reserved'):
                if state[field] != settings[field]:
                    raise ValueError('Address plan changed; migrate existing state explicitly')
        else:
            state = dict(settings, version=1, clients={}, nodes={
                'jump': {'client': keypair(), 'backbone': keypair()},
                'gateway': {'backbone': keypair()}},
                headers={'client': keypair()['private'], 'backbone': keypair()['private']})
            changed = True
    else:
        state = json.loads(path.read_text())
    if args.operation == 'init' and args.enable_xray and 'xray' not in state:
        state['xray'] = {
            'client': reality_identity(),
            'reverse': reality_identity(),
            'reverse_id': str(uuid.uuid4()),
        }
        changed = True
    if args.operation in ('init', 'add', 'route', 'revoke'):
        for client in state['clients'].values():
            if 'backbone' not in client:
                client['backbone'] = args.legacy_backbone
                changed = True
    if args.operation == 'add':
        changed = allocate(state, args.name, args.transport, args.backbone) or changed
    elif args.operation == 'route':
        client = state['clients'].get(args.name)
        if not client or client.get('revoked') or not args.backbone:
            raise ValueError('Route requires an active profile and a backbone')
        if client['backbone'] != args.backbone:
            client['backbone'] = args.backbone
            changed = True
    elif args.operation == 'revoke':
        client = state['clients'].get(args.name)
        if client is not None and not client.get('revoked', False):
            client['revoked'] = True
            changed = True
    elif args.operation == 'remove':
        changed = state['clients'].pop(args.name, None) is not None
    if changed:
        atomic_write(path, (json.dumps(state, indent=2) + '\n').encode())
    print(json.dumps({'changed': changed, 'state': state}))


if __name__ == '__main__':
    main()
