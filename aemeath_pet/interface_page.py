"""设置 → 拓展功能 → 外部程序接口：启用开关、接口目录、文件说明和最近的处理结果。规范见 docs/extensions/external-interface.md。"""
from PySide6.QtCore import Qt,QTimer,QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QLabel,QCheckBox,QPushButton,QHBoxLayout,QWidget
from . import pet_interface
from .paths import ROOT

DOC='extensions/external-interface.md'


class InterfacePage:
    def __init__(self,prefs,page):
        self.prefs=prefs; self.pet=pet=prefs.pet; self.loading=True
        page.section('外部程序接口')
        intro=QLabel('通过本地文件与外部程序交换数据（基于文件的进程间通信）。外部程序（例如接入大语言模型或 GPT-SoVITS 的脚本）'
                     '读取用户发给桌宠的消息，再向桌宠提交请求，让她播放音频、执行动作或显示文本。'
                     '桌宠只读写下面的接口目录，不发起网络请求，也不保存任何密钥；使用哪个模型、人设和语音合成方式，由外部程序决定。')
        intro.setWordWrap(True); page.addRow(intro)
        self.enabled=QCheckBox('启用外部程序接口'); self.enabled.toggled.connect(self.save); page.addRow(self.enabled)
        row=QWidget(); line=QHBoxLayout(row); line.setContentsMargins(0,0,0,0)
        folder=QLabel(str(pet_interface.FOLDER)); folder.setWordWrap(True); folder.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse); line.addWidget(folder,1)
        open_folder=QPushButton('打开接口目录'); open_folder.setMaximumWidth(260); open_folder.clicked.connect(self.open_folder); line.addWidget(open_folder)
        page.addRow('接口目录',row)
        files=QLabel(f'{pet_interface.MESSAGES}：消息日志（桌宠写入，外部程序读取）。每条消息一行 JSON，包含编号 id、时间、来源和文本。\n'
                     f'{pet_interface.REQUESTS}\\：请求队列（外部程序写入，桌宠读取）。每个 .json 或 .txt 文件是一个请求，可以包含音频、动作、字幕或文本；'
                     '桌宠按文件名顺序逐个处理，处理完删除。写入时先用 .tmp 扩展名，写完再重命名。\n'
                     f'{pet_interface.RESULTS}：处理结果（桌宠写入）。每个请求一行；校验失败的请求加上 .rejected 后缀保留，失败原因记录在这里。')
        files.setWordWrap(True); page.addRow(files)
        doc=QPushButton('查看接口文档'); doc.clicked.connect(lambda:pet.show_doc(DOC)); page.addRow(doc)
        example=QPushButton('打开示例程序所在文件夹'); example.clicked.connect(self.open_examples); page.addRow(example)
        example_note=QLabel('示例程序 tools\\examples\\echo_bridge.py（Python 3，只用标准库）读取新消息，并为每条消息提交一个回显请求，'
                            '可以用来确认接口已经连通，再替换成自己的处理逻辑。')
        example_note.setWordWrap(True); page.addRow(example_note)

        page.section('运行状态')
        self.status=QLabel(); self.status.setObjectName('settingsLabel'); self.status.setWordWrap(True); page.addRow('最近处理',self.status)
        self.timer=QTimer(self.status); self.timer.setInterval(1000); self.timer.timeout.connect(self.show_status); self.timer.start()
        note=QLabel('本功能与「语音指令」相互独立：只启用本项时，消息只写入消息日志，不与指令表匹配；两项都启用时，指令表能匹配的消息由桌宠直接执行，'
                    '并在日志的 command 字段中注明。在桌宠上输入文字需要另外启用「打字输入框」。')
        note.setWordWrap(True); page.addRow(note)
        self.loading=False; self.refresh()

    def refresh(self):
        self.loading=True; self.enabled.setChecked(self.pet.interface_on()); self.loading=False; self.show_status()

    def save(self,value):
        if self.loading: return
        ok=self.pet.set_interface(value); self.prefs.status.setText('已自动保存' if ok else '保存失败，请检查文件夹是否可写。'); self.show_status()

    def open_folder(self):
        (pet_interface.FOLDER/pet_interface.REQUESTS).mkdir(parents=True,exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(pet_interface.FOLDER)))

    def open_examples(self):
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(ROOT/'tools'/'examples')))

    def show_status(self):
        if not self.pet.interface_on(): self.status.setText('未启用。'); return
        waiting=len(pet_interface.pending(pet_interface.FOLDER/pet_interface.REQUESTS))
        self.status.setText((self.pet.interface_status or '尚未收到请求。')+(f'\n队列中还有 {waiting} 个请求。' if waiting else ''))
