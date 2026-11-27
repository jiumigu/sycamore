"""一块介质上的多块盘（C: / D: / E:）互不覆盖。

用户的实际处境：旧电脑有 C/D/E 三个盘，每次只扫一个盘、各出一份清单。
2026-11-22 之前 `rel_path` 不带盘前缀，于是两个静默错误同时存在：

① `E:\\影视` 与 `D:\\影视` 撞成同一条记录 —— 后导入的把先导入的覆盖掉，
   大小、文件数、`last_scanned` 全变成后一份的，前一份的东西无声消失；
② 导入 C 盘清单时，diff 拿**全介质**记录来比，E 盘整批进 `removed`
   并被 `mark_vanished` —— 数据好好躺在盘上，台账说它没了。

这组测试守的是：盘标签进 `rel_path`，且 diff 只在**本盘**范围内比。
"""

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
    """一块介质 = 一台旧电脑。盘是它下面的分区，不是独立介质。"""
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
                'rel_path': rel,
                'size_mb': size,
                'own_size_mb': 0.0,
                'file_count': files,
                'mtime': '2026-11-01T09:30:00',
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


# ══════════════════════════════════════════════════════════
# 路径带盘前缀
# ══════════════════════════════════════════════════════════

def test_import_prefixes_rel_path_with_volume_label(client, media):
    report = do_import(client, media, manifest('E:', ('影视', 1200.0, 12)))

    assert report['root_label'] == 'E:'
    assert report['prefix'] == 'E:/'

    row = DamsResource.objects.get()
    assert row.rel_path == 'E:/影视'
    assert row.size_mb == 1200.0


def test_same_dir_name_on_two_volumes_stays_two_rows(client, media):
    """E 盘的「影视」和 D 盘的「影视」是两坨东西，不能合成一条。"""
    do_import(client, media, manifest('E:', ('影视', 1200.0, 12)))
    do_import(client, media, manifest('D:', ('影视', 800.0, 9)))

    paths = sorted(DamsResource.objects.values_list('rel_path', flat=True))
    assert paths == ['D:/影视', 'E:/影视']

    # 先导入的那条没被改小 —— 这正是「静默覆盖」的表现
    assert DamsResource.objects.get(rel_path='E:/影视').size_mb == 1200.0


def test_importing_one_volume_does_not_vanish_another(client, media):
    """导入 C 盘清单，绝不能把 E 盘的记录标成「已消失」。"""
    do_import(client, media, manifest('E:', ('影视', 1200.0, 12), ('资料', 300.0, 4)))

    report = do_import(client, media, manifest('C:', ('Windows', 40000.0, 900)))

    assert report['removed'] == [], 'E 盘的记录不该进 removed'
    assert DamsAction.objects.filter(action='vanished').count() == 0
    assert DamsResource.objects.filter(rel_path__startswith='E:/').count() == 2


def test_reimporting_same_volume_is_idempotent(client, media):
    payload = manifest('E:', ('影视', 1200.0, 12))
    do_import(client, media, payload)
    report = do_import(client, media, payload)

    assert report['added'] == []
    assert report['updated'] == []
    assert report['unchanged'] == 1
    assert DamsResource.objects.count() == 1


def test_volume_removal_only_reports_its_own_paths(client, media):
    """E 盘里少了一个目录 ⇒ 只报它，不牵连 D 盘。"""
    do_import(client, media, manifest('D:', ('影视', 800.0, 9)))
    do_import(client, media, manifest('E:', ('影视', 1200.0, 12), ('资料', 300.0, 4)))

    report = do_import(client, media, manifest('E:', ('影视', 1200.0, 12)))

    assert report['removed'] == ['E:/资料']
    assert DamsResource.objects.get(rel_path='D:/影视').size_mb == 800.0


def test_manifest_without_label_keeps_flat_paths(client, media):
    """没有盘标签的清单（手工拼的、老脚本产的）仍按原样落，不硬加前缀。"""
    report = do_import(client, media, manifest('', ('影视', 1200.0, 12)))

    assert report['prefix'] == ''
    assert DamsResource.objects.get().rel_path == '影视'


def test_dry_run_also_respects_prefix(client, media):
    """预览不写库，但差异必须按本盘范围算 —— 否则预览报「全盘消失」。"""
    do_import(client, media, manifest('E:', ('影视', 1200.0, 12)))

    report = do_import(client, media, manifest('C:', ('Windows', 40000.0, 900)), dry_run=True)

    assert report['removed'] == []
    assert report['added'] == ['C:/Windows']
    assert DamsResource.objects.count() == 1


# ══════════════════════════════════════════════════════════
# 浏览树顶层：盘节点
# ══════════════════════════════════════════════════════════

def test_tree_top_level_shows_volume_nodes(client, media):
    """清单里没有「E:」这一条记录，顶层得合成一个，否则一片空白。"""
    do_import(client, media, manifest(
        'E:', ('影视', 1200.0, 12), ('资料', 300.0, 4),
    ))
    do_import(client, media, manifest('D:', ('影视', 800.0, 9)))

    payload = client.get(f'/api/dams/resources/tree/?media={media.id}').json()
    rows = {row['name']: row for row in payload['rows']}

    assert set(rows) == {'E:', 'D:'}
    assert rows['E:']['virtual'] is True
    assert rows['E:']['id'] is None, '盘节点不能拿来判决'
    assert rows['E:']['rel_path'] == 'E:/'
    # 只累加盘下直接子项，父子递归大小相加会虚高
    assert rows['E:']['size_mb'] == 1500.0
    assert rows['E:']['has_children'] is True


def test_tree_drills_into_volume(client, media):
    do_import(client, media, manifest('E:', ('影视', 1200.0, 12), ('资料', 300.0, 4)))

    payload = client.get(f'/api/dams/resources/tree/?media={media.id}&prefix=E:/').json()

    assert payload['prefix'] == 'E:'
    assert {row['name'] for row in payload['rows']} == {'影视', '资料'}
    assert all(row['rel_path'].startswith('E:/') for row in payload['rows'])
    assert [c['name'] for c in payload['breadcrumbs']] == ['E:']


def test_tree_summary_does_not_count_volume_as_unjudged(client, media):
    """「本层未判」数的是可判决的目录，盘节点不算一项。"""
    do_import(client, media, manifest('E:', ('影视', 1200.0, 12)))

    payload = client.get(f'/api/dams/resources/tree/?media={media.id}').json()

    assert payload['summary']['local_count'] == 1
    assert payload['summary']['local_unjudged'] == 0


# ══════════════════════════════════════════════════════════
# 前缀工具本身
# ══════════════════════════════════════════════════════════

@pytest.mark.parametrize('label,expected', [
    ('E:', 'E:/'),
    (' E: ', 'E:/'),
    ('E:/', 'E:/'),
    # 不是一个盘符，就是一个叫 E 的目录名 —— 后端不替它补冒号，那是扫描器的活
    ('E', 'E/'),
    ('Seagate', 'Seagate/'),
    ('', ''),
    (None, ''),
])
def test_root_prefix(label, expected):
    assert services.root_prefix(label) == expected


@pytest.mark.parametrize('raw,expected', [
    ('E:\\003-成果库', 'E:/003-成果库'),
    ('e:/资料/', 'E:/资料'),
    ('影视/繁花', '影视/繁花'),
    ('  /影视/  ', '影视'),
])
def test_normalize_rel_path(raw, expected):
    assert services.normalize_rel_path(raw) == expected


# ══════════════════════════════════════════════════════════
# 概览：盲区与逐盘汇总
# ══════════════════════════════════════════════════════════

def test_blind_spot_still_counts_prefixed_top_level(client, media):
    """盘前缀是斜杠，不能再用「不含斜杠」判顶层 —— 那样已登记恒为 0。

    表现会很「合理」：盲区 = 整盘容量，像在说「这块盘都还没登记」。
    """
    do_import(client, media, manifest(
        'E:', ('影视', 1200.0, 12), ('影视/漫长的季节', 1000.0, 10),
    ))

    body = client.get('/api/dams/overview/').json()
    row = next(m for m in body['media'] if m['id'] == media.id)

    # 只算盘下直接子项：父子递归大小相加会虚高
    assert row['registered_mb'] == 1200.0
    assert row['blind_mb'] == 1500 * 1024 - 1200.0
    assert row['resource_count'] == 2


def test_overview_rolls_up_per_volume(client, media):
    do_import(client, media, manifest('E:', ('影视', 1200.0, 12), ('资料', 300.0, 4)))
    do_import(client, media, manifest('D:', ('备份', 500.0, 3)))

    body = client.get('/api/dams/overview/').json()
    row = next(m for m in body['media'] if m['id'] == media.id)
    vols = {v['label']: v for v in row['volumes']}

    assert set(vols) == {'E:', 'D:'}
    assert vols['E:']['count'] == 2
    assert vols['E:']['top_size_mb'] == 1500.0
    assert vols['E:']['unjudged'] == 2
    assert vols['D:']['count'] == 1
    assert vols['E:']['last_scanned'] is not None


def test_overview_groups_labelless_rows_last(client, media):
    """老清单 / 手工登记的裸路径归到空标签，排在盘节点后面。"""
    do_import(client, media, manifest('E:', ('影视', 1200.0, 12)))
    do_import(client, media, manifest('', ('零散', 10.0, 1)))

    body = client.get('/api/dams/overview/').json()
    row = next(m for m in body['media'] if m['id'] == media.id)

    assert [v['label'] for v in row['volumes']] == ['E:', '']


def test_over_capacity_is_reported_not_hidden(client, media):
    """三块盘合进一块介质、容量只填了其中一块 ⇒ 必须说出来。

    不说的话盲区被 `max(...,0)` 压成 0，看起来像「刚好装满」，
    而实际是「填的量根本装不下」。这是把 0 当缺数的老毛病换了个地方。
    """
    do_import(client, media, manifest('E:', ('影视', 1200.0, 12)))
    do_import(client, media, manifest('D:', ('备份', 900.0, 3)))

    # 把容量调到比登记量小
    media.capacity_gb = 1
    media.save(update_fields=['capacity_gb'])

    body = client.get('/api/dams/overview/').json()
    row = next(m for m in body['media'] if m['id'] == media.id)

    assert row['blind_mb'] == 0.0
    assert row['over_capacity'] is True
    assert row['over_mb'] == 2100.0 - 1024.0


def test_not_over_capacity_by_default(client, media):
    do_import(client, media, manifest('E:', ('影视', 1200.0, 12)))
    body = client.get('/api/dams/overview/').json()
    row = next(m for m in body['media'] if m['id'] == media.id)

    assert row['over_capacity'] is False
    assert row['over_mb'] is None


def test_scanning_a_subdir_does_not_vanish_rest_of_volume(client, media):
    """先扫整盘、再扫某个子目录 —— 盘上其余部分不能被标成「清单里不再出现」。

    这是最容易撞上的顺序：今天先整盘跑一次，明天只想重扫某个大目录。
    比对范围若只按盘（`E:/`），第二天就会把整盘其余部分判成消失。
    """
    do_import(client, media, manifest('E:', ('影视', 1200.0, 12), ('003-成果库', 800.0, 5)))

    sub = manifest('E:', ('003-成果库/ONEDAY', 800.0, 5))
    sub['root_subpath'] = '003-成果库'
    report = do_import(client, media, sub)

    assert report['scope'] == 'E:/003-成果库/'
    assert report['removed'] == [], '子目录之外的东西不该进 removed'
    assert DamsAction.objects.filter(action='vanished').count() == 0
    assert DamsResource.objects.filter(rel_path='E:/影视').exists()
    assert DamsResource.objects.filter(rel_path='E:/003-成果库/ONEDAY').exists()


@pytest.mark.parametrize('payload,expected', [
    ({'root_label': 'E:'}, 'E:/'),
    ({'root_label': 'E:', 'root_subpath': ''}, 'E:/'),
    ({'root_label': 'E:', 'root_subpath': '003-成果库'}, 'E:/003-成果库/'),
    ({'root_label': 'E:', 'root_subpath': '003-成果库/影视'}, 'E:/003-成果库/影视/'),
    ({'root_label': 'Seagate', 'root_subpath': '资料'}, 'Seagate/资料/'),
    # 老脚本没有 root_label：不划分范围，行为与加前缀之前一致
    ({}, ''),
])
def test_import_scope(payload, expected):
    assert services.import_scope(payload) == expected


# ══════════════════════════════════════════════════════════
# 只扫某个子目录（从未扫过整盘）
# ══════════════════════════════════════════════════════════
#
# 用户的真实节奏：旧电脑上 D 盘很大，某次只想重扫 `D:\照片`，
# 从来没跑过整盘。此时清单里的最浅路径是 `D:/照片/2024` —— 三段，
# 而「盘下第一段」的判据一条都命中不了，于是：
#   ① 浏览树顶层空白（人会以为清单没导进来）
#   ② 已登记 0、盲区 = 整盘容量（页面看着还挺合理）
# 两个都是静默的。这组测试守的是「按路径推层级，不按固定段数假设」。

def _subdir_manifest(label, sub, *rows):
    payload = manifest(label, *rows)
    payload['root_subpath'] = sub
    return payload


def test_only_subdir_scanned_tree_is_not_blank(client, media):
    do_import(client, media, _subdir_manifest(
        'D:', '照片', ('照片/2024', 500.0, 5), ('照片/2025', 300.0, 3),
    ))

    payload = client.get(f'/api/dams/resources/tree/?media={media.id}').json()

    assert payload['rows'], '只扫了 D:\\照片 也不该一片空白'
    assert [r['name'] for r in payload['rows']] == ['D:']
    assert payload['rows'][0]['virtual'] is True


def test_only_subdir_scanned_can_drill_two_levels(client, media):
    """盘节点 → 目录节点，两层都能下钻（`D:/照片` 自己没记录也不断链）。"""
    do_import(client, media, _subdir_manifest(
        'D:', '照片', ('照片/2024', 500.0, 5), ('照片/2025', 300.0, 3),
    ))

    volume = client.get(
        f'/api/dams/resources/tree/?media={media.id}&prefix=D:/'
    ).json()
    assert [r['name'] for r in volume['rows']] == ['照片']
    assert volume['rows'][0]['rel_path'] == 'D:/照片'
    assert volume['rows'][0]['virtual'] is True, '没有自己的记录 ⇒ 只能合成'
    assert volume['rows'][0]['size_mb'] == 800.0, '两段之和，不是父子叠算'

    inside = client.get(
        f'/api/dams/resources/tree/?media={media.id}&prefix=D:/照片'
    ).json()
    assert {r['name'] for r in inside['rows']} == {'2024', '2025'}
    assert all(r['id'] is not None for r in inside['rows']), '这一层是真实记录，要能判'
    assert [c['name'] for c in inside['breadcrumbs']] == ['D:', '照片']


def test_only_subdir_scanned_registered_is_not_zero(client, media):
    do_import(client, media, _subdir_manifest(
        'D:', '照片', ('照片/2024', 500.0, 5), ('照片/2025', 300.0, 3),
    ))

    body = client.get('/api/dams/overview/').json()
    row = next(m for m in body['media'] if m['id'] == media.id)

    assert row['registered_mb'] == 800.0, '已登记 0 会把盲区说成整盘容量'
    assert row['blind_mb'] == 1500 * 1024 - 800.0
    vols = {v['label']: v for v in row['volumes']}
    assert vols['D:']['top_size_mb'] == 800.0


def test_whole_volume_after_subdir_does_not_double_count(client, media):
    """先只扫子目录、再扫整盘：已登记量不能变成两倍。

    子目录那一次的 `D:/照片/2024` 会被整盘清单里的 `D:/照片` 覆盖 ——
    父目录的 size 已含子目录，两条都算就是虚高。
    """
    do_import(client, media, _subdir_manifest(
        'D:', '照片', ('照片/2024', 500.0, 5), ('照片/2025', 300.0, 3),
    ))
    do_import(client, media, manifest(
        'D:', ('照片', 800.0, 8), ('照片/2024', 500.0, 5), ('照片/2025', 300.0, 3),
    ))

    body = client.get('/api/dams/overview/').json()
    row = next(m for m in body['media'] if m['id'] == media.id)

    assert row['registered_mb'] == 800.0
    # 整盘清单到了 ⇒ `D:/照片` 有了自己的记录，能判了
    tree = client.get(
        f'/api/dams/resources/tree/?media={media.id}&prefix=D:/'
    ).json()
    assert tree['rows'][0].get('virtual', False) is False
    assert tree['rows'][0]['id'] is not None


# ══════════════════════════════════════════════════════════
# 求和口径本身
# ══════════════════════════════════════════════════════════

@pytest.mark.parametrize('paths,expected', [
    # 整盘扫：只算盘下第一段
    (['E:/影视', 'E:/影视/漫长的季节', 'E:/资料'], {'E:/影视', 'E:/资料'}),
    # 只扫子目录：最浅的那条就是起点
    (['D:/照片/2024', 'D:/照片/2025'], {'D:/照片/2024', 'D:/照片/2025'}),
    # 有祖先就不算后代（否则父子叠算虚高）
    (['D:/照片', 'D:/照片/2024'], {'D:/照片'}),
    # 同名前缀不是祖先：`照片2` 不能被 `照片` 吃掉
    (['D:/照片', 'D:/照片2'], {'D:/照片', 'D:/照片2'}),
    ([], set()),
])
def test_cover_paths(paths, expected):
    assert set(services.cover_paths(paths)) == expected
