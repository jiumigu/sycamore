"""用词（`/api/vocab/`）—— 逐条对应设计稿 v0.5 与改动清单「测试用例」。

钉住的都是「不报错、只有对比才发现」的口径：
① 入库门槛只有「词 + 出处」：糙话留空也能存（收录词），出处 source/quote 至少一项
② used_now 不要求糙话；客户端不能直接写 status；收录词可 unuse 放回收藏
③ ready ⇒ gap 非空；改挂别句糙话不重置 ready_at（防改字续期）
④ 休眠是派生的：GET 不写库；满 14 天自动退出待用清单
⑤ 删糙话不连带删词；删摘录只断链
⑥ reading 选填、存取去空白
"""
from datetime import timedelta

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.toolkit.models import Quote
from apps.vocab import constants, services
from apps.vocab.models import VocabEntry, VocabGap

pytestmark = pytest.mark.django_db

GAPS = '/api/vocab/gaps/'
ENTRIES = '/api/vocab/entries/'


@pytest.fixture
def client():
    return APIClient()


def post_entry(client, **payload):
    data = {'term': '倦怠', 'source': '《慢慢来》'}
    data.update(payload)
    return client.post(ENTRIES, data, format='json')


def make_gap(rough='挺累的'):
    return VocabGap.objects.create(rough=rough)


# ══════════════════════════════════════════════════════════════
# 一、入库门槛：词 + 出处；糙话选填
# ══════════════════════════════════════════════════════════════

class TestCreate:

    @pytest.mark.parametrize('term', ['', '   '])
    def test_term_blank_rejected(self, client, term):
        """① 词必填，空白串归一后拒绝。"""
        res = post_entry(client, term=term)
        assert res.status_code == 400
        assert 'term' in res.data

    def test_source_required(self, client):
        """① 出处至少一项：source 与 quote 都没有 ⇒ 400。"""
        res = client.post(ENTRIES, {'term': '倦怠'}, format='json')
        assert res.status_code == 400
        assert 'source' in res.data
        assert VocabEntry.objects.count() == 0

    def test_quote_alone_is_valid_source(self, client):
        """① quote 也算出处：只给 quote 不给 source 可以创建。"""
        quote = Quote.objects.create(content='他觉得很倦怠，什么也不想做。')
        res = client.post(ENTRIES, {'term': '倦怠', 'quote': quote.id}, format='json')
        assert res.status_code == 201, res.data
        assert res.data['quote'] == quote.id
        assert res.data['source'] == ''

    def test_entry_without_gap_is_unhooked(self, client):
        """① 糙话留空 ⇒ 201、doubtful、gap=None，并出现在「没挂钩的词」列表。"""
        res = post_entry(client)
        assert res.status_code == 201, res.data
        data = res.data
        assert data['status'] == 'doubtful'
        assert data['effective_status'] == 'doubtful'
        assert data['gap'] is None
        assert data['ready_at'] is None and data['used_at'] is None

        unhooked = client.get(ENTRIES, {'unhooked': 1})
        assert unhooked.status_code == 200
        assert [row['term'] for row in unhooked.data] == ['倦怠']
        # 默认列表也会返回它（不只有 unhooked 才看得到）
        assert len(client.get(ENTRIES).data) == 1

    def test_entry_with_new_gap_rough_is_ready(self, client):
        """① 记词时顺手新建糙话 ⇒ 自动建 gap、status=ready、写 ready_at。"""
        res = post_entry(client, gap_rough='挺累的')
        assert res.status_code == 201, res.data
        data = res.data
        assert data['status'] == 'ready'
        assert data['gap']['rough'] == '挺累的'
        assert data['ready_at'] is not None

        assert VocabGap.objects.count() == 1
        gaps = client.get(GAPS).data
        assert len(gaps) == 1
        assert gaps[0]['rough'] == '挺累的'
        assert gaps[0]['in_ready'] is True
        assert gaps[0]['is_complete'] is False
        assert [e['term'] for e in gaps[0]['entries']] == ['倦怠']

    def test_multiple_entries_share_one_gap(self, client):
        """备选并存：同一糙话下可挂多个词（不选唯一替换品）。"""
        first = post_entry(client, term='倦怠', gap_rough='挺累的')
        gap_id = first.data['gap']['gap_id']
        second = post_entry(client, term='心力交瘁', gap=gap_id)
        third = post_entry(client, term='身心俱疲', gap=gap_id)
        assert second.status_code == 201 and third.status_code == 201
        assert VocabGap.objects.count() == 1
        gap = VocabGap.objects.get()
        assert set(gap.entries.values_list('term', flat=True)) == {
            '倦怠', '心力交瘁', '身心俱疲'}
        assert gap.entries.filter(status='ready').count() == 3

    def test_duplicate_term_in_same_gap_rejected(self, client):
        """同一句糙话下不重复挂同一个词 ⇒ 400。"""
        first = post_entry(client, term='倦怠', gap_rough='挺累的')
        gap_id = first.data['gap']['gap_id']
        dup = post_entry(client, term='倦怠', gap=gap_id)
        assert dup.status_code == 400
        assert 'term' in dup.data
        # 跨糙话可以各挂一条
        other = post_entry(client, term='倦怠', gap_rough='没精神')
        assert other.status_code == 201

    def test_used_now_without_gap_is_collected_active(self, client):
        """② 勾「已经用过了」不必有糙话：收录词直接 active，仍留在收录区。"""
        res = post_entry(client, used_now=True)
        assert res.status_code == 201, res.data
        assert res.data['status'] == 'active'
        assert res.data['effective_status'] == 'active'
        assert res.data['gap'] is None
        assert res.data['used_at'] is not None

        rows = client.get(ENTRIES, {'unhooked': 1}).data
        assert [r['term'] for r in rows] == ['倦怠']
        assert rows[0]['status'] == 'active'

    def test_used_now_with_gap_is_active(self, client):
        """② used_now + 糙话 ⇒ 直接 active、写 used_at，不进待用清单。"""
        res = post_entry(client, used_now=True, gap_rough='挺累的')
        assert res.status_code == 201, res.data
        assert res.data['status'] == 'active'
        assert res.data['used_at'] is not None
        assert res.data['ready_at'] is None
        # 只有已用的糙话：默认列表不出现（completed 隐藏）；include_complete=1 才出现
        assert client.get(GAPS).data == []
        shown = client.get(GAPS, {'include_complete': 1}).data
        assert len(shown) == 1 and shown[0]['is_complete'] is True
        assert shown[0]['in_ready'] is False

    def test_client_cannot_write_status_directly(self, client):
        """② 客户端直接传 status 不生效：状态只由入参规则得出。"""
        res = post_entry(client, status='active')
        assert res.status_code == 201, res.data
        assert res.data['status'] == 'doubtful'

        res2 = post_entry(client, term='裨益', status='active', gap_rough='帮助很大')
        assert res2.status_code == 201, res2.data
        assert res2.data['status'] == 'ready'

    def test_reading_optional_and_trimmed(self, client):
        """⑥ 读音选填：填了去空白保存、列表出参带 reading；不填为空串。"""
        res = post_entry(client, reading='  chī xiāo  ')
        assert res.status_code == 201, res.data
        assert res.data['reading'] == 'chī xiāo'

        blank = post_entry(client, term='鸱鸮')
        assert blank.status_code == 201, blank.data
        assert blank.data['reading'] == ''

        patched = client.patch(
            f"{ENTRIES}{res.data['entry_id']}/", {'reading': ' 吃消 '}, format='json')
        assert patched.status_code == 200, patched.data
        assert patched.data['reading'] == '吃消'

        rows = client.get(ENTRIES, {'unhooked': 1}).data
        by_term = {r['term']: r for r in rows}
        assert by_term['倦怠']['reading'] == '吃消'
        assert by_term['鸱鸮']['reading'] == ''

    def test_invalid_quote_or_gap_id_is_400(self, client):
        """非法外键 ⇒ 400，不是 500。"""
        bad_quote = post_entry(client, quote=999999)
        assert bad_quote.status_code == 400
        bad_gap = post_entry(client, gap=999999)
        assert bad_gap.status_code == 400


# ══════════════════════════════════════════════════════════════
# 二、状态动作
# ══════════════════════════════════════════════════════════════

class TestActions:

    def test_use_from_doubtful_and_ready_and_idempotent(self, client):
        """③ use：doubtful / ready → active 写 used_at；已 active 再调幂等。"""
        e1 = post_entry(client, term='倦怠').data
        r1 = client.post(f"{ENTRIES}{e1['entry_id']}/use/")
        assert r1.status_code == 200 and r1.data['status'] == 'active'
        used_at = r1.data['used_at']
        assert used_at is not None

        r2 = client.post(f"{ENTRIES}{e1['entry_id']}/use/")
        assert r2.status_code == 200 and r2.data['used_at'] == used_at

        e2 = post_entry(client, term='心力交瘁', gap_rough='挺累的').data
        r3 = client.post(f"{ENTRIES}{e2['entry_id']}/use/")
        assert r3.status_code == 200 and r3.data['status'] == 'active'

    def test_requeue_resets_used_at_and_requires_gap(self, client):
        """③ requeue：active → ready（重算 ready_at、清 used_at）；无 gap ⇒ 400。"""
        e = post_entry(client, term='倦怠', gap_rough='挺累的').data
        eid = e['entry_id']
        client.post(f"{ENTRIES}{eid}/use/")
        res = client.post(f"{ENTRIES}{eid}/requeue/")
        assert res.status_code == 200, res.data
        assert res.data['status'] == 'ready'
        assert res.data['ready_at'] is not None
        assert res.data['used_at'] is None

        # 没挂钩的已用词（先挂钩、用过、再解除）不能放回待用
        e2 = post_entry(client, term='心力交瘁', gap_rough='没精神').data
        eid2 = e2['entry_id']
        client.post(f"{ENTRIES}{eid2}/use/")
        client.patch(f"{ENTRIES}{eid2}/", {'gap': None}, format='json')
        back = client.post(f"{ENTRIES}{eid2}/requeue/")
        assert back.status_code == 400

    def test_unuse_only_active_without_gap(self, client):
        """② unuse 放回收藏：仅 active 且无糙话 → doubtful 清 used_at；其余 ⇒ 400。"""
        e = post_entry(client, term='鸱鸮').data
        eid = e['entry_id']
        assert client.post(f"{ENTRIES}{eid}/unuse/").status_code == 400  # 还没用过

        client.post(f"{ENTRIES}{eid}/use/")
        back = client.post(f"{ENTRIES}{eid}/unuse/")
        assert back.status_code == 200, back.data
        assert back.data['status'] == 'doubtful'
        assert back.data['effective_status'] == 'doubtful'
        assert back.data['used_at'] is None
        assert back.data['gap'] is None

        # 有糙话的 active 不走 unuse（走 requeue 放回待用）
        hooked = post_entry(client, term='倦怠', gap_rough='挺累的').data
        hid = hooked['entry_id']
        client.post(f"{ENTRIES}{hid}/use/")
        assert client.post(f"{ENTRIES}{hid}/unuse/").status_code == 400

    def test_activate_and_unsure(self, client):
        """③ activate：须有 gap；unsure：ready → doubtful 保留 gap、清 ready_at。"""
        e = post_entry(client, term='倦怠', gap_rough='挺累的').data
        eid = e['entry_id']
        gap_id = e['gap']['gap_id']

        # 先挂回存疑（ready → doubtful，保留 gap）
        r = client.post(f"{ENTRIES}{eid}/unsure/")
        assert r.status_code == 200, r.data
        assert r.data['status'] == 'doubtful'
        assert r.data['gap']['gap_id'] == gap_id
        assert r.data['ready_at'] is None
        # 糙话 in_ready 随之 False（且不是完成：全部 active 才算完成）
        gap = client.get(GAPS, {'include_complete': 1}).data[0]
        assert gap['in_ready'] is False and gap['is_complete'] is False

        # 要用：doubtful(带gap) → ready
        r2 = client.post(f"{ENTRIES}{eid}/activate/")
        assert r2.status_code == 200, r2.data
        assert r2.data['status'] == 'ready'
        assert r2.data['ready_at'] is not None

        # 没挂过钩的词不能「要用」
        e2 = post_entry(client, term='裨益').data
        r3 = client.post(f"{ENTRIES}{e2['entry_id']}/activate/")
        assert r3.status_code == 400

    def test_hook_and_unhook_via_patch(self, client):
        """③ PATCH gap：挂上自动 ready；gap=null 解除 → doubtful、清 ready_at。"""
        gap = make_gap()
        e = post_entry(client, term='倦怠').data
        eid = e['entry_id']

        hooked = client.patch(f"{ENTRIES}{eid}/", {'gap': gap.gap_id}, format='json')
        assert hooked.status_code == 200, hooked.data
        assert hooked.data['status'] == 'ready'
        assert hooked.data['ready_at'] is not None
        assert hooked.data['gap']['gap_id'] == gap.gap_id

        cleared = client.patch(f"{ENTRIES}{eid}/", {'gap': None}, format='json')
        assert cleared.status_code == 200, cleared.data
        assert cleared.data['status'] == 'doubtful'
        assert cleared.data['gap'] is None
        assert cleared.data['ready_at'] is None

    def test_change_gap_keeps_ready_at(self, client):
        """③ 改挂别句糙话不重置 ready_at（不让改字把 14 天钟拨回去）。"""
        e = post_entry(client, term='倦怠', gap_rough='挺累的').data
        eid = e['entry_id']
        old_ready_at = timezone.now() - timedelta(days=3)
        VocabEntry.objects.filter(pk=eid).update(ready_at=old_ready_at)

        other_gap = make_gap('没精神')
        res = client.patch(f"{ENTRIES}{eid}/", {'gap': other_gap.gap_id}, format='json')
        assert res.status_code == 200, res.data
        entry = VocabEntry.objects.get(pk=eid)
        assert entry.gap_id == other_gap.gap_id
        assert entry.status == 'ready'
        assert entry.ready_at == old_ready_at

    def test_reactivate_only_from_dormant(self, client):
        """③ reactivate：只有休眠的词能「重新放回待用」，ready_at 重置为现在。"""
        e = post_entry(client, term='倦怠', gap_rough='挺累的').data
        eid = e['entry_id']

        fresh = client.post(f"{ENTRIES}{eid}/reactivate/")
        assert fresh.status_code == 400

        old = timezone.now() - timedelta(days=constants.DORMANT_AFTER_DAYS + 1)
        VocabEntry.objects.filter(pk=eid).update(ready_at=old)
        res = client.post(f"{ENTRIES}{eid}/reactivate/")
        assert res.status_code == 200, res.data
        assert res.data['effective_status'] == 'ready'
        entry = VocabEntry.objects.get(pk=eid)
        assert entry.ready_at > old


# ══════════════════════════════════════════════════════════════
# 三、派生：休眠、in_ready、is_complete
# ══════════════════════════════════════════════════════════════

class TestDerived:

    def test_dormant_boundary_exact(self):
        """④ 满 14 天不算休眠，超 1 秒才算（service 层精确边界）。"""
        gap = make_gap()
        entry = VocabEntry.objects.create(
            term='倦怠', source='书', gap=gap, status='ready',
            ready_at=timezone.now())
        t0 = entry.ready_at
        assert services.effective_status(
            entry, t0 + timedelta(days=constants.DORMANT_AFTER_DAYS)) == 'ready'
        assert services.effective_status(
            entry, t0 + timedelta(days=constants.DORMANT_AFTER_DAYS, seconds=1)) == 'dormant'

    def test_get_does_not_write_and_dormant_leaves_ready_list(self, client):
        """④ 休眠由读时现算：GET 不改库；满 14 天自动退出待用清单（in_ready=False）。"""
        e = post_entry(client, term='倦怠', gap_rough='挺累的').data
        eid = e['entry_id']
        gap_id = e['gap']['gap_id']
        old = timezone.now() - timedelta(days=constants.DORMANT_AFTER_DAYS, seconds=5)
        VocabEntry.objects.filter(pk=eid).update(ready_at=old)
        before = VocabEntry.objects.filter(pk=eid).values(
            'status', 'ready_at', 'used_at').get()

        gaps = client.get(GAPS).data
        assert len(gaps) == 1
        assert gaps[0]['in_ready'] is False
        assert gaps[0]['entries'][0]['effective_status'] == 'dormant'
        assert gaps[0]['entries'][0]['status'] == 'ready'  # 落库值不变

        after = VocabEntry.objects.filter(pk=eid).values(
            'status', 'ready_at', 'used_at').get()
        assert before == after  # GET 不写库

    def test_in_ready_and_is_complete(self, client):
        """④ 派生：有 ready ⇒ in_ready；全部 active ⇒ is_complete。"""
        res = client.get(GAPS, {'include_complete': 1}).data
        assert res == []

        e1 = post_entry(client, term='倦怠', gap_rough='挺累的').data
        e2 = post_entry(client, term='心力交瘁', gap=e1['gap']['gap_id']).data
        gap = client.get(GAPS, {'include_complete': 1}).data[0]
        assert gap['in_ready'] is True and gap['is_complete'] is False

        client.post(f"{ENTRIES}{e1['entry_id']}/use/")
        gap = client.get(GAPS, {'include_complete': 1}).data[0]
        assert gap['in_ready'] is True and gap['is_complete'] is False

        client.post(f"{ENTRIES}{e2['entry_id']}/use/")
        gap = client.get(GAPS, {'include_complete': 1}).data[0]
        assert gap['in_ready'] is False and gap['is_complete'] is True
        # 默认列表排除已完成
        assert client.get(GAPS).data == []

    def test_empty_gap_is_not_complete(self):
        """④ 糙话名下无词：in_ready=False、is_complete=False（不许空集算完成）。"""
        gap = make_gap()
        assert services.gap_in_ready([], timezone.now()) is False
        assert services.gap_is_complete([], timezone.now()) is False
        assert gap.entries.count() == 0


# ══════════════════════════════════════════════════════════════
# 四、删除与外键
# ══════════════════════════════════════════════════════════════

class TestDelete:

    def test_delete_gap_unhooks_entries_not_delete(self, client):
        """⑤ 删糙话：词一个不删；原 ready→doubtful 清 ready_at；active 保持 active。"""
        e1 = post_entry(client, term='倦怠', gap_rough='挺累的').data
        gap_id = e1['gap']['gap_id']
        e2 = post_entry(client, term='心力交瘁', gap=gap_id).data
        e3 = post_entry(client, term='身心俱疲', gap=gap_id).data
        client.post(f"{ENTRIES}{e2['entry_id']}/use/")  # e2 = 已用

        res = client.delete(f"{GAPS}{gap_id}/")
        assert res.status_code == 204
        assert VocabGap.objects.count() == 0
        assert VocabEntry.objects.count() == 3

        e1_db = VocabEntry.objects.get(pk=e1['entry_id'])
        e2_db = VocabEntry.objects.get(pk=e2['entry_id'])
        e3_db = VocabEntry.objects.get(pk=e3['entry_id'])
        assert (e1_db.gap_id, e1_db.status, e1_db.ready_at) == (None, 'doubtful', None)
        assert (e3_db.gap_id, e3_db.status, e3_db.ready_at) == (None, 'doubtful', None)
        assert (e2_db.gap_id, e2_db.status) == (None, 'active')
        assert e2_db.used_at is not None

    def test_delete_quote_keeps_entry(self, client):
        """⑤ 删摘录只断链：词还在，quote=None。"""
        quote = Quote.objects.create(content='原文一句。')
        e = client.post(ENTRIES, {'term': '倦怠', 'quote': quote.id}, format='json').data
        quote.delete()
        entry = VocabEntry.objects.get(pk=e['entry_id'])
        assert entry.quote is None
        assert entry.term == '倦怠'

    def test_patch_gap_rough(self, client):
        """糙话可改字（改 rough 不影响名下词状态）。"""
        e = post_entry(client, term='倦怠', gap_rough='挺累的').data
        gap_id = e['gap']['gap_id']
        res = client.patch(f"{GAPS}{gap_id}/", {'rough': '  好累  '}, format='json')
        assert res.status_code == 200, res.data
        assert res.data['rough'] == '好累'
        assert res.data['entries'][0]['term'] == '倦怠'
        blank = client.patch(f"{GAPS}{gap_id}/", {'rough': '   '}, format='json')
        assert blank.status_code == 400


# ══════════════════════════════════════════════════════════════
# 五、列表形状、搜索与不限数量
# ══════════════════════════════════════════════════════════════

class TestListAndSearch:

    def test_lists_are_bare_arrays(self, client):
        """⑤ 不分页：返回裸数组（不是 {count, results}）。"""
        post_entry(client, gap_rough='挺累的')
        post_entry(client, term='裨益')
        gaps = client.get(GAPS).data
        entries = client.get(ENTRIES).data
        assert isinstance(gaps, list) and isinstance(entries, list)
        assert isinstance(entries[0], dict) and 'count' not in gaps[0]

    def test_q_matches_rough_or_term(self, client):
        """⑤ ?q=：命中 rough 或名下任一 term（搜词能带出它所在的糙话）。"""
        post_entry(client, term='倦怠', gap_rough='挺累的')
        post_entry(client, term='裨益', gap_rough='帮助很大')
        post_entry(client, term='踟蹰')  # 没挂钩

        assert [g['rough'] for g in client.get(GAPS, {'q': '挺累'}).data] == ['挺累的']
        assert [g['rough'] for g in client.get(GAPS, {'q': '倦怠'}).data] == ['挺累的']
        assert [g['rough'] for g in client.get(GAPS, {'q': '裨益'}).data] == ['帮助很大']
        assert client.get(GAPS, {'q': '查无此词'}).data == []

        hits = client.get(ENTRIES, {'q': '踟蹰'}).data
        assert [row['term'] for row in hits] == ['踟蹰']

    def test_unhooked_filter(self, client):
        """⑤ ?unhooked=1 只返回 gap=null 的词。"""
        post_entry(client, term='倦怠', gap_rough='挺累的')
        post_entry(client, term='踟蹰')
        rows = client.get(ENTRIES, {'unhooked': 1}).data
        assert [row['term'] for row in rows] == ['踟蹰']
        assert rows[0]['gap'] is None

    def test_no_quantity_limit(self, client):
        """⑤ 不限数量：连建 8 个待用糙话全 201；一句糙话挂 8 个词也成功。"""
        for i in range(8):
            res = post_entry(client, term=f'词{i}', gap_rough=f'糙话{i}')
            assert res.status_code == 201, res.data
        assert len(client.get(GAPS).data) == 8

        first_gap = client.get(GAPS).data[-1]
        for i in range(8):
            res = post_entry(client, term=f'备选{i}', gap=first_gap['gap_id'])
            assert res.status_code == 201, res.data
        # 该糙话原有 1 个词（建糙话时随词产生）+ 追加 8 个 = 9
        assert len(VocabEntry.objects.filter(gap_id=first_gap['gap_id'])) == 9
