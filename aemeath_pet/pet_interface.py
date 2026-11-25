"""外部程序接口: two plain files in <桌宠文件夹>/interface, so the user's own programs can talk with her. docs/INTERFACES.md.

记录 interface/said.jsonl — one JSON object per line (UTF-8), appended for every line typed into her input box and every
  spoken line that starts with her name:
  {"version":1,"id":"…","time":"2026-11-25T20:30:00+08:00","source":"typed"|"voice","text":"…","command":"<action>"|""}
  command: the action her command table already played for it ("" = not a command; that is the line to answer).
  Over 1 MB it moves to said.1.jsonl (replacing an older one) and a new said.jsonl starts.

扳机 interface/trigger/ — a program loads a round (弹药) by writing <name>.json there (write <name>.json.tmp, then rename),
  or <name>.txt for plain text. Rounds are fired one at a time in file-name order, never over a line she is still saying:
  {"version":1,"audio":"D:/x.wav","action":"feed","subtitle":"…"}  or  {"text":"…"}  (every field optional, at least one)
  A fired round is deleted; a rejected one is renamed <name>.bad. Each one gets a line in interface/trigger-log.jsonl.

Both only work while 设置 → 外部程序接口 is on (settings.json 'external_interface', off by default). It is independent of
语音指令: with only the interface on, typed lines are written down and never matched against the command table.
The pet sends nothing anywhere.
"""
import datetime,json,os,pathlib,uuid
from .paths import ROOT

VERSION=1
FOLDER=ROOT/'interface'
SAID_LIMIT=1024*1024
AUDIO_TYPES={'.wav','.mp3','.ogg','.flac','.m4a','.aac'}
MAX_TEXT=1000


def _item(settings):
    item=settings.get('external_interface') if isinstance(settings,dict) else None
    return item if isinstance(item,dict) else {}


def enabled(settings): return _item(settings).get('enabled') is True


def typing_enabled(settings):
    """The typing bar (右键「和爱弥斯说句话…」) has its own switch, off by default."""
    return _item(settings).get('typing') is True


def now():
    return datetime.datetime.now().astimezone().isoformat(timespec='seconds')


def append_line(path,record,limit=None):
    path=pathlib.Path(path); path.parent.mkdir(parents=True,exist_ok=True)
    if limit and path.is_file() and path.stat().st_size>limit: os.replace(path,path.with_name(path.stem+'.1'+path.suffix))
    with open(path,'a',encoding='utf-8',newline='\n') as f: f.write(json.dumps(record,ensure_ascii=False)+'\n')


def record_said(folder,source,text,command=''):
    """Append what the user said to her; returns the record."""
    record=dict(version=VERSION,id=uuid.uuid4().hex,time=now(),source=source,text=str(text)[:MAX_TEXT],command=command or '')
    append_line(pathlib.Path(folder)/'said.jsonl',record,SAID_LIMIT); return record


def load_round(path,folder,states):
    """A round from <name>.json or <name>.txt: dict(audio,action,subtitle,text). Raises ValueError with the reason."""
    path=pathlib.Path(path)
    raw=path.read_bytes()
    if len(raw)>64*1024: raise ValueError('文件超过 64 KB')
    text=raw.decode('utf-8-sig')
    if path.suffix.lower()=='.txt':
        data=dict(text=text)
    else:
        try: data=json.loads(text)
        except ValueError as error: raise ValueError(f'不是有效的 JSON（{error}）')
        if not isinstance(data,dict): raise ValueError('JSON 必须是一个对象 {…}')
    def string(key):
        value=data.get(key,'')
        if not isinstance(value,str): raise ValueError(f'{key} 必须是字符串')
        return value.strip()
    shot=dict(audio=string('audio'),action=string('action'),subtitle=string('subtitle')[:MAX_TEXT],text=string('text')[:MAX_TEXT])
    if shot['action'] and shot['action'] not in states: raise ValueError(f"不认识的动作 {shot['action']}")
    if shot['audio']:
        audio=pathlib.Path(shot['audio'])
        if not audio.is_absolute(): audio=pathlib.Path(folder)/audio
        if audio.suffix.lower() not in AUDIO_TYPES: raise ValueError('音频只支持 '+'/'.join(sorted(t[1:] for t in AUDIO_TYPES)))
        if not audio.is_file(): raise ValueError(f'找不到音频文件 {audio}')
        shot['audio']=str(audio.resolve())
    if not any(shot.values()): raise ValueError('弹药是空的：audio、action、subtitle、text 至少要有一个')
    return shot


def pending(trigger):
    """Rounds waiting in the trigger folder, in file-name order."""
    trigger=pathlib.Path(trigger)
    if not trigger.is_dir(): return []
    return sorted((p for p in trigger.iterdir() if p.is_file() and p.suffix.lower() in ('.json','.txt')),key=lambda p:p.name)


def log_round(folder,name,result,reason=''):
    append_line(pathlib.Path(folder)/'trigger-log.jsonl',dict(version=VERSION,time=now(),file=name,result=result,reason=reason),SAID_LIMIT)


def reject(path,folder,reason):
    path=pathlib.Path(path); target=path.with_name(path.name+'.bad')
    try: os.replace(path,target)
    except OSError: pass
    log_round(folder,path.name,'rejected',reason)
