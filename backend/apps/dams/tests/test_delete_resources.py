"""删台账记录（不是清磁盘，也不是判决）。

为什么要有这条：判决回答「这个东西要不要留」，但**记录本身**可能一开始就是错的
（导错清单、旧脚本产物、重复导入）。没有删除口，一次错误导入就永久污染台账 ——
用户当前的处境正是三条旧脚本产物在库里。

守三件事：
① 判过的删不掉（判过就是历史）；
② 系统写的 `vanished` 不挡删除（否则「导错清单 + 再导正确清单」之后永远删不掉）；
③ 父目录连带子树，不留孤儿。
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


def make(media, rel_path, *, verdict='unjudged', size=100.0):
    return DamsResource.objects.create(
        media=media, rel_path=rel_path, kind='dir', size_mb=size,
        own_size_mb=0.0, file_count=1, verdict=verdict,
    )


def do_delete(client, ids, dry_run=False):
    return client.post(
        '/api/dams/resources/delete/',
        {'ids': ids, 'dry_run': dry_run},
        format='json',
    )


# ══════════════════════════════════════════════════════════
# 能删的
# ══════════════════════════════════════════════════════════

def test_delete_one_unjudged_record(client, media):
    row = make(media, 'ONEDAY')

    resp = do_delete(client, [row.id])

    assert resp.status_code == 200, resp.content
    assert resp.json()['deleted'] == 1
    assert not DamsResource.objects.filter(id=row.id).exists()


def test_delete_directory_takes_descendants(client, media):
    root = make(media, 'E:/003-成果库')
    make(media, 'E:/003-成果库/ONEDAY')
    make(media, 'E:/003-成果库/影视')

    report = do_delete(client, [root.id]).json()

    assert report['deleted'] == 3
    assert {d['rel_path'] for d in report['descendants']} == {
        'E:/003-成果库/ONEDAY', 'E:/003-成果库/影视',
    }
    assert DamsResource.objects.count() == 0


def test_delete_does_not_touch_sibling_with_similar_name(client, media):
    """`照片` 的前缀不能吃掉 `照片2` —— 删一棵树不能按字符串近似来。"""
    row = make(media, '照片')
    keep = make(media, '照片2')

    do_delete(client, [row.id])

    assert DamsResource.objects.filter(id=keep.id).exists()


def test_delete_does_not_cross_volume(client, media):
    """同一介质两块盘：`D:/影视` 与 `E:/影视` 是两条记录，只删点了的那条。"""
    d_row = make(media, 'D:/影视')
    e_row = make(media, 'E:/影视')

    do_delete(client, [d_row.id])

    assert DamsResource.objects.filter(id=e_row.id).exists()


def test_vanished_action_does_not_block_delete(client, media):
    """系统写的 `vanished` 不是人的结论，不该挡删除。

    反例最疼：导错一份清单 → 再导正确清单 → 旧路径全被自动记 `vanished`
    → 若它挡删除，错误记录就永远删不掉了。
    """
    row = make(media, 'D:/旧路径')
    DamsAction.objects.create(resource=row, action='vanished', note='清单里不再出现')

    resp = do_delete(client, [row.id])

    assert resp.status_code == 200, resp.content
    assert not DamsResource.objects.filter(id=row.id).exists()
    # 系统动作随记录一起消失，人为动作才会被拦
    assert DamsAction.objects.count() == 0


# ══════════════════════════════════════════════════════════
# 删不掉的
# ══════════════════════════════════════════════════════════

def test_judged_record_is_blocked(client, media):
    row = make(media, '影视', verdict='keep')

    resp = do_delete(client, [row.id])

    assert resp.status_code == 409, resp.content
    body = resp.json()
    assert body['code'] == 'has_judged'
    assert body['blocked'][0]['rel_path'] == '影视'
    assert DamsResource.objects.filter(id=row.id).exists(), '整批拒绝，一条都不删'


def test_one_judged_child_blocks_the_whole_tree(client, media):
    """子树里有一条判过，整棵都不能删 —— 部分成功会留下残缺子树。"""
    root = make(media, 'E:/影视')
    make(media, 'E:/影视/繁花', verdict='keep')

    resp = do_delete(client, [root.id])

    assert resp.status_code == 409
    assert resp.json()['blocked'][0]['rel_path'] == 'E:/影视/繁花'
    assert DamsResource.objects.count() == 2


def test_human_action_blocks_even_when_unjudged(client, media):
    """理论上不会出现（判过才有动作），但历史数据可能有 —— 一律当「判过」。"""
    row = make(media, '旧记录')
    DamsAction.objects.create(resource=row, action='purge', note='清过')

    resp = do_delete(client, [row.id])

    assert resp.status_code == 409
    assert DamsAction.objects.count() == 1


# ══════════════════════════════════════════════════════════
# 预览与参数
# ══════════════════════════════════════════════════════════

def test_dry_run_writes_nothing(client, media):
    root = make(media, 'E:/影视')
    make(media, 'E:/影视/繁花')

    report = do_delete(client, [root.id], dry_run=True).json()

    assert report['dry_run'] is True
    assert report['deleted'] == 0
    assert len(report['descendants']) == 1
    assert DamsResource.objects.count() == 2


def test_dry_run_reports_blocked_without_erroring(client, media):
    """预览要把「哪些删不了」说出来，而不是直接 409 —— 前端才能先摆给用户看。"""
    row = make(media, '影视', verdict='keep')

    resp = do_delete(client, [row.id], dry_run=True)

    assert resp.status_code == 200
    assert resp.json()['blocked'][0]['rel_path'] == '影视'


def test_missing_id_is_rejected(client, media):
    row = make(media, '影视')
    row_id = row.id
    DamsResource.objects.filter(id=row_id).delete()

    resp = do_delete(client, [row_id])

    assert resp.status_code == 400
    assert '不存在' in resp.json()['detail']


def test_empty_ids_is_rejected(client):
    assert do_delete(client, []).status_code == 400
