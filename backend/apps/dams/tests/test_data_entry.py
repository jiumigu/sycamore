"""数字资产 —— 三个「数据怎么进来」的入口。

这三条路曾全是断头路：`scan_mode` 是个三选一，但选完没有任何对应动作 ——
「导出清单」没有导入入口（只有命令行），「手工填写」在只读视图集上根本不存在。
这组测试守的是补上之后不会退化：

① 预览（dry_run）**一个字都不写库**；
② 页面导入与命令行是同一个 service（schema 校验也只有一份）；
③ 手工登记落 `unjudged`，且 `last_scanned` 必须为空（它不是扫出来的）；
④ 绝对路径拦在入口（存进去换机就是死字符串）。
"""

from datetime import date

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


def manifest(*rows, schema='dams-manifest/1'):
    return {
        'schema': schema,
        'scanned_at': '2026-11-22T10:00:00',
        'entries': [
            {
                'rel_path': rel,
                'size_mb': size,
                'own_size_mb': own,
                'file_count': files,
                'mtime': '2026-11-01T09:30:00',
            }
            for rel, size, own, files in rows
        ],
    }


# ══════════════════════════════════════════════════════════
# 扫描引导：三种取数方式各自有「下一步」
# ══════════════════════════════════════════════════════════

def test_scan_guide_covers_all_three_modes(client):
    for mode in ('direct', 'export', 'manual'):
        resp = client.get(f'/api/dams/scan-guide/?mode={mode}')
        assert resp.status_code == 200, mode
        body = resp.json()
        assert body['mode'] == mode
        assert body['steps'], f'{mode} 必须给步骤，否则还是一条断头路'

    # manual 拿不到清单，不能假装有命令
    assert client.get('/api/dams/scan-guide/?mode=manual').json()['supported'] is False
    assert client.get('/api/dams/scan-guide/?mode=export').json()['supported'] is True


def test_scan_guide_ships_command_templates(client):
    """命令模板由后端下发，前端只替换 {root} —— 前端不拼参数。"""
    body = client.get('/api/dams/scan-guide/?mode=export').json()
    variants = body['variants']
    assert {v['platform'] for v in variants} == {'windows', 'posix'}
    for variant in variants:
        assert '{root}' in variant['template']
        assert 'dams_scan.py' in variant['template']
        assert variant['placeholder']


def test_scan_guide_rejects_unknown_mode(client):
    resp = client.get('/api/dams/scan-guide/?mode=lol')
    assert resp.status_code == 400
    assert '未知的取数方式' in resp.json()['detail']


def test_scan_script_is_downloadable(client):
    """脚本本体必须能直接下走 —— 要扫的机器上常常没有这个仓库。

    2026-11-22 真机：旧电脑装了 Python 但没有仓库，
    `python scripts\\dams_scan.py "E:\\003-成果库"` 两次都报 `can't open file`。
    只给命令不给文件，和「只给判决按钮不给理由输入框」是同一种断头路。
    """
    resp = client.get('/api/dams/scan-script/')

    assert resp.status_code == 200
    assert 'attachment' in resp['Content-Disposition']
    assert 'dams_scan.py' in resp['Content-Disposition']
    assert resp['Content-Length'] == str(len(resp.content))

    body = resp.content.decode('utf-8')
    assert body.startswith('#!'), '下发的应该是可执行脚本，不是占位文本'
    assert 'dams-manifest/1' in body, '产出的清单版本要与后端校验的一致'
    assert '--max-depth' in body
    assert 'shutil.rmtree' not in body, '脚本承诺只读，不该有删除操作'


def test_scan_commands_run_from_download_dir(client):
    """命令要在「下载文件夹」里就能跑，不能写 `scripts/dams_scan.py`。

    `scripts/` 前缀只在有仓库的机器上成立；旧电脑只装了 Python。
    Windows 还必须 `cd /d` —— 不带 `/d` 从 E: 切不到 C:，cd 会静默失败留在原地。
    """
    for mode in ('direct', 'export'):
        body = client.get(f'/api/dams/scan-guide/?mode={mode}').json()
        assert body['variants'], f'{mode} 有命令可用就不能交白卷'
        for variant in body['variants']:
            label = f'{mode}/{variant["platform"]}'
            assert 'scripts' not in variant['template'], f'{label} 又写回仓库路径了'
            assert 'Downloads' in variant['template'], f'{label} 得先 cd 到下载目录'

        windows = next(v for v in body['variants'] if v['platform'] == 'windows')
        assert 'cd /d ' in windows['template'], 'Windows 跨盘 cd 必须带 /d'


# ══════════════════════════════════════════════════════════
# 导入：预览不写库、导入幂等
# ══════════════════════════════════════════════════════════

def test_import_dry_run_writes_nothing(client, media):
    payload = manifest(
        ('影视/漫长的季节', 1200.0, 0.0, 12),
        ('影视/繁花', 800.0, 0.0, 9),
    )
    resp = client.post(
        f'/api/dams/media/{media.id}/import/',
        {'manifest': payload, 'dry_run': True},
        format='json',
    )
    assert resp.status_code == 200
    report = resp.json()
    assert len(report['added']) == 2
    assert report['dry_run'] is True
    assert DamsResource.objects.count() == 0, '预览必须一个字都不写库'
    media.refresh_from_db()
    assert media.last_scanned_at is None


def test_import_commits_then_is_idempotent(client, media):
    payload = manifest(
        ('影视/漫长的季节', 1200.0, 0.0, 12),
        ('影视/繁花', 800.0, 0.0, 9),
    )
    first = client.post(
        f'/api/dams/media/{media.id}/import/', {'manifest': payload}, format='json',
    )
    assert first.status_code == 200
    assert len(first.json()['added']) == 2

    rows = DamsResource.objects.filter(media=media)
    assert rows.count() == 2
    assert all(r.verdict == 'unjudged' for r in rows)
    assert all(r.last_scanned == date.today() for r in rows)

    media.refresh_from_db()
    assert media.last_scanned_at == date.today(), '导入成功要更新介质的最后扫描日'

    second = client.post(
        f'/api/dams/media/{media.id}/import/', {'manifest': payload}, format='json',
    )
    assert second.json()['added'] == []
    assert second.json()['unchanged'] == 2
    assert DamsResource.objects.filter(media=media).count() == 2


def test_import_rejects_bad_schema_without_writing(client, media):
    payload = manifest(('影视/x', 1.0, 0.0, 1), schema='dams-manifest/0')
    resp = client.post(
        f'/api/dams/media/{media.id}/import/', {'manifest': payload}, format='json',
    )
    assert resp.status_code == 400
    assert '清单格式不对' in resp.json()['detail']
    assert DamsResource.objects.count() == 0


def test_import_flags_resurfaced_on_second_scan(client, media):
    """清过的东西又出现在清单里 —— 这是「重复下载」唯一能被抓到的时机。"""
    services.import_manifest(media, manifest(('影视/老片', 500.0, 0.0, 3)))
    row = DamsResource.objects.get(media=media, rel_path='影视/老片')
    services.decide(row, verdict='purge', reason='看过不再留', title_key='老片')
    services.mark_purged(row, note='已删')

    report = services.import_manifest(media, manifest(('影视/老片', 500.0, 0.0, 3)))
    assert report['resurfaced'] == ['影视/老片']


# ══════════════════════════════════════════════════════════
# 手工登记：给导不出清单的介质兜底
# ══════════════════════════════════════════════════════════

def test_manual_creates_unjudged_without_last_scanned(client, media):
    resp = client.post(
        '/api/dams/resources/manual/',
        {'media': media.id, 'rel_path': '影视/漫长的季节', 'size_mb': 1200.0, 'file_count': 12},
        format='json',
    )
    assert resp.status_code == 201, resp.content
    body = resp.json()
    assert body['rel_path'] == '影视/漫长的季节'
    assert body['verdict'] == 'unjudged'

    row = DamsResource.objects.get(pk=body['id'])
    assert row.first_seen == date.today()
    # 🔴 不是扫出来的 ⇒ 不能说「今天扫过它」，新鲜度全靠这个字段
    assert row.last_scanned is None


def test_manual_normalizes_surrounding_slashes(client, media):
    resp = client.post(
        '/api/dams/resources/manual/',
        {'media': media.id, 'rel_path': '  影视/繁花/  '},
        format='json',
    )
    assert resp.status_code == 201
    assert resp.json()['rel_path'] == '影视/繁花'


@pytest.mark.parametrize('bad', ['/Volumes/Seagate/影视', '~/Downloads', '   ', 'D:', 'D:\\'])
def test_manual_rejects_absolute_and_bare_drive(client, media, bad):
    """绝对路径与「只有盘符」都要拦。

    `D:/资料` 不在此列 —— 一块介质上有多块盘，`rel_path` 必须能带盘前缀
    （见 `test_manual_keeps_drive_prefix`）。要拦的是「写到根就没了」的那种。
    """
    resp = client.post(
        '/api/dams/resources/manual/',
        {'media': media.id, 'rel_path': bad},
        format='json',
    )
    assert resp.status_code == 400, bad
    assert DamsResource.objects.count() == 0


def test_manual_keeps_drive_prefix(client, media):
    """「E盘里的影视」要能登记，且反斜杠归一成正斜杠。

    旧电脑有 C/D/E 三块盘，`影视` 这种裸路径在两块盘上撞成同一条记录 ——
    后导入的静默覆盖先导入的。所以盘前缀必须保留。
    """
    resp = client.post(
        '/api/dams/resources/manual/',
        {'media': media.id, 'rel_path': 'e:\\003-成果库\\影视\\'},
        format='json',
    )
    assert resp.status_code == 201
    assert resp.json()['rel_path'] == 'E:/003-成果库/影视'


def test_manual_duplicate_is_409_not_500(client, media):
    """撞唯一约束是 500，这里要的是一句人话。"""
    payload = {'media': media.id, 'rel_path': '影视/繁花'}
    assert client.post('/api/dams/resources/manual/', payload, format='json').status_code == 201
    again = client.post('/api/dams/resources/manual/', payload, format='json')
    assert again.status_code == 409
    assert '已经登记过' in again.json()['detail']
    assert DamsResource.objects.count() == 1


def test_manual_rejects_negative_size(client, media):
    resp = client.post(
        '/api/dams/resources/manual/',
        {'media': media.id, 'rel_path': '影视/x', 'size_mb': -1},
        format='json',
    )
    assert resp.status_code == 400


def test_manual_does_not_append_scan_action(client, media):
    """登记不是「对它做了什么」，不该在动作流水里留 `scan`。"""
    client.post(
        '/api/dams/resources/manual/',
        {'media': media.id, 'rel_path': '影视/x'},
        format='json',
    )
    assert DamsAction.objects.count() == 0
