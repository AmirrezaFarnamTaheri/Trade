"""Independent local retention witnesses; no source pruning or remote custody claim."""
import hashlib
import json
import runpy
import zipfile
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / 'scripts' / 'stage_historical_evidence.py'
api = runpy.run_path(str(SCRIPT))
stage, verify, restore = (api[name] for name in ('stage', 'verify', 'restore'))


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def record(path, raw, **extra):
    return {'path':path, 'bytes':len(raw), 'sha256':digest(raw), **extra}


def manifest(root, rows):
    raw = json.dumps({'schema':'all-reports-git-publication/1','records':rows}).encode()
    (root/'publication-manifest.json').write_bytes(raw)
    return digest(raw)


def fixture(tmp_path, *, member=b'frozen evidence', unsafe=False, duplicate=False):
    root = tmp_path/'source'
    root.mkdir()
    (root/'reports').mkdir()
    (root/'archives').mkdir()
    raw = b'frozen evidence'
    (root/'reports'/'r.txt').write_bytes(raw)
    (root/'reports'/'copy.txt').write_bytes(raw)
    archive = root/'archives'/'archive.zip'
    with zipfile.ZipFile(archive,'w') as package:
        package.writestr('report.txt',member)
        if unsafe:
            package.writestr('../outside','unsafe')
        if duplicate:
            with pytest.warns(UserWarning):
                package.writestr('report.txt', member)
    rows = [record('reports/r.txt',raw,archive='archive.zip',archive_member='report.txt'),
            record('reports/copy.txt',raw),record('archives/archive.zip',archive.read_bytes(),kind='canonical_complete_evidence_archive')]
    return root, manifest(root,rows), rows


def test_stage_verify_restore_exact_bytes_and_idempotent(tmp_path):
    root, anchor, rows = fixture(tmp_path)
    store = tmp_path/'store'
    target = tmp_path/'restore'
    before = {p.relative_to(root): p.read_bytes() for p in root.rglob('*') if p.is_file()}
    first = stage(root, store, anchor)
    assert first['records_verified'] == 3 and first['unique_payload_objects'] == 2
    assert first['archive_member_references_verified'] == 1 and not first['independent_custody']
    assert not first['source_pruning_authorized']
    assert stage(root, store, anchor) == first
    assert verify(store, anchor) == first
    assert restore(store, anchor, target) == first
    assert {p.relative_to(target):p.read_bytes() for p in target.rglob('*') if p.is_file()} == before
    assert {p.relative_to(root):p.read_bytes() for p in root.rglob('*') if p.is_file()} == before
    with pytest.raises(ValueError,match='exists'):
        restore(store,anchor,target)


def test_anchored_source_mismatch_fails_before_success(tmp_path):
    root, anchor, _ = fixture(tmp_path)
    with pytest.raises(ValueError,match='anchor'):
        stage(root,tmp_path/'store','0'*64)
    (root/'reports'/'r.txt').write_bytes(b'changed')
    with pytest.raises(ValueError,match='digest|size'):
        stage(root,tmp_path/'store',anchor)


def test_corrupt_store_never_overwritten_or_certified(tmp_path):
    root, anchor, rows = fixture(tmp_path)
    store = tmp_path/'store'
    stage(root,store,anchor)
    key=rows[0]['sha256']
    obj=store/'objects'/'sha256'/key[:2]/key
    obj.write_bytes(b'corrupt')
    with pytest.raises(ValueError,match='digest|size'):
        verify(store,anchor)
    with pytest.raises(ValueError,match='digest|size'):
        stage(root,store,anchor)
    target=tmp_path/'restore'
    with pytest.raises(ValueError,match='digest|size'):
        restore(store,anchor,target)
    assert not target.exists() and obj.read_bytes()==b'corrupt'


@pytest.mark.parametrize('bad_path',['../escape','/absolute','a/../b','a//b','a\\b','C:drive','publication-manifest.json','REPORTS/R.TXT','reports','reports/r.txt/child'])
def test_manifest_path_escape_collision_and_prefix_are_rejected(tmp_path,bad_path):
    root, _, rows = fixture(tmp_path)
    anchor = manifest(root,rows+[record(bad_path,b'x')])
    with pytest.raises(ValueError,match='path|collision|manifest'):
        stage(root,tmp_path/'store',anchor)


@pytest.mark.parametrize('kwargs',[{'member':b'wrong'},{'unsafe':True},{'duplicate':True}])
def test_archive_member_mismatch_unsafe_path_and_duplicate_names_refused(tmp_path,kwargs):
    root, anchor, _ = fixture(tmp_path,**kwargs)
    with pytest.raises(ValueError,match='archive|path|digest'):
        stage(root,tmp_path/'store',anchor)


def test_symlinks_refused_in_source_or_store(tmp_path):
    root, anchor, rows = fixture(tmp_path)
    src=root/'reports'/'r.txt'
    raw=src.read_bytes()
    src.unlink()
    outside=tmp_path/'outside'
    outside.write_bytes(raw)
    src.symlink_to(outside)
    with pytest.raises(ValueError,match='symlink'):
        stage(root,tmp_path/'store',anchor)
    src.unlink()
    src.write_bytes(raw)
    store=tmp_path/'store'
    stage(root,store,anchor)
    key=rows[0]['sha256']
    obj=store/'objects'/'sha256'/key[:2]/key
    obj.unlink()
    obj.symlink_to(outside)
    with pytest.raises(ValueError,match='symlink'):
        verify(store,anchor)


def test_store_and_restore_must_be_separate_from_source_or_store(tmp_path):
    root,anchor,_ = fixture(tmp_path)
    with pytest.raises(ValueError,match='separate'):
        stage(root,root/'store',anchor)
    store=tmp_path/'store'
    stage(root,store,anchor)
    with pytest.raises(ValueError,match='separate'):
        restore(store,anchor,store/'restored')


def test_directory_spelling_collision_refused_before_copy(tmp_path):
    root, _, rows = fixture(tmp_path)
    other = root / 'Reports'
    other.mkdir()
    (other / 'new.txt').write_bytes(b'x')
    anchor = manifest(root, rows + [record('Reports/new.txt', b'x')])
    with pytest.raises(ValueError, match='spelling collision'):
        stage(root, tmp_path / 'store', anchor)
    assert not (tmp_path / 'store').exists()
