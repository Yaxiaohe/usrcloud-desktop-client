# -*- coding: utf-8 -*-
"""置顶站点的服务端持久化。

为什么不放 localStorage：Electron 每次启动后端都绑随机端口（webui_server
用 127.0.0.1:0），页面地址变成 http://127.0.0.1:<新端口>/，而 localStorage
按 origin 隔离。用户 2026-12-11 报的「保存后重开就没了」就是这个原因——
旧端口下写的 usrcloud_pins 在新端口下读不到。置顶是用户设置，应该跟
变量排序.json、监控规则.json 一样落在本机文件里，与端口无关。

设计：
· normalize 是零依赖纯函数，前后端同口径，坏数据一律收敛成空/合法条目；
· 文件写在程序目录，原子写（.tmp + os.replace），断电不留半个 JSON；
· 文件损坏或读不到一律当空列表，绝不因为一个坏文件让界面起不来；
· 这个文件是用户数据：加进 updater 的 PRIVATE / MAC_SKIP，更新不覆盖。
"""
import json
import os

BASE = os.path.dirname(os.path.abspath(__file__))
FILE = os.path.join(BASE, '置顶站点.json')
MAX_PINS = 60
_CACHE = {'mtime': None, 'pins': None}


def normalize(data):
    """任意输入 → 合法置顶列表（零依赖纯函数，边界见 verify/test_pins_persist.py）。"""
    if not isinstance(data, list):
        return []
    out = []
    seen = set()
    for item in data:
        if not isinstance(item, dict):
            continue
        no = str(item.get('no') or '').strip()
        name = str(item.get('name') or '').strip()
        acc = str(item.get('acc') or '').strip()
        if not no and not name:
            continue
        key = ('no:' + no) if no else ('name:' + name)
        if key in seen:
            # 同编号/同名字重复：留后写的那条（与前端 togglePin 的「再点一次取消」口径一致）
            for i, old in enumerate(out):
                oldkey = ('no:' + old['no']) if old['no'] else ('name:' + old['name'])
                if oldkey == key:
                    out.pop(i)
                    break
        seen.add(key)
        out.append({'no': no, 'name': name, 'acc': acc})
    return out[-MAX_PINS:]


def load():
    """读置顶列表；文件缺失/损坏/权限问题一律返回空列表。"""
    try:
        st = os.stat(FILE)
        if _CACHE['mtime'] == st.st_mtime and _CACHE['pins'] is not None:
            return [dict(x) for x in _CACHE['pins']]
        with open(FILE, encoding='utf-8') as f:
            pins = normalize(json.load(f))
        _CACHE['mtime'], _CACHE['pins'] = st.st_mtime, pins
        return [dict(x) for x in pins]
    except Exception:
        return []


def save(data):
    """原子写入；返回是否成功。非列表输入直接拒绝，不碰已有文件。"""
    pins = normalize(data)
    if not isinstance(data, list):
        return False
    tmp = FILE + '.tmp'
    try:
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(pins, f, ensure_ascii=False, indent=2)
        os.replace(tmp, FILE)
        _CACHE['mtime'], _CACHE['pins'] = os.stat(FILE).st_mtime, pins
        return True
    except Exception as e:
        print('[警告] 置顶站点保存失败: {}'.format(repr(e)[:160]))
        try:
            if os.path.exists(tmp):
                os.remove(tmp)
        except Exception:
            pass
        return False
