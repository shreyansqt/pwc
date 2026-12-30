import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'hub'))
import baseline  # noqa: E402


def schema(**extra):
    return {t: set(cols.split()) | set(extra.get(t, ())) for t, cols in baseline.BASE.items()}


def test_empty_database_records_nothing():
    assert baseline.detect({}) == []


def test_records_only_the_columns_that_exist():
    assert baseline.detect(schema()) == ['0000_initial.sql']
    assert baseline.detect(schema(tasks=['snoozed_until'], task_sessions=['cwd'])) == [
        '0000_initial.sql', '0001_snoozed_until.sql', '0002_task_sessions_cwd.sql']


@pytest.mark.parametrize('columns', [
    schema(tasks=['surprise']),
    {t: c for t, c in schema().items() if t != 'events'},
    {**schema(), 'events': {'id'}},
])
def test_unexpected_schema_stops(columns):
    with pytest.raises(ValueError):
        baseline.detect(columns)


def test_every_hand_applied_migration_exists():
    folder = Path(baseline.__file__).parent / 'migrations'
    for name in [baseline.FIRST, *baseline.BY_HAND]:
        assert (folder / name).is_file()
