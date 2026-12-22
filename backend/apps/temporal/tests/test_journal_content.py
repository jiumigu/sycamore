"""日记全文（`/oneday/journal/`）与 Logseq 正文清洗。

守四件事：
① `{{renderer :wordcount_}}` 这类 Logseq 占位宏不进正文（也不破坏子级缩进）；
② 文件不存在 → 200 + `exists=False`；文件在但只剩占位 → `exists=True` + 空正文；
③ 路径只从 `UserProfile.logseq_path` 拼日期，调用方不能指定任意文件；
④ 接口参数缺失 / 格式错 → 400。
"""

from datetime import date

import pytest
from rest_framework.test import APIClient

from apps.core.models import UserProfile
from apps.temporal.services import clean_journal_markdown, read_journal

pytestmark = pytest.mark.django_db

URL = '/api/temporal/oneday/journal/'
OPEN_URL = '/api/temporal/open-logseq/'


def _profile(tmp_path):
    UserProfile.objects.update_or_create(user_id=1, defaults={'logseq_path': str(tmp_path)})


def _journal(tmp_path, day, text):
    (tmp_path / f'{day:%Y_%m_%d}.md').write_text(text, encoding='utf-8')


class TestCleanJournalMarkdown:
    def test_strips_front_matter_and_macro_line_then_dedents_children(self):
        raw = (
            '---\ntitle: 普通一天\n---\n'
            '- {{renderer :wordcount_}}\n'
            '\t- 第一段\n'
            '\t- 第二段\n'
        )
        assert clean_journal_markdown(raw) == '- 第一段\n- 第二段'

    def test_macro_with_uuid_suffix_is_also_a_placeholder(self):
        raw = '- {{renderer :wordcount_67bbc6f8-2382-4aaf-a539-5d545be664e4}}\n\t- 正文\n'
        assert clean_journal_markdown(raw) == '- 正文'

    def test_macro_with_trailing_tag_keeps_rest_of_line(self):
        raw = '- {{renderer :wordcount_}}#普通 #记录\n\t- 正文\n'
        assert clean_journal_markdown(raw) == '- #普通 #记录\n\t- 正文'

    def test_space_indented_children_are_dedented_one_level(self):
        raw = '- {{renderer :wordcount_}}\n  - 缩进两格\n    - 缩进四格\n'
        assert clean_journal_markdown(raw) == '- 缩进两格\n  - 缩进四格'

    def test_nested_macro_bullet_keeps_parent_structure(self):
        raw = '- 父项\n\t- {{renderer :wordcount_}}\n\t\t- 子项\n'
        assert clean_journal_markdown(raw) == '- 父项\n\t- 子项'

    def test_leaf_empty_bullet_dropped_but_parent_bullet_kept(self):
        raw = '- 父项\n\t- 子项\n-\n'
        assert clean_journal_markdown(raw) == '- 父项\n\t- 子项'

    def test_macro_only_file_becomes_empty(self):
        assert clean_journal_markdown('- {{renderer :wordcount_}}\n\t-\n') == ''

    def test_collapsed_property_removed(self):
        raw = '- 正文\ncollapsed:: true\n'
        assert clean_journal_markdown(raw) == '- 正文'


class TestReadJournal:
    def test_missing_file_is_exists_false(self, tmp_path):
        _profile(tmp_path)
        assert read_journal(date(2026, 12, 22)) == {
            'date': '2026-12-22', 'exists': False, 'content': '',
        }

    def test_no_profile_path_configured_is_exists_false(self, tmp_path):
        UserProfile.objects.update_or_create(user_id=1, defaults={'logseq_path': ''})
        assert read_journal(date(2026, 12, 22))['exists'] is False

    def test_existing_file_is_cleaned(self, tmp_path):
        _profile(tmp_path)
        _journal(tmp_path, date(2026, 12, 21), '- {{renderer :wordcount_}}\n\t- 当天的正文\n')

        result = read_journal(date(2026, 12, 21))
        assert result == {'date': '2026-12-21', 'exists': True, 'content': '- 当天的正文'}

    def test_macro_only_file_is_exists_true_with_empty_content(self, tmp_path):
        _profile(tmp_path)
        _journal(tmp_path, date(2026, 12, 22), '- {{renderer :wordcount_}}\n\t-\n')

        result = read_journal(date(2026, 12, 22))
        assert result == {'date': '2026-12-22', 'exists': True, 'content': ''}


class TestJournalApi:
    def test_returns_cleaned_content(self, tmp_path):
        _profile(tmp_path)
        _journal(tmp_path, date(2026, 12, 21), '- {{renderer :wordcount_}}\n\t- 当天的正文\n')

        r = APIClient().get(URL, {'date': '2026-12-21'})

        assert r.status_code == 200
        assert r.data == {'date': '2026-12-21', 'exists': True, 'content': '- 当天的正文'}

    def test_missing_date_is_400(self):
        assert APIClient().get(URL).status_code == 400

    def test_bad_date_format_is_400(self):
        assert APIClient().get(URL, {'date': '2026/12/21'}).status_code == 400

    def test_open_logseq_uses_same_cleaning(self, tmp_path):
        path = tmp_path / '2026_12_21.md'
        path.write_text('- {{renderer :wordcount_}}\n\t- 当天的正文\n', encoding='utf-8')

        r = APIClient().get(OPEN_URL, {'path': str(path)})

        assert r.status_code == 200
        assert r.data['content'] == '- 当天的正文'
