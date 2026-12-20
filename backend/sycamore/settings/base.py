from pathlib import Path

import environ

BASE_DIR = Path(__file__).resolve().parent.parent.parent

env = environ.Env()
env.read_env(BASE_DIR / '.env')

# SECRET_KEY 必须由 .env 提供（backend/.env，已被 gitignore）；
# 此默认值仅为占位，泄露无实际意义，请勿在未配置 .env 的环境下运行
SECRET_KEY = env('SECRET_KEY', default='django-insecure-placeholder-set-SECRET_KEY-in-dotenv')

DEBUG = env.bool('DEBUG', default=False)

ALLOWED_HOSTS = env.list('ALLOWED_HOSTS', default=['*'])

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'rest_framework',
    'corsheaders',
    'apps.book',
    # 影视观看（v3.65.0）：书籍的平行模块 —— 只借「状态 + 评分 + 一句话」三样，
    # 不借单本指针（剧是并行追的，单行指针会让第二部一开第一部就消失）。
    # ⚠️ 不进七维：七维是**封顶**体系（阅读 20 本/年），影视没有对应的年目标，
    #    硬接要么改七维、要么设一个假封顶。
    'apps.media',
    'apps.sugar',
    'apps.goals',
    'apps.reward',
    'apps.temporal',
    'apps.wealth',
    'apps.dance',
    'apps.health',
    'apps.relation',
    'apps.toolkit',
    'apps.travel',
    'apps.lifesample',
    'apps.summary',
    'apps.dams',
    'apps.food',
    'apps.inbox',
    'apps.core',
    'apps.treasure',
    'apps.redemption',
    'apps.selfrun',
    # 作品（v3.62.0）：从经历里长出来、以后还能再用的东西。
    # ⚠️ 它同时是自我运转 KPI「留下件数」的取数源（`selfrun.readers.works_count`），
    #    必须在 selfrun **之后**注册 —— 前者只依赖后者的 models，顺序无硬要求，
    #    这里排在后面只是为了「读起来是后加的」。
    'apps.works',
    # 展厅：对外输出端口——可被潜在客户走进去看的策展空间。
    # ⚠️ 依赖 works（作品馆引用 works.Work），故排在 works 之后。
    'apps.showroom',
    # 生活资料库（v3.68.0）：一条=一个信息点（账号/联系方式/地址…）。
    # 只存信息本身不存密码；不进任何统计口径，与其余 app 无依赖 ⇒ 排末尾。
    'apps.lifeinfo',
    # 用词（v3.69.0）：读书遇到的词 + 可空的糙话挂钩。
    # ⚠️ quote 外键指向 toolkit.Quote（SET_NULL），故排在 toolkit 之后；
    #    不进任何统计口径，与其余 app 无依赖。
    'apps.vocab',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'corsheaders.middleware.CorsMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'sycamore.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'sycamore.wsgi.application'

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'Asia/Shanghai'
USE_I18N = True
USE_TZ = True

STATIC_URL = 'static/'

MEDIA_ROOT = BASE_DIR / 'media'
MEDIA_URL = '/media/'

CORS_ALLOW_ALL_ORIGINS = True

REST_FRAMEWORK = {
    'DEFAULT_RENDERER_CLASSES': [
        'rest_framework.renderers.JSONRenderer',
        'rest_framework.renderers.BrowsableAPIRenderer',
    ],
    'DEFAULT_PARSER_CLASSES': [
        'rest_framework.parsers.JSONParser',
    ],
    'DEFAULT_PAGINATION_CLASS': 'apps.core.pagination.StandardPagination',
    'DATETIME_FORMAT': '%Y-%m-%d %H:%M:%S',
    'DATE_FORMAT': '%Y-%m-%d',
}

# ─── 财富模块配置 ───
# 用户出生日期（影响周历年龄映射和热力图显示）
WEALTH_BIRTH_DATE = env.str('WEALTH_BIRTH_DATE', default='1994-10-01')

# 复盘模块配置
WEALTH_REVIEW_DEFAULT_MONTHS = 12  # 趋势图默认显示月数
WEALTH_REVIEW_AUTO_GENERATE = True  # 是否自动生成复盘数据

# 资产健康阈值
WEALTH_HEALTH_EMERGENCY_MONTHS = 6  # 建议紧急备用金月数
WEALTH_HEALTH_MAX_DEBT_RATIO = 30   # 最大负债率(%)
WEALTH_HEALTH_MIN_LIQUIDITY_RATIO = 10  # 最小活期占比(%)
