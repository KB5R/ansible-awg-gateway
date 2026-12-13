"""Offline checks for the transport matrix. Pass the pinned Xray binary as argv[1]."""
import json
from pathlib import Path
import subprocess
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
    upgraded = registry('init', '--enable-xray')['state']
    assert all(upgraded[key] == value for key, value in original.items())
    assert not registry('init', '--enable-xray')['changed']
    request = ['--name', 'phone', '--transport', 'xray']
    state = registry('add', *request)['state']
    assert not registry('add', *request)['changed']
    assert registry('add', '--name', 'other')['state']['clients']['other']['address'] == '10.70.0.3'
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
    profile = directory / 'phone.url'
    profile.write_text(url)
    for expected in [True, False]:
        assert json.loads(subprocess.check_output([*STATE, 'export', '--conf', profile]))['changed'] == expected
    assert profile.read_text() == url
    assert profile.with_suffix('.png').read_bytes().startswith(b'\x89PNG')
    for node in ['jump', 'gateway']:
        for clients in [['awg'], ['xray'], ['awg', 'xray']]:
            for backbone in ['awg', 'xray']:
                variables.update(group_names=[node], client_transports=clients, backbone_transport=backbone)
                firewall = render('firewall', 'nftables.conf.j2', variables)
                assert ('udp dport 51820 accept' in firewall) == (node == 'jump' and 'awg' in clients)
                assert ('tcp dport 443 accept' in firewall) == (node == 'jump' and 'xray' in clients)
                assert ('tcp dport 8443 accept' in firewall) == (backbone == 'xray')
                assert ('udp dport 51821 accept' in firewall) == (backbone == 'awg')
                rules = firewall.replace('skuid "awg-xray"', 'skuid 0')
                subprocess.run(['unshare', '-Urnm', 'nft', '-f', '-'], input=rules, text=True, check=True)
                if backbone == 'awg' and (node == 'gateway' or 'xray' not in clients):
                    continue
                config = render('xray', 'config.json.j2', variables)
                if node == 'gateway':
                    assert 'inbounds' not in json.loads(config)
                    assert state['xray']['reverse']['private'] not in config
                path = directory / 'config.json'
                path.write_text(config)
                subprocess.run([XRAY, 'run', '-test', '-config', path], check=True, stdout=subprocess.DEVNULL)
    variables.update(group_names=['jump'], xray_registry=registry('revoke', '--name', 'phone')['state'])
    assert parsed.username not in render('xray', 'config.json.j2', variables)
    print('PASS: registry upgrade, repeat export, revocation, firewall and Xray matrix')


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as temporary:
        check(Path(temporary))
