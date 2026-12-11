# -*- coding: utf-8 -*-
"""变量排序（置顶）——数据监控 / 巡站截图 / 历史数据三处共用同一份规则。

为什么要有这个模块
------------------------------------------------------------------
v1.3 之前三处各自排序：
  · 数据监控：完全按平台返回顺序，平台每次返回的变量次序不一定相同；
  · 巡站截图：run_usrcloud.water_temp_first 只保证「水温在一组」，组内仍按平台序；
  · 历史数据：前端 HVAR_PRIO 正则分级，出水/进水同属一级，同级看原序。
于是「出水温度」和「进水温度」谁先谁后全看平台心情 —— 用户看到的就是
两个变量位置反复跳。

现在统一为一张有序的「关键词」列表（默认：出水温度 → 进水温度 → 供水温度 →
回水温度），按列表顺序逐条匹配，先命中者排前面；没命中的保持原相对顺序。
列表对用户可编辑（设置页），可增删、上下移动、置顶 —— 顺序一旦定下就固定，
除非平台真换了变量名。

匹配口径
------------------------------------------------------------------
关键词的写法和「异常提醒 → 添加规则」的三个输入框是同一套判定符
（2026-12-11 统一，前后端共用 parse_key/match_key）：
· 空 或 *  → 全部；
· =名字    → 一字不差；
· 带 *     → 按 * 切段，命中任一段就算；
· 其余     → 名字里含这几个字。

名次分两段：精确命中排第一段（按规则顺序），其余命中排第二段（也按规则顺序）。
「出水温度」不会因为「风机化霜出水温度1」也含这三个字就被挤到后面去。
· 带 修正/原值/设定/系数/补偿/偏置 的一律不参与置顶（这些是工程参数、
  设定值、修正量，不是读数）；
· 大小写不敏感（英文关键词也能用，如 t1）。

文件
------------------------------------------------------------------
变量排序.json（与 accounts.csv 同目录）
    {"version": 1, "rules": [{"key": "出水温度", "on": true}, ...]}
文件不存在 = 用默认规则（新装即用，不需要预置文件）。
"""
import json
import os

BASE = os.path.dirname(os.path.abspath(__file__))
FILE = os.path.join(BASE, '变量排序.json')

# 默认置顶顺序：出水/进水一组，供水/回水一组。
# 用户 2026-10-19 明确要求：出水温度固定第 1、进水固定第 2；供水固定第 1、回水固定第 2。
DEFAULT_RULES = [
    {'key': '出水温度', 'on': True},
    {'key': '进水温度', 'on': True},
    {'key': '供水温度', 'on': True},
    {'key': '回水温度', 'on': True},
]

# 工程参数/设定值：名字里带这些字样的一律不置顶（否则「回水温度修正」「T1修正」
# 这类会跟着关键词一起被提到最前，屏幕上反而更难读）。
SKIP_WORDS = ('修正', '原值', '设定', '系数', '补偿', '偏置')

MAX_RULES = 40          # 关键词条数上限（防止误粘贴几百条把列表拖垮）
UNMATCHED = 10 ** 6     # 未命中规则的排序值：稳定排序下 = 保持原顺序

# 名次分两段（2026-10-26 加）：
#   0 .. MAX_RULES-1             变量名「完全等于」关键词
#   SEG .. SEG+MAX_RULES-1       变量名只是「包含」关键词
# 为什么必须分段：关键词「出水温度」也会命中「风机化霜出水温度1」。两段混在同一个
# 名次里时，稳定排序只能按平台返回顺序摆，于是置顶的 4 条被同类变量隔开，用户看到
# 的是「出水温度 / 风机化霜出水温度1 / 进水温度 / 风机化霜进水温度1」交错。
# 分段后：精确的一个不留排完（出水→进水→供水→回水），只是包含的紧跟其后。
SEG = 10 ** 3

_cache = {'mtime': None, 'rules': None}


def default_rules():
    """默认规则（深拷贝，调用方随便改不会污染模块常量）。"""
    return [dict(r) for r in DEFAULT_RULES]


def normalize(rules):
    """把任意输入整理成 [{key, on}]：去空、去重（保留首次出现）、截断超长。"""
    out, seen = [], set()
    for r in rules or []:
        if isinstance(r, dict):
            key = str(r.get('key') or '').strip()
            on = bool(r.get('on', True))
        else:
            key, on = str(r or '').strip(), True
        if not key or key.lower() in seen:
            continue
        seen.add(key.lower())
        out.append({'key': key, 'on': on})
        if len(out) >= MAX_RULES:
            break
    return out


def load():
    """读规则；文件不存在 / 读坏了都用默认规则（不能让排序把功能搞挂）。"""
    try:
        st = os.stat(FILE)
        if _cache['rules'] is not None and _cache['mtime'] == st.st_mtime:
            return [dict(r) for r in _cache['rules']]
        with open(FILE, 'r', encoding='utf-8') as f:
            data = json.load(f)
        rules = normalize(data.get('rules') if isinstance(data, dict) else data)
        if not rules:
            rules = default_rules()
        _cache['mtime'], _cache['rules'] = st.st_mtime, rules
        return [dict(r) for r in rules]
    except Exception:
        return default_rules()


def save(rules):
    """原子写入（先写临时文件再替换），避免断电/并发留下半个 JSON。"""
    rules = normalize(rules)
    if not rules:
        rules = default_rules()
    tmp = FILE + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump({'version': 1, 'rules': rules}, f, ensure_ascii=False, indent=2)
    os.replace(tmp, FILE)
    _cache['mtime'], _cache['rules'] = os.stat(FILE).st_mtime, rules
    return rules


def skip_name(name):
    return any(w in str(name or '') for w in SKIP_WORDS)


def parse_key(raw):
    """关键词里的判定符怎么读（零依赖纯函数，边界见 test_pinned_edit.py）。

    和 watch_engine.parse_name / 前端 __ruleParse 逐条同实现：
      空 或 *  → (*, False, 'all')
      =名字   → (名字, True, 'exact')；只写 = 或 =* 退回全部
      带 *    → (原文, False, 'frag')
      其余    → (原文, False, 'contains')
    """
    v = str(raw or '').strip()
    if not v or v == '*':
        return '*', False, 'all'
    if v.startswith('='):
        nm = v[1:].strip()
        return (nm, True, 'exact') if nm and nm != '*' else ('*', False, 'all')
    if '*' in v:
        return v, False, 'frag'
    return v, False, 'contains'


def match_key(key, name):
    """关键词对名字的命中强度：2=精确（第一段）1=规则命中（第二段）0=不命中。"""
    pat, _exact, mode = parse_key(key)
    n = str(name or '').strip().lower()
    p = str(pat).strip().lower()
    if mode == 'all':
        return 1
    if not n:
        return 0
    if mode == 'exact':
        return 2 if n == p else 0
    if mode == 'frag':
        # 段要 strip 后再判空：'* *' 这种全空片段按「全部」处理，
        # 和 watch_engine.match_name / 前端 __ruleSplitFrag 保持同一口径。
        segs = [s.strip() for s in p.split('*') if s.strip()]
        if not segs:
            return 1
        return 1 if any(s in n for s in segs) else 0
    if not p:
        return 1
    return 2 if n == p else (1 if p in n else 0)


def rank(name, rules=None):
    """变量名 → 排序值。0 最靠前（第一条规则），未命中 = UNMATCHED。

    精确等于关键词优先（返回 0..n-1），只是包含关键词的排在其后（返回 SEG+i）。
    注意顺序：先扫完全部规则找「精确命中」，扫的过程中顺手记下第一个「包含命中」，
    精确命中直接返回，不等后面的规则 —— 出水温度不会被「进水温度」之类的包含规则改判。
    """
    rules = load() if rules is None else rules
    n = str(name or '')
    if not n or skip_name(n):
        return UNMATCHED
    part = None                                  # 非精确命中时的名次（取第一条命中的规则）
    for i, r in enumerate(rules):
        if not r.get('on', True):
            continue
        m = match_key(r.get('key'), n)
        if m == 2:                               # 精确命中：直接锁定最前一段
            return i
        if m == 1 and part is None:
            part = i
    return UNMATCHED if part is None else SEG + part


def order(items, name_of=None, rules=None):
    """按规则稳定排序（只改顺序，不增删）。

    items  : 变量名列表，或任意对象列表（此时用 name_of 取名字）
    name_of: items 元素 → 变量名；为 None 时元素本身就是名字
    rules  : 不传则读文件
    """
    seq = list(items or [])
    if not seq:
        return seq
    rules = load() if rules is None else rules
    get = name_of or (lambda x: x)
    # Python 的 sorted 是稳定排序：同 rank 的项保持原相对顺序，
    # 所以「没配置的变量」不会因为排序而互相换位置。
    return sorted(seq, key=lambda x: rank(get(x), rules))


def pick_top(items, name_of=None, limit=6, rules=None):
    """按规则排序后只挑前 limit 个：温度关键词置顶，其余保持平台原顺序补满。

    云端历史每轮最多拉 max_vars 个变量（省平台请求）。旧版直接取平台返回的
    前几个，温度往往排在后面就被砍掉，折线图里一个温度都看不到——前端排序
    规则再对也没用，因为变量压根没被拉下来。这里改成先按 varsort 规则排，
    再截取，保证出水/进水/供水/回水温度先入选。

    limit<=0 返回空；limit 超过总数返回全部；rules 显式传入时是零依赖纯函数。
    """
    if limit <= 0:
        return []
    return order(items, name_of=name_of, rules=rules)[:limit]
