"""Offline checks for the transport matrix. Pass the pinned Xray binary as argv[1]."""
import json
from pathlib import Path
import subprocess
import shutil
import sys
import tempfile
from urllib.parse import parse_qs, urlsplit

from jinja2 import Environment, FileSystemLoader, StrictUndefined
import yaml

ROOT = Path(__file__).resolve().parents[1]
XRAY = Path(sys.argv[1]).resolve()
STATE = [sys.executable, str(ROOT / 'scripts/state.py')]


def render(role, source, variables):
    environment = Environment(
        loader=FileSystemLoader(ROOT / 'roles' / role / 'templates'),
        undefined=StrictUndefined, trim_blocks=True,
    )
    return environment.get_template(source).render(variables)


def check(directory):
    settings = {'client_subnet': '10.70.0.0/24', 'backbone_subnet': '10.71.0.0/30',
                'reserved': ['10.70.0.1', '10.70.0.254']}

    def registry(operation, *options):
        command = [*STATE, operation, '--state', str(directory / 'state.json'), *options]
        return json.loads(subprocess.check_output(command, input=json.dumps(settings).encode()))

    registry('init')
    original = registry('add', '--name', 'legacy')['state']
    # Simulate the registry format deployed before per-profile routing.
    del original['clients']['legacy']['backbone']
    (directory / 'state.json').write_text(json.dumps(original))
    upgraded = registry('init', '--enable-xray', '--legacy-backbone', 'xray')['state']
    original['clients']['legacy']['backbone'] = 'xray'
    assert all(upgraded[key] == value for key, value in original.items())
    assert not registry('init', '--enable-xray')['changed']
    request = ['--name', 'phone', '--transport', 'xray']
    state = registry('add', *request)['state']
    assert not registry('add', *request)['changed']
    assert registry('add', '--name', 'other')['state']['clients']['other']['address'] == '10.70.0.3'
    registry('add', '--name', 'second', '--transport', 'xray', '--backbone', 'xray')
    for name in ['phone', 'other']:
        before = registry('read')['state']['clients'][name]
        change = ['--name', name, '--backbone', 'xray']
        assert registry('route', *change)['changed']
        assert not registry('route', *change)['changed']
        after = registry('read')['state']['clients'][name]
        assert after == dict(before, backbone='xray')
        state = registry('route', '--name', name, '--backbone', 'awg')['state']
    routes = registry('routes')
    assert routes == {'awg': ['10.70.0.3'], 'xray': ['10.70.0.2']}
    variables = yaml.safe_load((ROOT / 'group_vars/all.yml').read_text())
    variables.update(awg_jump_public_ip='192.0.2.10', awg_gateway_public_ip='198.51.100.10',
                     awg_external_interface='eth0', xray_server_name='test.example',
                     xray_target_ip='192.0.2.1', xray_registry=state, users_registry=state,
                     client_name='phone')
    url = render('users', 'vless.url.j2', variables)
    parsed = urlsplit(url)
    assert parsed.scheme == 'vless' and parsed.username == state['clients']['phone']['id']
    query = parse_qs(parsed.query)
    assert query['pbk'] == [state['xray']['client']['public']]
    assert query['sid'] == [state['xray']['client']['short_id']]
    assert query['sni'] == ['test.example']
    variables['xray_tls_overrides'] = {
        'client': dict(xray_server_name='client.example', xray_target_ip='192.0.2.21'),
        'backbone': dict(xray_server_name='reverse.example', xray_target_ip='192.0.2.22'),
    }
    url = render('users', 'vless.url.j2', variables)
    assert parse_qs(urlsplit(url).query)['sni'] == ['client.example']
    profile = directory / 'phone.url'
    profile.write_text(url)
    for expected in [True, False]:
        assert json.loads(subprocess.check_output([*STATE, 'export', '--conf', profile]))['changed'] == expected
    assert profile.read_text() == url
    assert profile.with_suffix('.png').read_bytes().startswith(b'\x89PNG')
    if shutil.which('zbarimg'):
        payload = subprocess.check_output(['zbarimg', '--quiet', '--raw', profile.with_suffix('.png')],
                                          stderr=subprocess.DEVNULL)
        decoded = json.loads(payload)
        assert decoded['inbounds'][0]['listen'] == '127.0.0.1'
        outbound = decoded['outbounds'][0]
        dest = outbound['settings']['vnext'][0]
        assert (dest['address'], dest['port'], dest['users'][0]['id']) == (parsed.hostname, parsed.port, parsed.username)
        assert outbound['streamSettings']['realitySettings'] == {
            'serverName': 'client.example', 'fingerprint': 'firefox',
            'publicKey': query['pbk'][0], 'shortId': query['sid'][0],
        }
        subprocess.run([XRAY, 'run', '-test', '-format', 'json', '-config', 'stdin:'],
                       input=payload, check=True, stdout=subprocess.DEVNULL)
    for node in ['jump', 'gateway']:
        for clients in [['awg'], ['xray'], ['awg', 'xray']]:
            for channels in [['awg'], ['xray'], ['awg', 'xray']]:
                backbone = channels[0]
                variables.update(backbone_transports=channels, firewall_routes=routes)
                variables.update(group_names=[node], client_transports=clients, backbone_transport=backbone)
                firewall = render('firewall', 'nftables.conf.j2', variables)
                assert ('udp dport 51820 accept' in firewall) == (node == 'jump' and 'awg' in clients)
                assert ('tcp dport 443 accept' in firewall) == (node == 'jump' and 'xray' in clients)
                assert ('tcp dport 8443 accept' in firewall) == ('xray' in channels)
                assert ('udp dport 51821 accept' in firewall) == ('awg' in channels)
                assert ('ip daddr 192.0.2.21 tcp dport 443' in firewall) == (node == 'jump' and 'xray' in clients)
                assert ('ip daddr 192.0.2.22 tcp dport 443' in firewall) == (node == 'jump' and 'xray' in channels)
                assert 'ip daddr 192.0.2.1 tcp dport 443' not in firewall
                rules = firewall.replace('skuid "awg-xray"', 'skuid 0')
                subprocess.run(['unshare', '-Urnm', 'nft', '-f', '-'], input=rules, text=True, check=True)
                if 'xray' not in channels and (node == 'gateway' or 'xray' not in clients):
                    continue
                config = render('xray', 'config.json.j2', variables)
                assert 'api' not in json.loads(config)
                enabled = dict(variables, xray_user_activity=True)
                observed = render('xray', 'config.json.j2', enabled)
                probe = json.loads(observed)
                unit = render('xray', 'xray.service.j2', dict(enabled, xray_version='test'))
                if node == 'jump' and 'xray' in clients:
                    assert probe['api']['listen'] == '/run/awg-xray/activity.sock'
                    assert probe['api']['services'] == ['StatsService']
                    assert probe['policy']['levels']['0'] == {'statsUserOnline': True}
                    assert probe['log']['access'] == 'none'
                    assert 'RuntimeDirectoryMode=0700' in unit
                    subprocess.run([XRAY, 'run', '-test', '-format', 'json', '-config', 'stdin:'],
                                   input=observed.encode(), check=True, stdout=subprocess.DEVNULL)
                else:
                    assert observed == config
                    assert 'RuntimeDirectory=' not in unit
                if node == 'jump':
                    for entry in json.loads(config)['inbounds']:
                        if entry['tag'] not in ('devices', 'backbone'):
                            continue
                        reality = entry['streamSettings']['realitySettings']
                        device = entry['tag'] == 'devices'
                        assert reality['target'] == ('192.0.2.21:443' if device else '192.0.2.22:443')
                        assert reality['serverNames'] == ['client.example' if device else 'reverse.example']
                else:
                    register = next(o for o in json.loads(config)['outbounds'] if o['tag'] == 'register')
                    assert register['streamSettings']['realitySettings']['serverName'] == 'reverse.example'
                if node == 'jump' and len(channels) == 2 and 'xray' in clients:
                    rules = json.loads(config)['routing']['rules']
                    destinations = {user: rule['outboundTag'] for rule in rules for user in rule.get('user', [])}
                    assert destinations == {'phone': 'via-awg', 'second': 'via-xray'}
                    assert rules[-1]['outboundTag'] == 'deny'
                if node == 'gateway':
                    assert 'inbounds' not in json.loads(config)
                    assert state['xray']['reverse']['private'] not in config
                path = directory / 'config.json'
                path.write_text(config)
                subprocess.run([XRAY, 'run', '-test', '-config', path], check=True, stdout=subprocess.DEVNULL)
    variables.update(group_names=['jump'], xray_registry=registry('revoke', '--name', 'phone')['state'])
    assert parsed.username not in render('xray', 'config.json.j2', variables)
    registry('revoke', '--name', 'legacy')
    assert registry('routes')['xray'] == []
    print('PASS: registry upgrade, repeat export, revocation, firewall and Xray matrix')


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as temporary:
        check(Path(temporary))
