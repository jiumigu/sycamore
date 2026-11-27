#!/usr/bin/env python3
"""数字资产台账 —— 只读目录扫描器（单文件，Windows / macOS / Linux 通用）。

用途：把一台机器上的目录结构导成一份 JSON 清单，拷到跑 Sycamore 的机器上导入。
判据：这个脚本**只读**——不打开文件、不算哈希、不改 mtime、不往被扫目录写任何东西。

用法：
    # 扫整个 E 盘，最深三层；输出自动命名为 manifest-E.json
    python dams_scan.py E:\\

    # 只扫某个目录，多跳两层（输出 manifest-E-资料.json —— 盘和目录都进文件名）
    python dams_scan.py "E:\\资料" --max-depth 5

    # 想自己指定文件名
    python dams_scan.py E:\\ --out 旧电脑E.json

    # 先看会扫多大范围，不写文件
    python dams_scan.py E:\\ --dry-run

输出（UTF-8，无 BOM）：
    {
      "schema": "dams-manifest/1",
      "scanned_at": "2026-11-22T11:20:00+08:00",
      "host": "DESKTOP-XXXX",
      "root_label": "E:",              # 哪个盘。后端拿它当 rel_path 前缀
      "root_subpath": "",              # 扫描根相对盘根的那一段；扫整盘为空
      "max_depth": 3,
      "entry_count": 128,
      "skipped": {"reparse": 12, "denied": 3, "system": 4},
      "entries": [
        {"rel_path": "影视", "size_mb": 1234.5, "file_count": 88,
         "mtime": "2026-11-01T10:00:00"}
      ]
    }

⚠️ 清单里的 `rel_path` 相对**盘根**，不含盘符；盘符在 `root_label` 里单列。
   导入时后端拼成 `E:/影视` —— 一块盘扫多次、多块盘各扫一次，都不会互相覆盖。
   （2026-11-22 之前 `root_label` 取的是目录名，`E:\003-成果库` 会得到
   `003-成果库`，导入后完全看不出它来自哪个盘。）

⚠️ 扫的是**子目录**时，清单里会多一条「这个目录自己」（`rel_path` 就是
   `root_subpath`）。它必须存在：台账按路径建树，缺了这条 `E:/003-成果库`
   这一层在台账里就不存在，想在这层判「留 / 清」都没有可判对象。
   扫整盘时不加这条 —— 盘不是目录，容量由介质承担。

   分工：`--media` 指定**哪台机器**（清单不自称，由导入时选）；`root_label` 指定
   这台机器上的**哪个盘**。一台机器多块盘时，两者缺一不可。
"""

from __future__ import annotations

import argparse
import json
import os
import re
import socket
import stat
import sys
from datetime import datetime

SCHEMA = 'dams-manifest/1'

# 系统目录：读不动、也没有判决价值。任意层级命中即整棵跳过。
SKIP_DIR_NAMES = {
    '$RECYCLE.BIN',
    'System Volume Information',
    '$WinREAgent',
    'Windows',
    'Program Files',
    'Program Files (x86)',
    'ProgramData',
    'AppData',
    'node_modules',
    '.git',
    '.Trashes',
    '.Spotlight-V100',
    '.fseventsd',
    'Library',
}

_REPARSE_FLAG = getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 0x400)


class Counter:
    def __init__(self):
        self.reparse = 0
        self.denied = 0
        self.system = 0

    def as_dict(self):
        return {'reparse': self.reparse, 'denied': self.denied, 'system': self.system}


def _is_link(entry):
    """符号链接 / Windows junction 一律跳过：会成环，也会把别处的容量算进来。"""
    try:
        if entry.is_symlink():
            return True
        st = entry.stat(follow_symlinks=False)
    except OSError:
        return True
    return bool(getattr(st, 'st_file_attributes', 0) & _REPARSE_FLAG)


class Node:
    __slots__ = ('rel_path', 'size', 'own_size', 'count', 'own_count',
                 'mtime', 'own_mtime', 'children')

    def __init__(self, rel_path):
        self.rel_path = rel_path
        self.size = 0        # 递归：含所有后代
        self.own_size = 0    # 直接：只算这一层自己的文件
        self.count = 0
        self.own_count = 0
        self.mtime = 0.0
        self.own_mtime = 0.0
        self.children = []


def walk(abs_path, rel_path, depth, max_depth, counter):
    """返回该目录的 Node（含递归大小）；深度超过 max_depth 的子目录不建 Node，但体积照样累加。"""
    node = Node(rel_path)
    try:
        with os.scandir(abs_path) as it:
            entries = list(it)
    except PermissionError:
        counter.denied += 1
        return node
    except OSError:
        counter.denied += 1
        return node

    for entry in entries:
        name = entry.name
        if _is_link(entry):
            counter.reparse += 1
            continue
        try:
            if entry.is_dir(follow_symlinks=False):
                if name in SKIP_DIR_NAMES:
                    counter.system += 1
                    continue
                child_rel = f'{rel_path}/{name}' if rel_path else name
                child = walk(entry.path, child_rel, depth + 1, max_depth, counter)
                node.size += child.size
                node.count += child.count
                node.mtime = max(node.mtime, child.mtime)
                if depth + 1 <= max_depth:
                    node.children.append(child)
            elif entry.is_file(follow_symlinks=False):
                st = entry.stat(follow_symlinks=False)
                node.size += st.st_size
                node.own_size += st.st_size
                node.count += 1
                node.own_count += 1
                node.mtime = max(node.mtime, st.st_mtime)
                node.own_mtime = max(node.own_mtime, st.st_mtime)
        except OSError:
            # 单个文件 stat 失败不该中断整轮（Windows 上长路径、被占用的文件很常见）
            counter.denied += 1
            continue

    return node


def flatten(node, out):
    for child in node.children:
        out.append({
            'rel_path': child.rel_path,
            # size_mb = 递归（这一批总共多大）｜own_size_mb = 直接（这一层自己的文件）
            # 两个都要：只有递归值，下钻时父目录看起来等于所有子目录之和，分不清「这层本身有没有东西」
            'size_mb': round(child.size / 1024 / 1024, 2),
            'own_size_mb': round(child.own_size / 1024 / 1024, 2),
            'file_count': child.count,
            'own_file_count': child.own_count,
            'mtime': datetime.fromtimestamp(child.mtime).isoformat(timespec='seconds')
            if child.mtime else None,
        })
        flatten(child, out)


_DRIVE_PATH_RE = re.compile(r'^([A-Za-z]:)(?:/(.*))?$')
_VOLUME_PATH_RE = re.compile(r'^(/Volumes/[^/]+)(?:/(.*))?$')


def scan_sub_path(root: str) -> str:
    """扫描根相对「盘根」的那一段；扫整盘时返回空串。

    为什么需要：扫 `E:\\003-成果库` 时目录项相对**这个目录**，但台账按盘管理。
    不补这一段，导入后得到 `E:/ONEDAY`，而它真实在 `E:\\003-成果库\\ONEDAY` ——
    下钻时与盘上的实际结构对不上，而且和「扫整盘」得到的路径是两套。

    🔴 用原始路径算，不 `abspath`：`abspath` 会把它变成 `/tmp/E:\\...`，
       盘符认不出来（在 Mac 上测、在 Windows 上跑，必须是同一个结果）。
    """
    text = root.replace('\\', '/').rstrip('/')
    for pattern in (_DRIVE_PATH_RE, _VOLUME_PATH_RE):
        matched = pattern.match(text)
        if matched:
            return (matched.group(2) or '').strip('/')
    return text.strip('/')


def root_label_of(root: str) -> str:
    """清单的「这是哪个盘」—— 人认这个，不是目录名。

    Windows：`E:\\` 和 `E:\\003-成果库` 都给 `E:`。盘符才是用户嘴里的「那个盘」；
             取 basename 会得到 `003-成果库`，导入后完全看不出它来自 E 盘。
    POSIX：  `/Volumes/Seagate` 给 `Seagate`；不在 `/Volumes/` 下的路径（家目录、`/tmp`）
             给空串 —— 那本来就不是「一块盘」，硬取一段名字反而误导。

    这个值会被后端拼成 `rel_path` 的前缀（`E:/003-成果库`），
    所以**同一块介质上的多个盘不会撞车**，导入也按前缀划定 diff 范围。
    """
    cleaned = root.rstrip('/\\') or root
    # 手动认盘符：`os.path.splitdrive` 在 POSIX 上不认 `E:`，
    # 于是「Mac 上测过、Windows 上却是另一个结果」—— 最不该有的差异。
    if len(cleaned) >= 2 and cleaned[1] == ':':
        return cleaned[:2].upper()
    matched = _VOLUME_PATH_RE.match(cleaned.replace('\\', '/'))
    if matched:
        return matched.group(1)[len('/Volumes/'):]
    return ''


def _slug(text: str) -> str:
    return re.sub(r'[^0-9A-Za-z._\u4e00-\u9fa5-]+', '-', text or '').strip('-._')


def default_out_name(root: str) -> str:
    """不传 `--out` 时按「盘 + 扫描根子路径」命名：
    `manifest-E.json`（整盘）｜`manifest-D-照片.json`（只扫了 D:\\照片）。

    🔴 只带盘是不够的：同一个盘扫两个不同子目录，两次都叫 `manifest-D.json`
       ⇒ 后一次覆盖前一次，等到导入时「这份是哪个目录」就再无答案。
       文件名带子路径是唯一零成本的证据，人不用记、系统也不用猜。
    """
    label = _slug(root_label_of(root)) or 'scan'
    sub = _slug(scan_sub_path(root))
    return f'manifest-{label}-{sub}.json' if sub else f'manifest-{label}.json'


def main(argv=None):
    parser = argparse.ArgumentParser(description='只读扫描目录，产出数字资产台账清单')
    parser.add_argument('root', help='要扫描的根目录，如 D:\\ 或 "D:\\资料"')
    parser.add_argument(
        '--out', default=None,
        help='输出文件。不传则按盘命名，如 manifest-E.json（三个盘不会互相覆盖）',
    )
    parser.add_argument('--max-depth', type=int, default=3, help='输出到第几层（默认 3）')
    parser.add_argument('--dry-run', action='store_true', help='只统计，不写文件')
    args = parser.parse_args(argv)

    root = os.path.abspath(args.root)
    if not os.path.isdir(root):
        print(f'不是目录：{root}', file=sys.stderr)
        return 2
    if args.max_depth < 1:
        print('--max-depth 至少为 1', file=sys.stderr)
        return 2

    # 在 abspath 之前算：用户传的就是 E:\ ，不能被 abspath 改掉盘符判断
    out_path = args.out or default_out_name(args.root)

    started = datetime.now()
    counter = Counter()
    sub_path = scan_sub_path(args.root)
    tree = walk(root, sub_path, 0, args.max_depth, counter)

    entries = []
    # 扫的是**子目录**时，这个目录自己也得有一条记录。
    # 扫整盘时根是「盘」——盘不是目录，台账里由盘节点承担，不需要这一条；
    # 但 `D:\照片` 是真实目录，缺了它导入后 `D:/照片` 这一层在台账里不存在，
    # 想在这一层判「留 / 清」都没有可判的对象（前端只能显示成不可判决的虚拟节点）。
    if sub_path:
        entries.append({
            'rel_path': sub_path,
            'kind': 'dir',
            'size_mb': round(tree.size / 1024 / 1024, 2),
            'own_size_mb': round(tree.own_size / 1024 / 1024, 2),
            'file_count': tree.count,
            'own_file_count': tree.own_count,
            'mtime': datetime.fromtimestamp(tree.mtime).isoformat(timespec='seconds')
            if tree.mtime else None,
        })
    # 根目录直接散落的文件：不成目录，但也是资产。不给这一条，它们永远不会进台账，
    # 盲区（容量 − 已登记）会少算，而且永远发现不了。用 '.' 作 rel_path，不与任何真实目录重名。
    if tree.own_count:
        entries.append({
            'rel_path': f'{sub_path}/.' if sub_path else '.',
            'kind': 'file',
            'size_mb': round(tree.own_size / 1024 / 1024, 2),
            'own_size_mb': round(tree.own_size / 1024 / 1024, 2),
            'file_count': tree.own_count,
            'own_file_count': tree.own_count,
            'mtime': datetime.fromtimestamp(tree.own_mtime).isoformat(timespec='seconds')
            if tree.own_mtime else None,
        })
    flatten(tree, entries)
    entries.sort(key=lambda e: -e['size_mb'])

    payload = {
        'schema': SCHEMA,
        'scanned_at': started.isoformat(timespec='seconds'),
        'host': socket.gethostname(),
        'root_label': root_label_of(args.root),
        'root_subpath': sub_path,
        'max_depth': args.max_depth,
        'entry_count': len(entries),
        'total_size_mb': round(tree.size / 1024 / 1024, 2),
        'skipped': counter.as_dict(),
        'entries': entries,
    }

    print(f'条目 {len(entries)} 个（深度 ≤ {args.max_depth}）'
          f'｜合计 {payload["total_size_mb"] / 1024:.1f} GB'
          f'｜文件 {tree.count} 个')
    skipped = payload['skipped']
    if any(skipped.values()):
        print(f'跳过：链接/联接 {skipped["reparse"]}｜系统目录 {skipped["system"]}'
              f'｜无权限 {skipped["denied"]}')

    if args.dry_run:
        print('（--dry-run，未写文件）')
        return 0

    with open(out_path, 'w', encoding='utf-8') as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2)
    print(f'已写入 {out_path}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
