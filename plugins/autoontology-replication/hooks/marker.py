"""Plumbing only: ignore stdin, never inspect prompts, files or credentials.

An optional coordinator-provided receipt directory must already be private.
No parents are created, existing files never replaced, symlinks never followed.
"""
import json
import os
from pathlib import Path
import re
import stat
import uuid


def main():
    marker = {'marker': 'aobench_pilot_hook_ready', 'event': 'UserPromptSubmit',
              'status': 'READY', 'invocation_id': uuid.uuid4().hex}
    turn = os.environ.get('AOBENCH_PILOT_TURN_ID')
    if turn is not None:
        if not re.fullmatch(r'[A-Za-z0-9_-]{1,80}', turn):
            return 1
        marker['coordinator_turn_id'] = turn
    destination = os.environ.get('AOBENCH_PILOT_HOOK_RECEIPT')
    if destination:
        path = Path(destination)
        if not path.is_absolute() or path.parent.is_symlink():
            return 1
        # Open the directory itself, then use a relative exclusive open. This
        # prevents a final-component symlink race and replacement of the parent.
        directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            info = os.fstat(directory)
            if stat.S_IMODE(info.st_mode) != 0o700 or info.st_uid != os.getuid():
                return 1
            fd = os.open(path.name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                         0o600, dir_fd=directory)
            with os.fdopen(fd, 'w') as stream:
                stream.write(json.dumps(marker, sort_keys=True) + '\n')
                stream.flush()
                os.fsync(stream.fileno())
            os.fsync(directory)
        finally:
            os.close(directory)
    print(json.dumps({'continue': True, 'systemMessage': json.dumps(marker, sort_keys=True)}))
    return 0


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (OSError, ValueError):
        # No error body or path disclosure.
        print(json.dumps({'continue': False, 'stopReason': 'Pilot hook receipt unavailable'}))
        raise SystemExit(1)
