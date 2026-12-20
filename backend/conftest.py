"""pytest 全局配置：测试库建表与共享 fixture"""
import pytest
from django.db import connection

# wealth_bill_list 无 Django 模型（纯原生 SQL 操作的外部表），
# Django migrate 不会在测试库创建它，这里手动镜像生产表结构。
_CREATE_BILL_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS `wealth_bill_list` (
  `id` int NOT NULL AUTO_INCREMENT,
  `transaction_type` varchar(10) NOT NULL,
  `date` datetime NOT NULL,
  `category` varchar(50) DEFAULT NULL,
  `subcategory` varchar(50) DEFAULT NULL,
  `necessity` varchar(10) DEFAULT NULL,
  `effect` varchar(10) DEFAULT NULL COMMENT '消费效果(旺自己/克自己)',
  `period_tag` varchar(10) DEFAULT NULL COMMENT '赎回归属(为自己/过渡/为别人)',
  `exclude_from_period` tinyint(1) NOT NULL DEFAULT 0 COMMENT '不计入3年归属期',
  `project` varchar(100) DEFAULT NULL,
  `account` varchar(50) DEFAULT NULL,
  `account_currency` varchar(10) DEFAULT NULL,
  `amount` decimal(10,2) NOT NULL,
  `member` varchar(50) DEFAULT NULL,
  `merchant` varchar(100) DEFAULT NULL,
  `notes` text,
  `related_id` varchar(100) DEFAULT NULL,
  `year` int DEFAULT NULL,
  `month` int DEFAULT NULL,
  `day` int DEFAULT NULL,
  `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  `user_id` int DEFAULT NULL,
  PRIMARY KEY (`id`),
  KEY `idx_date` (`date`),
  KEY `idx_type` (`transaction_type`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
"""

# temporal_time_atracker_tasks_list（TemporalTask managed=False 外部表镜像）
_CREATE_TASK_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS `temporal_time_atracker_tasks_list` (
  `id` int NOT NULL AUTO_INCREMENT,
  `task_name` varchar(255) NOT NULL,
  `task_description` text,
  `start_time` datetime DEFAULT NULL,
  `end_time` datetime DEFAULT NULL,
  `duration` time DEFAULT NULL,
  `duration_hours` double DEFAULT NULL,
  `notes` text,
  `tags` text,
  `task_type` varchar(100) DEFAULT '其他',
  `year` int DEFAULT NULL,
  `mon` varchar(10) DEFAULT NULL,
  `day` int DEFAULT NULL,
  `week` int DEFAULT NULL,
  `quarter` int DEFAULT NULL,
  `category_level1` varchar(50) DEFAULT NULL,
  `category_level2` varchar(50) DEFAULT NULL,
  `category_color` varchar(20) DEFAULT NULL,
  `import_batch` varchar(50) DEFAULT NULL,
  `updated_at` datetime DEFAULT NULL,
  PRIMARY KEY (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
"""

# temporal_oneday_page_list（OneDayPage managed=False 外部表镜像）
_CREATE_ONEDAY_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS `temporal_oneday_page_list` (
  `oid` int NOT NULL AUTO_INCREMENT,
  `years` varchar(25) DEFAULT NULL,
  `oneday` int DEFAULT NULL,
  `page` int DEFAULT NULL,
  `total` int DEFAULT NULL,
  `title` varchar(255) NOT NULL,
  `begin_date` date NOT NULL,
  `otype` varchar(50) DEFAULT 'ONEDAY',
  `update_date` date DEFAULT NULL,
  `flag` varchar(50) DEFAULT NULL,
  `remark` varchar(255) DEFAULT NULL,
  `user_id` bigint DEFAULT NULL,
  PRIMARY KEY (`oid`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
"""

# health_step_info（HealthRecord managed=False 外部表镜像）
_CREATE_STEP_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS `health_step_info` (
  `hid` int NOT NULL AUTO_INCREMENT,
  `steps` int DEFAULT NULL,
  `htype` int DEFAULT 1,
  `cofficient` double DEFAULT NULL,
  `total` double DEFAULT NULL,
  `time` datetime DEFAULT NULL,
  `remark` varchar(255) DEFAULT NULL,
  `years` varchar(25) DEFAULT NULL,
  `user_id` int DEFAULT NULL,
  PRIMARY KEY (`hid`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
"""
# relationship_relationship（Relationship managed=False 镜像）
_CREATE_RELATIONSHIP_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS `relationship_relationship` (
  `id` int NOT NULL AUTO_INCREMENT,
  `name` varchar(100) NOT NULL,
  `alias` varchar(200) DEFAULT '',
  `met_date` date DEFAULT NULL,
  `met_place` varchar(200) DEFAULT '',
  `met_scene` text,
  `identity_then` varchar(200) DEFAULT '',
  `they_give_me` text,
  `i_give_them` text,
  `current_status` varchar(20) DEFAULT 'active',
  `current_quality` varchar(20) DEFAULT 'neutral',
  `notes` text,
  `tags` varchar(200) DEFAULT '',
  `user_id` int NOT NULL,
  `created_at` datetime DEFAULT CURRENT_TIMESTAMP,
  `updated_at` datetime DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
"""

# relationship_interaction（Interaction managed=False 镜像）
_CREATE_INTERACTION_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS `relationship_interaction` (
  `id` int NOT NULL AUTO_INCREMENT,
  `relationship_id` int NOT NULL,
  `happened_at` datetime NOT NULL,
  `method` varchar(20) DEFAULT '',
  `energy_score` smallint NOT NULL,
  `summary` varchar(200) DEFAULT '',
  `quality_shift` varchar(20) DEFAULT '',
  `next_reminder` varchar(200) DEFAULT '',
  `user_id` int NOT NULL,
  `created_at` datetime DEFAULT CURRENT_TIMESTAMP,
  `my_action` longtext NOT NULL,
  PRIMARY KEY (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
"""

# wealth_balance_list（WealthBalanceList managed=False 镜像）
_CREATE_BALANCE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS `wealth_balance_list` (
  `yearmon` varchar(10) NOT NULL,
  `wageincome` float DEFAULT NULL,
  `otherincome` float DEFAULT NULL,
  `outmoney` float DEFAULT NULL,
  `mbalance` float DEFAULT NULL,
  `btime` datetime DEFAULT NULL,
  `balance` float DEFAULT NULL,
  `accumulationfund` float DEFAULT NULL,
  `total` float DEFAULT NULL,
  `remarks` varchar(255) DEFAULT NULL,
  `distance` float DEFAULT NULL,
  `borrow` float DEFAULT NULL,
  `lend` float DEFAULT NULL,
  `realnum` float DEFAULT NULL,
  `user_id` int DEFAULT NULL,
  PRIMARY KEY (`yearmon`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
"""

# wealth_regular_list（WealthRegularList managed=False 镜像）
#
# 🔴 v3.62.20 补：这张表**一直没被镜像**，但迁移 0030 要给它发
#    `ALTER TABLE ... COMMENT`。`--reuse-db` 的旧测试库里它恰好存在，
#    所以此前看不出问题；一旦 `--create-db` 重建，迁移会直接
#    `Table 'wealth_regular_list' doesn't exist` 而整轮测试中断。
#    （这也是「外部表必须逐个镜像」这条约定的漏网之鱼。）
_CREATE_REGULAR_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS `wealth_regular_list` (
  `id` int NOT NULL AUTO_INCREMENT,
  `begin_date` date DEFAULT NULL,
  `end_date` date DEFAULT NULL,
  `value` float DEFAULT NULL,
  `flag` tinyint(1) DEFAULT NULL,
  `interest` float DEFAULT NULL,
  `remark` varchar(100) DEFAULT NULL,
  `bankinfo` varchar(20) DEFAULT NULL,
  `rate` float DEFAULT NULL,
  `user_id` int DEFAULT NULL,
  PRIMARY KEY (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
"""
# hobby_dance_list（DanceRecord managed=False 外部表镜像）
#
# 🔴 2026-10-16 补：它是**唯一没有镜像的外部表**。此前一直没暴雷，是因为
#    dance app 至今没有用例用到它；哪天有人给舞蹈记录写用例，`--create-db`
#    重建测试库后就会直接报「表不存在」—— 属于「等着踩」的坑。
#    DDL 与 `sqlmigrate dance 0001` 的输出逐字对齐（两处刻意的偏差：
#    ① 加 `IF NOT EXISTS`，与本文件其余镜像一致；② 末尾显式写 COLLATE，
#    因为 0001 的建表语句本轮刚从 utf8mb3 改为 utf8mb4 COLLATE utf8mb4_0900_ai_ci）。
_CREATE_DANCE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS `hobby_dance_list` (
  `id` bigint NOT NULL AUTO_INCREMENT,
  `study_time` date DEFAULT NULL COMMENT '学习日期',
  `score` int DEFAULT NULL COMMENT '自我评分（1-10）',
  `teacher_name` varchar(20) DEFAULT NULL COMMENT '授课老师',
  `dance_type` varchar(12) NOT NULL DEFAULT 'jazz' COMMENT '舞蹈类型：jazz, hiphop, 古典, 身体开发, MV, 形体软开',
  `difficulty` varchar(10) NOT NULL DEFAULT '入门' COMMENT '难度等级：入门, 入门小班, 二星, 进阶',
  `weekinfo` varchar(10) DEFAULT NULL COMMENT '周几（周一~周日）',
  `remark` varchar(100) DEFAULT NULL COMMENT '备注',
  `file_path` varchar(100) DEFAULT NULL COMMENT '录屏文件地址',
  `year` int DEFAULT NULL COMMENT '年份',
  `month` int DEFAULT NULL COMMENT '月份',
  `quarter` int DEFAULT NULL COMMENT '季度',
  `duration_minutes` int DEFAULT 60 COMMENT '课程时长（分钟）',
  `energy_level` int DEFAULT NULL COMMENT '体能消耗（1-5）',
  `improvement_note` varchar(200) DEFAULT NULL COMMENT '进步/待改进点',
  PRIMARY KEY (`id`),
  KEY `idx_study_time` (`study_time`),
  KEY `idx_dance_type` (`dance_type`),
  KEY `idx_teacher` (`teacher_name`),
  KEY `idx_difficulty` (`difficulty`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci
"""
# travel_list_info（TravelRecord managed=False 镜像，summary 聚合器依赖）
_CREATE_TRAVEL_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS `travel_list_info` (
  `tid` int NOT NULL AUTO_INCREMENT,
  `parentnode` varchar(50) DEFAULT NULL,
  `tname` varchar(255) DEFAULT NULL,
  `tyear` int DEFAULT NULL,
  `tcost` float DEFAULT NULL,
  `duration_days` int DEFAULT NULL,
  `rating` int DEFAULT NULL,
  `companions` varchar(200) DEFAULT NULL,
  `latitude` decimal(10,6) DEFAULT NULL,
  `longitude` decimal(10,6) DEFAULT NULL,
  `ttime` date DEFAULT NULL,
  `tremark` varchar(255) DEFAULT NULL,
  `user_id` int DEFAULT NULL,
  `district` varchar(100) DEFAULT '',
  PRIMARY KEY (`tid`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
"""
# toolkit_definition（ToolkitDefinition managed=False 镜像）
_CREATE_TOOLKIT_DEF_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS `toolkit_definition` (
  `id` int NOT NULL AUTO_INCREMENT,
  `tool_key` varchar(100) NOT NULL,
  `name` varchar(100) NOT NULL,
  `description` text,
  `icon` varchar(50) DEFAULT '?',
  `category` varchar(50) DEFAULT 'other',
  `input_schema` json NOT NULL,
  `output_type` varchar(50) DEFAULT 'file',
  `is_enabled` tinyint DEFAULT 1,
  `is_async` tinyint DEFAULT 1,
  `timeout_seconds` int DEFAULT 300,
  `user_id` int DEFAULT NULL,
  `created_at` datetime DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
"""


# toolkit_decision_tracker / toolkit_decision_record（managed 新表，--no-migrations 下镜像）
_CREATE_TRACKER_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS `toolkit_decision_tracker` (
  `id` integer NOT NULL AUTO_INCREMENT PRIMARY KEY,
  `user_id` integer NOT NULL,
  `topic` varchar(200) NOT NULL,
  `background` longtext NOT NULL,
  `start_date` date NOT NULL,
  `end_date` date NOT NULL,
  `status` varchar(20) NOT NULL,
  `final_decision` varchar(50) NOT NULL,
  `decision_date` date NULL,
  `review_note` longtext NOT NULL,
  `lean_options` json NULL,
  `result_top_n` smallint unsigned NOT NULL DEFAULT 1,
  `final_choices` json NULL,
  `created_at` datetime(6) NOT NULL,
  `updated_at` datetime(6) NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
"""
_CREATE_RECORD_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS `toolkit_decision_record` (
  `id` integer NOT NULL AUTO_INCREMENT PRIMARY KEY,
  `record_date` date NOT NULL,
  `tendency` varchar(50) NOT NULL,
  `reason` longtext NOT NULL,
  `intensity` smallint unsigned NOT NULL,
  `created_at` datetime(6) NOT NULL,
  `tracker_id` integer NOT NULL,
  KEY `tracker_record_idx` (`tracker_id`, `record_date`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
"""

# toolkit_electricity_record（managed 表，--no-migrations 下镜像）
# ⚠️ DDL 与 `manage.py sqlmigrate toolkit 0001_squashed_0018` 逐字对齐
_CREATE_ELECTRICITY_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS `toolkit_electricity_record` (
  `id` integer NOT NULL AUTO_INCREMENT PRIMARY KEY,
  `user_id` integer NOT NULL,
  `record_date` date NOT NULL,
  `meter_reading` numeric(10, 1) NOT NULL,
  `interval_usage` numeric(10, 1) NULL,
  `interval_days` integer NULL,
  `daily_avg` numeric(10, 2) NULL,
  `month_usage` numeric(10, 1) NULL,
  `notes` longtext NOT NULL,
  `created_at` datetime(6) NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
"""

# core_user_profile（用户配置，managed 表，--no-migrations 下镜像）
# ⚠️ 2026-09-30（v3.60.12）首次纳入：core app 长期**零测试**，所以这张表一直
#    靠 `--reuse-db` 复用旧测试库里的表在「蒙着」—— 测试库一旦重建就全挂。
#    DDL 与 `sqlmigrate core 0001`（建表）＋ `sqlmigrate core 0007`（补列）逐字对齐。
_CREATE_CORE_USER_PROFILE_SQL = """
CREATE TABLE IF NOT EXISTS `core_user_profile` (
  `id` bigint NOT NULL AUTO_INCREMENT PRIMARY KEY,
  `user_id` integer NOT NULL UNIQUE,
  `privacy_mode` bool NOT NULL,
  `logseq_path` varchar(500) NOT NULL,
  `quote_pool_max_len` integer UNSIGNED NOT NULL DEFAULT 500,
  `motto` varchar(200) NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
"""

# toolkit_quote（摘录馆，managed 表，--no-migrations 下镜像）
# ⚠️ 2026-09-30 补建：此前漏了这一张，靠 `--reuse-db` 在旧测试库上「蒙着」能跑 ——
#    一旦测试库重建（换机器 / 删库重跑），所有涉及摘录的用例会直接报「表不存在」。
#    DDL 与 `sqlmigrate toolkit 0001_squashed_0018` 的输出逐字对齐。
_CREATE_QUOTE_SQL = """
CREATE TABLE IF NOT EXISTS `toolkit_quote` (
  `id` integer NOT NULL AUTO_INCREMENT PRIMARY KEY,
  `user_id` integer NOT NULL,
  `content` longtext NOT NULL,
  `author` varchar(200) NOT NULL,
  `language` varchar(20) NOT NULL,
  `category` varchar(50) NOT NULL,
  `is_paragraph` bool NOT NULL,
  `short_title` varchar(100) NOT NULL,
  `source` varchar(200) NOT NULL,
  `tags` varchar(500) NOT NULL,
  `is_favorite` bool NOT NULL,
  `review_count` integer NOT NULL,
  `created_at` datetime(6) NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
"""

# toolkit_ask_topic / toolkit_ask_answer / toolkit_ask_scene（managed 表，--no-migrations 下镜像）
_CREATE_ASK_SCENE_SQL = """
CREATE TABLE IF NOT EXISTS `toolkit_ask_scene` (
  `id` integer NOT NULL AUTO_INCREMENT PRIMARY KEY,
  `user_id` integer NOT NULL,
  `name` varchar(100) NOT NULL,
  `description` longtext NOT NULL,
  `sort` integer NOT NULL,
  `created_at` datetime(6) NOT NULL,
  `updated_at` datetime(6) NOT NULL,
  UNIQUE KEY `name` (`name`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
"""
_CREATE_ASK_TOPIC_SQL = """
CREATE TABLE IF NOT EXISTS `toolkit_ask_topic` (
  `id` integer NOT NULL AUTO_INCREMENT PRIMARY KEY,
  `user_id` integer NOT NULL,
  `scene_id` integer NULL,
  `title` varchar(200) NOT NULL,
  `question` longtext NOT NULL,
  `background` longtext NOT NULL,
  `tags` json NOT NULL,
  `created_at` datetime(6) NOT NULL,
  `updated_at` datetime(6) NOT NULL,
  KEY `ask_topic_scene_idx` (`scene_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
"""
_CREATE_ASK_ANSWER_SQL = """
CREATE TABLE IF NOT EXISTS `toolkit_ask_answer` (
  `id` integer NOT NULL AUTO_INCREMENT PRIMARY KEY,
  `parent_id` integer NULL,
  `question` longtext NOT NULL,
  `ai` varchar(50) NOT NULL,
  `session` varchar(100) NOT NULL,
  `answer` longtext NOT NULL,
  `asked_at` datetime(6) NOT NULL,
  `verdict` varchar(10) NOT NULL,
  `note` longtext NOT NULL,
  `created_at` datetime(6) NOT NULL,
  `topic_id` integer NOT NULL,
  KEY `ask_topic_asked_idx` (`topic_id`, `asked_at`),
  KEY `ask_answer_parent_idx` (`parent_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
"""

# travel_wish（旅行心愿单，镜像迁移 0003 的建表，--reuse-db 下已手动补齐）
_CREATE_WISH_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS `travel_wish` (
  `id` integer NOT NULL AUTO_INCREMENT PRIMARY KEY,
  `user_id` integer NOT NULL,
  `name` varchar(200) NOT NULL,
  `category` varchar(20) NOT NULL,
  `province` varchar(50) NOT NULL,
  `city` varchar(100) NOT NULL,
  `district` varchar(100) NOT NULL DEFAULT '',
  `lng` double NULL,
  `lat` double NULL,
  `status` varchar(20) NOT NULL,
  `visited_at` date NULL,
  `visit_rating` smallint unsigned NULL,
  `visit_notes` longtext NOT NULL,
  `worth_revisit` tinyint(1) NOT NULL,
  `visit_plan_id` int NULL,
  `visit_record_id` int NULL,
  `notes` longtext NOT NULL,
  `created_at` datetime(6) NOT NULL,
  `updated_at` datetime(6) NOT NULL,
  KEY `travel_wish_name_c47f26_idx` (`name`),
  KEY `travel_wish_provinc_b3c39f_idx` (`province`),
  KEY `travel_wish_status_ce8a7b_idx` (`status`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
"""

# travel_plan_stop（旅行 0010，managed 新表；--no-migrations --reuse-db 下镜像）
#
# ⚠️ DDL 与 `manage.py sqlmigrate travel 0010` 逐字对齐（`id` 是 integer、
#    `order` / `days` 是 smallint unsigned）。两张 CHECK 刻意不写：
#    非负由 Django 侧字段类型保证，测试库不必依赖 DB CHECK。
#    FK 不带 ON DELETE（Django 在应用层管级联：plan CASCADE、item→stop PROTECT）。
# ⚠️ 顺序：`travel_plan` 由模型建表（managed），故本表排在文件任意位置都不缺前置。
_CREATE_TRAVEL_STOP_SQL = """
CREATE TABLE IF NOT EXISTS `travel_plan_stop` (
  `id` integer NOT NULL AUTO_INCREMENT PRIMARY KEY,
  `city` varchar(100) NOT NULL,
  `province` varchar(50) NOT NULL,
  `order` smallint unsigned NOT NULL,
  `days` smallint unsigned NULL,
  `notes` longtext NOT NULL,
  `plan_id` integer NOT NULL,
  CONSTRAINT `uniq_travel_stop_plan_order` UNIQUE (`plan_id`, `order`),
  CONSTRAINT `travel_plan_stop_plan_id_64a28bbd_fk_travel_plan_id` FOREIGN KEY (`plan_id`) REFERENCES `travel_plan` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
"""

# ⚠️ travel 0010 给**已存在**的 `travel_plan_item` 加了 `stop_id`。
#    `--reuse-db` 复用的旧测试库里那张表还是 0009 的样子，而
#    `CREATE TABLE IF NOT EXISTS` 遇到已存在的表什么也不做 ⇒ 列不存在，
#    随后 ORM 一 SELECT `stop_id` 就报 Unknown column（看着像「迁移没跑」）。
#    处置与其余补列 patch 一致：查 information_schema，缺什么补什么（幂等、不删不动）。
_TRAVEL_PLAN_ITEM_STOP_FK = 'travel_plan_item_stop_id_43326aef_fk_travel_plan_stop_id'


def _patch_travel_plan_item_columns(cursor) -> None:
    """给已存在的 `travel_plan_item` 补 0010 的 `stop_id` 列与外键（幂等、不删不动）。"""
    cursor.execute(
        """
        SELECT COLUMN_NAME FROM information_schema.COLUMNS
         WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'travel_plan_item'
        """,
    )
    existing = {row[0] for row in cursor.fetchall()}
    if not existing:
        return          # 表还没建：Django 侧用当前模型建表，已经带着新列
    if 'stop_id' not in existing:
        cursor.execute('ALTER TABLE `travel_plan_item` ADD COLUMN `stop_id` integer NULL')
    cursor.execute(
        """
        SELECT CONSTRAINT_NAME FROM information_schema.TABLE_CONSTRAINTS
         WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'travel_plan_item'
           AND CONSTRAINT_TYPE = 'FOREIGN KEY'
        """,
    )
    constraints = {row[0] for row in cursor.fetchall()}
    if _TRAVEL_PLAN_ITEM_STOP_FK not in constraints:
        cursor.execute(
            f'ALTER TABLE `travel_plan_item` ADD CONSTRAINT `{_TRAVEL_PLAN_ITEM_STOP_FK}`'
            ' FOREIGN KEY (`stop_id`) REFERENCES `travel_plan_stop` (`id`)',
        )


# ⚠️ 2026-11-02 起赎回期**已无表**（v3.64.20 第 4 轮）：
#    `redemption_period` / `redemption_week_snapshot` 退役，
#    `redemption_pool_inject` 搬到 `selfrun_pool_inject`（见 selfrun 那一段）。
#    旧镜像 DDL 已删 —— 留着会让 `--reuse-db` 下的旧库继续带着三张本该消失的表，
#    于是「已删表」这件事在测试里永远看不出来。


# 时间重构 L1 分组 / L2 活动类型映射（managed 表，--no-migrations 下镜像）
_CREATE_ACTIVITY_GROUP_SQL = """
CREATE TABLE IF NOT EXISTS `temporal_activity_group` (
  `id` integer NOT NULL AUTO_INCREMENT PRIMARY KEY,
  `name` varchar(50) NOT NULL,
  `color` varchar(7) NULL,
  `sort_order` integer NOT NULL,
  `is_system` tinyint(1) NOT NULL,
  `note` longtext NULL,
  `created_at` datetime(6) NOT NULL,
  `updated_at` datetime(6) NOT NULL,
  UNIQUE KEY `temporal_activity_group_name_4a5c8d_idx` (`name`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
"""
_CREATE_TASK_META_SQL = """
CREATE TABLE IF NOT EXISTS `temporal_task_meta` (
  `id` integer NOT NULL AUTO_INCREMENT PRIMARY KEY,
  `task_name` varchar(255) NOT NULL,
  `activity_type` varchar(50) NOT NULL,
  `default_attribution` varchar(10) NULL,
  `is_system` tinyint(1) NOT NULL,
  `counts_growth` tinyint(1) DEFAULT 0 NOT NULL,
  `daily_role` varchar(20) DEFAULT '' NOT NULL,
  `note` longtext NULL,
  `created_at` datetime(6) NOT NULL,
  `updated_at` datetime(6) NOT NULL,
  `group_id` integer NULL,
  UNIQUE KEY `temporal_task_meta_task_name_6b7e1f_idx` (`task_name`),
  KEY `temporal_ta_activi_2d3a6f_idx` (`activity_type`),
  KEY `temporal_ta_group_3c4b7e_idx` (`group_id`),
  CONSTRAINT `temporal_task_meta_group_id_8c9d2a_fk` FOREIGN KEY (`group_id`)
    REFERENCES `temporal_activity_group` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
"""

# 实时计时会话（v3.63.x，managed 新表；--no-migrations --reuse-db 下镜像）。
# ⚠️ 列定义与 `manage.py sqlmigrate temporal 0016` 逐字对齐：
#    少一列 ⇒ 测试报「表存在但没有 xxx 列」，且报错点在业务代码里、看起来像代码 bug。
_CREATE_TIMER_SESSION_SQL = """
CREATE TABLE IF NOT EXISTS `temporal_timer_session` (
  `id` integer NOT NULL AUTO_INCREMENT PRIMARY KEY,
  `task_name` varchar(255) NOT NULL,
  `start_time` datetime(6) NOT NULL,
  `end_time` datetime(6) NULL,
  `notes` longtext NOT NULL,
  `status` varchar(20) NOT NULL,
  `task_id` integer NULL,
  `created_at` datetime(6) NOT NULL,
  `updated_at` datetime(6) NOT NULL,
  KEY `temporal_timer_status_idx` (`status`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
"""


# 负债明细 / 应收借出（wealth app managed 新表，--no-migrations --reuse-db 下镜像）
# ⚠️ DDL 必须与 manage.py sqlmigrate wealth 0016 的输出逐字对齐，
#    否则测试库与开发库结构漂移，测试通过只说明「镜像自洽」。
_CREATE_LIABILITY_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS `wealth_liability_detail` (
  `id` integer NOT NULL AUTO_INCREMENT PRIMARY KEY,
  `name` varchar(50) NOT NULL,
  `category` varchar(10) NOT NULL,
  `principal` double NOT NULL,
  `outstanding` double NOT NULL,
  `annual_rate` double NOT NULL,
  `start_date` date NULL,
  `due_date` date NULL,
  `repayment_method` varchar(10) NOT NULL,
  `monthly_payment` double NOT NULL,
  `status` varchar(10) NOT NULL,
  `remark` varchar(200) NULL,
  `user_id` integer NOT NULL,
  `created_at` datetime(6) NOT NULL,
  `updated_at` datetime(6) NOT NULL,
  KEY `wealth_liab_user_id_b0abef_idx` (`user_id`, `status`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
"""
_CREATE_RECEIVABLE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS `wealth_receivable_detail` (
  `id` integer NOT NULL AUTO_INCREMENT PRIMARY KEY,
  `counterparty` varchar(50) NOT NULL,
  `principal` double NOT NULL,
  `received` double NOT NULL,
  `lend_date` date NULL,
  `due_date` date NULL,
  `annual_rate` double NOT NULL,
  `status` varchar(10) NOT NULL,
  `remark` varchar(200) NULL,
  `user_id` integer NOT NULL,
  `created_at` datetime(6) NOT NULL,
  `updated_at` datetime(6) NOT NULL,
  KEY `wealth_rece_user_id_95e4d6_idx` (`user_id`, `status`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
"""


# wealth_cash_flow（WealthCashFlow managed=False 镜像）
# 这张是外部遗留表，Django migrate 不建；此前仅靠「复用已有测试库」碰巧存在，
# 一旦有人跑 --create-db 就会消失，整组资产口径测试集体报「表不存在」。
# 补上镜像后 --create-db 也能自洽（--reuse-db 仍照常走 IF NOT EXISTS 跳过）。
_CREATE_CASHFLOW_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS `wealth_cash_flow` (
  `baid` int NOT NULL AUTO_INCREMENT COMMENT '编号',
  `yearmon` varchar(10) DEFAULT NULL COMMENT '年月',
  `zplay` float DEFAULT NULL COMMENT '支付宝',
  `wechat` float DEFAULT NULL COMMENT '微信',
  `cash` float DEFAULT NULL COMMENT '现金',
  `jianbank` float DEFAULT NULL COMMENT '建行',
  `gongbank` float DEFAULT NULL COMMENT '工行',
  `zhongbank` float DEFAULT NULL COMMENT '中国银行',
  `nongbank` float DEFAULT NULL COMMENT '农村信用社',
  `accumulationfund` float DEFAULT NULL COMMENT '公积金',
  `lend` float DEFAULT NULL COMMENT '借出',
  `borrow` float DEFAULT NULL COMMENT '负债',
  `flow_total` float DEFAULT NULL COMMENT '总现金流',
  `total` float DEFAULT NULL COMMENT '总额',
  `btime` date DEFAULT NULL COMMENT '复盘时间',
  `remarks` varchar(255) DEFAULT NULL COMMENT '备注',
  `realnum` float DEFAULT NULL COMMENT '真正在手里的',
  PRIMARY KEY (`baid`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
"""

# 资产科目 / 快照头 / 快照明细（wealth app managed 新表，--no-migrations --reuse-db 下镜像）
# ⚠️ DDL 必须与 manage.py sqlmigrate wealth 0017 的输出逐字对齐，
#    否则测试库与开发库结构漂移，测试通过只说明「镜像自洽」。
#    注意两条 FK 未写 ON DELETE：MySQL 默认 RESTRICT，与 Django 侧
#    `on_delete=PROTECT`（account）双保险一致 —— 被快照引用的科目删不掉。
_CREATE_ASSET_ACCOUNT_SQL = """
CREATE TABLE IF NOT EXISTS `wealth_asset_account` (
  `id` integer AUTO_INCREMENT NOT NULL PRIMARY KEY,
  `code` varchar(20) NULL,
  `name` varchar(50) NOT NULL,
  `category` varchar(10) NOT NULL,
  `account_kind` varchar(20) NOT NULL,
  `institution` varchar(50) NULL,
  `is_liquid` bool NOT NULL,
  `include_in_balance_sheet` bool NOT NULL,
  `sort` integer NOT NULL,
  `is_active` bool NOT NULL,
  `note` varchar(200) NULL,
  `user_id` integer NOT NULL,
  `created_at` datetime(6) NOT NULL,
  `updated_at` datetime(6) NOT NULL,
  CONSTRAINT `wealth_asset_account_user_code_uniq` UNIQUE (`user_id`, `code`),
  KEY `wealth_acct_user_active_idx` (`user_id`, `is_active`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
"""
_CREATE_ASSET_SNAPSHOT_SQL = """
CREATE TABLE IF NOT EXISTS `wealth_asset_snapshot` (
  `id` integer AUTO_INCREMENT NOT NULL PRIMARY KEY,
  `yearmon` varchar(10) NOT NULL,
  `snapshot_date` date NULL,
  `borrow` double precision NOT NULL,
  `lend` double precision NOT NULL,
  `remarks` varchar(255) NULL,
  `user_id` integer NOT NULL,
  `created_at` datetime(6) NOT NULL,
  `updated_at` datetime(6) NOT NULL,
  CONSTRAINT `wealth_asset_snap_user_yearmon_uniq` UNIQUE (`user_id`, `yearmon`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
"""
_CREATE_ASSET_SNAPSHOT_ITEM_SQL = """
CREATE TABLE IF NOT EXISTS `wealth_asset_snapshot_item` (
  `id` integer AUTO_INCREMENT NOT NULL PRIMARY KEY,
  `amount` double precision NOT NULL,
  `account_id` integer NOT NULL,
  `snapshot_id` integer NOT NULL,
  CONSTRAINT `wealth_asset_item_snap_acct_uniq` UNIQUE (`snapshot_id`, `account_id`),
  CONSTRAINT `wealth_asset_snapsho_account_id_75c9cd8f_fk_wealth_as` FOREIGN KEY (`account_id`) REFERENCES `wealth_asset_account` (`id`),
  CONSTRAINT `wealth_asset_snapsho_snapshot_id_a6f8d20b_fk_wealth_as` FOREIGN KEY (`snapshot_id`) REFERENCES `wealth_asset_snapshot` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
"""


# ⚠️ DDL 必须与 manage.py sqlmigrate wealth 0018 的输出逐字对齐
_CREATE_CLASSIFY_RULE_SQL = """
CREATE TABLE IF NOT EXISTS `wealth_classify_rule` (
  `id` integer AUTO_INCREMENT NOT NULL PRIMARY KEY,
  `rule_field` varchar(20) NOT NULL,
  `match_value` varchar(100) NOT NULL,
  `income_type` varchar(10) NULL,
  `expense_nature` varchar(10) NULL,
  `cashflow_class` varchar(20) NULL,
  `priority` integer NOT NULL,
  `is_active` bool NOT NULL,
  `note` varchar(200) NULL,
  `user_id` integer NOT NULL,
  `created_at` datetime(6) NOT NULL,
  `updated_at` datetime(6) NOT NULL,
  CONSTRAINT `wealth_classify_user_field_value_uniq` UNIQUE (`user_id`, `rule_field`, `match_value`),
  KEY `wealth_cls_user_active_idx` (`user_id`, `is_active`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
"""


# ⚠️ 以下 5 张 DDL 必须与 manage.py sqlmigrate wealth 0019 的输出逐字对齐
#    （--no-migrations --reuse-db 下新 managed 表不会自动进测试库）。
#    建表顺序不能改：item 的 unit_id 外键指向 unit，必须先建 category → unit。
_CREATE_SURVIVAL_CATEGORY_SQL = """
CREATE TABLE IF NOT EXISTS `wealth_survival_category` (
  `id` integer AUTO_INCREMENT NOT NULL PRIMARY KEY,
  `user_id` integer NOT NULL,
  `name` varchar(50) NOT NULL,
  `consume_mode` varchar(20) NOT NULL,
  `aggregate_mode` varchar(20) NOT NULL,
  `icon` varchar(20) NOT NULL,
  `description` varchar(200) NOT NULL,
  `sort_order` integer NOT NULL,
  `created_at` datetime(6) NOT NULL,
  `updated_at` datetime(6) NOT NULL,
  CONSTRAINT `wealth_surv_cat_user_name_uniq` UNIQUE (`user_id`, `name`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
"""
_CREATE_SURVIVAL_UNIT_SQL = """
CREATE TABLE IF NOT EXISTS `wealth_survival_unit` (
  `id` integer AUTO_INCREMENT NOT NULL PRIMARY KEY,
  `user_id` integer NOT NULL,
  `name` varchar(20) NOT NULL,
  `base_unit` varchar(20) NOT NULL,
  `to_base_rate` numeric(14, 4) NOT NULL,
  `is_serving_unit` bool NOT NULL,
  `note` varchar(100) NOT NULL,
  `sort_order` integer NOT NULL,
  `created_at` datetime(6) NOT NULL,
  `category_id` integer NOT NULL,
  CONSTRAINT `wealth_surv_unit_user_cat_name_uniq` UNIQUE (`user_id`, `category_id`, `name`),
  CONSTRAINT `wealth_survival_unit_category_id_268df492_fk_wealth_su` FOREIGN KEY (`category_id`) REFERENCES `wealth_survival_category` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
"""
_CREATE_SURVIVAL_ITEM_SQL = """
CREATE TABLE IF NOT EXISTS `wealth_survival_item` (
  `id` integer AUTO_INCREMENT NOT NULL PRIMARY KEY,
  `user_id` integer NOT NULL,
  `name` varchar(200) NOT NULL,
  `quantity` numeric(14, 2) NOT NULL,
  `satiety` varchar(20) NOT NULL,
  `grade` varchar(20) NOT NULL,
  `status` varchar(20) NOT NULL,
  `days_per_unit` numeric(10, 1) NULL,
  `uses_per_unit` numeric(10, 2) NULL,
  `use_cycle_num` numeric(6, 2) NULL,
  `use_cycle_unit` varchar(10) NULL,
  `use_times` numeric(6, 2) NULL,
  `stocktake_cycle_days` integer NULL,
  `restock_threshold` numeric(14, 2) NULL,
  `expire_date` date NULL,
  `purchase_date` date NULL,
  `purchase_cost` numeric(12, 2) NULL,
  `notes` longtext NOT NULL,
  `tags` json NOT NULL,
  `created_at` datetime(6) NOT NULL,
  `updated_at` datetime(6) NOT NULL,
  `category_id` integer NOT NULL,
  `unit_id` integer NULL,
  CONSTRAINT `wealth_survival_item_unit_id_17ac547d_fk_wealth_survival_unit_id` FOREIGN KEY (`unit_id`) REFERENCES `wealth_survival_unit` (`id`),
  CONSTRAINT `wealth_survival_item_category_id_c605b88a_fk_wealth_su` FOREIGN KEY (`category_id`) REFERENCES `wealth_survival_category` (`id`),
  KEY `wealth_surv_item_cat_idx` (`user_id`, `category_id`),
  KEY `wealth_surv_item_expire_idx` (`expire_date`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
"""
_CREATE_SURVIVAL_RECIPE_SQL = """
CREATE TABLE IF NOT EXISTS `wealth_survival_recipe` (
  `id` integer AUTO_INCREMENT NOT NULL PRIMARY KEY,
  `user_id` integer NOT NULL,
  `name` varchar(50) NOT NULL,
  `meals_per_day` numeric(4, 1) NOT NULL,
  `note` varchar(200) NOT NULL,
  `sort_order` integer NOT NULL,
  `created_at` datetime(6) NOT NULL,
  `updated_at` datetime(6) NOT NULL,
  `category_id` integer NOT NULL,
  CONSTRAINT `wealth_surv_recipe_user_cat_name_uniq` UNIQUE (`user_id`, `category_id`, `name`),
  CONSTRAINT `wealth_survival_reci_category_id_37c39886_fk_wealth_su` FOREIGN KEY (`category_id`) REFERENCES `wealth_survival_category` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
"""
_CREATE_SURVIVAL_RECIPE_LINE_SQL = """
CREATE TABLE IF NOT EXISTS `wealth_survival_recipe_line` (
  `id` integer AUTO_INCREMENT NOT NULL PRIMARY KEY,
  `role` varchar(20) NOT NULL,
  `quantity_per_serving` numeric(14, 4) NOT NULL,
  `note` varchar(200) NOT NULL,
  `created_at` datetime(6) NOT NULL,
  `item_id` integer NOT NULL,
  `recipe_id` integer NOT NULL,
  `unit_id` integer NULL,
  CONSTRAINT `wealth_survival_reci_item_id_7b239286_fk_wealth_su` FOREIGN KEY (`item_id`) REFERENCES `wealth_survival_item` (`id`),
  CONSTRAINT `wealth_survival_reci_recipe_id_880447c2_fk_wealth_su` FOREIGN KEY (`recipe_id`) REFERENCES `wealth_survival_recipe` (`id`),
  CONSTRAINT `wealth_survival_reci_unit_id_2be21627_fk_wealth_su` FOREIGN KEY (`unit_id`) REFERENCES `wealth_survival_unit` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
"""
# 盘点快照（v3.59.0 二期）—— 与 `sqlmigrate wealth 0020` 输出逐字对齐。
# ⚠️ 外键**不写 ON DELETE**：Django 的 CASCADE / SET_NULL 由应用层执行，
#    DB 层加了子句就与真实迁移不一致，测试会掩盖真实的删除行为。
_CREATE_SURVIVAL_SNAPSHOT_SQL = """
CREATE TABLE IF NOT EXISTS `wealth_survival_snapshot` (
  `id` integer AUTO_INCREMENT NOT NULL PRIMARY KEY,
  `user_id` integer NOT NULL,
  `snapshot_date` date NOT NULL,
  `source` varchar(20) NOT NULL,
  `note` varchar(200) NOT NULL,
  `days_optimistic` numeric(12, 2) NULL,
  `days_likely` numeric(12, 2) NULL,
  `days_pessimistic` numeric(12, 2) NULL,
  `days_expected` numeric(12, 2) NULL,
  `spread` numeric(12, 2) NULL,
  `shortest_category` varchar(50) NOT NULL,
  `bottleneck` varchar(20) NOT NULL,
  `cash_months` numeric(10, 2) NULL,
  `cash_days` numeric(12, 2) NULL,
  `coverage_pct` numeric(8, 2) NULL,
  `coverage_remaining_days` integer NULL,
  `category_count` integer NOT NULL,
  `item_count` integer NOT NULL,
  `snack_days` numeric(12, 2) NULL,
  `issue_count` integer NOT NULL,
  `trustworthy` bool NOT NULL,
  `created_at` datetime(6) NOT NULL,
  CONSTRAINT `wealth_surv_snap_user_date_uniq` UNIQUE (`user_id`, `snapshot_date`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
"""
_CREATE_SURVIVAL_SNAPSHOT_CATEGORY_SQL = """
CREATE TABLE IF NOT EXISTS `wealth_survival_snapshot_category` (
  `id` integer AUTO_INCREMENT NOT NULL PRIMARY KEY,
  `category_name` varchar(50) NOT NULL,
  `consume_mode` varchar(20) NOT NULL,
  `aggregate_mode_effective` varchar(20) NOT NULL,
  `days_optimistic` numeric(12, 2) NULL,
  `days_likely` numeric(12, 2) NULL,
  `days_pessimistic` numeric(12, 2) NULL,
  `days_expected` numeric(12, 2) NULL,
  `usable_item_count` integer NOT NULL,
  `item_count` integer NOT NULL,
  `snack_days` numeric(12, 2) NULL,
  `issue_count` integer NOT NULL,
  `trustworthy` bool NOT NULL,
  `category_id` integer NULL,
  `snapshot_id` integer NOT NULL,
  CONSTRAINT `wealth_surv_snapcat_name_uniq` UNIQUE (`snapshot_id`, `category_name`),
  CONSTRAINT `wealth_survival_snap_category_id_3d6defd1_fk_wealth_su` FOREIGN KEY (`category_id`) REFERENCES `wealth_survival_category` (`id`),
  CONSTRAINT `wealth_survival_snap_snapshot_id_5148c583_fk_wealth_su` FOREIGN KEY (`snapshot_id`) REFERENCES `wealth_survival_snapshot` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
"""
# 实盘盘点（v3.59.3）—— 与 `sqlmigrate wealth 0021` 输出逐字对齐。
# ⚠️ 同样不写 ON DELETE：`item` 的 SET_NULL 与 `stocktake` 的 CASCADE 都由应用层执行。
_CREATE_SURVIVAL_STOCKTAKE_SQL = """
CREATE TABLE IF NOT EXISTS `wealth_survival_stocktake` (
  `id` integer AUTO_INCREMENT NOT NULL PRIMARY KEY,
  `user_id` integer NOT NULL,
  `stocktake_date` date NOT NULL,
  `source` varchar(20) NOT NULL,
  `note` varchar(200) NOT NULL,
  `created_at` datetime(6) NOT NULL,
  KEY `wealth_surv_take_date_idx` (`user_id`, `stocktake_date`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
"""
_CREATE_SURVIVAL_STOCKTAKE_LINE_SQL = """
CREATE TABLE IF NOT EXISTS `wealth_survival_stocktake_line` (
  `id` integer AUTO_INCREMENT NOT NULL PRIMARY KEY,
  `item_name` varchar(200) NOT NULL,
  `category_name` varchar(50) NOT NULL,
  `unit_name` varchar(20) NOT NULL,
  `book_quantity` numeric(14, 2) NOT NULL,
  `actual_quantity` numeric(14, 2) NOT NULL,
  `note` varchar(200) NOT NULL,
  `created_at` datetime(6) NOT NULL,
  `item_id` integer NULL,
  `stocktake_id` integer NOT NULL,
  CONSTRAINT `wealth_survival_stoc_item_id_696ab844_fk_wealth_su` FOREIGN KEY (`item_id`) REFERENCES `wealth_survival_item` (`id`),
  CONSTRAINT `wealth_survival_stoc_stocktake_id_411b0c30_fk_wealth_su` FOREIGN KEY (`stocktake_id`) REFERENCES `wealth_survival_stocktake` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
"""

# 必需品基准清单（v3.59.7；v3.59.12 起关联改为多对多，本表不再有 `item_id`）
# —— 与 `sqlmigrate wealth 0024` 输出逐字对齐。
# ⚠️ 同样不写 ON DELETE：`category` 的 CASCADE 由应用层执行。
# ⚠️ 旧测试库（`--reuse-db` 复用的那份）里这张表**还留着 `item_id` 列** ——
#    `CREATE TABLE IF NOT EXISTS` 遇到已存在的表什么也不做。留着无害：
#    模型里已经没有这个字段，ORM 既不 SELECT 也不写它。不去 ALTER DROP
#    是为了守住「只加缺的列，不删列、不动数据」那条非破坏性约定。
_CREATE_SURVIVAL_ESSENTIAL_SQL = """
CREATE TABLE IF NOT EXISTS `wealth_survival_essential` (
  `id` integer AUTO_INCREMENT NOT NULL PRIMARY KEY,
  `user_id` integer NOT NULL,
  `name` varchar(100) NOT NULL,
  `scope` varchar(20) NOT NULL,
  `unit_name` varchar(20) NOT NULL,
  `hint` varchar(200) NOT NULL,
  `note` varchar(200) NOT NULL,
  `sort_order` integer NOT NULL,
  `created_at` datetime(6) NOT NULL,
  `updated_at` datetime(6) NOT NULL,
  `category_id` integer NOT NULL,
  KEY `wealth_surv_ess_cat_idx` (`user_id`, `category_id`),
  CONSTRAINT `wealth_surv_ess_user_name_uniq` UNIQUE (`user_id`, `name`),
  CONSTRAINT `wealth_survival_esse_category_id_09628944_fk_wealth_su` FOREIGN KEY (`category_id`) REFERENCES `wealth_survival_category` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
"""

# 必需品 ↔ 物品 的多对多中间表（v3.59.12）—— 与 `sqlmigrate wealth 0024` 逐字对齐。
# 🔴 这是本项目第一张 **Django 自动创建**的中间表（没有显式 through 模型），
#    表名与列名都是 Django 按规则拼的，不能凭印象写 ——
#    必须照抄 `sqlmigrate` 的输出。⚠️ 主键是 `bigint`（不是其它表的 `integer`）。
_CREATE_SURVIVAL_ESSENTIAL_ITEMS_SQL = """
CREATE TABLE IF NOT EXISTS `wealth_survival_essential_items` (
  `id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY,
  `survivalessential_id` integer NOT NULL,
  `survivalitem_id` integer NOT NULL,
  CONSTRAINT `wealth_survival_essentia_survivalessential_id_sur_79bcf1de_uniq` UNIQUE (`survivalessential_id`, `survivalitem_id`),
  CONSTRAINT `wealth_survival_esse_survivalessential_id_a3a66c92_fk_wealth_su` FOREIGN KEY (`survivalessential_id`) REFERENCES `wealth_survival_essential` (`id`),
  CONSTRAINT `wealth_survival_esse_survivalitem_id_0fc5ff14_fk_wealth_su` FOREIGN KEY (`survivalitem_id`) REFERENCES `wealth_survival_item` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
"""

# 组合（v3.59.13）—— 与 `sqlmigrate wealth 0025` 输出逐字对齐。
# 三张表都是**新建**的：既有 `wealth_survival_recipe_line` 一个字节都没动
# （组合行刻意另起一张表，见模型注释），所以这里没有补列 / 改列定义的活儿。
_CREATE_SURVIVAL_COMBO_SQL = """
CREATE TABLE IF NOT EXISTS `wealth_survival_combo` (
  `id` integer AUTO_INCREMENT NOT NULL PRIMARY KEY,
  `user_id` integer NOT NULL,
  `name` varchar(50) NOT NULL,
  `note` varchar(200) NOT NULL,
  `sort_order` integer NOT NULL,
  `created_at` datetime(6) NOT NULL,
  `updated_at` datetime(6) NOT NULL,
  `category_id` integer NOT NULL,
  KEY `wealth_surv_combo_cat_idx` (`user_id`, `category_id`),
  CONSTRAINT `wealth_surv_combo_user_cat_name_uniq` UNIQUE (`user_id`, `category_id`, `name`),
  CONSTRAINT `wealth_survival_comb_category_id_8bbccc4c_fk_wealth_su` FOREIGN KEY (`category_id`) REFERENCES `wealth_survival_category` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
"""
_CREATE_SURVIVAL_COMBO_ITEM_SQL = """
CREATE TABLE IF NOT EXISTS `wealth_survival_combo_item` (
  `id` integer AUTO_INCREMENT NOT NULL PRIMARY KEY,
  `quantity_per_serving` numeric(14, 4) NOT NULL,
  `created_at` datetime(6) NOT NULL,
  `combo_id` integer NOT NULL,
  `item_id` integer NOT NULL,
  `unit_id` integer NULL,
  CONSTRAINT `wealth_surv_combo_item_uniq` UNIQUE (`combo_id`, `item_id`),
  CONSTRAINT `wealth_survival_comb_combo_id_a268e7fe_fk_wealth_su` FOREIGN KEY (`combo_id`) REFERENCES `wealth_survival_combo` (`id`),
  CONSTRAINT `wealth_survival_comb_item_id_71420722_fk_wealth_su` FOREIGN KEY (`item_id`) REFERENCES `wealth_survival_item` (`id`),
  CONSTRAINT `wealth_survival_comb_unit_id_361aae7c_fk_wealth_su` FOREIGN KEY (`unit_id`) REFERENCES `wealth_survival_unit` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
"""
_CREATE_SURVIVAL_RECIPE_COMBO_LINE_SQL = """
CREATE TABLE IF NOT EXISTS `wealth_survival_recipe_combo_line` (
  `id` integer AUTO_INCREMENT NOT NULL PRIMARY KEY,
  `role` varchar(20) NOT NULL,
  `note` varchar(200) NOT NULL,
  `created_at` datetime(6) NOT NULL,
  `combo_id` integer NOT NULL,
  `recipe_id` integer NOT NULL,
  CONSTRAINT `wealth_surv_recipe_combo_uniq` UNIQUE (`recipe_id`, `combo_id`),
  CONSTRAINT `wealth_survival_reci_combo_id_21018b0a_fk_wealth_su` FOREIGN KEY (`combo_id`) REFERENCES `wealth_survival_combo` (`id`),
  CONSTRAINT `wealth_survival_reci_recipe_id_e66af64e_fk_wealth_su` FOREIGN KEY (`recipe_id`) REFERENCES `wealth_survival_recipe` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
"""
_CREATE_PROPERTY_CATEGORY_SQL = """
CREATE TABLE IF NOT EXISTS `wealth_property_category` (
  `id` integer AUTO_INCREMENT NOT NULL PRIMARY KEY,
  `user_id` integer NOT NULL,
  `name` varchar(50) NOT NULL,
  `icon` varchar(20) NOT NULL,
  `default_lifespan_months` integer NULL,
  `sort_order` integer NOT NULL,
  `note` varchar(200) NOT NULL,
  `created_at` datetime(6) NOT NULL,
  `updated_at` datetime(6) NOT NULL,
  CONSTRAINT `wealth_prop_cat_user_name_uniq` UNIQUE (`user_id`, `name`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
"""
_CREATE_PROPERTY_SQL = """
CREATE TABLE IF NOT EXISTS `wealth_property` (
  `id` integer AUTO_INCREMENT NOT NULL PRIMARY KEY,
  `user_id` integer NOT NULL,
  `name` varchar(100) NOT NULL,
  `spec` varchar(100) NOT NULL,
  `location` varchar(50) NOT NULL,
  `purchase_amount` numeric(12, 2) NULL,
  `purchase_date` date NULL,
  `lifespan_months` integer NULL,
  `status` varchar(20) NOT NULL,
  `condition` varchar(20) NOT NULL,
  `scrapped_date` date NULL,
  `dispose_note` varchar(200) NOT NULL,
  `note` longtext NOT NULL,
  `tags` json NOT NULL,
  `created_at` datetime(6) NOT NULL,
  `updated_at` datetime(6) NOT NULL,
  `category_id` integer NOT NULL,
  CONSTRAINT `wealth_property_category_id_7d927051_fk_wealth_pr` FOREIGN KEY (`category_id`) REFERENCES `wealth_property_category` (`id`),
  KEY `wealth_prop_user_cat_idx` (`user_id`, `category_id`),
  KEY `wealth_prop_status_idx` (`status`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
"""

# ⚠️ DDL 与 `manage.py sqlmigrate wealth 0027` 的输出逐字对齐。
#    两条外键：`item_id` → 物品表；`reverses_id` → **本表**（自引用）。
#    MySQL 支持表内自引用外键，所以两条都写在 CREATE TABLE 里。
#    FK 一律**不带 ON DELETE** —— Django 在应用层管级联，真实迁移里也不带；
#    手写时顺手加 `SET_NULL` 会让「测试库过了、开发库行为不同」。
_CREATE_SURVIVAL_FLOW_SQL = """
CREATE TABLE IF NOT EXISTS `wealth_survival_flow` (
  `id` integer AUTO_INCREMENT NOT NULL PRIMARY KEY,
  `user_id` integer NOT NULL,
  `item_name` varchar(200) NOT NULL,
  `category_name` varchar(50) NOT NULL,
  `unit_name` varchar(20) NOT NULL,
  `delta` numeric(14, 2) NOT NULL,
  `channel` varchar(20) NOT NULL,
  `reason` varchar(20) NOT NULL,
  `occurred_at` datetime(6) NOT NULL,
  `note` varchar(200) NOT NULL,
  `created_at` datetime(6) NOT NULL,
  `item_id` integer NULL,
  `reverses_id` integer NULL,
  CONSTRAINT `wealth_survival_flow_item_id_df20f67f_fk_wealth_survival_item_id` FOREIGN KEY (`item_id`) REFERENCES `wealth_survival_item` (`id`),
  CONSTRAINT `wealth_survival_flow_reverses_id_7fe23a1b_fk_wealth_su` FOREIGN KEY (`reverses_id`) REFERENCES `wealth_survival_flow` (`id`),
  KEY `wealth_surv_flow_time_idx` (`user_id`, `occurred_at`),
  KEY `wealth_surv_flow_item_idx` (`user_id`, `item_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
"""

# ⚠️ 自我运转（v3.61.0）：5 张 managed 表。
#    DDL 与 `manage.py sqlmigrate selfrun 0001` 的输出逐字对齐。
#    ⚠️ 迁移里 `selfrun_metric` 是「先建表、后 ALTER 加 stage_id」，
#       这里直接写成**最终状态**（含 `stage_id` 列），两条路径终点必须一致。
#    FK 一律**不带 ON DELETE**（Django 在应用层管级联）。
#    建表顺序：stage → metric → metric_log → period → checkin
#    （metric_log / checkin 的外键指向 metric，period 指向 stage）。
_CREATE_SELFRUN_STAGE_SQL = """
CREATE TABLE IF NOT EXISTS `selfrun_stage` (
  `id` integer AUTO_INCREMENT NOT NULL PRIMARY KEY,
  `name` varchar(100) NOT NULL,
  `stage_kind` varchar(10) NOT NULL,
  `parent_id` integer NULL,
  `start_date` date NOT NULL,
  `end_date` date NULL,
  `status` varchar(10) NOT NULL,
  `pause_reason` varchar(20) NULL,
  `paused_since` date NULL,
  `resume_at` date NULL,
  `last_seen_at` datetime(6) NULL,
  `summary` longtext NOT NULL,
  `summary_snapshot` json NULL,
  `summary_at` datetime(6) NULL,
  `note` varchar(200) NOT NULL,
  `ledger_config` json DEFAULT ('{}') NOT NULL,
  `created_at` datetime(6) NOT NULL,
  `updated_at` datetime(6) NOT NULL,
  CONSTRAINT `selfrun_stage_parent_id_e1842814_fk_selfrun_stage_id` FOREIGN KEY (`parent_id`) REFERENCES `selfrun_stage` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
"""

# selfrun 0008（v3.64.17）：给 `selfrun_stage` 加「上级阶段」与「账本参数」。
# ⚠️ 与 survival / treasure / showroom 同款问题：`--reuse-db` 的旧测试库里这张表
#    已经存在，`CREATE TABLE IF NOT EXISTS` 会**静默跳过** ⇒ 新列永远补不上，
#    随后 ORM 一 SELECT `parent_id` 就报 `Unknown column`（看着像「迁移没跑」）。
#    列定义逐字照抄 `sqlmigrate selfrun 0008`。
_SELFRUN_STAGE_COLUMNS_0008 = (
    ('parent_id', 'integer NULL'),
    ('ledger_config', "json DEFAULT ('{}') NOT NULL"),
)
_SELFRUN_STAGE_PARENT_FK_0008 = 'selfrun_stage_parent_id_e1842814_fk_selfrun_stage_id'


def _patch_selfrun_stage_columns(cursor) -> None:
    """给已存在的 `selfrun_stage` 补 0008 的两列 + 自引用外键（幂等、不删不动）。

    另补 0012 的 `stage_kind`（见函数末尾）。
    """
    cursor.execute(
        """
        SELECT COLUMN_NAME FROM information_schema.COLUMNS
         WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'selfrun_stage'
        """,
    )
    existing = {row[0] for row in cursor.fetchall()}
    if not existing:
        return          # 表还没建：上面那条 CREATE 已经带着新列一起建了
    for name, definition in _SELFRUN_STAGE_COLUMNS_0008:
        if name in existing:
            continue
        cursor.execute(
            f'ALTER TABLE `selfrun_stage` ADD COLUMN `{name}` {definition}',
        )
    if 'parent_id' not in existing:
        cursor.execute(
            f'ALTER TABLE `selfrun_stage` ADD CONSTRAINT `{_SELFRUN_STAGE_PARENT_FK_0008}`'
            ' FOREIGN KEY (`parent_id`) REFERENCES `selfrun_stage` (`id`)',
        )

    # selfrun 0012（v3.64.56）：`stage_kind`（run / record）。
    #
    # 🔴 必须**先带 `DEFAULT 'run'` 再 DROP DEFAULT**（与 `sqlmigrate` 的两条逐字一致）：
    #    直接 `ADD COLUMN ... NOT NULL` 时 MySQL 给存量行的隐式默认是**空串**，
    #    而 `''` 既不等于 `run` 也不等于 `record` ⇒ `list_stages()` 默认过滤
    #    （`filter(stage_kind='run')`）会把**所有存量阶段丢掉**，
    #    表现是「阶段全没了」—— 不报错、只是空。测试里就是一大片 404 / 空列表。
    if 'stage_kind' not in existing:
        cursor.execute(
            "ALTER TABLE `selfrun_stage`"
            " ADD COLUMN `stage_kind` varchar(10) NOT NULL DEFAULT 'run'",
        )
        cursor.execute(
            'ALTER TABLE `selfrun_stage` ALTER COLUMN `stage_kind` DROP DEFAULT',
        )


def _patch_selfrun_auto_close_columns(cursor) -> None:
    """给已存在的两张表补 0014 的两列（幂等、不删不动）。

    🔴 必须先 `DEFAULT b'0'` 再 `DROP DEFAULT`，与 `sqlmigrate selfrun 0014`
       的两条逐字一致：直接 `ADD COLUMN ... NOT NULL` 时 MySQL 给存量行的隐式
       默认行为不可依赖（0012 的 `stage_kind` 就吃过这个亏）。
    🔴 两张表**都要补**：漏了 `selfrun_period` 那张，所有归档路径都会报
       `Unknown column 'auto_closed'` —— 而报错点在 `close_period` 的 `save()`，
       表现是「归档整条 500」，不是「某个字段没值」。
    """
    for table, column, definition in (
        ('selfrun_period', 'auto_closed', "bool DEFAULT b'0' NOT NULL  COMMENT '系统自动归档'"),
        ('selfrun_stage', 'auto_close_missed',
         "bool DEFAULT b'0' NOT NULL  COMMENT '到期自动归档'"),
    ):
        cursor.execute(
            """
            SELECT COLUMN_NAME FROM information_schema.COLUMNS
             WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = %s
            """,
            [table],
        )
        existing = {row[0] for row in cursor.fetchall()}
        if not existing or column in existing:
            continue
        cursor.execute(f'ALTER TABLE `{table}` ADD COLUMN `{column}` {definition}')
        cursor.execute(f'ALTER TABLE `{table}` ALTER COLUMN `{column}` DROP DEFAULT')


def _patch_selfrun_sugar_reward_column(cursor) -> None:
    """给已存在的 selfrun_period 补 0016 的 sugar_record_id 列（幂等、不删不动）。

    🔴 可空列，直接 `ADD COLUMN ... NULL` 即可 —— 不需要 `DEFAULT b'0'` + `DROP DEFAULT`
       那套（那套只为「加 NOT NULL 列」准备，见 `_patch_selfrun_auto_close_columns`）。
    """
    cursor.execute(
        """
        SELECT COLUMN_NAME FROM information_schema.COLUMNS
         WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'selfrun_period'
        """,
    )
    existing = {row[0] for row in cursor.fetchall()}
    if not existing or 'sugar_record_id' in existing:
        return
    cursor.execute(
        "ALTER TABLE `selfrun_period` ADD COLUMN `sugar_record_id` integer NULL  COMMENT '复盘奖励小确幸ID'",
    )

_CREATE_SELFRUN_METRIC_SQL = """
CREATE TABLE IF NOT EXISTS `selfrun_metric` (
  `id` integer AUTO_INCREMENT NOT NULL PRIMARY KEY,
  `template_key` varchar(40) NOT NULL,
  `name` varchar(100) NOT NULL,
  `period_type` varchar(10) NOT NULL,
  `unit` varchar(20) NOT NULL,
  `direction` varchar(10) NOT NULL,
  `goal_value` numeric(12, 2) NULL,
  `floor_value` numeric(12, 2) NULL,
  `goal_why` varchar(200) NOT NULL,
  `floor_why` varchar(200) NOT NULL,
  `agg` varchar(20) NOT NULL,
  `source_kind` varchar(20) NOT NULL,
  `source_config` json NOT NULL,
  `status` varchar(10) NOT NULL,
  `sort_order` integer NOT NULL,
  `created_at` datetime(6) NOT NULL,
  `updated_at` datetime(6) NOT NULL,
  `stage_id` integer NOT NULL,
  CONSTRAINT `selfrun_metric_stage_id_40fb8076_fk_selfrun_stage_id` FOREIGN KEY (`stage_id`) REFERENCES `selfrun_stage` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
"""
_CREATE_SELFRUN_METRIC_LOG_SQL = """
CREATE TABLE IF NOT EXISTS `selfrun_metric_log` (
  `id` integer AUTO_INCREMENT NOT NULL PRIMARY KEY,
  `action` varchar(20) NOT NULL,
  `field_name` varchar(30) NULL,
  `from_value` json NULL,
  `to_value` json NULL,
  `reason` varchar(20) NULL,
  `reason_note` varchar(200) NOT NULL,
  `at` datetime(6) NOT NULL,
  `metric_id` integer NOT NULL,
  CONSTRAINT `selfrun_metric_log_metric_id_257d9b4d_fk_selfrun_metric_id` FOREIGN KEY (`metric_id`) REFERENCES `selfrun_metric` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
"""
_CREATE_SELFRUN_PERIOD_SQL = """
CREATE TABLE IF NOT EXISTS `selfrun_period` (
  `id` integer AUTO_INCREMENT NOT NULL PRIMARY KEY,
  `period_type` varchar(10) NOT NULL,
  `period_key` varchar(20) NOT NULL,
  `period_start` date NOT NULL,
  `period_end` date NOT NULL,
  `is_partial` bool NOT NULL,
  `status` varchar(20) NOT NULL,
  `readings` json NULL,
  `config_fingerprint` varchar(64) NOT NULL,
  `skipped_metric_ids` json NOT NULL,
  `answer_sheet` json NULL,
  `review_text` longtext NOT NULL,
  `review_edits` json NOT NULL,
  `closed_at` datetime(6) NULL,
  `is_backfilled` bool NOT NULL,
  `backfilled_at` datetime(6) NULL,
  `reopened_at` datetime(6) NULL,
  `reopen_count` integer NOT NULL,
  `reopen_reason` varchar(200) NOT NULL,
  `created_at` datetime(6) NOT NULL,
  `updated_at` datetime(6) NOT NULL,
  `stage_id` integer NOT NULL,
  CONSTRAINT `uniq_selfrun_period_stage_type_key` UNIQUE (`stage_id`, `period_type`, `period_key`),
  CONSTRAINT `selfrun_period_stage_id_f2601e98_fk_selfrun_stage_id` FOREIGN KEY (`stage_id`) REFERENCES `selfrun_stage` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
"""
_CREATE_SELFRUN_CHECKIN_SQL = """
CREATE TABLE IF NOT EXISTS `selfrun_checkin` (
  `id` integer AUTO_INCREMENT NOT NULL PRIMARY KEY,
  `checkin_date` date NOT NULL,
  `value` numeric(12, 2) NOT NULL,
  `note` varchar(200) NOT NULL,
  `created_at` datetime(6) NOT NULL,
  `metric_id` integer NOT NULL,
  CONSTRAINT `selfrun_checkin_metric_id_1ce953f8_fk_selfrun_metric_id` FOREIGN KEY (`metric_id`) REFERENCES `selfrun_metric` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
"""

# ⚠️ selfrun 0002（本轮）：模板库落库 + 按期目标。
#    DDL 与 `manage.py sqlmigrate selfrun 0002` 的输出逐字对齐。
#    ⚠️ 建表顺序：template（无依赖）→ metric_plan（外键指向 metric，必须排在它之后）。
#    ⚠️ 本轮**没有**给已有表加列，所以不需要 `information_schema` 补列探测。
#    🔴 注意：`--no-migrations` 下 Django 直接按 model 建表，
#       迁移里的 `RunPython(seed_templates)` **不会执行** ⇒
#       测试库里 `selfrun_template` 是**空的**。用例不许依赖那 9 条 seed 数据。
_CREATE_SELFRUN_TEMPLATE_SQL = """
CREATE TABLE IF NOT EXISTS `selfrun_template` (
  `id` integer AUTO_INCREMENT NOT NULL PRIMARY KEY,
  `key` varchar(40) NOT NULL UNIQUE,
  `name` varchar(100) NOT NULL,
  `period_type` varchar(10) NOT NULL,
  `unit` varchar(20) NOT NULL,
  `direction` varchar(10) NOT NULL,
  `goal_value` numeric(12, 2) NULL,
  `floor_value` numeric(12, 2) NULL,
  `goal_why` varchar(200) NOT NULL,
  `floor_why` varchar(200) NOT NULL,
  `agg` varchar(20) NOT NULL,
  `source_kind` varchar(20) NOT NULL,
  `source_config` json NOT NULL,
  `sort_order` integer NOT NULL,
  `created_at` datetime(6) NOT NULL,
  `updated_at` datetime(6) NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
"""
# selfrun 0010（v3.64.26）：池注入从「自记金额」改成「标记账单」。
#    ⚠️ 这张表的 DDL 与 `manage.py sqlmigrate selfrun 0010` 逐字对齐。
#    ⚠️ 不再有 `stage_id` / `amount` / `inject_date` —— 金额与日期从账单读，
#       注入额按阶段区间夹窗口算（与本金、消耗同一把尺子）。
#       ⇒ 建表顺序也不再依赖 `selfrun_stage`。
_CREATE_SELFRUN_POOL_INJECT_SQL = """
CREATE TABLE IF NOT EXISTS `selfrun_pool_inject` (
  `id` integer AUTO_INCREMENT NOT NULL PRIMARY KEY,
  `bill_id` integer NOT NULL,
  `created_at` datetime(6) NOT NULL,
  UNIQUE KEY `bill_id` (`bill_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
"""

_CREATE_SELFRUN_METRIC_PLAN_SQL = """
CREATE TABLE IF NOT EXISTS `selfrun_metric_plan` (
  `id` integer AUTO_INCREMENT NOT NULL PRIMARY KEY,
  `period_key` varchar(20) NOT NULL,
  `scope` varchar(10) NOT NULL,
  `goal_value` numeric(12, 2) NULL,
  `floor_value` numeric(12, 2) NULL,
  `goal_why` varchar(200) NOT NULL,
  `floor_why` varchar(200) NOT NULL,
  `note` varchar(200) NOT NULL,
  `created_at` datetime(6) NOT NULL,
  `updated_at` datetime(6) NOT NULL,
  `metric_id` integer NOT NULL,
  CONSTRAINT `uniq_selfrun_plan_metric_key_scope` UNIQUE (`metric_id`, `period_key`, `scope`),
  CONSTRAINT `selfrun_metric_plan_metric_id_c72d1bce_fk_selfrun_metric_id` FOREIGN KEY (`metric_id`) REFERENCES `selfrun_metric` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
"""

# ⚠️ 作品（v3.62.0）：2 张 managed 表。
#    DDL 与 `manage.py sqlmigrate works 0001` 的输出逐字对齐。
#    ⚠️ 建表顺序：work（无依赖）→ capture（外键指向 work）。
#    FK 一律**不带 ON DELETE**（Django 在应用层管级联）。
#    ⚠️ 主键是 `bigint`（works 用的是 `DEFAULT_AUTO_FIELD = BigAutoField`），
#       不要照抄 selfrun 那几张表的 `integer` —— 主键类型必须与迁移一致。
_CREATE_WORKS_WORK_SQL = """
CREATE TABLE IF NOT EXISTS `works_work` (
  `id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY,
  `name` varchar(120) NOT NULL,
  `summary` varchar(200) NOT NULL,
  `kind` varchar(20) NOT NULL,
  `status` varchar(10) NOT NULL,
  `channel` varchar(40) NOT NULL,
  `note` varchar(200) NOT NULL,
  `media` json DEFAULT ('[]') NOT NULL,
  `created_at` datetime(6) NOT NULL,
  `updated_at` datetime(6) NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
"""
_CREATE_WORKS_CAPTURE_SQL = """
CREATE TABLE IF NOT EXISTS `works_capture` (
  `id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY,
  `source_type` varchar(20) NOT NULL,
  `source_id` integer NOT NULL,
  `title` varchar(200) NOT NULL,
  `excerpt` varchar(300) NOT NULL,
  `status` varchar(10) NOT NULL,
  `captured_at` datetime(6) NOT NULL,
  `work_id` bigint NULL,
  CONSTRAINT `uniq_works_capture_source` UNIQUE (`source_type`, `source_id`),
  CONSTRAINT `works_capture_work_id_083900a2_fk_works_work_id` FOREIGN KEY (`work_id`) REFERENCES `works_work` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
"""

# 身上之物（v3.62.4）：2 张 managed 表。DDL 逐字照抄 `sqlmigrate wealth 0028`
# 的输出（含主键类型与**约束名**）—— 手写时最容易顺手加 `ON DELETE`，
# 而真实迁移里的 FK 约束**不带** ON DELETE（Django 在应用层管级联）。
# ⚠️ 顺序不能反：`wealth_body_need` 的两个 FK 指向 `wealth_property` 与
#    `wealth_survival_item`，第三个指向 `wealth_body_part`，
#    三者都必须先建好（本位置在文件末尾，前两个天然已建）。
_CREATE_BODY_PART_SQL = """
CREATE TABLE IF NOT EXISTS `wealth_body_part` (
  `id` integer AUTO_INCREMENT NOT NULL PRIMARY KEY,
  `user_id` integer NOT NULL,
  `name` varchar(30) NOT NULL,
  `sort_order` integer NOT NULL,
  `note` varchar(200) NOT NULL,
  `created_at` datetime(6) NOT NULL,
  `updated_at` datetime(6) NOT NULL,
  CONSTRAINT `wealth_body_part_user_name_uniq` UNIQUE (`user_id`, `name`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
"""
_CREATE_BODY_NEED_SQL = """
CREATE TABLE IF NOT EXISTS `wealth_body_need` (
  `id` integer AUTO_INCREMENT NOT NULL PRIMARY KEY,
  `user_id` integer NOT NULL,
  `name` varchar(60) NOT NULL,
  `find_status` varchar(20) NOT NULL,
  `satisfaction` varchar(10) NULL,
  `wish` longtext NOT NULL,
  `note` longtext NOT NULL,
  `created_at` datetime(6) NOT NULL,
  `updated_at` datetime(6) NOT NULL,
  `property_id` integer NULL,
  `survival_item_id` integer NULL,
  `part_id` integer NOT NULL,
  CONSTRAINT `wealth_body_need_property_id_cb49b61a_fk_wealth_property_id` FOREIGN KEY (`property_id`) REFERENCES `wealth_property` (`id`),
  CONSTRAINT `wealth_body_need_survival_item_id_c144fd53_fk_wealth_su` FOREIGN KEY (`survival_item_id`) REFERENCES `wealth_survival_item` (`id`),
  CONSTRAINT `wealth_body_need_part_id_f11c9581_fk_wealth_body_part_id` FOREIGN KEY (`part_id`) REFERENCES `wealth_body_part` (`id`),
  KEY `wealth_body_need_user_part_idx` (`user_id`, `part_id`),
  KEY `wealth_body_need_status_idx` (`find_status`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
"""

# 展厅（v3.64.0）：4 张 managed 表。DDL 逐字照抄 `sqlmigrate showroom 0001`。
# ⚠️ 顺序：profile / case / skill 无外键，work 的外键指向 works_work（本文件上方已建）。
# ⚠️ 主键是 bigint（showroom 用 BigAutoField）；FK 不带 ON DELETE（Django 应用层管级联）。
_CREATE_SHOWROOM_PROFILE_SQL = """
CREATE TABLE IF NOT EXISTS `showroom_profile` (
  `id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY,
  `ip_name` varchar(50) NOT NULL,
  `tagline` varchar(100) NOT NULL,
  `positioning` varchar(200) NOT NULL,
  `bio` longtext NOT NULL,
  `email` varchar(254) NOT NULL,
  `wechat` varchar(50) NOT NULL,
  `other_contact` longtext NOT NULL,
  `updated_at` datetime(6) NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
"""
_CREATE_SHOWROOM_CASE_SQL = """
CREATE TABLE IF NOT EXISTS `showroom_case` (
  `id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY,
  `title` varchar(200) NOT NULL,
  `client` varchar(100) NOT NULL,
  `time_label` varchar(50) NOT NULL,
  `problem` longtext NOT NULL,
  `result` longtext NOT NULL,
  `skill_tags` json NOT NULL,
  `media` json DEFAULT ('[]') NOT NULL,
  `source_module` varchar(50) NOT NULL,
  `source_id` integer NULL,
  `is_visible` bool NOT NULL,
  `sort_order` integer NOT NULL,
  `created_at` datetime(6) NOT NULL,
  `updated_at` datetime(6) NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
"""
_CREATE_SHOWROOM_SKILL_SQL = """
CREATE TABLE IF NOT EXISTS `showroom_skill` (
  `id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY,
  `name` varchar(50) NOT NULL,
  `level` varchar(20) NOT NULL,
  `is_visible` bool NOT NULL,
  `sort_order` integer NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
"""
_CREATE_SHOWROOM_WORK_SQL = """
CREATE TABLE IF NOT EXISTS `showroom_work` (
  `id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY,
  `title_snapshot` varchar(120) NOT NULL,
  `curator_note` longtext NOT NULL,
  `media` json DEFAULT ('[]') NOT NULL,
  `is_visible` bool NOT NULL,
  `sort_order` integer NOT NULL,
  `created_at` datetime(6) NOT NULL,
  `work_id` bigint NULL,
  CONSTRAINT `showroom_work_work_id_fe8809ad_fk_works_work_id` FOREIGN KEY (`work_id`) REFERENCES `works_work` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
"""

# book 0005（v3.65.x）：当前在读指针（全库一行）。
# ⚠️ 与 survival / works / showroom 同款问题：`--reuse-db` 的旧测试库里
#    `book_read_list` 早已存在，但 `book_reading_focus` 是**新表** ——
#    迁移在 pytest 下不执行（`--no-migrations`），不镜像就会
#    「指针查询报 Table doesn't exist」，看着像模型写错、其实是环境缺表。
#    列定义对齐 `sqlmigrate book 0005`（列注释不镜像，与本文件既有条目一致）。
_CREATE_BOOK_READING_FOCUS_SQL = """
CREATE TABLE IF NOT EXISTS `book_reading_focus` (
  `id` integer AUTO_INCREMENT NOT NULL PRIMARY KEY,
  `started_on` date NULL,
  `updated_at` datetime(6) NOT NULL,
  `book_id` integer NULL,
  CONSTRAINT `book_reading_focus_book_id_2a4250fb_fk_book_read_list_bid` FOREIGN KEY (`book_id`) REFERENCES `book_read_list` (`bid`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
"""

# 人生议题 / 借鉴卡（lifesample 0006，v3.68.11）：两张 managed 表。
# ⚠️ 与 selfrun / works / showroom 同款问题：--reuse-db 复用的旧测试库里
#    这两张表不存在（它们是本轮新增），`CREATE TABLE IF NOT EXISTS` 负责在
#    旧库把它们建出来；DDL 逐字对齐 `sqlmigrate lifesample 0006`。
#    顺序不能改：`life_lesson.issue_id` 外键指向 `life_issue`，
#    `life_lesson.sample_id` 指向早期表 `life_sample`（Django 早已建好）。
_CREATE_LIFE_ISSUE_SQL = """
CREATE TABLE IF NOT EXISTS `life_issue` (
  `id` integer AUTO_INCREMENT NOT NULL PRIMARY KEY  COMMENT '主键',
  `title` varchar(120) NOT NULL  COMMENT '议题',
  `category` varchar(20) NOT NULL  COMMENT '分类',
  `status` varchar(20) NOT NULL  COMMENT '状态',
  `note` longtext NOT NULL  COMMENT '背景补充',
  `created_at` datetime(6) NOT NULL  COMMENT '创建时间',
  `updated_at` datetime(6) NOT NULL  COMMENT '更新时间'
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
"""

_CREATE_LIFE_LESSON_SQL = """
CREATE TABLE IF NOT EXISTS `life_lesson` (
  `id` integer AUTO_INCREMENT NOT NULL PRIMARY KEY  COMMENT '主键',
  `person_name` varchar(80) NOT NULL  COMMENT '人名',
  `source` varchar(20) NOT NULL  COMMENT '来源',
  `quote` varchar(200) NOT NULL  COMMENT '他的一句话原话',
  `dilemma` longtext NOT NULL  COMMENT '他面对什么困境',
  `response` longtext NOT NULL  COMMENT '他怎么应对',
  `my_move` varchar(200) NOT NULL  COMMENT '我迁移成什么动作',
  `outcome` longtext NOT NULL  COMMENT '回看：帮到我没',
  `reviewed_at` datetime(6) NULL  COMMENT '回看时间',
  `created_at` datetime(6) NOT NULL  COMMENT '创建时间',
  `updated_at` datetime(6) NOT NULL  COMMENT '更新时间',
  `issue_id` integer NOT NULL  COMMENT '议题',
  `sample_id` integer NULL  COMMENT '人生样本',
  CONSTRAINT `life_lesson_issue_id_5429c5bf_fk_life_issue_id` FOREIGN KEY (`issue_id`) REFERENCES `life_issue` (`id`),
  CONSTRAINT `life_lesson_sample_id_49a113f8_fk_life_sample_id` FOREIGN KEY (`sample_id`) REFERENCES `life_sample` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
"""

# ⚠️ 0021 给**已存在**的 `wealth_survival_item` 加了 6 列，这是本项目第一次
#    「给 survival 组的既有表加列」。`--reuse-db` 复用的旧测试库里那张表还是
#    0019 的样子，而 `CREATE TABLE IF NOT EXISTS` 遇到已存在的表**什么也不做** ——
#    结果是列不存在，一片用例报 OperationalError，看着像代码错、其实是环境错。
#    MySQL 又没有 `ADD COLUMN IF NOT EXISTS`，所以先查 information_schema 再补：
#    **只加缺的列，不删列、不动数据**（幂等的非破坏性 DDL）。
#    列定义取自 `sqlmigrate wealth 0021` 的 ALTER 语句原文；
#    带 DEFAULT 只是为了给已存在的行一个值，Django 在应用层仍会自己填默认值。
_SURVIVAL_ITEM_COLUMNS_0021 = (
    ('uses_per_unit', 'numeric(10, 2) NULL'),
    ('use_cycle_num', 'numeric(6, 2) NOT NULL DEFAULT 1'),
    ('use_cycle_unit', "varchar(10) NOT NULL DEFAULT 'day'"),
    ('use_times', 'numeric(6, 2) NOT NULL DEFAULT 1'),
    ('stocktake_cycle_days', 'integer NULL'),
    ('restock_threshold', 'numeric(14, 2) NULL'),
)


_SURVIVAL_ITEM_NULLABLE_0022 = (
    ('use_cycle_num', 'numeric(6, 2) NULL'),
    ('use_cycle_unit', 'varchar(10) NULL'),
    ('use_times', 'numeric(6, 2) NULL'),
)


def _patch_survival_item_columns(cursor) -> None:
    """给已存在的 `wealth_survival_item` 对齐 0021 / 0022 的列定义（幂等、不删不动）

    `--reuse-db` 下这张表早就建好了，而 `CREATE TABLE IF NOT EXISTS` 既不会补列、
    更不会改列定义 —— 两条路径都得显式走一遍：
      0021 补列（缺的才补）；0022 把频次三列放宽成可空（还是 NOT NULL 才改）。
    """
    cursor.execute(
        """
        SELECT COLUMN_NAME, IS_NULLABLE FROM information_schema.COLUMNS
         WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'wealth_survival_item'
        """,
    )
    rows = {row[0]: row[1] for row in cursor.fetchall()}
    if not rows:
        return          # 表还没建：上面那条 CREATE 已经带着新列一起建了
    for name, definition in _SURVIVAL_ITEM_COLUMNS_0021:
        if name in rows:
            continue
        # 列名与定义都是本文件里的字面量，不来自外部输入
        cursor.execute(
            f'ALTER TABLE `wealth_survival_item` ADD COLUMN `{name}` {definition}',
        )
    for name, definition in _SURVIVAL_ITEM_NULLABLE_0022:
        if rows.get(name) != 'NO':
            continue
        cursor.execute(
            f'ALTER TABLE `wealth_survival_item` MODIFY COLUMN `{name}` {definition}',
        )


# relation 0009 给**已存在**的 `relation_reader_monthly_summary` 加了两个可空列。
# 与 survival 0021 同款坑：`--reuse-db` 复用的旧测试库不会因为迁移文件新增就补列，
# 结果是 ORM 一 INSERT 就 `Unknown column 'published_count'`，看着像代码错、其实是环境错。
# MySQL 没有 `ADD COLUMN IF NOT EXISTS`，所以先查 information_schema，只补缺的列。
_READER_MONTHLY_COLUMNS_0009 = (
    ('published_count', 'integer NULL'),
    ('top_article_views', 'integer NULL'),
)


def _patch_reader_monthly_columns(cursor) -> None:
    """给已存在的 `relation_reader_monthly_summary` 补 0009 的两列（幂等、不删不动）"""
    cursor.execute(
        """
        SELECT COLUMN_NAME FROM information_schema.COLUMNS
         WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'relation_reader_monthly_summary'
        """,
    )
    rows = {row[0] for row in cursor.fetchall()}
    if not rows:
        return          # 表还没建：迁移会在建表时带上这两列
    for name, definition in _READER_MONTHLY_COLUMNS_0009:
        if name in rows:
            continue
        # 列名与定义都是本文件里的字面量，不来自外部输入
        cursor.execute(
            f'ALTER TABLE `relation_reader_monthly_summary` ADD COLUMN `{name}` {definition}',
        )


def _patch_core_user_profile_columns(cursor) -> None:
    """给**已存在**的 `core_user_profile` 补上 0007 的新列（幂等、不删不动）。

    `--reuse-db` 复用的旧测试库里这张表还是 0001 的样子，而
    `CREATE TABLE IF NOT EXISTS` 遇到已存在的表**什么也不做** ⇒ 新列不存在、
    凡读配置的用例一片 OperationalError（看着像代码错、其实是环境错）。
    MySQL 没有 `ADD COLUMN IF NOT EXISTS`，所以先查 information_schema 再补。

    列定义取自 `sqlmigrate core 0007` 的 ALTER 原文
    （`integer UNSIGNED DEFAULT 500 NOT NULL`；未带 CHECK，与 survival 补列的既有写法一致 ——
    该约束由 Django 侧 `validators` 保证，测试不依赖 DB CHECK）。
    """
    cursor.execute(
        """
        SELECT COLUMN_NAME FROM information_schema.COLUMNS
         WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'core_user_profile'
        """,
    )
    existing = {row[0] for row in cursor.fetchall()}
    if not existing:
        return          # 表还没建：上面那条 CREATE 已经带着新列一起建了
    if 'quote_pool_max_len' not in existing:
        cursor.execute(
            'ALTER TABLE `core_user_profile` ADD COLUMN `quote_pool_max_len` '
            'integer UNSIGNED NOT NULL DEFAULT 500',
        )
    if 'motto' not in existing:
        cursor.execute(
            'ALTER TABLE `core_user_profile` ADD COLUMN `motto` '
            "varchar(200) NOT NULL DEFAULT ''",
        )


# ── 好恶物档案馆（v3.60.32）──
# `treasure_good_thing` 是 **managed** 表：`--no-migrations` 下「首次建库」时
# Django 会用当前模型把它建出来（含全部新列），但 `--reuse-db` 复用的旧测试库里
# 那张表还是 0002 的样子 —— 而 `CREATE TABLE IF NOT EXISTS` 遇到已存在的表
# **什么也不做** ⇒ 新列不存在，用例一片 OperationalError
# （看着像代码错、其实是环境错）。处置与 `wealth_survival_item` 一致：
# 先查 information_schema，缺列才补（幂等、不删不动）。
#
# 列定义取自 `sqlmigrate treasure 0003` 的 ALTER 原文。
# ⚠️ Django 生成的是「ADD COLUMN ... DEFAULT x NOT NULL」跟一条「DROP DEFAULT」；
#    这里保留 DEFAULT，只为给**已存在的行**一个值（Django 在应用层仍会自己填）。
_TREASURE_COLUMNS_0003 = (
    ('subject_kind', "varchar(10) NOT NULL DEFAULT '实物'"),
    ('method_group', "varchar(20) NOT NULL DEFAULT ''"),
    ('property_id', 'integer NULL'),
    ('survival_item_id', 'integer NULL'),
)

# 🔴 索引是**另一件事**：`CREATE TABLE` 补不了已存在表上的索引，得显式查
#    `information_schema.STATISTICS` 再建。少了这一步，「一件实物只能有一条评价」
#    这条约束在测试库里**根本不存在** —— 而用例会以为它生效了
#    （用 ORM 走 `objects.create()` 绕过序列化器时，DB 是唯一的防线）。
_TREASURE_CONSTRAINTS_0003 = (
    ('uniq_treasure_good_thing_property', 'UNIQUE (`property_id`)'),
    ('uniq_treasure_good_thing_survival_item', 'UNIQUE (`survival_item_id`)'),
)


def _patch_treasure_columns(cursor) -> None:
    """给已存在的 `treasure_good_thing` 补 0003 的列与唯一索引（幂等、不删不动）。"""
    cursor.execute(
        """
        SELECT COLUMN_NAME FROM information_schema.COLUMNS
         WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'treasure_good_thing'
        """,
    )
    existing = {row[0] for row in cursor.fetchall()}
    if not existing:
        return          # 表还没建：Django 侧用当前模型建表，已经带着新列
    for name, definition in _TREASURE_COLUMNS_0003:
        if name in existing:
            continue
        # 列名与定义都是本文件里的字面量，不来自外部输入
        cursor.execute(
            f'ALTER TABLE `treasure_good_thing` ADD COLUMN `{name}` {definition}',
        )
    cursor.execute(
        """
        SELECT DISTINCT INDEX_NAME FROM information_schema.STATISTICS
         WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'treasure_good_thing'
        """,
    )
    indexes = {row[0] for row in cursor.fetchall()}
    for name, definition in _TREASURE_CONSTRAINTS_0003:
        if name in indexes:
            continue
        cursor.execute(
            f'ALTER TABLE `treasure_good_thing` ADD CONSTRAINT `{name}` {definition}',
        )


# works 0005（v3.64.x）：给 `works_work` 加 `media` 列。
# ⚠️ 与 survival / treasure / showroom 同款问题：--reuse-db 的旧测试库表已存在，
#    CREATE TABLE IF NOT EXISTS 不会补列；列定义逐字照抄 `sqlmigrate works 0005`。
_WORKS_WORK_MEDIA_COLUMNS_0005 = (
    ('media', "json DEFAULT ('[]') NOT NULL"),
)


def _patch_works_media_column(cursor) -> None:
    """给已存在的 `works_work` 补 0005 的 media 列（幂等、不删不动）。"""
    cursor.execute(
        """
        SELECT COLUMN_NAME FROM information_schema.COLUMNS
         WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'works_work'
        """,
    )
    existing = {row[0] for row in cursor.fetchall()}
    if not existing:
        return          # 表还没建：上面那条 CREATE 已经带着新列一起建了
    for name, definition in _WORKS_WORK_MEDIA_COLUMNS_0005:
        if name in existing:
            continue
        cursor.execute(
            f'ALTER TABLE `works_work` ADD COLUMN `{name}` {definition}',
        )


# 展厅 0002（v3.64.x）：给 `showroom_case` / `showroom_work` 加 `media` 列。
# ⚠️ 与上面 survival / treasure 同款问题：--reuse-db 的旧测试库表已存在，
#    CREATE TABLE IF NOT EXISTS 不会补列；列定义逐字照抄 `sqlmigrate showroom 0002`。
_SHOWROOM_MEDIA_COLUMNS_0002 = (
    ('media', "json DEFAULT ('[]') NOT NULL"),
)


def _patch_showroom_media_columns(cursor) -> None:
    """给已存在的两张展厅表补 0002 的 media 列（幂等、不删不动）。"""
    for table, columns in (
        ('showroom_case', _SHOWROOM_MEDIA_COLUMNS_0002),
        ('showroom_work', _SHOWROOM_MEDIA_COLUMNS_0002),
    ):
        cursor.execute(
            """
            SELECT COLUMN_NAME FROM information_schema.COLUMNS
             WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = %s
            """,
            [table],
        )
        existing = {row[0] for row in cursor.fetchall()}
        if not existing:
            continue      # 表还没建：Django 侧用当前模型建表，已经带着新列
        for name, definition in columns:
            if name in existing:
                continue
            cursor.execute(
                f'ALTER TABLE `{table}` ADD COLUMN `{name}` {definition}',
            )


# health 0009（v3.64.73）：体重表去掉 `uk_weight_user_date`，允许一天记多条。
#
# 🔴 这是「往反方向改」的第一例：前面所有 patch 都是给旧测试库**补**列 / 加索引，
#    而 `--reuse-db --no-migrations` 的旧库会**继续带着**那条唯一索引 ——
#    迁移文件（0009）在 pytest 下根本不执行，于是业务代码按新口径插两条，
#    数据库仍按旧口径拒绝：`Duplicate entry '1-2026-11-16'`。
#    新增的用例会全红，而且报错点在 INSERT，看着像业务代码写错。
#    MySQL 里唯一约束就是唯一索引，`DROP INDEX` 即等价于 Django 的 RemoveConstraint。
def _drop_weight_daily_unique(cursor) -> None:
    """删掉 `health_weight_record` 上的旧唯一索引（幂等：不存在就跳过）。"""
    cursor.execute(
        """
        SELECT INDEX_NAME FROM information_schema.STATISTICS
         WHERE TABLE_SCHEMA = DATABASE()
           AND TABLE_NAME = 'health_weight_record'
           AND INDEX_NAME = 'uk_weight_user_date'
        """,
    )
    if not cursor.fetchall():
        return          # 新库 / 已删过：当前模型建表本来就没有这条索引
    cursor.execute(
        'ALTER TABLE `health_weight_record` DROP INDEX `uk_weight_user_date`',
    )


# 决策追踪 0025（v3.63.20）：给 `toolkit_decision_tracker` 加「结论取前 N 项」与「采纳的选项」。
# ⚠️ 与 survival / treasure / works / showroom 同款问题：`--reuse-db` 的旧测试库
#    表已存在，`CREATE TABLE IF NOT EXISTS` 会静默跳过 ⇒ 新列永远补不上，
#    随后 ORM 一 SELECT `result_top_n` 就报 Unknown column（看着像「迁移没跑」）。
#    列定义对齐 `sqlmigrate toolkit 0025`；但**刻意保留 `DEFAULT 1`**
#    （Django 生成的是「ADD ... DEFAULT 1 NOT NULL」再一条 DROP DEFAULT）——
#    测试库是靠 SQL 镜像建的，不经过模型层，没有默认值的老行会拦住 INSERT。
_DECISION_TRACKER_MULTI_COLUMNS_0025 = (
    ('result_top_n', 'smallint unsigned DEFAULT 1 NOT NULL'),
    ('final_choices', 'json NULL'),
)


def _patch_decision_tracker_columns(cursor) -> None:
    """给已存在的 `toolkit_decision_tracker` 补 0025 的两列（幂等、不删不动）。"""
    cursor.execute(
        """
        SELECT COLUMN_NAME FROM information_schema.COLUMNS
         WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'toolkit_decision_tracker'
        """,
    )
    existing = {row[0] for row in cursor.fetchall()}
    if not existing:
        return          # 表还没建：上面那条 CREATE 已经带着新列一起建了
    for name, definition in _DECISION_TRACKER_MULTI_COLUMNS_0025:
        if name in existing:
            continue
        cursor.execute(
            f'ALTER TABLE `toolkit_decision_tracker` ADD COLUMN `{name}` {definition}',
        )


# 成长计时（v3.64.11）：给 `temporal_task_meta` 加 `counts_growth`。
# ⚠️ 同款问题：`--reuse-db` 的旧测试库表已存在，上面那条 CREATE 会静默跳过，
#    随后 ORM 一 SELECT `counts_growth` 就报 Unknown column ——
#    报错点在业务代码里，看着像「代码写错了」，其实是测试库没补列。
#    列定义对齐 `sqlmigrate temporal 0017`；**刻意保留 `DEFAULT 0`**
#    （Django 生成的是「ADD ... DEFAULT b'0' NOT NULL」再一条 DROP DEFAULT）——
#    测试库靠 SQL 镜像建，不经过模型层，没有默认值的老行会拦住 INSERT。
_TASK_META_GROWTH_COLUMNS_0017 = (
    ('counts_growth', 'tinyint(1) DEFAULT 0 NOT NULL'),
)

# 「今天的三条线」角色列（v3.64.12）。同样对齐 `sqlmigrate temporal 0018`、
# 同样**刻意保留 `DEFAULT ''`** —— `--reuse-db` 下老表靠 ALTER 补列，
# 没有默认值的话，不带该列的 INSERT 会被 NOT NULL 拦下（报错点在业务代码里）。
_TASK_META_ROLE_COLUMNS_0018 = (
    ('daily_role', "varchar(20) DEFAULT '' NOT NULL"),
)


def _patch_task_meta_columns(cursor) -> None:
    """给已存在的 `temporal_task_meta` 补 0017 / 0018 的新列（幂等、不删不动）。"""
    cursor.execute(
        """
        SELECT COLUMN_NAME FROM information_schema.COLUMNS
         WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'temporal_task_meta'
        """,
    )
    existing = {row[0] for row in cursor.fetchall()}
    if not existing:
        return          # 表还没建：上面那条 CREATE 已经带着新列一起建了
    for name, definition in _TASK_META_GROWTH_COLUMNS_0017 + _TASK_META_ROLE_COLUMNS_0018:
        if name in existing:
            continue
        cursor.execute(
            f'ALTER TABLE `temporal_task_meta` ADD COLUMN `{name}` {definition}',
        )


# 数字资产（dams 0005，v3.66.8）：导入对账批次表 + `dams_action` 补三列。
# ⚠️ `--no-migrations --reuse-db` 下 Django 不会再跑这条迁移 ⇒ 旧测试库里
#    必须自己补，否则报 `Unknown column 'dams_action.batch_id'`，
#    而报错点在业务代码的 INSERT 里，看着像模型写错了。
_CREATE_DAMS_IMPORT_BATCH_SQL = """
CREATE TABLE IF NOT EXISTS `dams_import_batch` (
  `id` int NOT NULL AUTO_INCREMENT,
  `root_label` varchar(16) NOT NULL DEFAULT '',
  `prefix` varchar(32) NOT NULL DEFAULT '',
  `scope` varchar(512) NOT NULL DEFAULT '',
  `scanned_at` datetime(6) DEFAULT NULL,
  `imported_at` datetime(6) NOT NULL,
  `entry_count` int NOT NULL DEFAULT 0,
  `added_items` int NOT NULL DEFAULT 0,
  `added_files` int DEFAULT NULL,
  `added_mb` double DEFAULT NULL,
  `removed_items` int NOT NULL DEFAULT 0,
  `removed_files` int DEFAULT NULL,
  `removed_mb` double DEFAULT NULL,
  `changed_items` int NOT NULL DEFAULT 0,
  `unchanged_items` int NOT NULL DEFAULT 0,
  `net_files` int DEFAULT NULL,
  `net_mb` double DEFAULT NULL,
  `shrunk_files` int DEFAULT NULL,
  `shrunk_mb` double DEFAULT NULL,
  `grown_files` int DEFAULT NULL,
  `grown_mb` double DEFAULT NULL,
  `changed_rows` json NOT NULL,
  `media_id` int NOT NULL,
  PRIMARY KEY (`id`),
  KEY `idx_dams_batch_media_time` (`media_id`, `imported_at`),
  CONSTRAINT `dams_import_batch_media_id_59ca918f_fk_dams_media_id`
    FOREIGN KEY (`media_id`) REFERENCES `dams_media` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
  COMMENT='一次导入的对账结果：只记本次多了/少了多少，判决不在这里'
"""

_DAMS_ACTION_COLUMNS_0005 = (
    ('file_count', "integer NULL COMMENT '动作发生时的文件数快照；不随后续重扫变化'"),
    ('size_mb', "double precision NULL COMMENT '动作发生时的递归大小快照；不随后续重扫变化'"),
    ('batch_id', "integer NULL COMMENT '导入批次'"),
)


def _patch_dams_action_columns(cursor) -> None:
    """给已存在的 `dams_action` 补 0005 的三列 + 批次外键（幂等、不删不动）。"""
    cursor.execute(
        """
        SELECT COLUMN_NAME FROM information_schema.COLUMNS
         WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'dams_action'
        """,
    )
    existing = {row[0] for row in cursor.fetchall()}
    if not existing:
        return          # 表还没建：Django 会按当前 models 一次建全
    for name, definition in _DAMS_ACTION_COLUMNS_0005:
        if name in existing:
            continue
        cursor.execute(
            f'ALTER TABLE `dams_action` ADD COLUMN `{name}` {definition}',
        )
    # 外键单独查一次：列和约束是两条独立的事实，重复跑不该报 1826（重名约束）
    cursor.execute(
        """
        SELECT CONSTRAINT_NAME FROM information_schema.KEY_COLUMN_USAGE
         WHERE TABLE_SCHEMA = DATABASE()
           AND TABLE_NAME = 'dams_action'
           AND COLUMN_NAME = 'batch_id'
           AND REFERENCED_TABLE_NAME = 'dams_import_batch'
        """,
    )
    if not cursor.fetchall():
        cursor.execute(
            'ALTER TABLE `dams_action` ADD CONSTRAINT '
            '`dams_action_batch_id_eb0d4dff_fk_dams_import_batch_id` '
            'FOREIGN KEY (`batch_id`) REFERENCES `dams_import_batch` (`id`)',
        )


_DAMS_BATCH_COLUMNS_0006 = (
    ('net_files', "integer NULL COMMENT '净变化文件数'"),
    ('net_mb', "double precision NULL COMMENT '净变化大小(MB)'"),
    ('shrunk_files', "integer NULL COMMENT '目录内变少文件数'"),
    ('shrunk_mb', "double precision NULL COMMENT '目录内变少(MB)'"),
    ('grown_files', "integer NULL COMMENT '目录内变多文件数'"),
    ('grown_mb', "double precision NULL COMMENT '目录内变多(MB)'"),
    ('changed_rows', "json NULL COMMENT '目录内变化明细'"),
)


def _patch_dams_import_batch_columns(cursor) -> None:
    """给已存在的 `dams_import_batch` 补 0006 的七列（幂等、不删不动）。

    `--reuse-db` 下这张表是上次建的，`CREATE TABLE IF NOT EXISTS` 不会加列 ⇒
    新代码一 SELECT 就是 `Unknown column 'net_files'`，「导入与清理」整块 500。
    """
    cursor.execute(
        """
        SELECT COLUMN_NAME FROM information_schema.COLUMNS
         WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'dams_import_batch'
        """,
    )
    existing = {row[0] for row in cursor.fetchall()}
    if not existing:
        return          # 表还没建：`_CREATE_DAMS_IMPORT_BATCH_SQL` 已按当前 models 建全
    for name, definition in _DAMS_BATCH_COLUMNS_0006:
        if name in existing:
            continue
        cursor.execute(
            f'ALTER TABLE `dams_import_batch` ADD COLUMN `{name}` {definition}',
        )


# 数字资产（dams 0008，v3.68.2）：备份跟踪 —— dams_media 加 is_primary、
# dams_resource 加 importance。--reuse-db 下旧表不加列 ⇒ 新代码 SELECT 报 Unknown column。
_DAMS_BACKUP_COLUMNS = {
    'dams_media': (('is_primary', "bool NOT NULL DEFAULT 0 COMMENT '主介质'"),),
    'dams_resource': (('importance', "varchar(10) NOT NULL DEFAULT 'normal' COMMENT '重要程度'"),),
}


def _patch_dams_backup_columns(cursor) -> None:
    """给已存在的 dams_media / dams_resource 补备份跟踪两列（幂等、不删不动）。"""
    for table, columns in _DAMS_BACKUP_COLUMNS.items():
        cursor.execute(
            f"""
            SELECT COLUMN_NAME FROM information_schema.COLUMNS
             WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = '{table}'
            """,
        )
        existing = {row[0] for row in cursor.fetchall()}
        if not existing:
            continue          # 表还没建：Django 会按当前 models 一次建全
        for name, definition in columns:
            if name in existing:
                continue
            cursor.execute(
                f'ALTER TABLE `{table}` ADD COLUMN `{name}` {definition}',
            )


def _patch_bill_columns(cursor) -> None:
    """给**已存在**的 `wealth_bill_list` 补上 0032 的新列（幂等、不删不动）。

    `--reuse-db` 复用的旧测试库里这张表还是 0031 的样子，而
    `CREATE TABLE IF NOT EXISTS` 遇到已存在的表**什么也不做** ⇒ 新列不存在、
    凡读 effect / exclude_from_period 的用例一片 OperationalError。
    MySQL 没有 `ADD COLUMN IF NOT EXISTS`，所以先查 information_schema 再补。
    列定义取自 `sqlmigrate wealth 0032` 的 ALTER 原文。
    """
    cursor.execute(
        """
        SELECT COLUMN_NAME FROM information_schema.COLUMNS
         WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'wealth_bill_list'
        """,
    )
    existing = {row[0] for row in cursor.fetchall()}
    if not existing:
        return          # 表还没建：上面那条 CREATE 已经带着新列一起建了
    for name, definition in (
        ('effect', 'varchar(10) NULL'),
        ('exclude_from_period', 'tinyint(1) NOT NULL DEFAULT 0'),
    ):
        if name in existing:
            continue
        cursor.execute(
            f'ALTER TABLE `wealth_bill_list` ADD COLUMN `{name}` {definition}',
        )


@pytest.fixture(scope='session')
def django_db_setup(django_db_setup, django_db_blocker):
    """在 Django 迁移建库之后，补齐原生 SQL 表"""
    with django_db_blocker.unblock():
        with connection.cursor() as cursor:
            # 用户配置（v3.60.12）：金句池长度上限存在这张表里，toolkit 侧要读它
            # ⇒ 排在所有 toolkit 相关的建表之前；旧库里缺列时由 patch 顺手补上
            cursor.execute(_CREATE_CORE_USER_PROFILE_SQL)
            _patch_core_user_profile_columns(cursor)
            cursor.execute(_CREATE_BILL_TABLE_SQL)
            _patch_bill_columns(cursor)
            cursor.execute(_CREATE_TASK_TABLE_SQL)
            cursor.execute(_CREATE_ONEDAY_TABLE_SQL)
            cursor.execute(_CREATE_STEP_TABLE_SQL)
            cursor.execute(_CREATE_RELATIONSHIP_TABLE_SQL)
            cursor.execute(_CREATE_INTERACTION_TABLE_SQL)
            cursor.execute(_CREATE_BALANCE_TABLE_SQL)
            cursor.execute(_CREATE_REGULAR_TABLE_SQL)
            cursor.execute(_CREATE_TRAVEL_TABLE_SQL)
            cursor.execute(_CREATE_DANCE_TABLE_SQL)
            cursor.execute(_CREATE_TOOLKIT_DEF_TABLE_SQL)
            cursor.execute(_CREATE_TRACKER_TABLE_SQL)
            cursor.execute(_CREATE_RECORD_TABLE_SQL)
            _patch_decision_tracker_columns(cursor)
            cursor.execute(_CREATE_QUOTE_SQL)
            cursor.execute(_CREATE_ASK_SCENE_SQL)
            cursor.execute(_CREATE_ASK_TOPIC_SQL)
            cursor.execute(_CREATE_ASK_ANSWER_SQL)
            cursor.execute(_CREATE_ELECTRICITY_TABLE_SQL)
            cursor.execute(_CREATE_WISH_TABLE_SQL)
            # 旅行计划站点（travel 0010）：先建站点表，再给 item 补 stop_id 外键
            cursor.execute(_CREATE_TRAVEL_STOP_SQL)
            _patch_travel_plan_item_columns(cursor)
            cursor.execute(_CREATE_ACTIVITY_GROUP_SQL)
            cursor.execute(_CREATE_TASK_META_SQL)
            _patch_task_meta_columns(cursor)
            cursor.execute(_CREATE_TIMER_SESSION_SQL)
            cursor.execute(_CREATE_LIABILITY_TABLE_SQL)
            cursor.execute(_CREATE_RECEIVABLE_TABLE_SQL)
            cursor.execute(_CREATE_CASHFLOW_TABLE_SQL)
            cursor.execute(_CREATE_ASSET_ACCOUNT_SQL)
            cursor.execute(_CREATE_ASSET_SNAPSHOT_SQL)
            cursor.execute(_CREATE_ASSET_SNAPSHOT_ITEM_SQL)
            cursor.execute(_CREATE_CLASSIFY_RULE_SQL)
            # 生存资源盘点（v3.59.0）：顺序不能改 —— item 的外键指向 unit
            cursor.execute(_CREATE_SURVIVAL_CATEGORY_SQL)
            cursor.execute(_CREATE_SURVIVAL_UNIT_SQL)
            cursor.execute(_CREATE_SURVIVAL_ITEM_SQL)
            cursor.execute(_CREATE_SURVIVAL_RECIPE_SQL)
            cursor.execute(_CREATE_SURVIVAL_RECIPE_LINE_SQL)
            # 快照两张表：明细有外键指向快照头与类别，顺序不能反
            cursor.execute(_CREATE_SURVIVAL_SNAPSHOT_SQL)
            cursor.execute(_CREATE_SURVIVAL_SNAPSHOT_CATEGORY_SQL)
            # 实盘盘点（v3.59.3）：先给 item 补上 0021 的新列，再建盘点两张表 ——
            # 明细表的 item_id 外键指向 item，先补列读起来顺序更清楚
            _patch_survival_item_columns(cursor)
            # 读者月末复盘（relation 0009）：老表加两列，同款幂等补列
            _patch_reader_monthly_columns(cursor)
            cursor.execute(_CREATE_SURVIVAL_STOCKTAKE_SQL)
            cursor.execute(_CREATE_SURVIVAL_STOCKTAKE_LINE_SQL)
            # 必需品基准清单（v3.59.7）：外键指向 category，故排在类别之后
            cursor.execute(_CREATE_SURVIVAL_ESSENTIAL_SQL)
            # 必需品 ↔ 物品 中间表（v3.59.12）：两个外键分别指向上面两张表，
            # 必须排在两者**都建好之后**，否则建表直接失败
            cursor.execute(_CREATE_SURVIVAL_ESSENTIAL_ITEMS_SQL)
            # 组合（v3.59.13）：外键分别指向 category / item / unit / recipe，
            # 故排在它们**全部建好之后**；组合行最后建（它的外键指向组合与配方）
            cursor.execute(_CREATE_SURVIVAL_COMBO_SQL)
            cursor.execute(_CREATE_SURVIVAL_COMBO_ITEM_SQL)
            cursor.execute(_CREATE_SURVIVAL_RECIPE_COMBO_LINE_SQL)
            # 物件资产（v3.60.0）：物件表的外键指向类别表，故类别必须先建
            cursor.execute(_CREATE_PROPERTY_CATEGORY_SQL)
            cursor.execute(_CREATE_PROPERTY_SQL)
            # 库存流水（v3.60.18 · P0）：外键指向 `wealth_survival_item`，
            # 故排在它之后（本文件最末尾，天然满足）
            cursor.execute(_CREATE_SURVIVAL_FLOW_SQL)
            # 好恶物档案馆（v3.60.32）：给已存在的 treasure 表补 4 列 + 2 个唯一索引。
            # 排在物件 / 物品两张表之后 —— 两个新外键分别指向它们。
            _patch_treasure_columns(cursor)
            # 自我运转（v3.61.0）：5 张 managed 表。顺序不能改 ——
            # metric 指向 stage，metric_log / checkin 指向 metric，period 指向 stage。
            cursor.execute(_CREATE_SELFRUN_STAGE_SQL)
            cursor.execute(_CREATE_SELFRUN_METRIC_SQL)
            cursor.execute(_CREATE_SELFRUN_METRIC_LOG_SQL)
            cursor.execute(_CREATE_SELFRUN_PERIOD_SQL)
            cursor.execute(_CREATE_SELFRUN_CHECKIN_SQL)
            # selfrun 0002（本轮）：模板库 + 按期目标。顺序不能改 ——
            # `selfrun_metric_plan.metric_id` 指向 `selfrun_metric`。
            cursor.execute(_CREATE_SELFRUN_TEMPLATE_SQL)
            cursor.execute(_CREATE_SELFRUN_METRIC_PLAN_SQL)
            # selfrun 0008（v3.64.17）：旧测试库的 stage 表已存在 ⇒ 补 parent / ledger_config
            _patch_selfrun_stage_columns(cursor)
            # selfrun 0014（v3.66.10）：到期自动归档开关 + 「系统自动归档」留痕
            _patch_selfrun_auto_close_columns(cursor)
            # selfrun 0016（v3.68.5）：复盘奖励幂等标记（sugar_record_id）
            _patch_selfrun_sugar_reward_column(cursor)
            # selfrun 0009（v3.64.20）：池注入流水（原 redemption_pool_inject）
            cursor.execute(_CREATE_SELFRUN_POOL_INJECT_SQL)
            # 作品（v3.62.0）：2 张 managed 表。顺序不能改 ——
            # `works_capture.work_id` 指向 `works_work`。
            cursor.execute(_CREATE_WORKS_WORK_SQL)
            cursor.execute(_CREATE_WORKS_CAPTURE_SQL)
            # works 0005：旧测试库的 works_work 已存在 ⇒ 补 media 列（幂等）
            _patch_works_media_column(cursor)
            # 身上之物（v3.62.4）：2 张 managed 表。顺序不能改 ——
            # `wealth_body_need` 的三个 FK 指向 body_part / wealth_property /
            # wealth_survival_item，三者都已在上方建好。
            cursor.execute(_CREATE_BODY_PART_SQL)
            cursor.execute(_CREATE_BODY_NEED_SQL)
            # 展厅（v3.64.0）：4 张 managed 表。顺序 —— showroom_work 的外键
            # 指向 works_work（本文件上方已建），故全部排在末尾天然满足。
            cursor.execute(_CREATE_SHOWROOM_PROFILE_SQL)
            cursor.execute(_CREATE_SHOWROOM_CASE_SQL)
            cursor.execute(_CREATE_SHOWROOM_SKILL_SQL)
            cursor.execute(_CREATE_SHOWROOM_WORK_SQL)
            # 展厅 0002：旧测试库的两张表已存在 ⇒ 补 media 列（幂等）
            _patch_showroom_media_columns(cursor)
            # health 0009（v3.64.73）：体重改成一天可记多条 ⇒ 删掉旧唯一索引
            _drop_weight_daily_unique(cursor)
            # book 0005：当前在读指针。外键指向 `book_read_list`，
            # 那张表由 Django 早期迁移建好，天然在上方；本表排最后即可。
            cursor.execute(_CREATE_BOOK_READING_FOCUS_SQL)
            # 数字资产（dams 0005）：先建批次表，再给 dams_action 补 batch_id 外键
            cursor.execute(_CREATE_DAMS_IMPORT_BATCH_SQL)
            _patch_dams_import_batch_columns(cursor)
            _patch_dams_action_columns(cursor)
            # dams 0008（备份跟踪）：给 dams_media / dams_resource 补两列
            _patch_dams_backup_columns(cursor)
            # 人生议题 / 借鉴卡（lifesample 0006，v3.68.11）：本轮新增两张 managed 表。
            # 顺序不能改 —— life_lesson 的两个外键分别指向 life_issue 与 life_sample。
            cursor.execute(_CREATE_LIFE_ISSUE_SQL)
            cursor.execute(_CREATE_LIFE_LESSON_SQL)
            # 用词（v3.69.0 / v3.69.1）：2 张 managed 表。顺序不能改 ——
            # `vocab_entry` 的 FK 指向 `toolkit_quote`（上方已建）与 `vocab_gap`；gap 在前。
            cursor.execute(_CREATE_VOCAB_GAP_SQL)
            cursor.execute(_CREATE_VOCAB_ENTRY_SQL)
            # vocab 0002（v3.69.1）：旧测试库的 vocab_entry 已存在（无 reading）⇒ 补列（幂等）
            _patch_vocab_entry_reading_column(cursor)


# ── 用词（vocab，v3.69.0 / v3.69.1，managed 表，--no-migrations 下镜像） ──
# ⚠️ 2026-12-15 补建：v3.69.0 首版漏了镜像，靠 --reuse-db 的旧测试库「蒙着」能跑；
#    0002 给 vocab_entry 加 reading 列后旧库缺列 ⇒ 必须镜像 + 补列（幂等、不删不动）。
#    DDL 与 sqlmigrate vocab 0001 / 0002 对齐。
_CREATE_VOCAB_GAP_SQL = """
CREATE TABLE IF NOT EXISTS `vocab_gap` (
  `gap_id` integer NOT NULL AUTO_INCREMENT PRIMARY KEY,
  `rough` varchar(200) NOT NULL,
  `user_id` integer NOT NULL,
  `created_at` datetime(6) NOT NULL,
  `updated_at` datetime(6) NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
"""

_CREATE_VOCAB_ENTRY_SQL = """
CREATE TABLE IF NOT EXISTS `vocab_entry` (
  `entry_id` integer NOT NULL AUTO_INCREMENT PRIMARY KEY,
  `term` varchar(100) NOT NULL,
  `reading` varchar(100) DEFAULT '' NOT NULL,
  `example` longtext NOT NULL,
  `source` varchar(200) NOT NULL,
  `status` varchar(10) NOT NULL,
  `ready_at` datetime(6) NULL,
  `used_at` datetime(6) NULL,
  `user_id` integer NOT NULL,
  `created_at` datetime(6) NOT NULL,
  `updated_at` datetime(6) NOT NULL,
  `quote_id` integer NULL,
  `gap_id` integer NULL,
  CONSTRAINT `vocab_entry_quote_id_f88f7f99_fk_toolkit_quote_id` FOREIGN KEY (`quote_id`) REFERENCES `toolkit_quote` (`id`),
  CONSTRAINT `vocab_entry_gap_id_c1950f27_fk_vocab_gap_gap_id` FOREIGN KEY (`gap_id`) REFERENCES `vocab_gap` (`gap_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
"""


def _patch_vocab_entry_reading_column(cursor) -> None:
    """给已存在的 `vocab_entry` 补 0002 的 reading 列（幂等、不删不动）。"""
    cursor.execute(
        """
        SELECT COLUMN_NAME FROM information_schema.COLUMNS
         WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'vocab_entry'
        """,
    )
    existing = {row[0] for row in cursor.fetchall()}
    if not existing:
        return          # 表还没建：上面那条 CREATE 已经带着新列一起建了
    if 'reading' not in existing:
        cursor.execute(
            "ALTER TABLE `vocab_entry` ADD COLUMN `reading` varchar(100) DEFAULT '' NOT NULL",
        )
