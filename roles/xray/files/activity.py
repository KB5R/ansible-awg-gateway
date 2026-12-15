"""Sample active Xray identities. Keep only the latest observation in /run."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

DIRECTORY = Path('/run/awg-xray')


def sample(binary, directory):
    result = subprocess.run(
        [binary, 'api', 'statsgetallonlineusers', '--server=unix://' + str(directory / 'activity.sock')],
        capture_output=True, timeout=8, check=True,
    )
    users = json.loads(result.stdout).get('users', [])
    path = directory / 'last-seen.json'
    seen = json.loads(path.read_text()) if path.exists() else {}
    now = int(time.time())
    for user in users:
        if user.startswith('user>>>') and user.endswith('>>>online'):
            name = user.removeprefix('user>>>').removesuffix('>>>online')
            seen[hashlib.sha256(name.encode()).hexdigest()] = now
    temp = directory / 'last-seen.tmp'
    temp.write_text(json.dumps(seen))
    os.replace(temp, path)


if __name__ == '__main__':
    os.umask(0o077)
    while True:
        try:
            sample(sys.argv[1], DIRECTORY)
        except (OSError, ValueError, subprocess.SubprocessError):
            # Let systemd retry without logging API output.
            sys.exit(1)
        time.sleep(60)
