"""生活资料库口径单一真源。

🔴 前端不写第二份 label：`kind_options` 从这里的 KIND_CHOICES 派生，
经 `/api/lifeinfo/meta/` 下发（下拉里有、模型不认的老坑）。
"""

# 类型：同一轴上真正同质的五值（都是「这段信息是什么」），不会变成兜底桶。
# 具体什么账号（缴费 / 网站 / 游戏）写进 title，不在这里细分——
# 设计稿 0 条数据，猜一套二级枚举就是猜，攒到 30 条再看。
KIND_ACCOUNT = 'account'
KIND_CONTACT = 'contact'
KIND_ADDRESS = 'address'
KIND_DOCUMENT = 'document'
KIND_OTHER = 'other'

KIND_CHOICES = [
    (KIND_ACCOUNT, '账号'),
    (KIND_CONTACT, '联系方式'),
    (KIND_ADDRESS, '地址'),
    (KIND_DOCUMENT, '证件'),
    (KIND_OTHER, '其他'),
]


def kind_options():
    """给 meta 端点下发，前端只渲染不重写。"""
    return [{'value': value, 'label': label} for value, label in KIND_CHOICES]
