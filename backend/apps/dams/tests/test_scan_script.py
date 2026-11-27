"""扫描脚本里的三个纯函数：盘标签、扫描根子路径、默认文件名。

脚本不属于 Django app（要能在没装本仓库的机器上跑），所以用 importlib
从文件加载，不 import `apps.dams` —— 顺带守住「脚本零依赖」这条。
"""

import importlib.util
import json
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[4] / 'scripts' / 'dams_scan.py'


@pytest.fixture(scope='module')
def scan():
    spec = importlib.util.spec_from_file_location('dams_scan_under_test', SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# ══════════════════════════════════════════════════════════
# 盘标签：人认的是盘符，不是目录名
# ══════════════════════════════════════════════════════════

@pytest.mark.parametrize('root,expected', [
    ('E:\\', 'E:'),
    # 扫子目录也必须给出盘符 —— 取 basename 会得到「003-成果库」，
    # 导入后完全看不出它来自哪个盘
    ('E:\\003-成果库', 'E:'),
    ('e:/资料', 'E:'),
    ('D:\\资料', 'D:'),
    ('/Volumes/Seagate', 'Seagate'),
    ('/Volumes/Seagate/资料', 'Seagate'),
    # 不在卷下的路径不是「一块盘」，硬取名字反而误导
    ('/tmp/x', ''),
    ('/Users/me/Documents', ''),
])
def test_root_label(scan, root, expected):
    assert scan.root_label_of(root) == expected


# ══════════════════════════════════════════════════════════
# 扫描根相对盘根的那一段
# ══════════════════════════════════════════════════════════

@pytest.mark.parametrize('root,expected', [
    ('E:\\', ''),
    ('E:\\003-成果库', '003-成果库'),
    ('E:\\003-成果库\\影视', '003-成果库/影视'),
    ('/Volumes/Seagate', ''),
    ('/Volumes/Seagate/资料', '资料'),
])
def test_scan_sub_path(scan, root, expected):
    """扫子目录时 rel_path 仍相对**盘根** —— 否则下钻时与盘上的结构对不上。"""
    assert scan.scan_sub_path(root) == expected


def test_label_plus_sub_rebuilds_the_path(scan):
    """两个函数拼起来要能还原原路径，否则导入后的树与盘上不是一回事。"""
    for root in ('E:\\003-成果库', 'E:\\003-成果库\\影视'):
        label = scan.root_label_of(root)
        sub = scan.scan_sub_path(root)
        rebuilt = f'{label}/{sub}' if sub else f'{label}/'
        assert rebuilt == root.replace('\\', '/').rstrip('/') + ('/' if not sub else '')


# ══════════════════════════════════════════════════════════
# 默认输出文件名：三个盘各扫一次不能互相覆盖
# ══════════════════════════════════════════════════════════

@pytest.mark.parametrize('root,expected', [
    ('E:\\', 'manifest-E.json'),
    # 同一块盘扫不同子目录，文件名必须不同 —— 否则后一次覆盖前一次
    ('E:\\003-成果库', 'manifest-E-003-成果库.json'),
    ('D:\\资料', 'manifest-D-资料.json'),
    ('/Volumes/Seagate', 'manifest-Seagate.json'),
    ('/Volumes/Seagate/资料', 'manifest-Seagate-资料.json'),
    # 认不出盘就退成一个固定名，不能给出空文件名
    ('/tmp/x', 'manifest-scan-tmp-x.json'),
])
def test_default_out_name(scan, root, expected):
    assert scan.default_out_name(root) == expected


def test_two_subdirs_of_same_volume_never_collide(scan):
    """用户「有时候从 D 盘底下某个目录扫」—— 两个子目录不能写同一个文件。"""
    names = {
        scan.default_out_name('D:\\照片'),
        scan.default_out_name('D:\\影视'),
        scan.default_out_name('D:\\'),
    }
    assert len(names) == 3


def test_out_name_never_contains_colon(scan):
    """Windows 文件名不能带冒号 —— 盘符拼进文件名之前必须先去掉。"""
    for root in ('E:\\', 'C:\\Users', 'D:\\资料'):
        assert ':' not in scan.default_out_name(root)


# ══════════════════════════════════════════════════════════
# 扫子目录：根自己也要有一条记录
# ══════════════════════════════════════════════════════════

def test_subdir_scan_emits_root_itself(scan, tmp_path):
    """扫 `D:\\照片` 时清单里必须有 `照片` 这一条。

    缺了它，导入后台账里 `D:/照片` 这一层根本不存在 —— 想在这一层判
    「留 / 清」都没有可判对象，前端只能画一个不可判决的虚拟节点。
    扫整盘时根是「盘」，盘不是目录（由盘节点承担），所以不补。
    """
    root = tmp_path / '照片'
    (root / '2024').mkdir(parents=True)
    (root / '2024' / 'a.jpg').write_bytes(b'x' * 1024)
    out = tmp_path / 'm.json'

    assert scan.main([str(root), '--out', str(out), '--max-depth', '2']) == 0

    payload = json.loads(out.read_text(encoding='utf-8'))
    sub = payload['root_subpath']
    assert sub, '扫的是子目录，root_subpath 不该为空'
    paths = {e['rel_path'] for e in payload['entries']}
    assert sub in paths, '扫描根自己也得有一条，否则这一层在台账里不存在'
    assert f'{sub}/2024' in paths


def test_volume_scan_does_not_emit_a_root_entry(scan, tmp_path, monkeypatch):
    """扫整盘时不能凭空多出一条「根」条目：盘不是目录，容量由介质承担。"""
    root = tmp_path / 'vol'
    (root / '影视').mkdir(parents=True)
    (root / '影视' / 'a.mkv').write_bytes(b'x' * 1024)
    # 让它看起来是一块盘：root_label_of 认 `X:` 形式，这里直接打桩
    monkeypatch.setattr(scan, 'root_label_of', lambda _p: 'E:')
    monkeypatch.setattr(scan, 'scan_sub_path', lambda _p: '')
    out = tmp_path / 'm.json'

    assert scan.main([str(root), '--out', str(out), '--max-depth', '2']) == 0

    payload = json.loads(out.read_text(encoding='utf-8'))
    assert payload['root_subpath'] == ''
    assert {e['rel_path'] for e in payload['entries']} == {'影视'}
