"""拓展功能中心: what each optional feature is, whether it is installed and switched on, and how features depend on
each other. No Qt widgets here; the page is extension_center.py. See docs/extensions/README.md.

Every feature is still shipped inside the program (its code updates with the program's one-click update):
- 安装 marks it installed, downloads what it needs (语音指令: the recognition model) and switches it on;
- 卸载 switches it off, deletes what was downloaded and marks it not installed (its settings stay);
- an update is shown when the program's next release lists the feature in its notes (release_updates).

Dependencies: needs=(ids…) means at least one of those features must be on for this one to work. With hard=True the
feature cannot work without one of them (对话模型 needs a way to talk to her); with hard=False the user may decline
(打字输入框 alone only shows a hint). Switching a feature on asks to switch on, and if needed install, one of its
needs; switching off a feature that another one relies on asks whether to switch that one off as well.
"""
import re
from . import voice_commands,pet_interface,chat_model
from .chat_input import options as typing_options

KEY='extensions'
CATALOG=(
    dict(id='voice',name='语音指令',version='1.0.0',page='voice_page',
         summary='说「爱弥斯，摸摸头」，她做对应的动作。本地离线识别，声音不上传。',
         size=f'需要下载约 {voice_commands.MODEL_BYTES/1048576:.0f} MB 识别模型',download=True,files=f'识别模型（约 {voice_commands.MODEL_BYTES/1048576:.0f} MB）',
         intro='extensions/intro/voice-commands.md',doc='extensions/voice-commands.md',demo=None,needs=(),hard=False),
    dict(id='chat_model',name='对话模型',version='1.0.0',page='chat_model_page',
         summary='填入你自己的 API Key，她用 DeepSeek、Gemini 等模型回复你打的字。',
         size='不需要下载',download=False,
         intro='extensions/intro/chat-model.md',doc='extensions/chat-model.md',demo=None,needs=('typing','voice'),hard=True,
         reason='对话模型需要一种对她说话的方式。'),
    dict(id='interface',name='外部程序接口',version='1.0.0',page='interface_page',
         summary='本机 WebSocket / HTTP 接口，让你自己的程序控制她说话、显示字幕和做动作。',
         size='不需要下载（包含示例程序）',download=False,
         intro='extensions/intro/external-interface.md',doc='extensions/external-interface.md',demo=None,needs=(),hard=False),
    dict(id='typing',name='打字输入框',version='1.0.0',page='typing_page',
         summary='桌宠下方的输入框，随她移动；把你打的字交给其他拓展功能处理。',
         size='不需要下载',download=False,
         intro='extensions/intro/chat-input.md',doc='extensions/chat-input.md',demo=None,needs=('chat_model','interface','voice'),hard=False,
         reason='打字输入框本身不处理消息，需要另一项功能来处理你打的字。'),
)
BY_ID={e['id']:e for e in CATALOG}
TITLES={e['name']:e['id'] for e in CATALOG}


def get(ext_id): return BY_ID[ext_id]


def enabled(settings,ext_id):
    if ext_id=='voice': return voice_commands.options(settings)['enabled']
    if ext_id=='chat_model': return chat_model.options(settings)['enabled']
    if ext_id=='interface': return pet_interface.options(settings)['enabled']
    if ext_id=='typing': return typing_options(settings)['enabled']
    raise KeyError(ext_id)


def record(settings,ext_id):
    saved=settings.get(KEY) if isinstance(settings,dict) else None
    item=saved.get(ext_id) if isinstance(saved,dict) else None
    return item if isinstance(item,dict) else {}


def installed(settings,ext_id):
    """Installed in the center; a feature switched on by an older build counts as installed."""
    item=record(settings,ext_id)
    if isinstance(item.get('installed'),bool): return item['installed']
    return enabled(settings,ext_id)


def set_installed(settings,ext_id,value):
    saved=settings.get(KEY) if isinstance(settings.get(KEY),dict) else {}
    saved=dict(saved); item=dict(saved.get(ext_id) or {})
    item['installed']=bool(value)
    if value: item['version']=get(ext_id)['version']
    saved[ext_id]=item; settings[KEY]=saved


def satisfied(ext_id,on):
    """Whether a feature's needs are met when the features in `on` are switched on."""
    needs=get(ext_id)['needs']
    return not needs or any(n in on for n in needs)


def switched_on(settings): return {e['id'] for e in CATALOG if enabled(settings,e['id'])}


def dependents(settings,ext_id):
    """Features that are on and would lose the last of their needs if ext_id were switched off (hard needs only)."""
    on=switched_on(settings); after=on-{ext_id}
    return [e['id'] for e in CATALOG if e['id'] in after and e['hard'] and e['needs'] and ext_id in e['needs'] and not satisfied(e['id'],after)]


def choices(settings,ext_id):
    """The features the user may switch on with ext_id, best first: ones already installed and without a download
    come first, in the catalog's order of needs. Empty when its needs are already met."""
    on=switched_on(settings)|{ext_id}
    if satisfied(ext_id,on): return []
    needs=list(get(ext_id)['needs'])
    return sorted(needs,key=lambda n:(get(n)['download'] and not installed(settings,n),needs.index(n)))


# Updates announced in the release notes of the next program version. The maintainer writes a section such as
#   ## 拓展功能更新
#   - 对话模型 1.1.0：支持把回复交给外部程序配音
RELEASE_LINE=re.compile(r'^\s*[-*]\s*(\S+)\s+v?(\d+\.\d+\.\d+)\s*[:：]?\s*(.*)$')


def version_tuple(text):
    try: return tuple(int(x) for x in str(text).removeprefix('v').split('.'))
    except ValueError: return (0,)


def release_updates(notes):
    """{ext_id: (version, text)} for features whose listed version is newer than the one in this program."""
    result={}; inside=False
    for line in str(notes or '').splitlines():
        if re.match(r'^\s*#{1,6}\s*',line): inside='拓展功能' in line; continue
        if not inside: continue
        match=RELEASE_LINE.match(line)
        if not match or match.group(1) not in TITLES: continue
        ext_id=TITLES[match.group(1)]
        if version_tuple(match.group(2))>version_tuple(get(ext_id)['version']): result[ext_id]=(match.group(2),match.group(3).strip())
    return result
