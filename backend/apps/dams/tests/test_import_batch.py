"""导入对账：每次导入落一条批次，回答「这次多了/少了多少条、多少个文件」。

用户的原话：「我还希望能看到本次清理减了多少个文件，删除了多少个文件，
新增了多少个文件」。改造前这三个数都拿不到：

| 想知道的 | 改造前 | 为什么拿不到 |
|---|---|---|
| 新增多少 | 只有 `added` 这个路径列表 | 新增路径只落在 `dams_resource`，没有留痕载体 |
| 少了多少 | 只有一条条 `vanished` 路径 | 没有合计，也看不出每条带走几个文件 |
| 净变化 | 无 | 两个数都不存在 |

这组测试守四件事：
1. 条数 ≠ 文件数：一条目录可能是 5000 个文件，两个数分开存；
2. 文件数只在**覆盖集**上求和：父子都加会把同一批文件算两三遍；
3. `null` ≠ `0`：清单里缺 `file_count` ⇒ 文件数是 `None`，不是 0；
4. 消失条目的文件数是**快照**：路径后来重新出现、资源行被重扫覆盖，
   历史流水不许跟着变。
"""

from datetime import timedelta

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.dams import services
from apps.dams.models import DamsAction, DamsImportBatch, DamsMedia, DamsResource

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


def manifest(label, *rows, sub_path=''):
    """rows: (rel_path, size_mb, file_count)；`file_count=None` 表示清单没带。"""
    payload = {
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
    if sub_path:
        payload['root_subpath'] = sub_path
    return payload


def do_import(client, media, payload, dry_run=False):
    resp = client.post(
        f'/api/dams/media/{media.id}/import/',
        {'manifest': payload, 'dry_run': dry_run},
        format='json',
    )
    assert resp.status_code == 200, resp.content
    return resp.json()


def _judge(*rel_paths, verdict='keep'):
    """给消失前的资源判过。

    🔴 自 v3.68.7 起「不再出现」分两类：未判的直接删台账行、判过的保留 + 记
    `vanished`。这组测试守的是「判过消失目录」的 vanished 快照 / 去重 / 批次行为，
    所以得先把消失的那条判过，否则它会被自动删、根本不会记 vanished。
    """
    for rel in rel_paths:
        DamsResource.objects.filter(rel_path=rel).update(verdict=verdict)


# ══════════════════════════════════════════════════════════
# 求和口径
# ══════════════════════════════════════════════════════════

def test_first_import_counts_parent_once(client, media):
    """父子都在清单里时，文件数只按父目录算一次。

    扫描器扫一个目录会同时输出根目录和整棵子树（`影视`、`影视/01-动漫`
    都在 `entries` 里）。全加一遍 100+50+30=180，实际只有 100 个文件。
    """
    report = do_import(client, media, manifest(
        'E:',
        ('影视', 1000.0, 100),
        ('影视/01-动漫', 500.0, 50),
        ('影视/01-动漫/剧', 300.0, 30),
    ))
    stats = report['stats']
    assert stats['added_items'] == 3          # 条数：三条都在台账里
    assert stats['added_files'] == 100        # 文件数：只有父目录那 100 个
    assert stats['added_mb'] == 1000.0
    assert stats['net_files'] == 100


def test_subdir_scan_does_not_double_count_root(client, media):
    """扫子目录时清单里同时有 `照片` 和 `照片/2024`：文件数还是 100，不是 160。"""
    report = do_import(client, media, manifest(
        'D:',
        ('照片', 1000.0, 100),
        ('照片/2024', 600.0, 60),
        sub_path='照片',
    ))
    assert report['stats']['added_items'] == 2
    assert report['stats']['added_files'] == 100


def test_new_parent_does_not_recount_known_children(client, media):
    """先按子目录扫，再扫整盘：父目录是「新增」，但它里面的子目录早就在册。

    不扣掉就变成「这次新增 100 个文件」，而盘上一个文件都没多。
    """
    DamsResource.objects.create(
        media=media, rel_path='D:/照片/2024', kind='dir',
        size_mb=600.0, file_count=60,
    )
    report = do_import(client, media, manifest(
        'D:',
        ('照片', 1000.0, 100),
        ('照片/2024', 600.0, 60),
    ))
    assert report['added'] == ['D:/照片']
    assert report['stats']['added_files'] == 40      # 100 − 60
    assert report['stats']['added_mb'] == 400.0      # 1000 − 600


def test_missing_file_count_is_null_not_zero(client, media):
    """清单没带 `file_count` ⇒ 文件数 `None`。

    0 会被读成「这次一个文件都没变」，而实际是「不知道」。
    """
    report = do_import(client, media, manifest(
        'E:', ('影视', 1000.0, None),
    ))
    stats = report['stats']
    assert stats['added_items'] == 1
    assert stats['added_files'] is None
    assert stats['added_mb'] == 1000.0
    assert stats['net_files'] is None


def test_removed_counts_files_and_size(client, media):
    """消失的条目要报出「带走了多少文件 / 多少 MB」，不是只有一个路径。"""
    do_import(client, media, manifest(
        'E:', ('影视', 1000.0, 100), ('影视/01-动漫', 500.0, 50),
    ))
    report = do_import(client, media, manifest('E:', ('影视', 1000.0, 100)))

    stats = report['stats']
    assert stats['removed_items'] == 1          # 只算真消失的那条
    assert stats['removed_files'] == 50
    assert stats['removed_mb'] == 500.0
    assert stats['added_items'] == 0
    assert stats['net_files'] == -50


def test_net_includes_in_place_shrink(client, media):
    """净变化 = 新增 − 不再出现 + 目录内变多 − 目录内变少。

    老实现直接算 `新增 − 不再出现`：这一批里「影视」从 100 掉到 90，
    页面上净变化却报 20（只有音乐那 20 个新增），少的 10 个文件凭空消失。
    """
    do_import(client, media, manifest('E:', ('影视', 1000.0, 100)))
    report = do_import(client, media, manifest(
        'E:', ('影视', 900.0, 90), ('音乐', 200.0, 20),
    ))
    stats = report['stats']
    assert (stats['added_files'], stats['removed_files']) == (20, 0)
    assert stats['shrunk_files'] == 10
    assert stats['grown_files'] == 0
    assert stats['net_files'] == 10          # 20 − 0 + 0 − 10


# ══════════════════════════════════════════════════════════
# 批次落库
# ══════════════════════════════════════════════════════════

def test_import_creates_batch_with_scope(client, media):
    do_import(client, media, manifest('E:', ('影视', 1000.0, 100)))
    batch = DamsImportBatch.objects.get()
    assert batch.media_id == media.id
    assert batch.root_label == 'E:'
    assert batch.prefix == 'E:/'
    assert batch.scope == 'E:/'
    assert batch.entry_count == 1
    assert batch.added_items == 1
    assert batch.added_files == 100


def test_each_import_is_its_own_batch(client, media):
    """两次导入两条批次 —— 后一次不许覆盖前一次，否则「上次少了多少」无从对账。"""
    do_import(client, media, manifest('E:', ('影视', 1000.0, 100)))
    do_import(client, media, manifest('E:', ('音乐', 200.0, 20)))
    assert DamsImportBatch.objects.count() == 2


def test_dry_run_writes_nothing_but_still_reports(client, media):
    report = do_import(client, media, manifest('E:', ('影视', 1000.0, 100)), dry_run=True)
    assert report['stats']['added_files'] == 100
    assert report['batch'] is None
    assert DamsImportBatch.objects.count() == 0
    assert DamsAction.objects.count() == 0


def test_vanished_action_carries_snapshot_and_batch(client, media):
    do_import(client, media, manifest('E:', ('影视', 1000.0, 100)))
    _judge('E:/影视')
    report = do_import(client, media, manifest('E:', ('音乐', 200.0, 20)))

    action = DamsAction.objects.get(action='vanished')
    assert action.file_count == 100
    assert action.size_mb == 1000.0
    assert action.batch_id == report['batch']
    assert action.freed_mb is None      # 已不在 ≠ 腾出：可能只是改名或移走


def test_vanished_snapshot_does_not_follow_later_rescans(client, media):
    """路径后来又出现、被重扫改成 5 个文件 —— 历史那条「带走 100 个」不能变。

    读资源行就会变（这正是「同一条记录昨天说 30 个、今天说 3 个」的来源）。
    """
    do_import(client, media, manifest('E:', ('影视', 1000.0, 100)))
    _judge('E:/影视')
    do_import(client, media, manifest('E:', ('音乐', 200.0, 20)))
    do_import(client, media, manifest('E:', ('影视', 50.0, 5), ('音乐', 200.0, 20)))

    action = DamsAction.objects.get(action='vanished')
    action.refresh_from_db()
    assert action.file_count == 100
    assert DamsResource.objects.get(rel_path='E:/影视').file_count == 5


def test_scope_only_compares_its_own_volume(client, media):
    """导 E 盘清单不许把 D 盘记录算成「消失」。"""
    do_import(client, media, manifest('D:', ('影视', 1000.0, 100)))
    report = do_import(client, media, manifest('E:', ('影视', 300.0, 30)))
    assert report['stats']['removed_items'] == 0
    assert report['stats']['removed_files'] == 0


# ══════════════════════════════════════════════════════════
# 「仍不在」≠「这次消失」：同一段消失只记一次
# ══════════════════════════════════════════════════════════
# 资源行不会因为消失而删除，所以只要它一直不回来，每次导入都会重新
# 落进 removed。不去重的话：一条路径消失一次、流水里出现 N 次
# （实测同一天导两次，17 个路径各记两条），对账数字也跟着重复。

def test_second_import_does_not_repeat_vanished(client, media):
    do_import(client, media, manifest('E:', ('影视', 1000.0, 100)))
    _judge('E:/影视')
    first = do_import(client, media, manifest('E:', ('音乐', 200.0, 20)))
    second = do_import(client, media, manifest('E:', ('音乐', 200.0, 20)))

    assert first['stats']['removed_items'] == 1
    # 第二次：同一条路径仍然不在，但这件事上次已经记过
    assert second['stats']['removed_items'] == 0
    assert second['stats']['removed_files'] == 0
    assert second['stats']['removed_mb'] == 0
    assert second['removed'] == []
    assert second['removed_repeat'] == 1
    # 流水里只有一条：不是「并排两行一模一样」
    assert DamsAction.objects.filter(action='vanished').count() == 1
    # 净变化也不许因为重复计数变成负数
    assert second['stats']['net_files'] == 0


def test_many_still_gone_paths_are_not_recounted(client, media):
    """整批仍然不在的，第二次一条都不许重记（批量预取的那条路径）。"""
    do_import(client, media, manifest(
        'E:', ('影视', 1000.0, 100), ('音乐', 200.0, 20), ('照片', 300.0, 30),
    ))
    _judge('E:/影视', 'E:/音乐')
    do_import(client, media, manifest('E:', ('照片', 300.0, 30)))
    second = do_import(client, media, manifest('E:', ('照片', 300.0, 30)))

    assert DamsAction.objects.filter(action='vanished').count() == 2
    assert second['removed_repeat'] == 2
    assert second['stats']['removed_items'] == 0


def test_come_back_then_gone_again_is_a_new_event(client, media):
    """消失 → 重新出现 → 再消失，是两件事，各记一条。

    判据是「最后一次被清单扫到」与「上次消失日」比：中途出现过就没法省。
    """
    do_import(client, media, manifest('E:', ('影视', 1000.0, 100)))
    _judge('E:/影视')
    do_import(client, media, manifest('E:', ('音乐', 200.0, 20)))
    # 上次消失挪到昨天，资源今天被扫到过 —— 就是「昨天没了、今天回来又没了」
    DamsAction.objects.filter(action='vanished').update(
        acted_on=timezone.localdate() - timedelta(days=1),
    )

    report = do_import(client, media, manifest('E:', ('音乐', 200.0, 20)))
    assert report['stats']['removed_items'] == 1
    assert DamsAction.objects.filter(action='vanished').count() == 2


def test_repeat_count_is_zero_on_first_disappearance(client, media):
    do_import(client, media, manifest('E:', ('影视', 1000.0, 100)))
    report = do_import(client, media, manifest('E:', ('音乐', 200.0, 20)))
    assert report['removed_repeat'] == 0


def test_dry_run_reports_repeat_without_writing(client, media):
    """预览也要区分「这次消失」和「仍然不在」，否则导前提示全是虚数。"""
    do_import(client, media, manifest('E:', ('影视', 1000.0, 100)))
    _judge('E:/影视')
    do_import(client, media, manifest('E:', ('音乐', 200.0, 20)))
    before = DamsAction.objects.count()

    report = do_import(client, media, manifest('E:', ('音乐', 200.0, 20)), dry_run=True)
    assert report['stats']['removed_items'] == 0
    assert report['removed_repeat'] == 1
    assert DamsAction.objects.count() == before


# ══════════════════════════════════════════════════════════
# 接口
# ══════════════════════════════════════════════════════════

def test_batch_list_is_paginated_and_newest_first(client, media):
    do_import(client, media, manifest('E:', ('影视', 1000.0, 100)))
    do_import(client, media, manifest('E:', ('音乐', 200.0, 20)))

    data = client.get('/api/dams/import-batches/').json()
    assert data['count'] == 2
    assert data['results'][0]['added_items'] == 1
    assert data['results'][0]['media_name'] == '旧电脑'
    # 净变化由后端给，前端不再算一遍：这次 20 个新增 − 100 个消失 = −80
    assert data['results'][0]['net_files'] == -80


def test_batch_detail_lists_vanished_items(client, media):
    do_import(client, media, manifest('E:', ('影视', 1000.0, 100)))
    _judge('E:/影视')
    report = do_import(client, media, manifest('E:', ('音乐', 200.0, 20)))

    data = client.get(f'/api/dams/import-batches/{report["batch"]}/').json()
    items = data['items']
    assert items['total'] == 1
    assert items['rows'][0]['rel_path'] == 'E:/影视'
    assert items['rows'][0]['file_count'] == 100
    assert items['rows'][0]['size_mb'] == 1000.0


def test_batch_detail_items_sorted_by_size(client, media):
    do_import(client, media, manifest(
        'E:', ('小片', 10.0, 1), ('大片', 900.0, 3),
    ))
    _judge('E:/小片', 'E:/大片')
    report = do_import(client, media, manifest('E:', ('留着', 1.0, 1)))

    rows = client.get(f'/api/dams/import-batches/{report["batch"]}/').json()['items']['rows']
    assert [r['rel_path'] for r in rows] == ['E:/大片', 'E:/小片']


def test_batch_list_filters_by_media(client, media):
    other = DamsMedia.objects.create(
        name='aigo 1TB', media_type='external', scan_mode='export',
        can_write=True, is_single_point=True, capacity_gb=1000,
    )
    do_import(client, media, manifest('E:', ('影视', 1000.0, 100)))
    do_import(client, other, manifest('F:', ('影视', 1000.0, 100)))

    data = client.get(f'/api/dams/import-batches/?media={media.id}').json()
    assert data['count'] == 1
    assert data['results'][0]['media'] == media.id


def test_batch_is_immutable_but_deletable(client, media):
    """对账结果是已发生的事实：**不许改**，但导错的那次可以整条撤掉。

    v3.67.1 起 DELETE 放开了（用户要求页面能删），PATCH 仍然 405 ——
    「改数字」和「撤销这次导入」是两件事：前者会让汇总与明细对不上，
    后者是一整条连根拔掉。
    """
    do_import(client, media, manifest('E:', ('影视', 1000.0, 100)))
    batch = DamsImportBatch.objects.get()

    assert client.patch(
        f'/api/dams/import-batches/{batch.id}/', {'added_files': 1}, format='json',
    ).status_code == 405
    assert client.delete(f'/api/dams/import-batches/{batch.id}/').status_code == 200


# ══════════════════════════════════════════════════════════
# 辅助函数的边界
# ══════════════════════════════════════════════════════════

@pytest.mark.parametrize('rows,expected', [
    ([], []),
    # 只有一层：父被丢，子留着
    ([('a', 1, 1), ('a/b', 1, 1), ('a/b/c', 1, 1)], [('a', 1, 1)]),
    # 不能因为前缀像就吃掉：`a/b` 不该吃掉 `a/bc`
    ([('a/b', 1, 1), ('a/bc', 1, 1)], [('a/b', 1, 1), ('a/bc', 1, 1)]),
    # 同层并列：都留
    ([('a/x', 1, 1), ('a/y', 1, 1)], [('a/x', 1, 1), ('a/y', 1, 1)]),
])
def test_covering_rows(rows, expected):
    assert services.covering_rows(rows) == expected


def test_sum_or_none():
    assert services._sum_or_none([]) == 0
    assert services._sum_or_none([1, 2]) == 3
    assert services._sum_or_none([1, None]) is None


# ══════════════════════════════════════════════════════════
# 目录内增减（v3.67.0）：目录没怎么变，里面的文件删了不少
# ══════════════════════════════════════════════════════════

def test_in_place_shrink_is_counted(client, media):
    """用户原话：「目录没怎么变，但里面的文件删减了不少」。

    改造前这一批报的是 新增 0 / 不再出现 0 / 净变化 0 —— 三个 0 摆在一起，
    看着像「这次什么都没发生」，实际少了 40 个文件。
    """
    do_import(client, media, manifest(
        'E:', ('影视', 1000.0, 100), ('音乐', 200.0, 20),
    ))
    stats = do_import(client, media, manifest(
        'E:', ('影视', 600.0, 60), ('音乐', 200.0, 20),
    ))['stats']

    assert stats['added_files'] == 0
    assert stats['removed_files'] == 0
    assert stats['changed_items'] == 1
    assert stats['shrunk_files'] == 40
    assert stats['shrunk_mb'] == 400.0
    assert stats['net_files'] == -40


def test_in_place_growth_is_counted(client, media):
    do_import(client, media, manifest('E:', ('影视', 1000.0, 100)))
    stats = do_import(client, media, manifest('E:', ('影视', 1300.0, 130)))['stats']

    assert stats['grown_files'] == 30
    assert stats['shrunk_files'] == 0
    assert stats['net_files'] == 30


def test_vanished_child_is_not_counted_twice(client, media):
    """子目录整个消失时父目录的计数也会跟着降 —— 那部分只归「不再出现」。

    不扣掉父目录的降幅，同一批 40 个文件会被报两次：一次在「不再出现」，
    一次在「目录内变少」。
    """
    do_import(client, media, manifest(
        'E:', ('影视', 1000.0, 100), ('影视/电影', 400.0, 40),
    ))
    stats = do_import(client, media, manifest('E:', ('影视', 600.0, 60)))['stats']

    assert stats['removed_items'] == 1
    assert stats['removed_files'] == 40
    assert stats['shrunk_files'] == 0
    assert stats['net_files'] == -40


def test_added_child_is_not_counted_twice(client, media):
    """反过来同理：新增子目录时父目录跟着涨，那部分只归「新增」。"""
    do_import(client, media, manifest('E:', ('影视', 1000.0, 100)))
    stats = do_import(client, media, manifest(
        'E:', ('影视', 1400.0, 140), ('影视/新片', 400.0, 40),
    ))['stats']

    assert stats['added_files'] == 40
    assert stats['grown_files'] == 0
    assert stats['net_files'] == 40


def test_three_causes_add_up_to_net(client, media):
    """三条成因（新增 / 不再出现 / 目录内增减）相加必等于净变化。

    这一批三种同时发生：旧片整条消失（30）、文档整条新增（20）、
    影视自己还多了 10 个文件（80 − 100 + 30）。盘上总数 150 → 150。
    """
    do_import(client, media, manifest(
        'E:', ('影视', 1000.0, 100), ('影视/旧片', 300.0, 30), ('音乐', 500.0, 50),
    ))
    stats = do_import(client, media, manifest(
        'E:', ('影视', 800.0, 80), ('音乐', 500.0, 50), ('文档', 200.0, 20),
    ))['stats']

    assert stats['removed_files'] == 30
    assert stats['added_files'] == 20
    assert stats['shrunk_files'] == 0
    assert stats['grown_files'] == 10
    assert stats['net_files'] == 0


def test_unknown_counts_make_shrunk_null_not_zero(client, media):
    """清单没带 `file_count` ⇒ 目录内增减是 `None`，不是 0。

    写 0 会被读成「这次一个文件都没动」，而实际是「不知道」。
    """
    do_import(client, media, manifest('E:', ('影视', 1000.0, 100)))
    stats = do_import(client, media, manifest('E:', ('影视', 900.0, None)))['stats']

    assert stats['shrunk_files'] is None
    assert stats['grown_files'] is None
    assert stats['net_files'] is None


def test_changed_rows_are_a_snapshot(client, media):
    """明细存的是导入那一刻的 before/after：资源行被下次重扫覆盖后仍可复核。"""
    do_import(client, media, manifest('E:', ('影视', 1000.0, 100)))
    do_import(client, media, manifest('E:', ('影视', 600.0, 60)))
    batch = DamsImportBatch.objects.order_by('-id').first()

    row = batch.changed_rows[0]
    assert row['rel_path'] == 'E:/影视'
    assert (row['before_files'], row['after_files']) == (100, 60)
    assert row['delta_files'] == -40

    # 再扫一次：新批次记新的，旧批次那一行不许被带着改
    do_import(client, media, manifest('E:', ('影视', 300.0, 30)))
    batch.refresh_from_db()
    assert batch.changed_rows[0]['after_files'] == 60


def test_batch_detail_lists_changed_items(client, media):
    do_import(client, media, manifest('E:', ('影视', 1000.0, 100)))
    do_import(client, media, manifest('E:', ('影视', 600.0, 60)))
    batch = DamsImportBatch.objects.order_by('-id').first()

    data = client.get(f'/api/dams/import-batches/{batch.id}/').json()
    assert data['changed']['total'] == 1
    row = data['changed']['rows'][0]
    assert row['rel_path'] == 'E:/影视'
    assert row['delta_files'] == -40


def test_batch_without_net_column_is_null_not_backfilled(client, media):
    """0006 之前落的批次没存过净变化 ⇒ `—`，不拿新口径倒推。

    那九批的「上次数值」当时没记，拿今天的数据反算只会造出一个
    看着合理、实际无从核对的历史事实。
    """
    batch = DamsImportBatch.objects.create(
        media=media, root_label='E:', prefix='E:/', added_files=10, removed_files=4,
    )
    data = client.get(f'/api/dams/import-batches/{batch.id}/').json()

    assert data['net_files'] is None
    assert data['shrunk_files'] is None
    assert data['changed']['total'] == 0


# ══════════════════════════════════════════════════════════
# 删除一条导入记录（v3.67.1）
# ══════════════════════════════════════════════════════════

def _batch_with_one_vanished(client, media):
    """造两批：第二批让 `影视/旧片` 整条消失 ⇒ 一条 vanished 挂在第二批上。

    旧片得先判过 —— 未判的消失目录会被自动删、不记 vanished。
    """
    do_import(client, media, manifest(
        'E:', ('影视', 1000.0, 100), ('影视/旧片', 400.0, 40),
    ))
    _judge('E:/影视/旧片')
    do_import(client, media, manifest('E:', ('影视', 600.0, 60)))
    return DamsImportBatch.objects.order_by('-id').first()


def test_delete_batch_removes_its_vanished_actions(client, media):
    batch = _batch_with_one_vanished(client, media)
    assert batch.actions.filter(action='vanished').count() == 1

    resp = client.delete(f'/api/dams/import-batches/{batch.id}/')

    assert resp.status_code == 200, resp.content
    assert resp.json()['actions'] == 1
    assert not DamsImportBatch.objects.filter(id=batch.id).exists()
    assert not DamsAction.objects.filter(action='vanished').exists()
    # 🔴 删的只是「这次导入了什么」—— 资源台账不动
    assert DamsResource.objects.filter(rel_path='E:/影视/旧片').exists()


def test_delete_batch_does_not_touch_manual_actions(client, media):
    """人做的动作 `batch` 是空的，删批次不许把它一起带走。"""
    batch = _batch_with_one_vanished(client, media)
    resource = DamsResource.objects.get(rel_path='E:/影视')
    manual = DamsAction.objects.create(
        resource=resource, action='purge', note='手动清理', freed_mb=12.5,
    )

    client.delete(f'/api/dams/import-batches/{batch.id}/')

    manual.refresh_from_db()
    assert manual.batch_id is None
    assert DamsAction.objects.filter(id=manual.id).exists()


def test_list_reports_action_count_so_confirm_can_be_honest(client, media):
    """确认框要能写「连带删 N 条」，N 只能后端给 —— 前端数不出来。"""
    batch = _batch_with_one_vanished(client, media)
    rows = client.get('/api/dams/import-batches/').json()['results']
    by_id = {r['id']: r for r in rows}

    assert by_id[batch.id]['action_count'] == 1
    first = DamsImportBatch.objects.order_by('id').first()
    assert by_id[first.id]['action_count'] == 0


def test_delete_batch_without_actions_is_zero_not_error(client, media):
    do_import(client, media, manifest('E:', ('影视', 1000.0, 100)))
    batch = DamsImportBatch.objects.first()

    resp = client.delete(f'/api/dams/import-batches/{batch.id}/')

    assert resp.status_code == 200
    assert resp.json() == {'deleted': 1, 'actions': 0, 'detached_actions': 0}
    assert not DamsImportBatch.objects.exists()


def test_deleted_batch_detail_is_404(client, media):
    batch = _batch_with_one_vanished(client, media)
    client.delete(f'/api/dams/import-batches/{batch.id}/')

    assert client.get(f'/api/dams/import-batches/{batch.id}/').status_code == 404


def test_deleting_batch_resets_the_dedup_anchor(client, media):
    """删掉批次 = 删掉「已不在」的去重锚点 ⇒ 下一条清单会重记一遍。

    这是删除的**既定后果**（基线重建），不是回归。留着这条是为了让以后
    有人「顺手」加别的删除路径时，能一眼看出这个后果是有意为之 ——
    页面的确认框也必须把这句话写出来。
    """
    batch = _batch_with_one_vanished(client, media)
    client.delete(f'/api/dams/import-batches/{batch.id}/')

    stats = do_import(client, media, manifest('E:', ('影视', 600.0, 60)))['stats']

    assert stats['removed_files'] == 40
    assert DamsAction.objects.filter(action='vanished').count() == 1
