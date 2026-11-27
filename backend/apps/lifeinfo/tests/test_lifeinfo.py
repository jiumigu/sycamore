"""生活资料库（`/api/lifeinfo/` + 全局搜索）—— 14 条，逐条对应设计稿第 11 节。

钉住的都是「不报错、只有对比才发现」的口径：
① 参数错要 400，不返空列表（`?kind=accout` 拼错若只是过滤不到，页面显示「还没记过」= 假 0）
② 列表不分页、返回裸数组（DRF 全局分页会包成 {count,results}，前端按数组取用就假 0）
③ 全局搜索分支必须真的接上（没接上时搜索结果看起来像「没这条记录」，静默失败）
④ 搜索结果不发 value（脱敏规则只留在前端 privacy.ts 一份，后端不新造 Python 掩码）
"""
import pytest
from rest_framework.test import APIClient

from apps.lifeinfo.models import LifeInfoItem

pytestmark = pytest.mark.django_db

LIST_URL = '/api/lifeinfo/'
META_URL = '/api/lifeinfo/meta/'
SEARCH_URL = '/api/core/search/'


@pytest.fixture
def client():
    return APIClient()


def make(title='电费缴费账号', value='3701021990', **kwargs):
    return LifeInfoItem.objects.create(title=title, value=value, **kwargs)


# ══════════════════════════════════════════════════════════════
# 一、创建与字段边界
# ══════════════════════════════════════════════════════════════

class TestCreate:

    def test_create_account_value_roundtrip(self, client):
        """① 原样入库、出参是原文（脱敏在前端，后端 API 不带掩码逻辑）。"""
        res = client.post(LIST_URL, {
            'title': '电费缴费账号', 'kind': 'account', 'value': '3701021990',
            'note': '国网 App 也能查', 'tags': '家,常用',
        }, format='json')
        assert res.status_code == 201, res.data
        assert res.data['value'] == '3701021990'
        assert res.data['kind'] == 'account'
        # kind_display 只在列表/详情读序列化器上有（write 用 WriteSerializer，同 media）
        listed = client.get(LIST_URL)
        assert listed.data[0]['kind_display'] == '账号'

    @pytest.mark.parametrize('payload', [
        {'value': 'x'},              # 没 title
        {'title': '   ', 'value': 'x'},
        {'title': '张三'},            # 没 value
        {'title': '张三', 'value': '  '},
    ])
    def test_title_and_value_required(self, client, payload):
        """② title / value 必填，空白串归一后也拒绝。"""
        res = client.post(LIST_URL, payload, format='json')
        assert res.status_code == 400
        assert 'title' in res.data or 'value' in res.data

    def test_same_title_two_records_allowed(self, client):
        """③ 同名不同值合法（两个「张三」各有号码）—— 不建唯一约束。"""
        make(title='张三', value='13800000001')
        make(title='张三', value='13800000002')
        assert LifeInfoItem.objects.filter(title='张三').count() == 2

    def test_kind_out_of_choices_rejected(self, client):
        """④ 枚举外的值 ⇒ 400，不静默存成 other。"""
        res = client.post(LIST_URL, {
            'title': 'x', 'value': 'y', 'kind': 'bank_card',
        }, format='json')
        assert res.status_code == 400
        assert 'kind' in res.data


# ══════════════════════════════════════════════════════════════
# 二、meta / 列表筛选
# ══════════════════════════════════════════════════════════════

class TestListAndMeta:

    def test_meta_matches_constants(self, client):
        """⑤ 下发的 kind_options 与 constants 逐项一致（前端不写第二份 label）。"""
        from apps.lifeinfo import constants
        res = client.get(META_URL)
        assert res.status_code == 200
        options = res.data['kind_options']
        assert [(o['value'], o['label']) for o in options] == constants.KIND_CHOICES

    def test_filter_by_kind(self, client):
        """⑥ `?kind=contact` 只出联系方式。"""
        make(title='电费', kind='account')
        make(title='张三', kind='contact')
        make(title='老家', kind='address')
        res = client.get(LIST_URL, {'kind': 'contact'})
        assert res.status_code == 200
        assert [r['title'] for r in res.data] == ['张三']

    def test_search_hits_value_tags_note(self, client):
        """⑥ search 命中 value / tags / note（不只搜 title）。"""
        make(title='电费缴费账号', value='3701021990')
        make(title='张三', value='13800000001', tags='常用')
        make(title='老家地址', value='福州市鼓楼区', note='门牌记在纸上')
        assert len(client.get(LIST_URL, {'search': '3701'}).data) == 1
        assert len(client.get(LIST_URL, {'search': '常用'}).data) == 1
        assert len(client.get(LIST_URL, {'search': '门牌'}).data) == 1

    def test_unknown_kind_is_400_not_empty(self, client):
        """① `?kind=accout`（拼错）⇒ 400，不返回空列表假装「没记录」。"""
        make(title='电费')
        res = client.get(LIST_URL, {'kind': 'accout'})
        assert res.status_code == 400
        assert 'kind' in res.data

    def test_list_is_plain_array_no_pagination(self, client):
        """② 无筛选时是裸数组、不分页（30 条以内全给）。"""
        for i in range(25):
            make(title=f'资料{i}', value=f'V{i}')
        res = client.get(LIST_URL)
        assert isinstance(res.data, list)
        assert len(res.data) == 25


# ══════════════════════════════════════════════════════════════
# 三、更新 / 删除
# ══════════════════════════════════════════════════════════════

class TestUpdateDelete:

    def test_update_changes_value(self, client):
        """⑧ 更新 value 生效（updated_at 由 auto_now 自动维护）。"""
        item = make(title='电费', value='OLD')
        res = client.put(f'{LIST_URL}{item.item_id}/', {
            'title': '电费', 'kind': 'account', 'value': 'NEW',
        }, format='json')
        assert res.status_code == 200, res.data
        item.refresh_from_db()
        assert item.value == 'NEW'

    def test_delete_removes_from_list(self, client):
        item = make(title='要删的', value='x')
        res = client.delete(f'{LIST_URL}{item.item_id}/')
        assert res.status_code == 204
        assert not LifeInfoItem.objects.filter(item_id=item.item_id).exists()


# ══════════════════════════════════════════════════════════════
# 四、全局搜索接入（最容易静默失败的一块）
# ══════════════════════════════════════════════════════════════

class TestGlobalSearch:

    def test_search_branch_wired(self, client):
        """⑨ `/core/search/?q=电费` 的 groups 含 module=lifeinfo（分支真的接上）。

        没接上时其它分支仍正常返回，页面看起来像「搜不到就是没这条」——
        钉死它，防止『代码写了但没人调用』。
        """
        make(title='电费缴费账号', value='3701021990')
        res = client.get(SEARCH_URL, {'q': '电费'})
        assert res.status_code == 200, res.data
        # 分组结构：groups = [{module_name, items: [{module, ...}]}]，module 在 items 上
        modules = [item['module'] for g in res.data['groups'] for item in g['items']]
        assert 'lifeinfo' in modules

    def test_search_result_does_not_leak_value(self, client):
        """⑪ 搜索结果不发明文 value —— 后端只发 title，content 空串。"""
        make(title='电费缴费账号', value='370102199012345678')
        res = client.get(SEARCH_URL, {'q': '电费'})
        assert res.status_code == 200
        items = [it for g in res.data['groups'] for it in g['items'] if it['module'] == 'lifeinfo']
        assert len(items) == 1
        assert items[0]['title'] == '电费缴费账号'
        assert items[0]['content'] == ''
        assert '370102199012345678' not in str(res.data)

    def test_single_char_query_returns_empty(self, client):
        """⑩ 查询 1 字 ⇒ 空（与现有行为一致）。"""
        make(title='电费')
        res = client.get(SEARCH_URL, {'q': '电'})
        assert res.status_code == 200
        # 短路分支直接返回 {'results': []}，不是带 total/groups 的完整结构
        assert res.data == {'results': []}
