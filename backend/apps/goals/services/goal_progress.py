"""目标进度服务（由 services.py 拆分）"""

from datetime import date, timedelta

from .milestone_reward import MilestoneRewardService

class GoalProgressService:
    """目标进度计算服务"""

    @staticmethod
    def recalculate(goal, _depth=0):
        """重新计算目标综合进度

        🔴 优先级（2026-12-20 改）：
           1. 目标**自己**有里程碑 → 进度 = 已完成里程碑数 / 总里程碑数 × 100
           2. 自己没里程碑、有子目标 → 进度 = 子目标平均进度
           3. 都没有 → 0

           之前反过来「有子目标就先取子目标平均」，导致「一月一城」自己有 6 个
           里程碑只完成 1 个（16%），却因为下面挂着一个 100% 的子目标
           「26年旅行计划」被显示成 100% 并自动标成已完成。自己的里程碑才是
           自己干的事，子目标只是拆解，不能顶替自身进度。

        🔴 无论自己走哪条口径，算完都要向上冒泡到父目标。
        """
        if _depth > 20:
            # 防御：历史脏数据若成环，不无限递归
            return
        subs = goal.sub_goals.exclude(status='archived').exclude(status='abandoned')
        # 2026-12-20：先判「自身有没有里程碑」——自己的事优先。
        # 旧逻辑先看子目标，导致 1/6 的「一月一城」被 100% 的子目标顶成 100%。
        if goal.milestones.exists():
            milestone_progress = GoalProgressService._milestone_progress(goal)
            goal.progress_percentage = min(milestone_progress, 100)
            GoalProgressService._auto_transition_status(goal)
            goal.save(update_fields=['progress_percentage', 'status'])

            # 所有里程碑完成 → 检查目标完成奖励
            if goal.progress_percentage >= 100 and not goal.milestones.exclude(status='completed').exists():
                MilestoneRewardService._check_goal_completion_bonus(goal)
        elif subs.exists():
            total = sum(s.progress_percentage for s in subs)
            goal.progress_percentage = min(round(total / subs.count()), 100)
            GoalProgressService._auto_transition_status(goal)
            goal.save(update_fields=['progress_percentage', 'status'])
        else:
            goal.progress_percentage = 0
            goal.save(update_fields=['progress_percentage'])

        # 向上冒泡：父目标（以及更上层）的进度跟着子目标变
        if goal.parent_goal_id:
            GoalProgressService.recalculate(goal.parent_goal, _depth + 1)

    @staticmethod
    def _milestone_progress(goal):
        """里程碑维度进度：已完成里程碑占比"""
        milestones = goal.milestones.all()
        total = milestones.count()
        if total == 0:
            return 0
        completed = milestones.filter(status='completed').count()
        return int((completed / total) * 100)

    @staticmethod
    def ledger_progress(goal):
        """**账本口径**进度（只读，绝不落库）—— 页面唯一进度数字。

        口径：
        - 目标自己有里程碑 → 已完成里程碑 / 总里程碑（**自己干的事优先**）
        - 否则有子目标 → 子目标 `progress_percentage` 的平均
        - **都没有 → 返回 `None`**（「没有账本」≠「进度 0%」，§null/0 是三件事）

        与 `recalculate()` 的区别：这里**不写库、不改状态**，
        所以可以在 GET / 序列化器里安全调用。
        """
        # 与 recalculate 同口径（2026-12-20）：自身里程碑优先，其次子目标平均。
        total = goal.milestones.count()
        if total:
            done = goal.milestones.filter(status='completed').count()
            return int(done / total * 100)
        subs = goal.sub_goals.exclude(status='archived').exclude(status='abandoned')
        if subs.exists():
            values = [s.progress_percentage for s in subs]
            return round(sum(values) / len(values)) if values else None
        return None

    @staticmethod
    def _auto_transition_status(goal):
        """进度 100% 时自动流转状态为已完成"""
        if goal.progress_percentage >= 100 and goal.status == 'in-progress':
            goal.status = 'completed'

    @staticmethod
    def _action_progress(goal, days=30):
        """行为维度进度：近期行为完成率"""
        actions = goal.actions.all()
        if not actions.exists():
            return 0

        since = date.today() - timedelta(days=days)
        total_checkins = 0
        completed_checkins = 0

        for action in actions:
            if not action.completion_log:
                continue
            log = action.completion_log
            if isinstance(log, dict):
                for d_str, done in log.items():
                    try:
                        d = date.fromisoformat(d_str)
                        if d >= since:
                            total_checkins += 1
                            if done:
                                completed_checkins += 1
                    except (ValueError, TypeError):
                        continue

        if total_checkins == 0:
            return 0
        return int((completed_checkins / total_checkins) * 100)

    @staticmethod
    def batch_recalculate(goals):
        """批量重新计算进度"""
        for goal in goals:
            GoalProgressService.recalculate(goal)


