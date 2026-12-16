"""Exercise the CLI and real Ansible dispatch with temporary inventory and stub services."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def exercise(work):
    for directory in ('playbooks', 'group_vars', 'roles', 'scripts'):
        shutil.copytree(ROOT / directory, work / directory, ignore=shutil.ignore_patterns('__pycache__'))
    for filename in ('ansible.cfg', 'gateway'):
        shutil.copy(ROOT / filename, work)
    (work / '.venv').symlink_to(ROOT / '.venv', target_is_directory=True)
    (work / 'inventory.ini').write_text(
        '[jump]\nj ansible_host=192.0.2.1\n[gateway]\ng ansible_host=192.0.2.2\n'
        '[all:vars]\nansible_connection=local\nansible_become=false\nawg_external_interface=lo\n')
    local = work / 'local'
    local.mkdir()
    settings = local / 'transports.yml'
    settings.write_text('client_transports: [awg, xray]\nbackbone_transports: [awg, xray]\n'
                        'xray_target_ip: 192.0.2.10\n')

    def task(role, name):
        return work / 'roles' / role / 'tasks' / (name + '.yml')

    def stub(role, name):
        task(role, name).write_text(
            '---\n- name: Record dispatch\n  ansible.builtin.debug:\n'
            '    msg: "probe/' + role + '/' + name + '/{{ inventory_hostname }}"\n')

    for role, files in {
        'prepare': ['resolve_tls', 'ssh'],
        'network': ['main'],
        'transports': ['cleanup'],
        'firewall': ['rules'],
        'awg': ['install', 'configure'],
        'xray': ['main', 'configure_service', 'configure'],
    }.items():
        for name in files:
            stub(role, name)
    # Keep the actual client role, including the conditional firewall dependency.
    clients = task('awg', 'clients')
    prefix = clients.read_text().split('- name: Обновить конфигурацию клиентов')[0]
    stub('awg', 'clients')
    clients.write_text(prefix + clients.read_text()[4:])
    for role, executable in [('awg', '/usr/bin/awg-quick'), ('xray', '/usr/local/lib/awg-xray/{{ xray_version }}/xray')]:
        path = task(role, 'apply')
        path.write_text(path.read_text().replace(executable, '/bin/true'))
    verify = task('firewall', 'verify')
    verify.write_text(verify.read_text().replace('/etc/nftables.conf', str(work / 'rules-{{ inventory_hostname }}')))
    task('firewall', 'main').write_text('''---
- name: Render firewall fixture
  ansible.builtin.template:
    src: nftables.conf.j2
    dest: "{{ playbook_dir }}/../rules-{{ inventory_hostname }}"
    mode: "0600"
  vars:
    firewall_routes: {awg: [], xray: []}
''')

    def check(command, *expected, failure=False):
        result = subprocess.run(
            ['./gateway', *command.split()], cwd=work, text=True, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, timeout=90,
            env={**os.environ, 'ANSIBLE_CONFIG': str(work / 'ansible.cfg'),
                 'ANSIBLE_ROLES_PATH': str(work / 'roles'), 'ANSIBLE_NOCOLOR': '1'})
        actual = re.findall(r'"probe/([^"]+)"', result.stdout)
        if (result.returncode != 0) != failure or sorted(actual) != sorted(expected):
            raise AssertionError((command, actual, expected, result.stdout[-2400:]))
        assert not (local / '.lock').exists()
        print('PASS', command, actual, flush=True)

    check('install', 'prepare/resolve_tls/j', *[f'{step}/{node}' for node in ('j', 'g') for step in
          ('prepare/ssh', 'network/main', 'transports/cleanup', 'awg/install', 'awg/configure', 'xray/main')])
    original = (local / 'state.json').read_bytes()
    check('apply xray', 'xray/configure_service/j', 'xray/configure_service/g')
    check('apply awg', 'awg/configure/j', 'awg/configure/g')
    assert original == (local / 'state.json').read_bytes()
    check('add phone --transport xray', 'xray/configure/j')
    check('add phone --transport xray', 'xray/configure/j')
    check('route phone --backbone awg', 'xray/configure/j')
    check('export phone')
    check('remove phone', 'xray/configure/j')
    check('remove phone')
    check('add old --client-transport awg --backbone xray', 'firewall/rules/j', 'awg/clients/j')
    check('route old --backbone awg', 'firewall/rules/j', 'awg/clients/j')
    check('remove old', 'firewall/rules/j', 'awg/clients/j')
    assert not json.loads((local / 'state.json').read_text())['clients']
    (work / 'rules-j').write_text('drift')
    check('apply xray', failure=True)
    settings.write_text('client_transports: [xray]\nbackbone_transports: [awg]\nxray_target_ip: 192.0.2.10\n')
    check('install', 'prepare/resolve_tls/j', 'xray/main/j', *[f'{step}/{node}' for node in ('j', 'g') for step in
          ('prepare/ssh', 'network/main', 'transports/cleanup', 'awg/install', 'awg/configure')])
    check('apply xray', 'xray/configure_service/j')


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as directory:
        exercise(Path(directory))
