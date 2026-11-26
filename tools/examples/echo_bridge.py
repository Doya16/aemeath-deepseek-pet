"""外部程序接口的最小示例（规范见 docs/extensions/external-interface.md）：把用户发来的消息原样回显。

  python tools/examples/echo_bridge.py [<桌宠文件夹>]

监视 interface/messages.jsonl，对每条 command 为空（指令表没有处理）的新消息，向 interface/requests/ 提交一个请求，
内容为“你说的是：<原文>”，reply_to 填该消息的 id。把 answer() 换成自己的逻辑即可接入聊天模型和语音合成
（例如 GPT-SoVITS）：返回 {"audio": 音频路径, "action": 动作名, "subtitle": 回复文本}。只使用 Python 标准库。
"""
import json,pathlib,sys,time,uuid

# 消息中出现这些词时选择对应的动作（动作名见文档第 8 节）。
ACTIONS={'累':'feed','困':'idle','开心':'pet','晚安':'unknown'}


def answer(message):
    """message：messages.jsonl 中的一条记录。返回一个请求（dict），返回 None 表示不回复。"""
    text=message['text']
    action=next((a for word,a in ACTIONS.items() if word in text),'')
    return {'version':1,'reply_to':message['id'],'text':f'你说的是：{text}','action':action}


def submit(requests,request):
    """原子写入：先写 .tmp 文件，写完再重命名，桌宠不会读到不完整的文件。返回请求文件路径。"""
    requests.mkdir(parents=True,exist_ok=True)
    name=f'{time.time_ns()}-{uuid.uuid4().hex[:6]}.json'; temp=requests/(name+'.tmp')
    temp.write_text(json.dumps(request,ensure_ascii=False),'utf-8'); temp.replace(requests/name)
    return requests/name


def new_messages(path,seen):
    """尚未处理的记录。文件被轮转后会从头读取新文件，已处理的 id 保存在 seen 中。"""
    if not path.is_file(): return []
    result=[]
    for raw in path.read_text('utf-8').splitlines():
        try: message=json.loads(raw)
        except ValueError: continue
        if message.get('id') not in seen: seen.add(message.get('id')); result.append(message)
    return result


def main(root):
    folder=pathlib.Path(root)/'interface'; messages=folder/'messages.jsonl'; seen=set()
    new_messages(messages,seen)  # 启动前已有的消息不回复
    print(f'正在监视 {messages}（Ctrl+C 结束）')
    while True:
        for message in new_messages(messages,seen):
            if message.get('command'): continue  # 指令表已经处理
            request=answer(message)
            if request: print('已提交请求：',submit(folder/'requests',request).name,request)
        time.sleep(.3)


if __name__=='__main__':
    main(sys.argv[1] if len(sys.argv)>1 else pathlib.Path(__file__).resolve().parents[2])
