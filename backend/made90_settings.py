"""Shared settings schema, atomic partial updates and the RGB transfer function."""
from copy import deepcopy
import json
import os
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
from made90_ipc import Mutex

SETTINGS_FILE = Path(os.environ['LOCALAPPDATA']) / 'MADE90-Lighting' / 'settings.json'
DEFAULT_CORE = '#FFFFFF'
DEFAULT_EDGE = '#002AFF'
DEFAULTS = dict(core=DEFAULT_CORE, edge=DEFAULT_EDGE, brightness=100, touch_speed=100, music_speed=100,
                touch_range=100, mouse_range=100, music_range=92, music_sensitivity=80, warm_touch=False,
                ambient_brightness=68, music_mode='radial', mouse_clicks=False,
                mouse_speed=100, mouse_brightness=100, touch_brightness=100, music_brightness=100,
                mouse_shape='linear', mouse_side='right', mouse_strip=True, mouse_buttons='both',
                mouse_color_mode='follow', mouse_core=DEFAULT_CORE, mouse_edge=DEFAULT_EDGE,
                gradient_stops=[[0,DEFAULT_CORE],[100,DEFAULT_EDGE]])
LIMITS = dict(brightness=(0, 100), ambient_brightness=(0,100), touch_speed=(50, 200), music_speed=(50, 200),
              touch_range=(20, 180), mouse_range=(20, 180), music_range=(0, 100), music_sensitivity=(0, 100))
LIMITS.update(mouse_speed=(50,200), mouse_brightness=(0,100), touch_brightness=(0,100),
              music_brightness=(0,100))
CHOICES = dict(music_mode=('radial','spectrum'), mouse_shape=('linear','spot'),
               mouse_side=('right','left'), mouse_buttons=('both','left','right'),
               mouse_color_mode=('follow','custom'))
COLORS = ('core','edge','mouse_core','mouse_edge')
SWITCHES = ('warm_touch','mouse_clicks','mouse_strip')


def color(v):
    return isinstance(v, str) and re.fullmatch(r'#[0-9a-fA-F]{6}',v) is not None


def valid(key,v):
    if key in LIMITS:
        lo,hi=LIMITS[key]
        return type(v) is int and lo<=v<=hi
    if key in COLORS:
        return color(v)
    if key in SWITCHES:
        return isinstance(v,bool)
    if key in CHOICES:
        return v in CHOICES[key]
    if key=='gradient_stops' and isinstance(v,list) and 2<=len(v)<=8:
        prev=-1
        for stop in v:
            if not isinstance(stop,list) or len(stop)!=2:
                return False
            pos,hue=stop
            if type(pos) is not int or not prev<pos<=100 or not color(hue):
                return False
            prev=pos
        return True
    return False


def merge(values, patch):
    values.update(deepcopy(patch))
    stops=values['gradient_stops']
    if 'gradient_stops' not in patch:
        stops[0][1],stops[-1][1]=values['core'],values['edge']
    for s in stops:
        s[1]=s[1].upper()
    values['core'],values['edge']=stops[0][1],stops[-1][1]
    return values


def restore_snapshot(saved):
    values=deepcopy(DEFAULTS)
    if not isinstance(saved,dict):
        return values
    saved=dict(saved)
    if 'mouse_range' not in saved and valid('touch_range',saved.get('touch_range')):
        saved['mouse_range'] = saved['touch_range']
    if 'mouse_speed' not in saved and valid('touch_speed',saved.get('touch_speed')):
        saved['mouse_speed'] = saved['touch_speed']
    return merge(values,{k:v for k,v in saved.items() if valid(k,v)})


def read_settings():
    try:
        saved=json.loads(SETTINGS_FILE.read_text(encoding='utf-8'))
    except (ValueError,OSError):
        saved={}
    return restore_snapshot(saved)


def save_settings(changes):
    if not isinstance(changes,dict) or not all(valid(k,v) for k,v in changes.items()):
        raise ValueError('设置字段或数值无效')
    lock=Mutex('Settings')
    try:
        with lock.locked():
            values=merge(read_settings(),changes)
            SETTINGS_FILE.parent.mkdir(parents=True,exist_ok=True)
            with NamedTemporaryFile(dir=SETTINGS_FILE.parent,delete=False,mode='w',encoding='utf-8') as tmp:
                try:
                    json.dump(values,tmp)
                    tmp.close()
                    os.replace(tmp.name,SETTINGS_FILE)
                finally:
                    Path(tmp.name).unlink(missing_ok=True)
            return values
    finally:
        lock.close()


def gradient(values):
    stops=[(p, bytes.fromhex(c[1:])) for p,c in values['gradient_stops']]
    table=[]
    for i in range(256):
        pos=100*(1-i/255)
        j=next((k for k in range(1,len(stops)) if pos<=stops[k][0]), len(stops)-1)
        p,a=stops[j-1]; q,b=stops[j]
        t=max(0.,min(1.,(q-pos)/(q-p)))**2.2
        table.append(tuple((y+(x-y)*t)/255 for x,y in zip(a,b)))
    return table

def profiles(action='list', name=''):
    """Save named copies in one user-owned file. Names are never paths."""
    if action!='list' and (not isinstance(name,str) or not 1<=len(name.strip())<=48):
        raise ValueError('请输入 1 至 48 字的方案名称')
    name=name.strip()
    path=SETTINGS_FILE.with_name('profiles.json')
    lock=Mutex('Profiles')
    try:
        with lock.locked():
            try:
                data=json.loads(path.read_text(encoding='utf-8'))
            except FileNotFoundError:
                data={}
            if action=='list':
                return sorted(data)
            if action=='save':
                if name in data:
                    raise ValueError('名称已存在，请换一个名称')
                data[name]=read_settings()
            elif name not in data:
                raise ValueError('未找到这个方案')
            elif action=='apply':
                if not isinstance(data[name],dict) or not all(valid(k,v) for k,v in data[name].items()):
                    raise ValueError('方案中的设置无效')
                return save_settings(restore_snapshot(data[name]))
            elif action=='delete':
                del data[name]
            else:
                raise ValueError('未知操作')
            path.parent.mkdir(parents=True,exist_ok=True)
            with NamedTemporaryFile(dir=path.parent,delete=False,mode='w',encoding='utf-8') as out:
                try:
                    json.dump(data,out,ensure_ascii=False)
                    out.close()
                    os.replace(out.name,path)
                finally:
                    Path(out.name).unlink(missing_ok=True)
            return sorted(data)
    finally:
        lock.close()
