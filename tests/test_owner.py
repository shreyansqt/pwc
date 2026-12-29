import json
import sqlite3
import subprocess
from pathlib import Path

import pytest

import hub_client

PWC = Path(__file__).resolve().parents[1] / 'bin' / 'pwc'


def run(root, *args, stdin=None):
    result = subprocess.run([str(PWC), '--workspace', str(root), *args], input=stdin,
                            capture_output=True, text=True, check=True)
    return json.loads(result.stdout)


def add(root, task, *args):
    return run(root, 'add-task', '--task', task, '--type', 'local', '--title', task, *args)


def ids(rows):
    return sorted(r['id'] for r in rows)


def test_owner_set_filter_and_clear(tmp_path):
    run(tmp_path, 'init')
    assert add(tmp_path, 'sam-task', '--owner', 'Sam')['owner'] == 'Sam'
    add(tmp_path, 'robin-task', '--owner', 'Robin')
    assert add(tmp_path, 'open-task')['owner'] is None
    assert ids(run(tmp_path, 'summary')) == ['open-task', 'robin-task', 'sam-task']
    assert ids(run(tmp_path, 'summary', '--owner', 'Sam')) == ['sam-task']
    assert ids(run(tmp_path, 'summary', '--owner', 'Sam', '--include-unowned')) == ['open-task', 'sam-task']
    updated = run(tmp_path, 'update-task', '--task', 'open-task', '--owner', 'Sam')
    assert (updated['owner'], updated['status']) == ('Sam', 'pending')
    assert run(tmp_path, 'update-task', '--task', 'open-task', '--priority', '1')['owner'] == 'Sam'
    assert run(tmp_path, 'update-task', '--task', 'open-task', '--owner', '')['owner'] is None


def test_include_unowned_needs_owner(tmp_path):
    run(tmp_path, 'init')
    with pytest.raises(subprocess.CalledProcessError):
        run(tmp_path, 'summary', '--include-unowned')


def test_existing_database_gains_a_null_owner(tmp_path):
    run(tmp_path, 'init')
    add(tmp_path, 'old-task')
    db = next((tmp_path / '.pwc').glob('*.db'))
    with sqlite3.connect(db) as conn:
        conn.execute('ALTER TABLE tasks DROP COLUMN owner')
    assert run(tmp_path, 'summary')[0]['owner'] is None


def test_owner_survives_export_and_import(tmp_path):
    source, target = tmp_path / 'source', tmp_path / 'target'
    for root in (source, target):
        root.mkdir()
        run(root, 'init')
    add(source, 'sam-task', '--owner', 'Sam')
    run(target, 'import', '--json', '-', stdin=json.dumps(run(source, 'export')))
    assert run(target, 'summary')[0]['owner'] == 'Sam'


@pytest.mark.parametrize('op, result', [('summary', [{'id': 'a'}]), ('add-task', {'id': 'a'}),
                                        ('update-task', {'id': 'a'})])
def test_hub_without_owner_support_is_an_error(op, result):
    with pytest.raises(SystemExit):
        hub_client._require_owner_support(op, {'owner': 'Sam'}, result)
    hub_client._require_owner_support(op, {'owner': None}, result)
