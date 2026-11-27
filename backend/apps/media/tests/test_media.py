"""影视观看（`/api/media/`）—— 16 条，逐条对应设计稿第 11 节

钉住的都是「不报错、只有对比才发现」的口径：

① **未评不是 0 分**：平均分的分母是「有评分的条数」，不是总条数
② **完成率的分母不含「想看」**：想看清单里堆 50 部不该把完成率稀释成 2%
③ **结束日跟着状态走**：进「看完/弃剧」必须给日期；离开时置空（显式抹数据）
④ **主创按字面聚合**：一格写 `A / B` 就是一个人，**不按分隔符智能拆**
   （拆开只会造出两个「作品数为 0」的假导演）
⑤ **参数错要 400，不返空**：`?status=finish` 少个字母不该显示成「还没有记录」
"""
import datetime as dt

import pytest
from rest_framework.test import APIClient

from apps.media.models import MediaItem

pytestmark = pytest.mark.django_db

LIST_URL = '/api/media/'
STATS_URL = '/api/media/stats/'
CREATORS_URL = '/api/media/creators/'


@pytest.fixture
def client():
    return APIClient()


def make(title='片', **kwargs):
    kwargs.setdefault('status', MediaItem.STATUS_FINISHED)
    kwargs.setdefault('closed_on', dt.date(2026, 11, 20))
    return MediaItem.objects.create(title=title, **kwargs)


# ══════════════════════════════════════════════════════════════
# 一、创建与字段边界
# ══════════════════════════════════════════════════════════════

class TestCreate:

    def test_movie_without_episodes_is_null(self, client):
        """① 电影不传集数 ⇒ 两个集数字段是 `null`，不是 0。

        `null` = 没这个概念 / 没填，`0` = 一集没看 —— 合成 0 之后
        「刚点开第一集」和「这是部电影」就分不出来了。
        """
        res = client.post(LIST_URL, {
            'title': '《罗小黑战记2》', 'creator': 'MTJJ', 'form': 'movie',
            'status': 'finished', 'rating': 4, 'closed_on': '2026-07-26',
            'note': '打戏比第一部好',
        }, format='json')
        assert res.status_code == 201, res.data
        assert res.data['episodes_total'] is None
        assert res.data['episodes_seen'] is None
        # 书名号的壳被剥掉：列表里再显示《》，外面又套一层就成《《》》
        assert res.data['title'] == '罗小黑战记2'

    @pytest.mark.parametrize('rating', [0, 6, -1])
    def test_rating_out_of_range(self, client, rating):
        """② 评分只有 1–5 或留空；0 不是「零分」，是书籍那边的「禁止阅读」。"""
        res = client.post(LIST_URL, {
            'title': '某片', 'status': 'finished', 'rating': rating,
            'closed_on': '2026-11-20',
        }, format='json')
        assert res.status_code == 400
        assert 'rating' in res.data

    def test_rating_omitted_is_null(self, client):
        res = client.post(LIST_URL, {'title': '某片'}, format='json')
        assert res.status_code == 201
        assert res.data['rating'] is None

    def test_finished_requires_closed_on(self, client):
        """③ 进「看完」不给结束日 ⇒ 400（前端默认今天，后端仍要守）。"""
        res = client.post(LIST_URL, {
            'title': '某片', 'status': 'finished', 'rating': 4,
        }, format='json')
        assert res.status_code == 400
        assert 'closed_on' in res.data

    def test_dropped_requires_closed_on(self, client):
        res = client.post(LIST_URL, {'title': '某片', 'status': 'dropped'}, format='json')
        assert res.status_code == 400
        assert 'closed_on' in res.data

    def test_episodes_seen_over_total(self, client):
        """⑧ 看到第 13 集 / 共 12 集 ⇒ 400，不静默存进去。"""
        res = client.post(LIST_URL, {
            'title': '某剧', 'form': 'series', 'status': 'watching',
            'episodes_total': 12, 'episodes_seen': 13,
        }, format='json')
        assert res.status_code == 400
        assert 'episodes_seen' in res.data

    def test_episodes_seen_zero_is_kept(self, client):
        """`0` 是「点开了但一集没看完」，必须原样存，不能被当成「没填」。"""
        res = client.post(LIST_URL, {
            'title': '某剧', 'form': 'series', 'status': 'watching',
            'episodes_total': 12, 'episodes_seen': 0,
        }, format='json')
        assert res.status_code == 201
        assert res.data['episodes_seen'] == 0


# ══════════════════════════════════════════════════════════════
# 二、状态机：结束日跟着状态走
# ══════════════════════════════════════════════════════════════

class TestStatusMachine:

    def test_leaving_finished_clears_closed_on(self, client):
        """④ 看完 → 在看，`closed_on` 置空。留着它，「今年看完几部」会多算一部。"""
        item = make(status=MediaItem.STATUS_FINISHED, closed_on=dt.date(2026, 11, 1))
        res = client.patch(f'{LIST_URL}{item.media_id}/', {'status': 'watching'}, format='json')
        assert res.status_code == 200, res.data
        assert res.data['status'] == 'watching'
        assert res.data['closed_on'] is None
        item.refresh_from_db()
        assert item.closed_on is None

    def test_leaving_dropped_clears_closed_on(self, client):
        item = make(status=MediaItem.STATUS_DROPPED, closed_on=dt.date(2026, 10, 2))
        client.patch(f'{LIST_URL}{item.media_id}/', {'status': 'watching'}, format='json')
        item.refresh_from_db()
        assert item.closed_on is None

    def test_patch_without_status_keeps_closed_on(self, client):
        """只改评分不动状态 ⇒ 结束日不能被顺手清掉。"""
        item = make(status=MediaItem.STATUS_FINISHED, closed_on=dt.date(2026, 11, 1))
        res = client.patch(f'{LIST_URL}{item.media_id}/', {'rating': 5}, format='json')
        assert res.status_code == 200
        assert res.data['closed_on'] == '2026-11-01'

    def test_patch_to_finished_without_date_rejected(self, client):
        """partial 更新时「没传」要回退到库里的值 —— 库里也没有日期就该 400。"""
        item = make(status=MediaItem.STATUS_WATCHING, closed_on=None)
        res = client.patch(f'{LIST_URL}{item.media_id}/', {'status': 'finished'}, format='json')
        assert res.status_code == 400
        assert 'closed_on' in res.data

    def test_to_watch_clears_closed_on(self, client):
        """任意状态 → 想看：结束日置空（想看的东西没有「哪天看完」）。"""
        item = make(status=MediaItem.STATUS_FINISHED, closed_on=dt.date(2026, 11, 1))
        client.patch(f'{LIST_URL}{item.media_id}/', {'status': 'to_watch'}, format='json')
        item.refresh_from_db()
        assert item.closed_on is None


# ══════════════════════════════════════════════════════════════
# 三、统计口径
# ══════════════════════════════════════════════════════════════

class TestStats:

    def test_avg_rating_ignores_unrated(self, client):
        """⑤ 3 条有分（4/5/3）+ 2 条未评 ⇒ 4.0，不是 (4+5+3)/5 = 2.4。"""
        for i, score in enumerate([4, 5, 3]):
            make(f'有分{i}', rating=score)
        make('未评1', rating=None)
        make('未评2', rating=None)
        data = client.get(STATS_URL).data
        assert data['avg_rating'] == 4.0
        assert data['rated_count'] == 3

    def test_completion_rate_excludes_to_watch(self, client):
        """⑥ 10 想看 + 2 看完 + 1 弃剧 ⇒ 2/3 = 66.7%，不是 2/13 = 15%。"""
        for i in range(10):
            make(f'想看{i}', status=MediaItem.STATUS_TO_WATCH, closed_on=None)
        for i in range(2):
            make(f'看完{i}')
        make('弃了', status=MediaItem.STATUS_DROPPED, closed_on=dt.date(2026, 9, 1))
        data = client.get(STATS_URL).data
        assert data['finished_count'] == 2
        assert data['dropped_count'] == 1
        assert data['completion_rate'] == 66.7
        assert round(data['completion_rate']) == 67

    def test_empty_table(self, client):
        """⑨ 空表：计数全 0，平均分是 `null`（不是 0.0），完成率也是 `null`。"""
        data = client.get(STATS_URL).data
        assert data['total_count'] == 0
        assert data['avg_rating'] is None
        assert data['completion_rate'] is None
        assert data['monthly_finished'][-1]['count'] == 0
        assert len(data['monthly_finished']) == 12
        # 年份下拉的选项也来自数据：空表就是空列表，不是「今年往前 6 年」
        assert data['closed_years'] == []

    def test_closed_years_from_data(self, client):
        make('二五', closed_on=dt.date(2025, 3, 1))
        make('二六', closed_on=dt.date(2026, 5, 1))
        make('二六二', closed_on=dt.date(2026, 6, 1))
        make('在看', status=MediaItem.STATUS_WATCHING, closed_on=None)
        assert client.get(STATS_URL).data['closed_years'] == [2026, 2025]

    def test_watching_excludes_to_watch(self, client):
        make('在看', status=MediaItem.STATUS_WATCHING, closed_on=None)
        make('想看', status=MediaItem.STATUS_TO_WATCH, closed_on=None)
        data = client.get(STATS_URL).data
        assert data['watching_count'] == 1
        assert data['to_watch_count'] == 1

    def test_unattributed_count(self, client):
        """⑭ 主创为空的条目：统计里报条数，榜单里一条都不出现。"""
        make('没主创1', creator='')
        make('没主创2', creator='')
        make('有主创', creator='张三', rating=5)
        stats = client.get(STATS_URL).data
        ranking = client.get(CREATORS_URL).data
        assert stats['unattributed_count'] == 2
        assert ranking['summary']['unattributed_read_count'] == 2
        assert [c['name'] for c in ranking['creators']] == ['张三']


# ══════════════════════════════════════════════════════════════
# 四、列表：筛选、分页、参数校验
# ══════════════════════════════════════════════════════════════

class TestList:

    def test_filter_by_status_and_form(self, client):
        """⑦ 列表按 status / form 筛选。"""
        make('电影看完', form='movie')
        make('剧在看', form='series', status=MediaItem.STATUS_WATCHING, closed_on=None)
        assert client.get(f'{LIST_URL}?status=watching').data['count'] == 1
        assert client.get(f'{LIST_URL}?form=movie').data['count'] == 1
        assert client.get(f'{LIST_URL}?form=series&status=watching').data['count'] == 1

    def test_filter_by_closed_year(self, client):
        """`year` 筛的是**结束年份** —— 想看/在看没有结束日，天然不在里面。"""
        make('2025看完', closed_on=dt.date(2025, 12, 31))
        make('2026看完', closed_on=dt.date(2026, 1, 1))
        make('在看', status=MediaItem.STATUS_WATCHING, closed_on=None)
        assert client.get(f'{LIST_URL}?year=2025').data['count'] == 1
        assert client.get(f'{LIST_URL}?year=2026').data['count'] == 1

    def test_pagination(self, client):
        """⑩ 25 条 ⇒ 第一页 20 条、`count` 25。"""
        for i in range(25):
            make(f'片{i}')
        data = client.get(LIST_URL).data
        assert data['count'] == 25
        assert len(data['results']) == 20

    def test_bad_enum_returns_400_not_empty(self, client):
        """⑤ 参数写错要报错。返空列表会显示成「还没有记录」，看着像数据丢了。"""
        assert client.get(f'{LIST_URL}?status=finish').status_code == 400
        assert client.get(f'{LIST_URL}?form=tv').status_code == 400
        assert client.get(f'{LIST_URL}?year=abc').status_code == 400

    def test_filter_by_creator_includes_to_watch(self, client):
        """⑮ 点主创列筛出他的全部作品 —— **含想看**（这不是榜单，是清单）。"""
        make('看完的', creator='张三', rating=4)
        make('想看的', creator='张三', status=MediaItem.STATUS_TO_WATCH, closed_on=None)
        make('别人的', creator='李四')
        data = client.get(f'{LIST_URL}?creator=张三').data
        assert data['count'] == 2


# ══════════════════════════════════════════════════════════════
# 五、主创榜
# ══════════════════════════════════════════════════════════════

class TestCreatorRanking:

    def test_two_rated_works_ranked(self, client):
        """⑪ 2 部（4、5 星）+ 1 部想看 ⇒ 榜上 2 部、平均 4.5，想看不算。"""
        make('一', creator='诺兰', rating=4)
        make('二', creator='诺兰', rating=5)
        make('想看', creator='诺兰', status=MediaItem.STATUS_TO_WATCH, closed_on=None)
        data = client.get(CREATORS_URL).data
        row = data['creators'][0]
        assert row['name'] == '诺兰'
        assert row['read_count'] == 2
        assert row['avg_rating'] == 4.5
        assert data['summary']['qualified_count'] == 1

    def test_single_rated_work_is_unqualified(self, client):
        """⑫ 只有 1 部有评分 ⇒ 「样本不足」段，不进主榜。"""
        make('唯一一部', creator='某导演', rating=5)
        data = client.get(CREATORS_URL).data
        assert data['summary']['qualified_count'] == 0
        assert data['summary']['single_count'] == 1
        assert data['creators'][0]['name'] == '某导演'

    def test_unrated_work_not_in_denominator(self, client):
        """⑬ 3 部（5 星 / 3 星 / 未评）⇒ 平均 4.0（分母 2），不是 2.67。"""
        make('一', creator='某人', rating=5)
        make('二', creator='某人', rating=3)
        make('未评', creator='某人', rating=None)
        row = client.get(CREATORS_URL).data['creators'][0]
        assert row['read_count'] == 3
        assert row['rated_count'] == 2
        assert row['avg_rating'] == 4.0
        assert row['best_rating'] == 5

    def test_dropped_counts_separately(self, client):
        make('看完的', creator='某人', rating=5)
        make('弃了', creator='某人', status=MediaItem.STATUS_DROPPED,
             closed_on=dt.date(2026, 10, 1), rating=2)
        row = client.get(CREATORS_URL).data['creators'][0]
        assert row['finished_count'] == 1
        assert row['dropped_count'] == 1
        assert row['read_count'] == 2

    def test_slash_is_not_split(self, client):
        """⑯ 一格写 `A / B` ⇒ 按字面聚合成一个叫 `A / B` 的人。

        拆开只会造出两个「作品数为 0」的假导演。这条钉子钉住的是
        「以后别给这里加『按分隔符智能拆分』」—— 那是个不会报错的错。
        """
        make('联合执导一', creator='A / B', rating=4)
        make('联合执导二', creator='A / B', rating=5)
        data = client.get(CREATORS_URL).data
        names = [c['name'] for c in data['creators']]
        assert names == ['A / B']
        assert data['creators'][0]['avg_rating'] == 4.5

    def test_names_cover_all_statuses(self, client):
        """补全源（`names`）含想看里的主创 —— 否则刚写完第一部片，补全里搜不到自己。"""
        make('在看', creator='张三', status=MediaItem.STATUS_WATCHING, closed_on=None)
        make('想看', creator='李四', status=MediaItem.STATUS_TO_WATCH, closed_on=None)
        data = client.get(CREATORS_URL).data
        assert data['names'] == ['张三', '李四']
        assert data['creators'] == []

    def test_sorted_by_avg_then_count(self, client):
        make('高1', creator='高分', rating=5)
        make('高2', creator='高分', rating=5)
        make('低1', creator='低分', rating=3)
        make('低2', creator='低分', rating=3)
        make('低3', creator='低分', rating=3)
        names = [c['name'] for c in client.get(CREATORS_URL).data['creators']]
        assert names == ['高分', '低分']
