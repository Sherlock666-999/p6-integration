"""Research input identity includes committed SQLite data still in a WAL."""
import hashlib
from pathlib import Path
import shutil

import pytest

from market.services.research_maintenance import _fingerprint, run_maintenance
from market.services.research_price_store import ResearchPriceStore
from tests.test_research_maintenance import stores
from tests.test_research_observed_labels import archives, cash_datasets, seed


def checksum(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_committed_wal_change_is_detected_before_main_file_checkpoint(tmp_path):
    source = ResearchPriceStore(tmp_path / 'source.sqlite3')
    source.initialize()
    with source._connect('rw') as writer:
        assert writer.execute('PRAGMA journal_mode=WAL').fetchone()[0] == 'wal'
        writer.execute('PRAGMA wal_autocheckpoint=0')
        before_main = checksum(source.path)
        before = _fingerprint((source,), {'purpose': 'isolated-test'})
        writer.execute('PRAGMA user_version=1')
        writer.commit()
        assert checksum(source.path) == before_main
        with source._connect('ro') as reader:
            assert reader.execute('PRAGMA user_version').fetchone()[0] == 1
        assert _fingerprint((source,), {'purpose': 'isolated-test'}) != before


def test_wal_change_during_real_fit_discards_candidate(archives, tmp_path, monkeypatch):
    import market.services.research_maintenance as maintenance
    sources = stores(tmp_path / 'job')
    sources[-1].path.parent.mkdir()
    shutil.copy2(archives[0].path, sources[4].path)
    shutil.copy2(archives[2].path, sources[6].path)
    original_fit = maintenance.train_shadow_model
    completed_fits = []
    with sources[6]._connect('rw') as writer:
        assert writer.execute('PRAGMA journal_mode=WAL').fetchone()[0] == 'wal'
        writer.execute('PRAGMA wal_autocheckpoint=0')
        before_main = checksum(sources[6].path)

        def concurrent_source_write(*args, **kwargs):
            artifact = original_fit(*args, **kwargs)
            completed_fits.append(artifact['provenance_sha256'])
            writer.execute('PRAGMA user_version=1')
            writer.commit()
            assert checksum(sources[6].path) == before_main
            return artifact

        monkeypatch.setattr(maintenance, 'train_shadow_model', concurrent_source_write)
        result = run_maintenance(*sources, job_kind='retrain', exchange='TWSE', symbols=['2330'], execute=True)
    assert completed_fits
    assert result['models_trained'] == 0
    assert result['horizons']['3']['status'] == 'blocked_data'
    assert not sources[8].path.exists()


def test_read_only_wal_open_does_not_change_logical_source_fingerprint(tmp_path):
    source = ResearchPriceStore(tmp_path / 'read-only.sqlite3')
    source.initialize()
    with source._connect('rw') as connection:
        assert connection.execute('PRAGMA journal_mode=WAL').fetchone()[0] == 'wal'
    assert not Path(str(source.path) + '-wal').exists()
    before = _fingerprint((source,), {})
    with source._connect('ro') as connection:
        connection.execute('SELECT COUNT(*) FROM research_price_bar').fetchone()
        assert Path(str(source.path) + '-wal').stat().st_size == 0
        assert _fingerprint((source,), {}) == before
    assert _fingerprint((source,), {}) == before


@pytest.mark.parametrize('suffix', ['-wal', '-journal'])
def test_nonempty_sidecar_content_participates_in_identity(tmp_path, suffix):
    source = ResearchPriceStore(tmp_path / 'sidecar.sqlite3')
    source.initialize()
    before = _fingerprint((source,), {})
    sidecar = Path(str(source.path) + suffix)
    sidecar.touch()
    assert _fingerprint((source,), {}) == before
    sidecar.write_bytes(b'isolated-first-revision')
    first = _fingerprint((source,), {})
    assert first != before
    sidecar.write_bytes(b'isolated-next-revision!')
    assert _fingerprint((source,), {}) != first


def test_sidecars_share_the_existing_total_input_byte_budget(tmp_path):
    source = ResearchPriceStore(tmp_path / 'bounded.sqlite3')
    source.initialize()
    with Path(str(source.path) + '-wal').open('wb') as stream:
        stream.truncate(200_000_001)
    with pytest.raises(ValueError, match='byte budget'):
        _fingerprint((source,), {})
