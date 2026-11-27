"""数字资产「判决台账」—— 口径测试。

重点不是 CRUD，是这几条**会产生后悔**的规则：
① 判 purge 时下面有 keep ⇒ 拦；
② 清过的路径再出现 ⇒ 报警（重复下载）；
③ 继承判决只在接口层算、不落库；
④ 盲区只按顶层求和（父目录已含子目录）；
⑤ 备份风险按「主介质 + 极重要 + 跨介质副本」算，同盘两份不算备份。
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


def make(media, rel, size=100.0, **kwargs):
    return DamsResource.objects.create(media=media, rel_path=rel, size_mb=size, **kwargs)


def manifest(*rows):
    return {
        'schema': 'dams-manifest/1',
        'scanned_at': '2026-11-22T10:00:00',
        'entries': [
            {
                'rel_path': rel,
                'size_mb': size,
                'own_size_mb': own,
                'file_count': files,
                'mtime': mtime,
            }
            for rel, size, own, files, mtime in rows
        ],
    }


# ══════════════════════════════════════════════════════════════════
# 判决
# ══════════════════════════════════════════════════════════════════


def test_decide_without_title_key_rejected(client, media):
    """不给可搜的名字，purge 记录等于不存在 —— 所以所有判决都必填。"""
    r = make(media, '影视')
    resp = client.post(f'/api/dams/resources/{r.id}/decide/', {'verdict': 'keep'}, format='json')
    assert resp.status_code == 400
    assert 'title_key' in resp.data['detail'] or '归一化名' in resp.data['detail']
    r.refresh_from_db()
    assert r.verdict == 'unjudged'


def test_decide_keep_normalizes_key_and_logs_action(client, media):
    r = make(media, '影视/漫长的季节')
    resp = client.post(
        f'/api/dams/resources/{r.id}/decide/',
        {'verdict': 'keep', 'title_key': '  漫长的季节 1080P ', 'reason': '只有这一份'},
        format='json',
    )
    assert resp.status_code == 200
    r.refresh_from_db()
    assert r.verdict == 'keep'
    assert r.title_key == '漫长的季节 1080p'
    assert r.decided_on == date.today()
    assert r.review_on is None
    action = DamsAction.objects.get(resource=r)
    assert action.action == 'decide'


def test_decide_defer_requires_review_on(client, media):
    r = make(media, '不知名目录')
    resp = client.post(
        f'/api/dams/resources/{r.id}/decide/',
        {'verdict': 'defer', 'title_key': '不知名'},
        format='json',
    )
    assert resp.status_code == 400
    assert '复查日' in resp.data['detail']

    later = (date.today() + timedelta(days=30)).isoformat()
    resp = client.post(
        f'/api/dams/resources/{r.id}/decide/',
        {'verdict': 'defer', 'title_key': '不知名', 'review_on': later},
        format='json',
    )
    assert resp.status_code == 200
    r.refresh_from_db()
    assert r.review_on.isoformat() == later


def test_decide_keep_clears_review_on(client, media):
    """从待定改成留，复查日必须清掉，否则它会永远挂在「待定过期」里。"""
    r = make(media, '某目录', verdict='defer', review_on=date.today() - timedelta(days=9))
    resp = client.post(
        f'/api/dams/resources/{r.id}/decide/',
        {'verdict': 'keep', 'title_key': '某目录'},
        format='json',
    )
    assert resp.status_code == 200
    r.refresh_from_db()
    assert r.review_on is None


def test_purge_blocked_by_kept_descendant(client, media):
    """这一条不做，就会出现「清理后悔」：整块清掉时把判过要留的也删了。"""
    parent = make(media, '影视', size=5000)
    keep = make(media, '影视/漫长的季节', size=900, verdict='keep', title_key='漫长的季节')
    make(media, '影视/垃圾', size=100, verdict='purge', title_key='垃圾')

    resp = client.post(
        f'/api/dams/resources/{parent.id}/decide/',
        {'verdict': 'purge', 'title_key': '影视'},
        format='json',
    )
    assert resp.status_code == 409
    assert resp.data['code'] == 'kept_descendants'
    assert [row['id'] for row in resp.data['blocked']] == [keep.id]
    parent.refresh_from_db()
    assert parent.verdict == 'unjudged'


def test_purge_force_overrides_block(client, media):
    parent = make(media, '影视', size=5000)
    make(media, '影视/漫长的季节', size=900, verdict='keep', title_key='漫长的季节')

    resp = client.post(
        f'/api/dams/resources/{parent.id}/decide/',
        {'verdict': 'purge', 'title_key': '影视', 'force': True, 'reason': '连它一起清'},
        format='json',
    )
    assert resp.status_code == 200
    parent.refresh_from_db()
    assert parent.verdict == 'purge'


def test_purge_descendant_allowed_when_parent_kept(client, media):
    """父 keep、子 purge 是最常见的操作，不能拦。"""
    make(media, '影视', size=5000, verdict='keep', title_key='影视总')
    child = make(media, '影视/垃圾', size=100)
    resp = client.post(
        f'/api/dams/resources/{child.id}/decide/',
        {'verdict': 'purge', 'title_key': '垃圾'},
        format='json',
    )
    assert resp.status_code == 200


def test_decide_back_to_keep_from_purge_logs_reacquire(client, media):
    r = make(media, '某网课', verdict='purge', title_key='某网课')
    resp = client.post(
        f'/api/dams/resources/{r.id}/decide/',
        {'verdict': 'keep', 'title_key': '某网课', 'reason': '又要用了'},
        format='json',
    )
    assert resp.status_code == 200
    assert DamsAction.objects.filter(resource=r, action='reacquire').count() == 1


def test_cannot_reset_to_unjudged(client, media):
    r = make(media, '某目录', verdict='keep', title_key='某目录')
    resp = client.post(
        f'/api/dams/resources/{r.id}/decide/',
        {'verdict': 'unjudged', 'title_key': '某目录'},
        format='json',
    )
    assert resp.status_code == 400


def test_patch_cannot_bypass_rules(client, media):
    """没有写路由，比「字段只读」更彻底：连入口都不存在。"""
    r = make(media, '影视')
    resp = client.patch(f'/api/dams/resources/{r.id}/', {'verdict': 'purge'}, format='json')
    assert resp.status_code == 405
    r.refresh_from_db()
    assert r.verdict == 'unjudged'


# ══════════════════════════════════════════════════════════════════
# 继承
# ══════════════════════════════════════════════════════════════════


def test_effective_inherits_from_nearest_judged_ancestor(media):
    make(media, '影视', verdict='keep', title_key='影视总')
    make(media, '影视/子目录', verdict='unjudged')
    make(media, '影视/子目录/更深', verdict='unjudged')
    make(media, '文档', verdict='purge', title_key='文档')

    resources = list(DamsResource.objects.filter(media=media))
    eff = services.effective_map(resources)
    by_path = {r.rel_path: eff[r.id] for r in resources}
    assert by_path['影视'] == 'keep'
    assert by_path['影视/子目录'] == 'keep'
    assert by_path['影视/子目录/更深'] == 'keep'
    assert by_path['文档'] == 'purge'


def test_effective_does_not_write_back(media):
    make(media, '影视', verdict='keep', title_key='影视总')
    child = make(media, '影视/子目录')

    resources = list(DamsResource.objects.filter(media=media))
    services.effective_map(resources)

    child.refresh_from_db()
    assert child.verdict == 'unjudged', '继承只在接口层算，落库就成了同一事实两处存'


def test_own_verdict_wins_over_ancestor(media):
    make(media, '影视', verdict='purge', title_key='影视总')
    make(media, '影视/要留', verdict='keep', title_key='要留')
    resources = list(DamsResource.objects.filter(media=media))
    eff = services.effective_map(resources)
    by_path = {r.rel_path: eff[r.id] for r in resources}
    assert by_path['影视/要留'] == 'keep'


# ══════════════════════════════════════════════════════════════════
# 树视图
# ══════════════════════════════════════════════════════════════════


def test_tree_returns_direct_children_with_breadcrumbs(client, media):
    make(media, 'Users', size=3000)
    make(media, 'Users/syca', size=2500)
    make(media, 'Users/syca/Downloads', size=2000)
    make(media, '影视', size=1000)
    make(media, 'Users/syca/Downloads/某剧', verdict='purge', title_key='某剧')

    resp = client.get(f'/api/dams/resources/tree/?media={media.id}&prefix=Users/syca')
    assert resp.status_code == 200
    data = resp.data
    assert data['prefix'] == 'Users/syca'
    assert [c['name'] for c in data['breadcrumbs']] == ['Users', 'syca']
    rows = data['rows']
    assert [row['name'] for row in rows] == ['Downloads']
    assert rows[0]['has_children'] is True
    assert rows[0]['judged_below'] == 1
    assert data['summary']['local_count'] == 1


def test_tree_root_level(client, media):
    make(media, 'Users', size=3000)
    make(media, '影视', size=1000)
    resp = client.get(f'/api/dams/resources/tree/?media={media.id}')
    assert resp.status_code == 200
    assert [row['name'] for row in resp.data['rows']] == ['Users', '影视']
    assert resp.data['breadcrumbs'] == []
    # 顶层按大小降序：先处理大的
    assert resp.data['rows'][0]['name'] == 'Users'


def test_tree_requires_media(client):
    resp = client.get('/api/dams/resources/tree/')
    assert resp.status_code == 400


# ══════════════════════════════════════════════════════════════════
# 清单导入与快照 diff
# ══════════════════════════════════════════════════════════════════


def test_import_creates_unjudged_and_sets_scan_date(media):
    report = services.import_manifest(media, manifest(
        ('影视', 1000.0, 0.0, 10, '2026-11-01T10:00:00'),
        ('影视/漫长的季节', 900.0, 900.0, 8, '2026-11-02T11:00:00'),
    ))
    assert len(report['added']) == 2
    assert DamsResource.objects.filter(media=media, verdict='unjudged').count() == 2
    media.refresh_from_db()
    assert media.last_scanned_at == date.today()
    row = DamsResource.objects.get(media=media, rel_path='影视')
    assert row.last_modified_on == date(2026, 11, 1)


def test_import_second_time_reports_changes(media):
    services.import_manifest(media, manifest(('影视', 1000.0, 0.0, 10, '2026-11-01T10:00:00')))
    report = services.import_manifest(media, manifest(
        ('影视', 1200.0, 0.0, 12, '2026-11-05T10:00:00'),
        ('文档', 50.0, 50.0, 2, '2026-11-05T10:00:00'),
    ))
    assert report['updated'] == ['影视']
    assert report['added'] == ['文档']
    assert report['unchanged'] == 0


def test_import_removed_keeps_verdict_and_logs_vanished(media):
    services.import_manifest(media, manifest(('影视', 1000.0, 0.0, 10, '2026-11-01T10:00:00')))
    row = DamsResource.objects.get(media=media, rel_path='影视')
    services.decide(row, verdict='keep', title_key='影视总')

    report = services.import_manifest(media, {'schema': 'dams-manifest/1', 'entries': []})
    assert report['removed'] == ['影视']
    row.refresh_from_db()
    assert row.verdict == 'keep', '消失不等于判清：判决是人的结论，不该被清单覆盖'
    assert DamsAction.objects.filter(resource=row, action='vanished').count() == 1


def test_import_warns_when_purged_path_is_back(media):
    """「重复下载」的报警：不靠人主动查，靠下次扫描自动撞上。

    注意资源行**永不删除**，所以「删了又下回来」和「根本没删干净」都从
    `resurfaced` 出 —— 系统不假装自己知道是哪种，只说「你清过，它又在了」。
    """
    services.import_manifest(media, manifest(('下载/漫长的季节', 12000.0, 0.0, 30, '2026-11-01T10:00:00')))
    row = DamsResource.objects.get(media=media, rel_path='下载/漫长的季节')
    services.decide(row, verdict='purge', title_key='漫长的季节 1080p', reason='网上随时能下')
    services.mark_purged(row)

    report = services.import_manifest(media, manifest(
        ('下载/漫长的季节', 12000.0, 0.0, 30, '2026-12-01T10:00:00'),
    ))
    assert report['resurfaced'] == ['下载/漫长的季节']

    # 先消失（记 vanished），之后再出现：仍然是同一条记录命中
    services.import_manifest(media, {'schema': 'dams-manifest/1', 'entries': []})
    report = services.import_manifest(media, manifest(
        ('下载/漫长的季节', 12000.0, 0.0, 30, '2026-12-20T10:00:00'),
    ))
    assert report['resurfaced'] == ['下载/漫长的季节']


def test_import_hints_similar_name(media):
    """目录名不可靠，所以「名字像」只是弱提示，不是断言。"""
    row = make(media, '下载/老片', verdict='purge', title_key='漫长的季节')
    services.mark_purged(row)

    report = services.import_manifest(media, manifest(
        ('下载/漫长的季节 1080p 全集', 12000.0, 0.0, 30, '2026-12-01T10:00:00'),
    ))
    assert report['added'] == ['下载/漫长的季节 1080p 全集']
    assert report['similar'] == [
        {'rel_path': '下载/漫长的季节 1080p 全集', 'title_key': '漫长的季节'},
    ]


def test_import_dry_run_writes_nothing(media):
    report = services.import_manifest(
        media,
        manifest(('影视', 1000.0, 0.0, 10, '2026-11-01T10:00:00')),
        dry_run=True,
    )
    assert report['added'] == ['影视']
    assert DamsResource.objects.filter(media=media).count() == 0
    media.refresh_from_db()
    assert media.last_scanned_at is None


def test_import_is_idempotent(media):
    payload = manifest(('影视', 1000.0, 0.0, 10, '2026-11-01T10:00:00'))
    services.import_manifest(media, payload)
    report = services.import_manifest(media, payload)
    assert report['added'] == []
    assert report['updated'] == []
    assert DamsResource.objects.filter(media=media).count() == 1


# ══════════════════════════════════════════════════════════════════
# 概览
# ══════════════════════════════════════════════════════════════════


def test_blind_spot_sums_only_top_level(client, media):
    """父目录已含子目录，全表求和会把同一批空间算两次。"""
    make(media, '影视', size=100.0)
    make(media, '影视/子', size=50.0)
    make(media, '文档', size=200.0)

    data = client.get('/api/dams/overview/').data
    row = [m for m in data['media'] if m['id'] == media.id][0]
    assert row['registered_mb'] == pytest.approx(300.0)
    assert row['blind_mb'] == pytest.approx(500 * 1024 - 300.0)


def test_blind_spot_is_null_without_capacity(client):
    media = DamsMedia.objects.create(name='不知道容量', capacity_gb=None)
    data = client.get('/api/dams/overview/').data
    row = [m for m in data['media'] if m['id'] == media.id][0]
    assert row['blind_mb'] is None
    assert row['blind_reason'] == 'no_capacity'
    assert data['cards']['blind_spot']['mb'] is None


def test_backup_risk_ignores_same_media_duplicate(client, media, media_b):
    """同一块盘上两份不算备份 —— 盘坏了两个一起没；跨介质才算有副本。"""
    media.is_primary = True
    media.save()
    make(media, '影视/漫长的季节', verdict='keep', title_key='漫长的季节',
         size=1000, importance='critical')
    make(media, '备份/漫长的季节', verdict='keep', title_key='漫长的季节',
         size=1000, importance='critical')

    data = client.get('/api/dams/overview/').data
    # 同盘两份、没有跨介质副本 ⇒ 仍进备份风险
    assert data['cards']['backup_at_risk']['count'] == 2

    make(media_b, '剧/漫长的季节', verdict='keep', title_key='漫长的季节', size=1000)
    data = client.get('/api/dams/overview/').data
    # media_b 上有同名副本 ⇒ 不再算风险
    assert data['cards']['backup_at_risk']['count'] == 0


def test_on_single_point_media(client, media, media_b):
    media_b.is_single_point = False
    media_b.save()
    make(media, '录音', verdict='keep', title_key='录音')
    make(media_b, '照片', verdict='keep', title_key='照片')
    data = client.get('/api/dams/overview/').data
    assert data['cards']['on_single_point']['count'] == 1


def test_defer_overdue(client, media):
    make(media, '旧项目', verdict='defer', title_key='旧项目',
         review_on=date.today() - timedelta(days=3))
    make(media, '新项目', verdict='defer', title_key='新项目',
         review_on=date.today() + timedelta(days=3))
    data = client.get('/api/dams/overview/').data
    card = data['cards']['defer_overdue']
    assert card['count'] == 1
    assert card['items'][0]['rel_path'] == '旧项目'
    assert card['items'][0]['days_over'] == 3


def test_overview_delivers_verdict_questions(client):
    """判据四问由后端下发，前端不写死一份文案。"""
    data = client.get('/api/dams/overview/').data
    assert len(data['verdict_questions']) == 4
    assert {q['verdict'] for q in data['verdict_questions']} == {'purge', 'keep', 'defer'}


def test_freed_totals_count_only_purge_actions(client, media):
    r1 = make(media, 'a', size=100.0, verdict='purge', title_key='a')
    r2 = make(media, 'b', size=200.0, verdict='purge', title_key='b')
    services.mark_purged(r1)
    services.mark_purged(r2)
    data = client.get('/api/dams/overview/').data
    assert data['freed']['total_mb'] == pytest.approx(300.0)
    assert data['freed']['month_mb'] == pytest.approx(300.0)


# ══════════════════════════════════════════════════════════════════
# 查重
# ══════════════════════════════════════════════════════════════════


def test_recheck_finds_purged(client, media):
    r = make(media, '下载/漫长的季节', size=12000.0, verdict='purge',
             title_key='漫长的季节 1080p', verdict_reason='网上随时能下')
    services.mark_purged(r)

    resp = client.get('/api/dams/check/?q=漫长的季节')
    assert resp.status_code == 200
    assert resp.data['count'] == 1
    hit = resp.data['hits'][0]
    assert hit['purged_on'] == date.today().isoformat()
    assert hit['verdict_reason'] == '网上随时能下'
    assert hit['size_mb'] == 12000.0


def test_recheck_ignores_keep(client, media):
    make(media, '影视/漫长的季节', verdict='keep', title_key='漫长的季节')
    resp = client.get('/api/dams/check/?q=漫长的季节')
    assert resp.data['count'] == 0


def test_recheck_requires_two_chars(client):
    resp = client.get('/api/dams/check/?q=长')
    assert resp.status_code == 400


# ══════════════════════════════════════════════════════════════════
# 动作流水
# ══════════════════════════════════════════════════════════════════


def test_actions_are_append_only(client, media):
    r = make(media, '影视')
    services.decide(r, verdict='keep', title_key='影视总')
    action = DamsAction.objects.get(resource=r)

    # 根视图集只挂了 list + create，detail 路由根本不存在（404）；
    # 换成 ReadOnlyModelViewSet 会是 405 —— 两种都等价于「改不了」
    for method in ('put', 'patch', 'delete'):
        resp = getattr(client, method)(f'/api/dams/actions/{action.id}/', {}, format='json')
        assert resp.status_code in (404, 405), method


def test_action_list_carries_readable_labels(client, media):
    r = make(media, '影视', size=100.0)
    services.decide(r, verdict='purge', title_key='影视总')
    services.mark_purged(r, note='删了')
    data = client.get('/api/dams/actions/?action=purge').data
    rows = data['results'] if isinstance(data, dict) else data
    assert rows[0]['action_display'] == '清理'
    assert rows[0]['rel_path'] == '影视'
    assert rows[0]['media_name'] == '旧电脑'
    assert rows[0]['freed_mb'] == 100.0


# ══════════════════════════════════════════════════════════════════
# 介质
# ══════════════════════════════════════════════════════════════════


def test_media_list_has_no_pagination_and_display_labels(client, media):
    resp = client.get('/api/dams/media/')
    assert isinstance(resp.data, list), '介质只有三五块，加分页是负资产'
    row = resp.data[0]
    assert row['media_type_display'] == '旧电脑'
    assert row['scan_mode_display'] == '导出清单'
    assert row['can_write'] is False
