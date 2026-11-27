#!/usr/bin/env python3
"""电子书文件命名审计器 —— 只读，不改名、不移动、不删除。

判据：本脚本只读。读 epub 元数据时会打开文件（zip 只读模式），
不改内容、不改 mtime；不往被扫目录写任何东西。

用法：
    # 扫一个书库目录（默认只看 epub/mobi/azw3/azw）
    python ebook_name_audit.py "F:\\三良书社epub500本"

    # 先试 200 个，看看报告长什么样
    python ebook_name_audit.py "F:\\三良书社epub500本" --limit 200

    # 连 pdf/txt 一起看（书库目录里通常会有讲义，谨慎）
    python ebook_name_audit.py "F:\\文学" --ext epub,mobi,azw3,pdf,txt

    # 排除课程目录
    python ebook_name_audit.py "F:\\00-电子书" --exclude 精讲班 --exclude 划重点

    # 指定报告文件名
    python ebook_name_audit.py "F:\\文学" --out 文学审计.csv

输出：
    控制台：汇总 + 前若干条示例
    CSV（utf-8-sig，Excel 直接打开不乱码）：
        status, reason, source, dir, current, suggested, meta_title, meta_author, ...

结果码：
    ok        现名已合规
    rename    建议名可信，可直接批量改
    review    有信息但不确定（缺作者 / 书名有歧义 / 系列名）
    conflict  改完会同目录撞名
    invalid   建议名为空、残留非法字符、超长

⚠️ 本脚本**不产生改名动作**。规范见 docs/2026-11-22-电子书文件命名-规范v1.0.md
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
import unicodedata
import zipfile
from datetime import datetime
from xml.etree import ElementTree as ET

SCHEMA = 'ebook-audit/1'
DEFAULT_EXTS = ('epub', 'mobi', 'azw3', 'azw')
MAX_PATH = 240
# 真实书名极少超过 60 字。超过这个数多半是把简介、目录、来源说明塞进了文件名，
# 240 只是系统上限，不是「人类还能读」的上限。
TITLE_SOFT_LIMIT = 120

# 系统目录：任意层级命中即整棵跳过
SKIP_DIR_NAMES = {
    '$RECYCLE.BIN', 'System Volume Information', '$WinREAgent',
    'node_modules', '.git', '.Trashes', '.Spotlight-V100', '.fseventsd',
}

# 下载站留下的噪声。顺序有讲究：先去掉长的、带括号的，再处理裸尾巴。
NOISE_PATTERNS = [
    r'【\s*更多电子书[^】]*】',
    r'[\[\(（【]\s*更多电子书[^\]\)）】]*[\]\)）】]',
    r'[\[\(（【]\s*(?:Z-?Library|zlibrary)[^\]\)）】]*[\]\)）】]',
    r'Z-?Library(?:\.\w+)?',
    r'www\.[\w.\-]+',
    r'[\w\-]{1,30}\.(?:com|net|cn|org|me|cc|top|xyz|vip)(?:/[\w\-./]*)?',
    r'[\[\(（【]\s*高清\s*[\]\)）】]',
    r'【高清】',
    r'[\[\(（【]\s*(?:完整版|全\d+册?|精校版|校对版)\s*[\]\)）】]',
    r'[-_—\s]*(?:副本|复制|下载|高清|完整版)\s*$',
    r'[\[\(（]\s*\d{1,2}\s*[\]\)）]\s*$',   # (1) (2) —— 下载重名，不是卷号
    r'扫码关注[^,，。]*',
    r'[\[\(（【]\s*[\w\-]{1,20}公众号\s*[\]\)）】]',
    r'\s*[-_—]\s*$',
]

# 国籍 / 地区前缀：只认常见词，避免把《第2版》当国籍
COUNTRY_WORDS = [
    '美', '英', '法', '德', '日', '俄', '韩', '意', '加', '澳', '印', '以',
    '奥', '瑞士', '瑞典', '荷兰', '西班牙', '葡萄牙', '捷克', '波兰',
    '丹麦', '挪威', '芬兰', '爱尔兰', '苏格兰', '新西兰', '巴西', '阿根廷',
    '南非', '土耳其', '伊朗', '埃及', '希腊', '罗马', '古罗马', '墨西哥',
    '智利', '秘鲁', '哥伦比亚', '以色列', '阿拉伯', '泰国', '越南',
    '新加坡', '马来西亚', '中国', '中', '台', '港', '澳门', '香港', '台湾',
    '美籍', '英籍', '法籍', '华裔', '苏联', '俄国',
]
COUNTRY_RE = re.compile(
    r'^\s*[\[\(（【]\s*(?:' + '|'.join(sorted(COUNTRY_WORDS, key=len, reverse=True)) +
    r')\s*[\]\)）】]\s*'
)
ROLE_RE = re.compile(
    r'\s*(?:[\(（\[【]\s*)?'
    r'(?:著|编著|主编|副主编|总主编|合著|原著|著者|撰|编译|编|译|校注|注|校|等)'
    r'(?:\s*[\)）\]】])?\s*$'
)
# 多作者分隔：只取第一个
MULTI_AUTHOR_RE = re.compile(r'\s*[、,，;；/&]\s*|\s+and\s+', re.I)

VOLUME_RES = [
    re.compile(r'第\s*(\d{1,3})\s*[卷册部集]'),
    re.compile(r'[Vv]ol(?:ume)?\.?\s*(\d{1,3})'),
]

CONTAINER_NS = '{urn:oasis:names:tc:opendocument:xmlns:container}'
DC_NS = '{http://purl.org/dc/elements/1.1/}'


# ---------------------------------------------------------------- 元数据

def read_epub_meta(path):
    """返回 (title, author)，读不出就 (None, None)。

    这里宽 except 是刻意的：一个坏文件不该中断整轮审计。
    失败次数会进报告（`meta_failed`），不是静默吞掉。
    """
    try:
        with zipfile.ZipFile(path) as z:
            container = ET.fromstring(z.read('META-INF/container.xml'))
            rootfile = container.find(f'.//{CONTAINER_NS}rootfile')
            if rootfile is None:
                return None, None
            opf_path = rootfile.get('full-path')
            if not opf_path:
                return None, None
            opf = ET.fromstring(z.read(opf_path))
    except Exception:
        return None, None

    title = None
    for el in opf.iter(f'{DC_NS}title'):
        if el.text and el.text.strip():
            title = el.text.strip()
            break
    author = None
    for el in opf.iter(f'{DC_NS}creator'):
        if el.text and el.text.strip():
            author = el.text.strip()
            break
    return title, author


# ---------------------------------------------------------------- 清洗

def strip_noise(text):
    out = text
    for pat in NOISE_PATTERNS:
        out = re.sub(pat, '', out, flags=re.I)
    return out


def clean_author(raw):
    """作者归一：去国籍 → 取第一个 → 去角色后缀 → 去首尾符号。"""
    if not raw:
        return ''
    s = str(raw).strip()
    # 下载站的尾巴常常直接挂在作者名后面（`兰小欢【更多电子书加微信xxx】`），
    # 不先剥掉就会变成一个叫「兰小欢【更多…】」的作者，全库拆成两个人。
    s = strip_noise(s)
    s = COUNTRY_RE.sub('', s)
    s = MULTI_AUTHOR_RE.split(s)[0].strip()
    # 角色后缀可能叠两层（「著 等」），剥到不变为止
    for _ in range(3):
        new = ROLE_RE.sub('', s).strip()
        if new == s:
            break
        s = new
    s = s.strip(' ._-·、,，')
    # 纯数字 / 纯标点 不算作者
    if not s or not re.search(r'[^\W\d_]', s):
        return ''
    return s


def clean_title(raw):
    """书名归一：去书名号 → 去噪声 → 统一冒号 → 去非法字符。"""
    if not raw:
        return ''
    s = str(raw).strip()
    # 先剥噪声再去书名号：`书名【更多电子书…】` 若先去掉结尾的 `】`，
    # 噪声括号就失去闭合，正则再也匹配不上，整段留在书名里。
    s = strip_noise(s)
    s = re.sub(r'^[《【\[]\s*', '', s)
    s = re.sub(r'\s*[》】\]]\s*$', '', s)
    s = s.replace(':', '：')
    s = re.sub(r'\s+[-–—]\s+', '：', s)       # 副标题连字符统一成冒号
    s = re.sub(r'[\\/:*?"<>|]', '', s)        # Windows 非法字符直接去掉
    s = re.sub(r'\s+', ' ', s)
    s = s.strip(' ._-')
    return s


def extract_volume(stem):
    """返回 (去掉卷册后的文本, 卷号字符串或 '')。"""
    for pat in VOLUME_RES:
        m = pat.search(stem)
        if m:
            return (stem[:m.start()] + stem[m.end():]).strip(), m.group(1)
    return stem, ''


# ---------------------------------------------------------------- 文件名解析

def parse_stem(stem, author_set):
    """从文件名猜 (title, author, source)。

    解析不出可信的书名时返回 (None, None, reason)，由上层标 review。
    """
    s = stem.strip()
    if not s:
        return None, None, 'empty'

    # 1) 《书名》作者
    m = re.match(r'^《\s*(.+?)\s*》\s*(.*)$', s)
    if m and m.group(1).strip():
        return clean_title(m.group(1)), clean_author(m.group(2)), 'bookmark'

    # 2) 【作者】书名 / [作者] 书名
    m = re.match(r'^[【\[]\s*([^】\]]{1,30})\s*[】\]]\s*(.+)$', s)
    if m:
        cand = clean_author(m.group(1))
        if cand:
            return clean_title(m.group(2)), cand, 'bracket'

    # 3) A - B（用全库作者词典判谁在前）
    m = re.match(r'^(.+?)\s+[-–—]\s+(.+)$', s)
    if m:
        left, right = m.group(1).strip(), m.group(2).strip()
        cl, cr = clean_author(left), clean_author(right)
        if cl in author_set and cr not in author_set:
            return clean_title(right), cl, 'dash-author-first'
        if cr in author_set and cl not in author_set:
            return clean_title(left), cr, 'dash-title-first'
        # 词典里没有（整批都没元数据时必然如此）：仍按「左作者右书名」给候选，
        # 但标 dash-guess —— 猜反了会得到一个和现名一模一样的建议名，
        # 那时若直接判 ok，就等于把错误锁死了。所以这里只给候选，不担保。
        return clean_title(right), cl, 'dash-guess'

    # 4) 书名 (作者)
    m = re.match(r'^(.+?)\s*[\(（]\s*([^\(\)（）]{1,30})\s*[\)）]\s*$', s)
    if m:
        cand = clean_author(m.group(2))
        if cand:
            return clean_title(m.group(1)), cand, 'paren'

    # 5) 书名_作者
    m = re.match(r'^(.+?)_([^_]{1,30})$', s)
    if m:
        cand = clean_author(m.group(2))
        if cand:
            return clean_title(m.group(1)), cand, 'underscore'

    # 6) 只有书名
    title = clean_title(s)
    if title:
        return title, '', 'title-only'
    return None, None, 'empty'


def build_name(author, title, volume, ext):
    base = f'{author} - {title}' if author else title
    if volume:
        try:
            base += f' {int(volume):02d}'
        except ValueError:
            base += f' {volume}'
    return f'{base}.{ext}'


# ---------------------------------------------------------------- 扫描

def iter_files(root, exts, excludes):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(
            d for d in dirnames
            if d not in SKIP_DIR_NAMES
            and not d.startswith('.')
            and not any(x in d for x in excludes)
        )
        for fn in sorted(filenames):
            if '.' not in fn:
                continue
            ext = fn.rsplit('.', 1)[-1].lower()
            if ext in exts:
                yield dirpath, fn, ext


def scan(root, exts, excludes, limit=0):
    """两阶段：先收集全部（含元数据），再用作者词典统一判定。

    作者词典必须来自整批——只扫一个文件时，「A - B」谁是作者无从判断。
    """
    raw = []
    meta_failed = 0
    seen = 0
    for dirpath, fn, ext in iter_files(root, exts, excludes):
        if limit and seen >= limit:
            break
        seen += 1
        path = os.path.join(dirpath, fn)
        stem = fn[:-(len(ext) + 1)]
        meta_title = meta_author = None
        if ext == 'epub':
            meta_title, meta_author = read_epub_meta(path)
            if meta_title is None and meta_author is None:
                meta_failed += 1
        try:
            size_mb = round(os.path.getsize(path) / 1048576, 2)
        except OSError:
            size_mb = None
        raw.append({
            'dir': dirpath,
            'name': fn,
            'ext': ext,
            'stem': stem,
            'size_mb': size_mb,
            'meta_title': meta_title,
            'meta_author': meta_author,
        })

    author_set = set()
    for r in raw:
        a = clean_author(r['meta_author'])
        if a:
            author_set.add(a)

    records = []
    for r in raw:
        records.append(judge(r, author_set))

    mark_conflicts(records)
    return records, meta_failed, author_set


def judge(r, author_set):
    stem = r['stem']
    bare, volume = extract_volume(stem)

    meta_title = clean_title(r['meta_title']) if r['meta_title'] else ''
    meta_author = clean_author(r['meta_author']) if r['meta_author'] else ''

    p_title, p_author, source = parse_stem(bare, author_set)

    if meta_title and meta_author:
        title, author, source = meta_title, meta_author, 'meta'
    elif meta_title:
        # 元数据有书名没作者：作者只能从文件名补，补不到就是缺
        title, author = meta_title, (p_author or '')
        source = 'meta+filename' if p_author else 'meta-title-only'
    else:
        title, author = p_title, p_author

    base = {
        'status': '', 'reason': '', 'source': source,
        'dir': r['dir'], 'current': r['name'], 'suggested': '',
        'meta_title': meta_title, 'meta_author': meta_author,
        'parsed_title': p_title or '', 'parsed_author': p_author or '',
        'size_mb': r['size_mb'],
    }

    if not title:
        base['status'] = 'review'
        base['reason'] = f'书名解析不出（{source}）'
        base['suggested'] = r['name']
        return base

    soft_cut = False
    if len(title) > TITLE_SOFT_LIMIT:
        title = title[:TITLE_SOFT_LIMIT].strip(' ._-') + '…'
        soft_cut = True

    suggested = build_name(author, title, volume, r['ext'])
    full = os.path.join(r['dir'], suggested)

    if len(full) > MAX_PATH:
        # 只报「超长」等于把活全推回给人。给一个截断后的候选，并写清截了多少。
        room = MAX_PATH - len(r['dir']) - len(f'.{r["ext"]}') - 1
        if author:
            room -= len(author) + 3          # ' - '
        if volume:
            room -= 3                        # ' 01'
        if room < 6:
            base['status'] = 'invalid'
            base['reason'] = f'路径 {len(full)} 超 {MAX_PATH}，且作者名已占满，请手工改'
            base['suggested'] = suggested
            return base
        short = title[:room - 1].strip(' ._-') + '…'
        base['status'] = 'invalid'
        base['reason'] = (f'路径 {len(full)} 超 {MAX_PATH}，书名已截断到 {len(short)} 字，'
                          f'请确认截在哪')
        base['suggested'] = build_name(author, short, volume, r['ext'])
        return base

    if re.search(r'[\\/:*?"<>|]', suggested):
        base['status'] = 'invalid'
        base['reason'] = '建议名残留非法字符'
        base['suggested'] = suggested
        return base

    base['suggested'] = suggested

    if soft_cut:
        base['status'] = 'review'
        base['reason'] = (f'书名超过 {TITLE_SOFT_LIMIT} 字，'
                          f'疑似把简介/目录塞进了名字，已截断，请确认')
        return base

    current_is_same = suggested == r['name'] or suggested.lower() == r['name'].lower()

    # 先说清「这条建议有没有担保」：词典没命中过的 A - B 只是形状推测，
    # 猜反了正好等于现名 —— 那种「ok」是假合规，必须留给人看。
    if source == 'dash-guess' and not current_is_same:
        base['status'] = 'review'
        base['reason'] = '按「作者 - 书名」推测，词典里查不到这位作者，请确认'
        return base

    if current_is_same:
        base['status'] = 'ok'
        return base

    if source in ('meta', 'meta+filename', 'dash-author-first', 'dash-title-first',
                  'bookmark', 'bracket', 'paren', 'underscore'):
        base['status'] = 'rename'
        return base

    if source == 'meta-title-only':
        base['status'] = 'review'
        base['reason'] = '有书名、缺作者'
        return base

    if source == 'title-only':
        base['status'] = 'review'
        base['reason'] = '只有书名，缺作者'
        return base

    base['status'] = 'review'
    base['reason'] = f'来源不明（{source}）'
    return base


def mark_conflicts(records):
    """同目录、改完同名（含扩展名）⇒ 全部标 conflict。

    大小写不敏感：Windows 上 `A.epub` 和 `a.epub` 是同一个文件。
    """
    groups = {}
    for r in records:
        if r['status'] == 'invalid':
            continue
        key = (r['dir'].lower(), r['suggested'].lower())
        groups.setdefault(key, []).append(r)
    for key, items in groups.items():
        if len(items) < 2:
            continue
        # 建议名本来就是这个文件的名字 ⇒ 它是「目标名的合法占用者」，
        # 该被改的是其余几个（副本），不是它。否则两个都标冲突，人反而不知道删哪个。
        stable = [i for i in items if i['current'].lower() == i['suggested'].lower()]
        movable = [i for i in items if i['current'].lower() != i['suggested'].lower()]
        if stable:
            holder = stable[0]['current']
            for r in movable:
                r['status'] = 'conflict'
                r['reason'] = f'目标名已被「{holder}」占用（可能是副本，先定留哪个）'
        else:
            names = ' / '.join(sorted({i['current'] for i in items}))
            for r in items:
                r['status'] = 'conflict'
                r['reason'] = f'与同目录 {len(items) - 1} 个文件撞名：{names}'


# ---------------------------------------------------------------- 输出

def console_summary(records, meta_failed, root, limit_show=12):
    from collections import Counter
    total = len(records)
    counts = Counter(r['status'] for r in records)
    sources = Counter(r['source'] for r in records)

    print()
    print(f'扫描根：{root}')
    print(f'电子书文件：{total}    epub 元数据读取失败：{meta_failed}')
    print()
    print('判定分布：')
    for key in ('ok', 'rename', 'review', 'conflict', 'invalid'):
        n = counts.get(key, 0)
        pct = (n / total * 100) if total else 0
        print(f'  {key:<9}{n:>7}  {pct:>5.1f}%')
    print()
    print('信息来源：')
    for key, n in sources.most_common():
        print(f'  {key:<18}{n:>7}')
    print()

    def show(title, status, n):
        items = [r for r in records if r['status'] == status][:n]
        if not items:
            return
        print(f'—— {title} ——')
        for r in items:
            cur = r['current']
            if len(cur) > 46:
                cur = cur[:43] + '...'
            sug = r['suggested']
            if len(sug) > 46:
                sug = sug[:43] + '...'
            print(f'  {cur}')
            print(f'    → {sug}' + (f'   [{r["reason"]}]' if r['reason'] else ''))
        print()

    show('可直接改（rename）', 'rename', limit_show)
    show('要你定（review）', 'review', limit_show)
    show('撞名（conflict）', 'conflict', 5)
    show('不合规（invalid）', 'invalid', 5)

    if counts.get('review', 0) + counts.get('conflict', 0) + counts.get('invalid', 0):
        print('⚠️  review / conflict / invalid 三类不要批量改，逐条定了再说。')
        print()


CSV_FIELDS = [
    'status', 'reason', 'source', 'dir', 'current', 'suggested',
    'meta_title', 'meta_author', 'parsed_title', 'parsed_author', 'size_mb',
]


def write_csv(records, path):
    with open(path, 'w', encoding='utf-8-sig', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=CSV_FIELDS, extrasaction='ignore')
        w.writeheader()
        for r in records:
            w.writerow(r)


def write_json(records, path, root):
    payload = {
        'schema': SCHEMA,
        'generated_at': datetime.now().astimezone().isoformat(timespec='seconds'),
        'root': root,
        'count': len(records),
        'records': records,
    }
    with open(path, 'w', encoding='utf-8') as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2)


def main(argv=None):
    ap = argparse.ArgumentParser(
        description='电子书文件命名审计（只读，不改名）',
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    ap.add_argument('root', help='要审计的目录，例如 "F:\\\\三良书社epub500本"')
    ap.add_argument('--ext', default=','.join(DEFAULT_EXTS),
                    help=f'扩展名白名单，逗号分隔（默认 {",".join(DEFAULT_EXTS)}）')
    ap.add_argument('--exclude', action='append', default=[],
                    help='目录名包含此串就跳过，可多次给')
    ap.add_argument('--limit', type=int, default=0, help='只处理前 N 个文件（试跑用）')
    ap.add_argument('--out', default='', help='CSV 输出路径（默认 ebook_audit_<时间>.csv）')
    ap.add_argument('--json', dest='json_out', default='', help='另存一份 JSON 明细')
    args = ap.parse_args(argv)

    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass

    root = os.path.abspath(args.root)
    if not os.path.isdir(root):
        print(f'❌ 目录不存在：{root}')
        return 2

    exts = {e.strip().lower().lstrip('.') for e in args.ext.split(',') if e.strip()}
    records, meta_failed, _authors = scan(root, exts, args.exclude, args.limit)

    if not records:
        print(f'⚠️  在 {root} 下没找到 {"/".join(sorted(exts))} 文件。')
        print('   如果这里本该有书，用 --ext 加上实际格式，或换个目录。')
        return 1

    console_summary(records, meta_failed, root)

    out = args.out or f'ebook_audit_{datetime.now():%Y%m%d_%H%M%S}.csv'
    write_csv(records, out)
    print(f'CSV 已写出：{os.path.abspath(out)}')
    if args.json_out:
        write_json(records, args.json_out, root)
        print(f'JSON 已写出：{os.path.abspath(args.json_out)}')
    print()
    print('提示：CSV 里 status=review/conflict/invalid 的请逐条定，')
    print('      定完把 suggested 改成你要的名字，再谈批量改名。')
    return 0


if __name__ == '__main__':
    sys.exit(main())
