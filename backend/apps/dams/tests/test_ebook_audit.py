"""电子书命名审计器的判定规则。

脚本不属于 Django app（要能在没装本仓库的机器上跑），用 importlib 从文件加载，
顺带守住「脚本零第三方依赖」这条 —— 加载得起来就说明只用了标准库。
"""

import importlib.util
import json
import zipfile
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[4] / 'scripts' / 'ebook_name_audit.py'

CONTAINER = '''<?xml version="1.0"?>
<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">
  <rootfiles><rootfile full-path="OEBPS/content.opf"
    media-type="application/oebps-package+xml"/></rootfiles>
</container>'''


@pytest.fixture(scope='module')
def audit():
    spec = importlib.util.spec_from_file_location('ebook_audit_under_test', SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def make_epub(path, title=None, creator=None):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    dc_t = f'<dc:title>{title}</dc:title>' if title else ''
    dc_c = f'<dc:creator>{creator}</dc:creator>' if creator else ''
    opf = f'''<?xml version="1.0" encoding="utf-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="id">
  <metadata xmlns:dc="http://purl.org/dc/elements/1.1/">{dc_t}{dc_c}</metadata>
  <manifest><item id="c1" href="c1.xhtml" media-type="application/xhtml+xml"/></manifest>
  <spine><itemref idref="c1"/></spine>
</package>'''
    with zipfile.ZipFile(path, 'w') as z:
        z.writestr('mimetype', 'application/epub+zip')
        z.writestr('META-INF/container.xml', CONTAINER)
        z.writestr('OEBPS/content.opf', opf)
        z.writestr('OEBPS/c1.xhtml', '<html><body><p>x</p></body></html>')


# ══════════════════════════════════════════════════════════
# 清洗：作者
# ══════════════════════════════════════════════════════════

@pytest.mark.parametrize('raw,expected', [
    # 国籍前缀：方括号、圆括号、全角、书名号式都要认
    ('[美] 贾雷德·戴蒙德', '贾雷德·戴蒙德'),
    ('（英）乔治·奥威尔', '乔治·奥威尔'),
    ('【日】村上春树', '村上春树'),
    # 角色后缀
    ('兰小欢 著', '兰小欢'),
    ('贾雷德·戴蒙德(著)', '贾雷德·戴蒙德'),
    ('张三 编著', '张三'),
    ('李四 主编', '李四'),
    ('王五 著 等', '王五'),
    # 译者不进文件名：取第一个作者，再剥角色
    ('罗纳德·B·阿德勒, 拉塞尔·F·普罗科特 著', '罗纳德·B·阿德勒'),
    ('村上春树 著 / 林少华 译', '村上春树'),
    # 下载站尾巴常挂在作者后面
    ('兰小欢【更多电子书加微信 xxx】', '兰小欢'),
    # 空与垃圾
    ('', ''),
    ('著', ''),
    ('2020', ''),
])
def test_clean_author(audit, raw, expected):
    assert audit.clean_author(raw) == expected


# ══════════════════════════════════════════════════════════
# 清洗：书名
# ══════════════════════════════════════════════════════════

@pytest.mark.parametrize('raw,expected', [
    ('《人类简史》', '人类简史'),
    ('置身事内【更多电子书加微信 xxx】', '置身事内'),
    ('人类简史:从动物到上帝', '人类简史：从动物到上帝'),
    ('人类简史 - 从动物到上帝', '人类简史：从动物到上帝'),
    # Windows 建不出来的字符一律去掉
    ('书名/带斜杠', '书名带斜杠'),
    ('书名*带星号', '书名带星号'),
    # 首尾的点、空格、下划线
    ('  书名.  ', '书名'),
])
def test_clean_title(audit, raw, expected):
    assert audit.clean_title(raw) == expected


def test_noise_副本后缀被清掉(audit):
    assert audit.clean_title('三体 - 副本') == '三体'


def test_noise_括号数字当副本不当卷号(audit):
    """`(1)` 是下载重名，不是第一卷 —— 绝大多数情况如此，认错会把副本改名成卷号。"""
    assert audit.clean_title('三体 (1)') == '三体'


# ══════════════════════════════════════════════════════════
# 卷册
# ══════════════════════════════════════════════════════════

@pytest.mark.parametrize('stem,title,volume', [
    ('银河帝国 第2卷', '银河帝国', '2'),
    ('三体 第1部', '三体', '1'),
    ('Dune Vol.3', 'Dune', '3'),
    ('人类简史', '人类简史', ''),
])
def test_extract_volume(audit, stem, title, volume):
    got_title, got_vol = audit.extract_volume(stem)
    assert got_title.strip() == title
    assert got_vol == volume


def test_build_name_卷号两位(audit):
    assert audit.build_name('阿西莫夫', '银河帝国', '2', 'epub') == '阿西莫夫 - 银河帝国 02.epub'


def test_build_name_缺作者就整段省略(audit):
    """不许留 `- 书名` 这种残形，也不许写「未知」。"""
    assert audit.build_name('', '万历十五年', '', 'epub') == '万历十五年.epub'


# ══════════════════════════════════════════════════════════
# 文件名解析
# ══════════════════════════════════════════════════════════

def test_parse_bookmark(audit):
    t, a, src = audit.parse_stem('《枪炮、病菌与钢铁》[美] 贾雷德·戴蒙德(著)', set())
    assert (t, a, src) == ('枪炮、病菌与钢铁', '贾雷德·戴蒙德', 'bookmark')


def test_parse_bookmark_作者段挂着下载站尾巴(audit):
    t, a, src = audit.parse_stem('《置身事内》兰小欢【更多电子书加微信 xxx】', set())
    assert t == '置身事内'
    assert a == '兰小欢'
    assert src == 'bookmark'


def test_parse_bracket_author(audit):
    t, a, src = audit.parse_stem('【刘慈欣】三体', set())
    assert (t, a, src) == ('三体', '刘慈欣', 'bracket')


def test_parse_dash_用词典判作者在前(audit):
    authors = {'尤瓦尔·赫拉利'}
    t, a, src = audit.parse_stem('尤瓦尔·赫拉利 - 人类简史', authors)
    assert (t, a, src) == ('人类简史', '尤瓦尔·赫拉利', 'dash-author-first')


def test_parse_dash_用词典判书名在前(audit):
    """原名是「书名 - 作者」序时要换位，不能照抄顺序。"""
    authors = {'当年明月'}
    t, a, src = audit.parse_stem('明朝那些事儿 - 当年明月', authors)
    assert (t, a, src) == ('明朝那些事儿', '当年明月', 'dash-title-first')


def test_parse_dash_词典空时只给候选不担保(audit):
    """整批都没元数据时词典是空的 —— 这时猜反了会得到一个和现名一样的建议名。"""
    t, a, src = audit.parse_stem('明朝那些事儿 - 当年明月', set())
    assert src == 'dash-guess'
    assert (t, a) == ('当年明月', '明朝那些事儿')   # 按左作者右书名猜


def test_parse_paren_author(audit):
    t, a, src = audit.parse_stem('三体 (刘慈欣)', set())
    assert (t, a, src) == ('三体', '刘慈欣', 'paren')


def test_parse_title_only(audit):
    t, a, src = audit.parse_stem('万历十五年', set())
    assert (t, a, src) == ('万历十五年', '', 'title-only')


# ══════════════════════════════════════════════════════════
# 端到端：造一批真文件，看判定
# ══════════════════════════════════════════════════════════

def _scan(audit, root, exts=None, excludes=()):
    exts = exts or {'epub'}
    records, _failed, _authors = audit.scan(str(root), exts, list(excludes))
    return {r['current']: r for r in records}


def test_元数据齐全时用元数据而不是猜名字(audit, tmp_path):
    make_epub(tmp_path / 'abc_xyz_2020.epub', '三体', '刘慈欣')
    rec = _scan(audit, tmp_path)['abc_xyz_2020.epub']
    assert rec['status'] == 'rename'
    assert rec['source'] == 'meta'
    assert rec['suggested'] == '刘慈欣 - 三体.epub'


def test_已经在规范形状上且词典命中的判ok(audit, tmp_path):
    """词典来自另一本书的元数据 —— 这就是「扫整批比逐个扫准」的原因。"""
    make_epub(tmp_path / '人类简史.epub', '人类简史', '尤瓦尔·赫拉利')
    make_epub(tmp_path / '尤瓦尔·赫拉利 - 人类简史：从动物到上帝.epub')
    rec = _scan(audit, tmp_path)['尤瓦尔·赫拉利 - 人类简史：从动物到上帝.epub']
    assert rec['status'] == 'ok'
    assert rec['source'] == 'dash-author-first'


def test_有书名缺作者要人定(audit, tmp_path):
    make_epub(tmp_path / '万历十五年.epub')
    rec = _scan(audit, tmp_path)['万历十五年.epub']
    # 名字本身合规（缺作者就省略），但信息不全这件事要说出来
    assert rec['status'] == 'ok'
    assert rec['source'] == 'title-only'


def test_副本撞名只怪副本不怪正本(audit, tmp_path):
    make_epub(tmp_path / '三体.epub')
    make_epub(tmp_path / '三体 (1).epub')
    recs = _scan(audit, tmp_path)
    assert recs['三体.epub']['status'] == 'ok'
    assert recs['三体 (1).epub']['status'] == 'conflict'
    assert '三体.epub' in recs['三体 (1).epub']['reason']


def test_书名过长标review而不是硬截到系统上限(audit, tmp_path):
    """240 是系统上限，不是人能读的上限。200 字的名字本身就是个错误信号。"""
    long_title = '超长书名' * 40
    make_epub(tmp_path / f'{long_title}.epub', long_title, '某作者')
    rec = _scan(audit, tmp_path)[f'{long_title}.epub']
    assert rec['status'] == 'review'
    assert '120' in rec['reason']
    assert len(rec['suggested']) < 200


def test_路径硬超长标invalid并给截断候选(audit, tmp_path):
    deep = tmp_path / ('很深的目录' * 18)
    deep.mkdir(parents=True, exist_ok=True)
    long_title = '书名' * 55
    make_epub(deep / f'{long_title}.epub', long_title, '作者')
    rec = _scan(audit, deep)[f'{long_title}.epub']
    assert rec['status'] == 'invalid'
    assert '240' in rec['reason']


def test_元数据里有非法字符会被清掉(audit, tmp_path):
    make_epub(tmp_path / 'x.epub', '书名:副标题/带斜杠', '作者')
    rec = _scan(audit, tmp_path)['x.epub']
    assert ':' not in rec['suggested'].replace('：', '')
    assert '/' not in rec['suggested']


def test_扩展名白名单生效(audit, tmp_path):
    make_epub(tmp_path / 'a.epub')
    (tmp_path / 'b.pdf').write_bytes(b'x')
    (tmp_path / 'c.txt').write_text('x')
    assert set(_scan(audit, tmp_path, {'epub'}).keys()) == {'a.epub'}
    assert set(_scan(audit, tmp_path, {'epub', 'pdf'}).keys()) == {'a.epub', 'b.pdf'}


def test_目录排除生效(audit, tmp_path):
    make_epub(tmp_path / 'a.epub')
    sub = tmp_path / '精讲班'
    sub.mkdir()
    make_epub(sub / 'b.epub')
    assert set(_scan(audit, tmp_path).keys()) == {'a.epub', 'b.epub'}
    assert set(_scan(audit, tmp_path, excludes=('精讲班',)).keys()) == {'a.epub'}


def test_坏epub不中断整轮且计数(audit, tmp_path):
    (tmp_path / 'broken.epub').write_bytes(b'not a zip')
    make_epub(tmp_path / 'good.epub', '三体', '刘慈欣')
    records, meta_failed, _ = audit.scan(str(tmp_path), {'epub'}, [])
    assert len(records) == 2
    assert meta_failed == 1
    good = next(r for r in records if r['current'] == 'good.epub')
    assert good['status'] == 'rename'


# ══════════════════════════════════════════════════════════
# 输出
# ══════════════════════════════════════════════════════════

def test_csv带BOM且列齐全(audit, tmp_path):
    """不带 BOM，Excel 打开中文全是乱码 —— 这个报告就是给人看的。"""
    make_epub(tmp_path / 'lib' / 'x.epub', '三体', '刘慈欣')
    records, _, _ = audit.scan(str(tmp_path / 'lib'), {'epub'}, [])
    out = tmp_path / 'r.csv'
    audit.write_csv(records, str(out))
    raw = out.read_bytes()
    assert raw.startswith(b'\xef\xbb\xbf')
    header = raw[3:].split(b'\r\n')[0].decode('utf-8')
    assert header == ','.join(audit.CSV_FIELDS)


def test_json明细可回读(audit, tmp_path):
    make_epub(tmp_path / 'lib' / 'x.epub', '三体', '刘慈欣')
    records, _, _ = audit.scan(str(tmp_path / 'lib'), {'epub'}, [])
    out = tmp_path / 'r.json'
    audit.write_json(records, str(out), str(tmp_path / 'lib'))
    payload = json.loads(out.read_text(encoding='utf-8'))
    assert payload['schema'] == 'ebook-audit/1'
    assert payload['count'] == 1
    assert payload['records'][0]['suggested'] == '刘慈欣 - 三体.epub'
