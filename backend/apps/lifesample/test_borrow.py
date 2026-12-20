"""人生借鉴闭环（v3.68.11）测试 — 人生议题 + 借鉴卡

对应设计稿 docs/2026-12-03-人生借鉴闭环-设计v1.0.md 的轻量版：
- `LifeIssue` 是锚点（我在纠结/想不清楚什么），借鉴卡挂在其下；
- `LifeLesson` 记录「他面对什么困境 → 怎么应对 → 我迁移成什么动作 → 回看帮到我没」。

⚠️ 文件位置：与 core/test_profile.py 同款 —— app 根目录的 `test_*.py`（pytest.ini 只收集
`test_*.py`，历史 `tests.py` 是 Django TestCase，pytest 下 app_label 解析不兼容）。
"""

import pytest
from rest_framework.test import APIClient

from apps.lifesample.models import LifeIssue, LifeLesson

ISSUE_URL = '/api/lifesample/issues/'
LESSON_URL = '/api/lifesample/lessons/'


def _create_issue(client: APIClient, **overrides) -> dict:
    payload = {'title': '自由职业怎么起步', 'category': 'livelihood', 'status': 'active'}
    payload.update(overrides)
    resp = client.post(ISSUE_URL, payload, format='json')
    assert resp.status_code == 201, resp.data
    return resp.data


def _create_lesson(client: APIClient, issue_id: int, **overrides) -> dict:
    payload = {
        'issue': issue_id,
        'person_name': '某某',
        'source': 'film',
        'dilemma': '他走投无路',
    }
    payload.update(overrides)
    resp = client.post(LESSON_URL, payload, format='json')
    assert resp.status_code == 201, resp.data
    return resp.data


@pytest.mark.django_db
def test_issue_crud_and_lesson_count() -> None:
    """议题创建后 lesson_count 从 0 起，挂一张卡后变 1（前端按它显示「这个问题下有谁给过启发」）"""
    c = APIClient()
    issue = _create_issue(c)
    assert issue['lesson_count'] == 0
    assert issue['status_label'] == '活跃'
    assert issue['category_label'] == '谋生'

    _create_lesson(c, issue['id'])
    listed = c.get(ISSUE_URL).data
    assert len(listed) == 1
    assert listed[0]['lesson_count'] == 1


@pytest.mark.django_db
def test_lesson_requires_issue_person_dilemma() -> None:
    """锚点（issue）与人名、困境必填 —— 缺了返回 400，不静默兜成默认值"""
    c = APIClient()
    # 缺 issue
    assert c.post(LESSON_URL, {'person_name': 'A', 'dilemma': 'x'}, format='json').status_code == 400
    issue = _create_issue(c)
    # 缺 person_name
    assert c.post(LESSON_URL, {'issue': issue['id'], 'dilemma': 'x'}, format='json').status_code == 400
    # 缺 dilemma
    assert c.post(LESSON_URL, {'issue': issue['id'], 'person_name': 'A'}, format='json').status_code == 400


@pytest.mark.django_db
def test_lesson_review_sets_and_clears_timestamp() -> None:
    """回看时间戳由 save() 维护：有 outcome 补、清空 outcome 清（口径一致，前端不手填）"""
    c = APIClient()
    issue = _create_issue(c)
    lesson = _create_lesson(c, issue['id'], my_move='每周固定三天出门见人')
    assert lesson['reviewed_at'] is None

    # 回看：补 outcome ⇒ 自动补 reviewed_at
    resp = c.patch(f"{LESSON_URL}{lesson['id']}/", {'outcome': '帮到了，敢开口了'}, format='json')
    assert resp.status_code == 200
    assert resp.data['reviewed_at'] is not None

    # 清空 outcome ⇒ 清空 reviewed_at（不能残留一个「没回看却有时间」的假回看）
    resp2 = c.patch(f"{LESSON_URL}{lesson['id']}/", {'outcome': ''}, format='json')
    assert resp2.status_code == 200
    assert resp2.data['reviewed_at'] is None


@pytest.mark.django_db
def test_lesson_pending_filter() -> None:
    """「待回看」= 已迁移出动作（my_move 有）但还没回看（outcome 空）"""
    c = APIClient()
    issue = _create_issue(c)
    # 卡 A：有动作、没回看 → 待回看
    _create_lesson(c, issue['id'], person_name='A', my_move='去做', outcome='')
    # 卡 B：没动作 → 不是待回看（还没到「回看」那一步）
    _create_lesson(c, issue['id'], person_name='B', my_move='', outcome='')
    # 卡 C：有动作、已回看 → 不待回看
    _create_lesson(c, issue['id'], person_name='C', my_move='去做', outcome='帮到了')

    pending = c.get(LESSON_URL, {'pending': '1'}).data
    assert [x['person_name'] for x in pending] == ['A']


@pytest.mark.django_db
def test_delete_issue_cascades_lessons() -> None:
    """删议题会连下面的借鉴卡一起删（CASCADE）—— 前端删议题前要给二次确认"""
    c = APIClient()
    issue = _create_issue(c)
    _create_lesson(c, issue['id'])

    assert c.delete(f"{ISSUE_URL}{issue['id']}/").status_code == 204
    assert LifeIssue.objects.count() == 0
    assert LifeLesson.objects.count() == 0


@pytest.mark.django_db
def test_issue_filter_by_status_and_category() -> None:
    """状态/分类筛选（分类只作筛选用，不参与主结构）"""
    c = APIClient()
    _create_issue(c, title='谋生议题', category='livelihood', status='active')
    _create_issue(c, title='已解决的自我议题', category='self', status='resolved')

    assert len(c.get(ISSUE_URL, {'status': 'active'}).data) == 1
    assert len(c.get(ISSUE_URL, {'category': 'self'}).data) == 1
    assert len(c.get(ISSUE_URL).data) == 2
