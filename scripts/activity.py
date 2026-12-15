"""One local observation per credential. Never cache the runtime snapshot."""
from datetime import datetime
import hashlib
import os
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time

from .state import atomic_write


def summarize(clients, snapshot, previous, now):
    handshakes = {}
    for line in (snapshot['awg'] or '').splitlines():
        key, timestamp = line.split()
        handshakes[key] = int(timestamp)
    online = set(snapshot['xray'] or [])
    cache, rows = {}, []
    for name, profile in sorted(clients.items()):
        transport = profile.get('transport', 'awg')
        via = profile.get('backbone', snapshot['legacy'])
        if profile.get('revoked'):
            rows.append((name, transport, via, 'отозван'))
            continue
        identity = profile['public'] if transport == 'awg' else profile['id']
        key = hashlib.sha256(identity.encode()).hexdigest()
        seen = previous.get(key, 0)
        if transport not in snapshot['enabled'] or via not in snapshot['channels']:
            status = 'отключён'
        elif transport == 'xray' and not snapshot['track_xray']:
            status = 'учёт выключен'
        elif snapshot[transport] is None:
            status = 'нет связи со службой'
        else:
            status = ''
            if transport == 'awg':
                stamp = handshakes.get(identity, 0)
                if 0 < stamp <= now + 60:
                    seen = max(seen, stamp)
            else:
                token = hashlib.sha256(name.encode()).hexdigest()
                stamp = snapshot.get('recent', {}).get(token, 0)
                if type(stamp) is int and 0 < stamp <= now + 60:
                    seen = max(seen, stamp)
                if f'user>>>{name}>>>online' in online:
                    seen = max(seen, now)
        if seen:
            cache[key] = seen
            when = datetime.fromtimestamp(seen).strftime('%Y-%m-%d %H:%M:%S')
            status = f'{when} ({status})' if status else when
        rows.append((name, transport, via, status or 'нет данных'))
    return rows, cache


def snapshot_table(python, args, local):
    registry = local / 'state.json'
    if not registry.exists():
        raise ValueError('Не найден local/state.json. Проверьте локальный реестр.')
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp) / 'snapshot.json'
        result = subprocess.run(
            [python, '-m', 'ansible.cli.playbook', *args, '-e', json.dumps({'users_activity_output': str(path)})],
            env={**os.environ, 'ANSIBLE_PIPELINING': 'true'},
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60,
        )
        if result.returncode or not path.is_file():
            raise ValueError('Не удалось опросить Jump. Проверьте inventory и SSH. Локальный список доступен через ./gateway list.')
        try:
            snapshot = json.loads(path.read_text())
        except ValueError:
            raise ValueError('Jump вернул некорректный ответ.') from None
    cache = local / 'last-seen.json'
    try:
        clients = json.loads(registry.read_text())['clients']
        previous = json.loads(cache.read_text()) if cache.exists() else {}
        rows, latest = summarize(clients, snapshot, previous, int(time.time()))
        if latest or cache.exists():
            atomic_write(cache, (json.dumps(latest, sort_keys=True) + '\n').encode())
    except (OSError, ValueError, TypeError, KeyError, OverflowError):
        raise ValueError('Не удалось прочитать данные активности или обновить local/last-seen.json.') from None
    if not rows:
        return 'Нет зарегистрированных профилей.'
    table = [('Профиль', 'Вход', 'Канал', 'Последняя активность (местное время)'), *rows]
    widths = [max(map(len, column)) for column in zip(*table)]
    return '\n'.join('  '.join(value.ljust(width) for value, width in zip(row, widths)).rstrip()
                     for row in table)


def show_activity(python, args, local, watch=False):
    try:
        while True:
            started = time.monotonic()
            try:
                output = snapshot_table(python, args, local)
            except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
                message = str(exc) if isinstance(exc, ValueError) else 'Не удалось обновить список клиентов.'
                if not watch:
                    return message
                output = message
            if watch and sys.stdout.isatty():
                print('\033[2J\033[H', end='')
            print(output, flush=True)
            if not watch:
                return 0
            time.sleep(max(1, 60 - (time.monotonic() - started)))
    except KeyboardInterrupt:
        return 130
