"""用词（`/vocab`）口径单一真源。

🔴 休眠阈值只此一处：`DORMANT_AFTER_DAYS`。前端不自己算天数，读后端下发的 `effective_status`。
"""

# 待用（ready）多久没用就派生为休眠：按「词」算，按持续时长判，不按自然日零点。
DORMANT_AFTER_DAYS = 14

STATUS_DOUBTFUL = 'doubtful'
STATUS_READY = 'ready'
STATUS_ACTIVE = 'active'

# 落库三值
STATUS_CHOICES = [
    (STATUS_DOUBTFUL, '存疑'),
    (STATUS_READY, '待用'),
    (STATUS_ACTIVE, '已用'),
]

# 派生第四值：不落库，读时按 ready_at 现算（见 services.effective_status）
EFFECTIVE_DORMANT = 'dormant'
EFFECTIVE_STATUS_CHOICES = STATUS_CHOICES + [(EFFECTIVE_DORMANT, '休眠')]
