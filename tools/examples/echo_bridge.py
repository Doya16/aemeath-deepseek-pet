"""The smallest program behind the pet's 外部程序接口 (docs/INTERFACES.md): it answers what you say to her by repeating it.

  python tools/examples/echo_bridge.py [<桌宠文件夹>]

It reads interface/said.jsonl, and for every line her command table did not answer, it loads a round into
interface/trigger/. Replace answer() with your own chat API and speech synthesis (e.g. GPT-SoVITS): return the audio
file, the action and the subtitle, and she says it.
"""
import json,pathlib,sys,time,uuid

ACTIONS={'累':'feed','困':'idle','开心':'pet','晚安':'unknown'}


def answer(line):
    """line: one record from said.jsonl. Returns a round (dict) or None. Put your chat API and voice here."""
    text=line['text']
    action=next((a for word,a in ACTIONS.items() if word in text),'')
    return {'version':1,'text':f'你说的是：{text}','action':action}


def fire(trigger,shot):
    """Write the round under a temporary name, then rename it: the pet never sees half a file."""
    trigger.mkdir(parents=True,exist_ok=True)
    name=f'{time.time_ns()}-{uuid.uuid4().hex[:6]}.json'; temp=trigger/(name+'.tmp')
    temp.write_text(json.dumps(shot,ensure_ascii=False),'utf-8'); temp.replace(trigger/name)
    return trigger/name


def new_lines(path,seen):
    """Records not handled yet; a file that shrank was replaced, so it is read from the start."""
    if not path.is_file(): return []
    result=[]
    for raw in path.read_text('utf-8').splitlines():
        try: line=json.loads(raw)
        except ValueError: continue
        if line.get('id') not in seen: seen.add(line.get('id')); result.append(line)
    return result


def main(root):
    folder=pathlib.Path(root)/'interface'; said=folder/'said.jsonl'; seen=set()
    new_lines(said,seen)  # what was said before this program started is not answered
    print(f'正在看 {said}（Ctrl+C 结束）')
    while True:
        for line in new_lines(said,seen):
            if line.get('command'): continue  # her command table already answered it
            shot=answer(line)
            if shot: print('开火：',fire(folder/'trigger',shot).name,shot)
        time.sleep(.3)


if __name__=='__main__':
    main(sys.argv[1] if len(sys.argv)>1 else pathlib.Path(__file__).resolve().parents[2])
