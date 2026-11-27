"""数字资产 —— 口径常量。

铁律：枚举、阈值、文案都只在这里出现一次。前端拿标签、不写第二份。
"""

# ─── 介质类型 ───
MEDIA_TYPE_CHOICES = [
    ('internal', '本机内置'),
    ('external', '移动硬盘'),
    ('old_pc', '旧电脑'),
    ('cloud', '网盘'),
]
MEDIA_TYPE_LABELS = dict(MEDIA_TYPE_CHOICES)


# ─── 取数方式（与 can_write 是两个轴，不可合并）───
SCAN_MODE_CHOICES = [
    ('direct', '直接扫描'),
    ('export', '导出清单'),
    ('manual', '手工填写'),
]
SCAN_MODE_LABELS = dict(SCAN_MODE_CHOICES)


# ─── 判决 ───
VERDICT_UNJUDGED = 'unjudged'
VERDICT_KEEP = 'keep'
VERDICT_PURGE = 'purge'
VERDICT_DEFER = 'defer'

VERDICT_CHOICES = [
    (VERDICT_UNJUDGED, '未判'),
    (VERDICT_KEEP, '留'),
    (VERDICT_PURGE, '清'),
    (VERDICT_DEFER, '待定'),
]
VERDICT_LABELS = dict(VERDICT_CHOICES)

VERDICT_TAG_TYPE = {
    VERDICT_UNJUDGED: 'info',
    VERDICT_KEEP: 'success',
    VERDICT_PURGE: 'danger',
    VERDICT_DEFER: 'warning',
}


# ─── 判决判据：冒号后那几句由后端下发，前端不写死 ──
# 「重要吗」的答案永远是「可能有用」，所以问「如果它没了，我会做什么」
VERDICT_QUESTIONS = [
    {'answer': '重新下载 / 网上还有', 'verdict': VERDICT_PURGE},
    {'answer': '花钱重买', 'verdict': VERDICT_KEEP, 'hint': '至少留两份'},
    {'answer': '只有这一份，找不回', 'verdict': VERDICT_KEEP, 'hint': '优先迁出单点介质'},
    {'answer': '想不起来是什么', 'verdict': VERDICT_DEFER, 'hint': '必须给复查日'},
]


# ─── 重要程度（备份跟踪用；与判决正交：判决回答「留不留」，重要程度回答「值不值得备份」）───
IMPORTANCE_CRITICAL = 'critical'
IMPORTANCE_NORMAL = 'normal'
IMPORTANCE_NONE = 'none'

IMPORTANCE_CHOICES = [
    (IMPORTANCE_CRITICAL, '极重要'),
    (IMPORTANCE_NORMAL, '一般'),
    (IMPORTANCE_NONE, '无所谓'),
]
IMPORTANCE_LABELS = dict(IMPORTANCE_CHOICES)

IMPORTANCE_TAG_TYPE = {
    IMPORTANCE_CRITICAL: 'danger',
    IMPORTANCE_NORMAL: 'warning',
    IMPORTANCE_NONE: 'info',
}


# ─── 资源形态 ───
KIND_CHOICES = [
    ('dir', '目录'),
    ('file', '文件'),
]


# ─── 清单格式 ───
# 扫描脚本产出、后端校验、命令与页面上传共用同一个字符串。改版本号 = 老清单会被拒。
MANIFEST_SCHEMA = 'dams-manifest/1'


# ─── 扫描脚本的命令（direct / export 共用一份）───
# 🔴 路径不写 `scripts/dams_scan.py`：要扫的机器上**根本没有这个仓库**。
#    2026-11-22 真机踩过 —— `python scripts\dams_scan.py` 只得到
#    `can't open file ... No such file or directory`，两次（C:\Users\xxx 与 E:\）都一样。
#    所以脚本一律从**下载目录**跑，页面提供下载（`/dams/scan-script/`）。
# 🔴 Windows 必须 `cd /d`：不带 `/d` 时从 E: 下切不到 C:，cd 会静默失败、留在原地。
# 🔴 不传 `--out`：脚本自己按盘命名（`manifest-E.json`）。三个盘各扫一次不会互相覆盖，
#    「我当时导的是哪个盘」在下载目录的文件名里就有答案。传了固定名，第二份就把第一份覆盖。
# 🔴 `{root}` 建议填**整个盘**（`E:\`），因为台账按盘管理；扫子目录时盘标签仍取盘符。
SCAN_COMMAND_VARIANTS = [
    {
        'platform': 'windows',
        'label': 'Windows',
        'template': (
            'cd /d "%USERPROFILE%\\Downloads"\n'
            'python dams_scan.py "{root}"'
        ),
        'placeholder': 'E:\\',
    },
    {
        'platform': 'posix',
        'label': 'macOS / Linux',
        'template': (
            'cd ~/Downloads\n'
            'python3 dams_scan.py "{root}"'
        ),
        'placeholder': '/Volumes/Seagate',
    },
]


# ─── 三种取数方式各自的「下一步」───
# 🔴 命令模板只在这里出现一次：前端只做 {root} 占位替换，不拼参数。
#    两个平台都下发，因为「扫的机器」与「跑 Sycamore 的机器」常常不是同一台。
SCAN_GUIDES = {
    'direct': {
        'title': '在本机直接扫',
        'hint': '跑 Sycamore 的这台机器能直接看到这块盘（内置盘，或正插着的外接盘）。',
        'supported': True,
        'steps': [
            '确认盘在：访达侧边栏能进，或终端 cd 得进去',
            '点下面的「下载扫描脚本」，存进下载文件夹（不用移动它）',
            '复制命令到终端跑 —— 只读，只数目录和大小，不动任何文件',
            '回本页点「导入清单」，把下载文件夹里的 manifest.json 选进去',
        ],
        'variants': SCAN_COMMAND_VARIANTS,
    },
    'export': {
        'title': '在那台机器上扫，把清单拷回来',
        'hint': '本机访问不到这块介质（旧电脑、另一台机器，或者盘没插在这台机上）。',
        'supported': True,
        'steps': [
            '在那台机器装 Python 3.9+（Windows 安装时勾上 Add python.exe to PATH）',
            '点下面的「下载扫描脚本」，把 dams_scan.py 拿到那台机器上，放进下载文件夹',
            '复制命令到命令行跑 —— Windows 用 cmd（不是 PowerShell），得到 manifest.json',
            '把 manifest.json 用 U 盘或网络拷回本机，回本页点「导入清单」',
        ],
        'variants': SCAN_COMMAND_VARIANTS,
    },
    'manual': {
        'title': '这块盘只能手工填',
        'hint': '云盘、手机、别人递过来的盘 —— 拿不到目录清单，只能在「浏览」页一条条加。',
        'supported': False,
        'steps': [
            '切到「浏览」页，选这块介质',
            '点「手工新增」，填相对路径（如「影视/漫长的季节」）与大小',
            '加进来的条目照样进待判决，判据与扫描来的完全一样',
        ],
        'variants': [],
    },
}
