import json
import subprocess
from pathlib import Path

PWC = Path(__file__).resolve().parents[1] / 'bin' / 'pwc'


def run(root, *args):
    result = subprocess.run([str(PWC), '--workspace', str(root), *args], capture_output=True, text=True, check=True)
    return json.loads(result.stdout)


def test_snooze_and_expiry(tmp_path):
    run(tmp_path, 'init')
    run(tmp_path, 'add-task', '--task', 'test-task', '--type', 'local', '--title', 'Task')
    run(tmp_path, 'update-task', '--task', 'test-task', '--status', 'snoozed', '--snoozed-until', '2999-01-01T00:00:00Z')
    task = run(tmp_path, 'summary')[0]
    assert task['status'] == 'snoozed'
    assert task['snoozed_until'] == '2999-01-01T00:00:00Z'
    run(tmp_path, 'update-task', '--task', 'test-task', '--status', 'snoozed', '--snoozed-until', '2000-01-01T00:00:00Z')
    task = run(tmp_path, 'summary')[0]
    assert task['status'] == 'pending'
    assert task['snoozed_until'] is None
    assert any(event['detail'] == 'snooze expired; status -> pending' for event in run(tmp_path, 'detail', '--task', 'test-task')['events'])
