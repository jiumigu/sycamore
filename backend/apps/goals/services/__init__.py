"""goals 服务包（由 services.py 拆分，对外接口不变）"""

from .completion_review import (
    COMPLETION_REVIEW_KEEP_REQUIRED,
    COMPLETION_REVIEW_REQUIRED,
    completion_review_clear_issue,
    completion_review_issue,
)
from .goal_checkup import build_checkup
from .goal_clone import GoalCloneService
from .goal_progress import GoalProgressService
from .milestone_reward import MilestoneRewardService
from .quick_goal import QuickGoalService
from .streak import calculate_streak
from .today_dashboard import build_today_dashboard

__all__ = [
    'COMPLETION_REVIEW_KEEP_REQUIRED',
    'COMPLETION_REVIEW_REQUIRED',
    'GoalCloneService',
    'GoalProgressService',
    'MilestoneRewardService',
    'QuickGoalService',
    'build_checkup',
    'build_today_dashboard',
    'calculate_streak',
    'completion_review_clear_issue',
    'completion_review_issue',
]
