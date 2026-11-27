"""数字资产「备份跟踪」—— 按重要程度 + 主介质，追「该备份的备份了没」。

设计稿 §10 的 11 条测试点，逐条对应。核心口径：
- 只盯**主介质**里 importance ∈ {critical, normal} 的内容；
- 「有副本」只看跨介质同 `title_key` 的存在性，日期只判「新鲜 vs 过期」；
- critical 未备份/过期 → 红色警报；normal → 淡提示；none / 非主介质 → 不出现。
"""

from datetime import date, timedelta

import pytest
from rest_framework.test import APIClient

from apps.dams import services
from apps.dams.models import DamsAction, DamsMedia, DamsResource

pytestmark = pytest.mark.django_db


@pytest.fixture
def client():
    return APIClient()


@pytest.fixture
def media():
    return DamsMedia.objects.create(
        name='旧电脑', media_type='old_pc', scan_mode='export',
        can_write=False, is_single_point=True, capacity_gb=500,
    )


@pytest.fixture
def media_b():
    return DamsMedia.objects.create(
        name='希捷 2T', media_type='external', scan_mode='direct',
        can_write=True, is_single_point=True, capacity_gb=2000,
    )


def make(media, rel, **kwargs):
    return DamsResource.objects.create(media=media, rel_path=rel, **kwargs)


def get_backup(client):
    return client.get('/api/dams/backup/').data


# ══════════════════════════════════════════════════════════════
# 1. 默认值
# ══════════════════════════════════════════════════════════════


def test_defaults(client):
    media = DamsMedia.objects.create(name='x')
    assert media.is_primary is False
    r = make(media, 'a', title_key='a')
    assert r.importance == 'normal'


# ══════════════════════════════════════════════════════════════
# 2-4. 极重要：无副本 / 新鲜 / 过期
# ══════════════════════════════════════════════════════════════


def test_critical_unbacked_alerts(client, media):
    media.is_primary = True
    media.save()
    make(media, '结婚录像', title_key='结婚录像', importance='critical', size_mb=5000)
    data = get_backup(client)
    assert data['summary']['critical_unbacked'] == 1
    assert len(data['alerts']) == 1
    assert data['alerts'][0]['state'] == 'unbacked'
    assert data['alerts'][0]['rel_path'] == '结婚录像'


def test_critical_fresh_not_alerted(client, media, media_b):
    media.is_primary = True
    media.save()
    d = date(2026, 11, 1)
    make(media, '结婚录像', title_key='结婚录像', importance='critical', last_modified_on=d)
    make(media_b, '备份/结婚录像', title_key='结婚录像',
         last_modified_on=d + timedelta(days=5))
    data = get_backup(client)
    assert data['summary']['critical_unbacked'] == 0
    assert data['summary']['critical_stale'] == 0
    assert len(data['alerts']) == 0
    assert len(data['ok']) == 1
    assert data['ok'][0]['state'] == 'fresh'


def test_critical_stale_alerts_with_days(client, media, media_b):
    media.is_primary = True
    media.save()
    d = date(2026, 11, 20)
    make(media, '结婚录像', title_key='结婚录像', importance='critical', last_modified_on=d)
    make(media_b, '备份/结婚录像', title_key='结婚录像',
         last_modified_on=d - timedelta(days=7))
    data = get_backup(client)
    assert data['summary']['critical_stale'] == 1
    assert len(data['alerts']) == 1
    assert data['alerts'][0]['state'] == 'stale'
    assert data['alerts'][0]['days_stale'] == 7


# ══════════════════════════════════════════════════════════════
# 5. 一般：淡提示，不上首页红警
# ══════════════════════════════════════════════════════════════


def test_normal_unbacked_warns_not_alerts(client, media):
    media.is_primary = True
    media.save()
    make(media, '工作文档', title_key='工作文档', importance='normal')
    data = get_backup(client)
    assert data['summary']['normal_unbacked'] == 1
    assert len(data['alerts']) == 0
    assert len(data['warnings']) == 1
    ov = client.get('/api/dams/overview/').data
    assert ov['cards']['backup_at_risk']['count'] == 0


# ══════════════════════════════════════════════════════════════
# 6-7. 无所谓 / 非主介质：不跟踪
# ══════════════════════════════════════════════════════════════


def test_none_not_tracked(client, media):
    media.is_primary = True
    media.save()
    make(media, '电影', title_key='电影', importance='none')
    data = get_backup(client)
    assert data['summary']['critical_unbacked'] == 0
    assert data['summary']['normal_unbacked'] == 0
    assert len(data['alerts']) == 0
    assert len(data['warnings']) == 0


def test_non_primary_not_tracked(client, media, media_b):
    media_b.is_primary = True
    media_b.save()
    make(media, '旧电脑资料', title_key='旧资料', importance='critical')
    data = get_backup(client)
    assert data['summary']['critical_unbacked'] == 0
    assert len(data['alerts']) == 0


# ══════════════════════════════════════════════════════════════
# 8. 同介质两条同名：仍算未备份（同盘两份不算备份）
# ══════════════════════════════════════════════════════════════


def test_same_media_two_entries_still_unbacked(client, media):
    media.is_primary = True
    media.save()
    make(media, 'a/照片', title_key='照片', importance='critical')
    make(media, 'b/照片', title_key='照片', importance='critical')
    data = get_backup(client)
    assert data['summary']['critical_unbacked'] == 2


# ══════════════════════════════════════════════════════════════
# 9. 手动「标记已备份」
# ══════════════════════════════════════════════════════════════


def test_mark_backed_up_writes_copy(client, media):
    media.is_primary = True
    media.save()
    r = make(media, '结婚录像', title_key='结婚录像', importance='critical')
    resp = client.post(f'/api/dams/resources/{r.id}/mark-backed-up/', {}, format='json')
    assert resp.status_code == 201
    assert DamsAction.objects.filter(resource=r, action='copy').count() == 1
    data = get_backup(client)
    assert data['summary']['critical_unbacked'] == 0
    assert len(data['alerts']) == 0


def test_last_backup_uses_max_of_copy_and_manual(client, media, media_b):
    media.is_primary = True
    media.save()
    d = date(2026, 11, 20)
    r = make(media, '项目', title_key='项目', importance='critical', last_modified_on=d)
    make(media_b, '备份/项目', title_key='项目', last_modified_on=d - timedelta(days=30))
    client.post(f'/api/dams/resources/{r.id}/mark-backed-up/', {}, format='json')
    data = get_backup(client)
    # 手动 copy 日期（今天）追平旧副本 ⇒ 不再过期
    assert data['summary']['critical_stale'] == 0
    assert len(data['alerts']) == 0


# ══════════════════════════════════════════════════════════════
# 10. 扫描导入不覆盖 importance / is_primary
# ══════════════════════════════════════════════════════════════


def test_import_does_not_overwrite_importance(client, media):
    media.is_primary = True
    media.save()
    r = make(media, 'E:/影视/漫长的季节', title_key='漫长的季节',
             importance='critical', size_mb=100.0)
    payload = {
        'schema': 'dams-manifest/1',
        'scanned_at': '2026-11-22T10:00:00',
        'root_label': 'E:',
        'entries': [{
            'rel_path': '影视/漫长的季节', 'size_mb': 200.0, 'own_size_mb': 0.0,
            'file_count': 20, 'mtime': '2026-11-20T00:00:00',
        }],
    }
    services.import_manifest(media, payload)
    r.refresh_from_db()
    assert r.size_mb == 200.0           # 扫描字段更新了
    assert r.importance == 'critical'   # 手动字段没被冲掉
    media.refresh_from_db()
    assert media.is_primary is True


# ══════════════════════════════════════════════════════════════
# 11. importance 非法值 → 400
# ══════════════════════════════════════════════════════════════


def test_importance_invalid_rejected(client, media):
    r = make(media, 'x', title_key='x')
    resp = client.post(
        f'/api/dams/resources/{r.id}/importance/',
        {'importance': 'super-important'}, format='json',
    )
    assert resp.status_code == 400


def test_importance_valid_updates(client, media):
    r = make(media, 'x', title_key='x')
    resp = client.post(
        f'/api/dams/resources/{r.id}/importance/',
        {'importance': 'critical'}, format='json',
    )
    assert resp.status_code == 200
    assert resp.data['importance'] == 'critical'
    r.refresh_from_db()
    assert r.importance == 'critical'
