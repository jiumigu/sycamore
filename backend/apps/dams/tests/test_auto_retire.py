"""v3.68.7：清单里「不再出现」的目录，未判的自动删台账、判过的保留标「已不在」。

用户 2026-11-30 反馈：磁盘上已经删掉的目录，重新导入清单后还躺在浏览列表里，
污染信息源。根因是旧行为「消失只记 vanished、台账行从不删除」。

新口径：
- 未判 + 无人类动作 + 子树里没有判过/动作/仍在清单的 → 自动删台账行（连带子树）；
- 判过 / 有人类动作 / 子树里藏着上面那些 → 保留台账行，浏览页标「已不在」；
- 空 label 老清单（scope=''）范围不明确 → 只标记、不自动删。
"""

import pytest
from rest_framework.test import APIClient

from apps.dams.models import DamsAction, DamsMedia, DamsResource

pytestmark = pytest.mark.django_db


@pytest.fixture
def client():
    return APIClient()


@pytest.fixture
def media():
    return DamsMedia.objects.create(
        name='旧电脑', media_type='old_pc', scan_mode='export',
        can_write=False, is_single_point=True, capacity_gb=1500,
    )


def manifest(label, *rows):
    return {
        'schema': 'dams-manifest/1',
        'scanned_at': '2026-11-22T10:00:00',
        'host': 'YEPIN-PC',
        'root_label': label,
        'entries': [
            {
                'rel_path': rel, 'size_mb': size, 'own_size_mb': 0.0,
                'file_count': files, 'mtime': '2026-11-01T09:30:00',
            }
            for rel, size, files in rows
        ],
    }


def do_import(client, media, payload, dry_run=False):
    resp = client.post(
        f'/api/dams/media/{media.id}/import/',
        {'manifest': payload, 'dry_run': dry_run},
        format='json',
    )
    assert resp.status_code == 200, resp.content
    return resp.json()


# ── 未判的消失目录 → 自动删台账 ──────────────────────────────

def test_unjudged_gone_dir_is_auto_deleted(client, media):
    do_import(client, media, manifest('E:', ('影视', 1000.0, 100)))
    report = do_import(client, media, manifest('E:', ('音乐', 200.0, 20)))

    assert report['auto_deleted'] == ['E:/影视']
    assert report['vanished_kept'] == []
    assert not DamsResource.objects.filter(rel_path='E:/影视').exists()
    assert not DamsAction.objects.filter(action='vanished').exists()


def test_auto_delete_removes_subtree(client, media):
    """删父连带删子：整棵消失的未判子树一起清掉，不留孤儿。"""
    do_import(client, media, manifest(
        'E:', ('影视', 1000.0, 100), ('影视/电影', 400.0, 40),
    ))
    report = do_import(client, media, manifest('E:', ('音乐', 200.0, 20)))

    assert set(report['auto_deleted']) == {'E:/影视', 'E:/影视/电影'}
    assert not DamsResource.objects.filter(rel_path__startswith='E:/影视').exists()


def test_dry_run_does_not_delete(client, media):
    do_import(client, media, manifest('E:', ('影视', 1000.0, 100)))
    report = do_import(client, media, manifest('E:', ('音乐', 200.0, 20)), dry_run=True)

    assert report['auto_deleted'] == ['E:/影视']
    assert DamsResource.objects.filter(rel_path='E:/影视').exists()


# ── 判过的消失目录 → 保留 + 记 vanished ──────────────────────

def test_judged_gone_dir_is_kept_and_vanished(client, media):
    do_import(client, media, manifest('E:', ('影视', 1000.0, 100)))
    DamsResource.objects.filter(rel_path='E:/影视').update(verdict='keep')
    report = do_import(client, media, manifest('E:', ('音乐', 200.0, 20)))

    assert report['vanished_kept'] == ['E:/影视']
    assert report['auto_deleted'] == []
    assert DamsResource.objects.filter(rel_path='E:/影视').exists()
    assert DamsAction.objects.filter(action='vanished').count() == 1


# ── 子树有判过的：父不连带删 ────────────────────────────────

def test_unjudged_parent_with_judged_child_is_kept(client, media):
    """父未判消失、但子判过：整棵子树保留（删父会连带删判过的子）。"""
    do_import(client, media, manifest(
        'E:', ('影视', 1000.0, 100), ('影视/旧片', 400.0, 40),
    ))
    DamsResource.objects.filter(rel_path='E:/影视/旧片').update(verdict='keep')
    report = do_import(client, media, manifest('E:', ('音乐', 200.0, 20)))

    assert report['auto_deleted'] == []
    assert set(report['vanished_kept']) == {'E:/影视', 'E:/影视/旧片'}
    assert DamsResource.objects.filter(rel_path='E:/影视').exists()
    assert DamsResource.objects.filter(rel_path='E:/影视/旧片').exists()


# ── 历史遗留的未判消失目录（repeat_gone）也删 ────────────────

def test_historical_unjudged_gone_is_cleared_on_next_import(client, media):
    """旧行为只记 vanished、没删台账；下次导入时这批复审：未判的一并清掉。"""
    do_import(client, media, manifest('E:', ('影视', 1000.0, 100), ('音乐', 200.0, 20)))
    res = DamsResource.objects.get(rel_path='E:/影视')
    DamsAction.objects.create(resource=res, action='vanished', note='旧行为留痕')

    report = do_import(client, media, manifest('E:', ('音乐', 200.0, 20)))

    assert report['auto_deleted'] == ['E:/影视']
    assert not DamsResource.objects.filter(rel_path='E:/影视').exists()


# ── 空 label 老清单（scope=''）不自动删 ──────────────────────

def test_empty_label_manifest_does_not_auto_delete(client, media):
    """空 label 老清单 scope='' 比全介质，别的盘的记录也会被算「不再出现」——
    这种「不再出现」不可靠，只标记、不自动删，否则老清单一导入就删光别的盘。"""
    do_import(client, media, manifest('E:', ('影视', 1000.0, 100)))
    report = do_import(client, media, manifest('', ('零散', 10.0, 1)))

    assert report['auto_deleted'] == []
    assert DamsResource.objects.filter(rel_path='E:/影视').exists()


# ── 父消失、子还在清单（不自洽）→ 保守保留 ──────────────────

def test_parent_gone_but_child_still_listed_is_kept(client, media):
    """父目录「不再出现」、但子目录还在清单里 = 清单不自洽，删父会连带删还在的子。"""
    do_import(client, media, manifest(
        'E:', ('影视', 1000.0, 100), ('影视/电影', 400.0, 40),
    ))
    report = do_import(client, media, manifest('E:', ('影视/电影', 400.0, 40)))

    assert report['auto_deleted'] == []
    assert DamsResource.objects.filter(rel_path='E:/影视').exists()
