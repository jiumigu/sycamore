"""作者榜（`GET /api/books/authors/`）—— 33 条

钉住的都是「改一处不报错、只有对比才发现」的口径：

① **待读 / 在读 / 搁置不算读过** —— 否则「想读清单」里堆 10 本的人，
   看榜上像忠实读者，而且平均分被没读过的书稀释。
② **`recommend = 0` 不是 0 分** —— 它是「禁止阅读」这个判决。
   混进平均分等于给作者打了个 0 分，谁都被拉低。
③ **没填作者不造「未知」** —— 造了就是一个永远第一名的兜底桶，
   所以只能报条数（`missing_author_count`），不能进 `authors`。
④ **归一化只剥壳不猜人** —— `[美]` `著` `；译者` 剥掉，
   但「诺兰」和「克里斯托弗·诺兰」**不合并**（自动合并会误伤同名不同人）。
⑤ **归一化不写库** —— 原文是用户数据，改不改由用户决定。
"""
import pytest
from rest_framework.test import APIClient

from apps.book.models import Book
from apps.book.services import normalize_author

pytestmark = pytest.mark.django_db

URL = '/api/books/authors/'


@pytest.fixture
def client():
    return APIClient()


def make(author, recommend=3, status=Book.STATUS_FINISHED, title='书'):
    return Book.objects.create(
        years='2026', btitle=title, author=author, status=status,
        reading_depth=3, recommend=recommend,
    )


# ══════════════════════════════════════════════════════════════
# 一、归一化：只剥壳，不猜人
# ══════════════════════════════════════════════════════════════

class TestNormalizeAuthor:

    @pytest.mark.parametrize('raw,expected', [
        ('[美] 布赖恩·费瑟斯通豪', '布赖恩·费瑟斯通豪'),
        ('（英）赫佩尔', '赫佩尔'),
        ('(日) 村上春树', '村上春树'),
        ('【法】加缪', '加缪'),
        ('（俄罗斯）玛丽亚·斯捷潘诺娃', '玛丽亚·斯捷潘诺娃'),
        ('周岭', '周岭'),
    ])
    def test_strip_nationality_prefix(self, raw, expected):
        assert normalize_author(raw) == expected

    @pytest.mark.parametrize('raw,expected', [
        ('朱惠荣译注', '朱惠荣'),
        ('朱凌，常清著', '朱凌，常清'),
        ('周岭 著', '周岭'),
        ('李笑来编著', '李笑来'),
    ])
    def test_strip_role_suffix(self, raw, expected):
        assert normalize_author(raw) == expected

    def test_cut_translator(self):
        """`著；译者` 只取分号前 —— 译者不是作者，混进榜就是一条噪音。"""
        assert normalize_author('（美）霍华德·舒尔茨著；吴果锦译') == '霍华德·舒尔茨'

    def test_do_not_split_multi_author(self):
        """多人合著保留成一条：拆了要给同一本书记两次，还会把两个人错并。"""
        assert normalize_author('朱凌，常清') == '朱凌，常清'

    def test_do_not_fuzzy_match(self):
        """中点与句点是两个不同的名字 —— 不自动合并（会误伤同名不同人）。"""
        assert normalize_author('博多.舍费儿') != normalize_author('博多·舍费尔')

    @pytest.mark.parametrize('raw', [None, '', '   '])
    def test_empty(self, raw):
        assert normalize_author(raw) == ''


# ══════════════════════════════════════════════════════════════
# 二、进榜门槛与排序
# ══════════════════════════════════════════════════════════════

class TestThreshold:

    def test_single_book_not_ranked(self, client):
        make('独一本', recommend=4)
        data = client.get(URL).data
        assert data['summary']['qualified_count'] == 0
        assert data['summary']['single_count'] == 1
        assert data['authors'][0]['name'] == '独一本'

    def test_two_books_ranked(self, client):
        make('两本', 3, title='一')
        make('两本', 4, title='二')
        make('一本', 5, title='三')
        data = client.get(URL).data
        assert data['summary']['qualified_count'] == 1
        # 进榜的在前面，哪怕单本那位的平均分更高
        assert data['authors'][0]['name'] == '两本'
        assert data['authors'][0]['read_count'] == 2
        assert data['authors'][0]['avg_recommend'] == 3.5

    def test_sort_by_avg_then_count(self, client):
        make('低分', 2, title='a')
        make('低分', 2, title='b')
        make('高分', 5, title='c')
        make('高分', 5, title='d')
        make('同分三本', 4, title='e')
        make('同分三本', 4, title='f')
        make('同分两本', 4, title='g')
        make('同分两本', 4, title='h')
        names = [a['name'] for a in client.get(URL).data['authors']]
        # 高分 → 同为 4.0 时本数多的在前 → 本数相同按名字
        assert names[:4] == ['高分', '同分三本', '同分两本', '低分']


# ══════════════════════════════════════════════════════════════
# 三、分母：哪些书算「读过」
# ══════════════════════════════════════════════════════════════

class TestDenominator:

    @pytest.mark.parametrize('status', [
        Book.STATUS_TO_READ, Book.STATUS_READING, Book.STATUS_REREADING, Book.STATUS_SHELVED,
    ])
    def test_unfinished_status_not_counted(self, client, status):
        """待读 / 在读 / 二刷 / 搁置：一本都没读完 ⇒ 不进榜、不进分母。"""
        make('某人', 5, status=status)
        make('某人', 5, status=status, title='另一本')
        data = client.get(URL).data
        assert data['summary']['read_total'] == 0
        assert data['authors'] == []
        assert data['summary']['author_count'] == 0

    def test_abandoned_counted_separately(self, client):
        """弃读算「读过」（真的读过才弃），但单独计数 —— 不然看着像读完 3 本。"""
        make('某人', 4)
        make('某人', 1, status=Book.STATUS_ABANDONED, title='弃了')
        row = client.get(URL).data['authors'][0]
        assert row['read_count'] == 2
        assert row['finished_count'] == 1
        assert row['abandoned_count'] == 1

    def test_banned_excluded_from_average(self, client):
        """`recommend = 0` = 禁止阅读：判决不是分数，不进平均，但要报出来。"""
        make('某人', 4, title='好')
        make('某人', 0, title='禁')
        row = client.get(URL).data['authors'][0]
        assert row['avg_recommend'] == 4.0
        assert row['rated_count'] == 1
        assert row['banned_count'] == 1
        assert row['best_recommend'] == 4

    def test_all_unrated_avg_is_none(self, client):
        """全没评分 ⇒ `avg_recommend` 是 `None`（前端显示 —），**不是 0 分**。"""
        make('某人', 0, title='禁一')
        make('某人', 0, title='禁二')
        row = client.get(URL).data['authors'][0]
        assert row['avg_recommend'] is None
        assert row['best_recommend'] is None


# ══════════════════════════════════════════════════════════════
# 四、空作者与重复名
# ══════════════════════════════════════════════════════════════

class TestMissingAndSplit:

    def test_missing_author_reported_not_bucketed(self, client):
        make(None, 4)
        make('', 5, title='另一本')
        make('真作者', 3)
        data = client.get(URL).data
        assert data['summary']['missing_author_count'] == 2
        assert [a['name'] for a in data['authors']] == ['真作者']

    def test_same_person_different_prefix_merged(self, client):
        """`[美] X` 与 `X` 是同一个人 —— 这是归一化唯一的正经用途。"""
        make('[美] 费瑟斯通豪', 3, title='一')
        make('费瑟斯通豪', 4, title='二')
        data = client.get(URL).data
        assert data['summary']['author_count'] == 1
        assert data['authors'][0]['read_count'] == 2

    def test_different_people_not_merged(self, client):
        make('诺兰', 5, title='一')
        make('克里斯托弗·诺兰', 5, title='二')
        assert client.get(URL).data['summary']['author_count'] == 2


# ══════════════════════════════════════════════════════════════
# 五、只报不改
# ══════════════════════════════════════════════════════════════

class TestReadOnly:

    def test_dirty_lists_raw_vs_normalized(self, client):
        book = make('（英）赫佩尔', 3)
        data = client.get(URL).data
        assert data['dirty'] == [{
            'bid': book.bid, 'btitle': '书', 'author': '（英）赫佩尔', 'normalized': '赫佩尔',
        }]

    def test_clean_name_not_in_dirty(self, client):
        make('周岭', 3)
        assert client.get(URL).data['dirty'] == []

    def test_does_not_write_back(self, client):
        """归一化只在聚合时发生 —— 库里的原文一个字都不能动。"""
        book = make('[美] 布赖恩·费瑟斯通豪', 3)
        client.get(URL)
        book.refresh_from_db()
        assert book.author == '[美] 布赖恩·费瑟斯通豪'

    def test_books_payload_keeps_raw_author(self, client):
        """书目里给的是**原文**：点开看到的名字必须和书页一致，不是榜上的化简名。"""
        make('（英）赫佩尔', 3)
        row = client.get(URL).data['authors'][0]
        assert row['name'] == '赫佩尔'
        assert row['books'][0]['author'] == '（英）赫佩尔'
