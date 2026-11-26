"""外部程序接口：桌宠与外部程序之间基于文件的进程间通信。完整规范见 docs/extensions/external-interface.md。

目录 <桌宠文件夹>/interface/（UTF-8）：
  messages.jsonl  消息日志，桌宠写、外部程序读。每条用户消息（打字输入框发送的消息，以及启用语音指令时以唤醒词开头的语音）
                  追加一行 JSON：
                  {"version":1,"id":"…","time":"2026-11-25T20:30:00+08:00","source":"typed"|"voice","text":"…","command":"<动作>"|""}
                  command 非空表示语音指令的指令表已处理该消息；为空表示需要外部程序回复。
                  文件超过 1 MB 时重命名为 messages.1.jsonl（覆盖旧文件），再新建 messages.jsonl。
  requests/       请求队列，外部程序写、桌宠读。每个 <名称>.json 或 <名称>.txt 是一个请求。外部程序先写 <名称>.json.tmp，
                  写完后重命名，保证桌宠不会读到不完整的文件。桌宠按文件名升序逐个处理，她正在播放台词时等待播放结束：
                  {"version":1,"reply_to":"<消息 id>","audio":"D:/x.wav","action":"feed","subtitle":"…","text":"…"}
                  所有字段均可省略，但 audio、action、subtitle、text 至少提供一个。处理后删除；校验失败的请求在原文件名后
                  加 .rejected（例如 001.json.rejected）。
  results.jsonl   处理结果，桌宠写：{"version":1,"time":"…","file":"…","status":"accepted"|"rejected","reason":"…","reply_to":"…"}

仅在 设置 → 拓展功能 → 外部程序接口 启用时工作（settings.json 'external_interface'，默认关闭），与语音指令相互独立：
只启用本项时，消息只写入日志，不与指令表匹配。桌宠不发起任何网络请求。
"""
import datetime,json,os,pathlib,uuid
from .paths import ROOT

VERSION=1
FOLDER=ROOT/'interface'
MESSAGES='messages.jsonl'
REQUESTS='requests'
RESULTS='results.jsonl'
LOG_LIMIT=1024*1024
REQUEST_LIMIT=64*1024
AUDIO_TYPES={'.wav','.mp3','.ogg','.flac','.m4a','.aac'}
MAX_TEXT=1000
MAX_ID=64


class RequestError(ValueError):
    """A request that failed validation; reply_to is kept when it could be read, so a waiting sender is released."""
    def __init__(self,reason,reply_to=''):
        super().__init__(reason); self.reply_to=reply_to


def enabled(settings):
    item=settings.get('external_interface') if isinstance(settings,dict) else None
    return isinstance(item,dict) and item.get('enabled') is True


def now():
    return datetime.datetime.now().astimezone().isoformat(timespec='seconds')


def append_line(path,record,limit=None):
    path=pathlib.Path(path); path.parent.mkdir(parents=True,exist_ok=True)
    if limit and path.is_file() and path.stat().st_size>limit: os.replace(path,path.with_name(path.stem+'.1'+path.suffix))
    with open(path,'a',encoding='utf-8',newline='\n') as f: f.write(json.dumps(record,ensure_ascii=False)+'\n')


def record_message(folder,source,text,command=''):
    """Append one user message to messages.jsonl; returns the record (its id is what a reply names in reply_to)."""
    record=dict(version=VERSION,id=uuid.uuid4().hex,time=now(),source=source,text=str(text)[:MAX_TEXT],command=command or '')
    append_line(pathlib.Path(folder)/MESSAGES,record,LOG_LIMIT); return record


def load_request(path,folder,states):
    """One request from <名称>.json or <名称>.txt: dict(reply_to,audio,action,subtitle,text). Raises RequestError."""
    path=pathlib.Path(path)
    raw=path.read_bytes()
    if len(raw)>REQUEST_LIMIT: raise RequestError(f'文件超过 {REQUEST_LIMIT//1024} KB')
    try: text=raw.decode('utf-8-sig')
    except UnicodeDecodeError: raise RequestError('文件不是 UTF-8 编码')
    if path.suffix.lower()=='.txt':
        data=dict(text=text)
    else:
        try: data=json.loads(text)
        except ValueError as error: raise RequestError(f'JSON 解析失败（{error}）')
        if not isinstance(data,dict): raise RequestError('顶层必须是 JSON 对象 {…}')
    reply_to=data.get('reply_to','')
    if not isinstance(reply_to,str) or len(reply_to)>MAX_ID: raise RequestError(f'reply_to 必须是不超过 {MAX_ID} 个字符的字符串')
    reply_to=reply_to.strip()
    def string(key):
        value=data.get(key,'')
        if not isinstance(value,str): raise RequestError(f'字段 {key} 必须是字符串',reply_to)
        return value.strip()
    request=dict(reply_to=reply_to,audio=string('audio'),action=string('action'),subtitle=string('subtitle')[:MAX_TEXT],text=string('text')[:MAX_TEXT])
    if request['action'] and request['action'] not in states: raise RequestError(f"未知的动作 {request['action']}",reply_to)
    if request['audio']:
        audio=pathlib.Path(request['audio'])
        if not audio.is_absolute(): audio=pathlib.Path(folder)/audio
        if audio.suffix.lower() not in AUDIO_TYPES: raise RequestError('音频格式只支持 '+'/'.join(sorted(t[1:] for t in AUDIO_TYPES)),reply_to)
        if not audio.is_file(): raise RequestError(f'音频文件不存在：{audio}',reply_to)
        request['audio']=str(audio.resolve())
    if not any(request[key] for key in ('audio','action','subtitle','text')):
        raise RequestError('请求为空：audio、action、subtitle、text 至少提供一个',reply_to)
    return request


def pending(requests):
    """Requests waiting in the queue, in ascending file-name order (.tmp and .rejected files are skipped)."""
    requests=pathlib.Path(requests)
    if not requests.is_dir(): return []
    return sorted((p for p in requests.iterdir() if p.is_file() and p.suffix.lower() in ('.json','.txt')),key=lambda p:p.name)


def log_result(folder,name,status,reason='',reply_to=''):
    record=dict(version=VERSION,time=now(),file=name,status=status,reason=reason,reply_to=reply_to)
    append_line(pathlib.Path(folder)/RESULTS,record,LOG_LIMIT)


def reject(path,folder,reason,reply_to=''):
    path=pathlib.Path(path); target=path.with_name(path.name+'.rejected')
    try: os.replace(path,target)
    except OSError: pass
    log_result(folder,path.name,'rejected',reason,reply_to)
