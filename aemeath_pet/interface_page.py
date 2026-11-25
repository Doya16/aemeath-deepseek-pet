"""设置 → 外部程序接口: one switch (off by default), the folder, and what came through the trigger lately."""
from PySide6.QtCore import Qt,QTimer,QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QLabel,QCheckBox,QPushButton,QHBoxLayout,QWidget
from . import pet_interface


class InterfacePage:
    def __init__(self,prefs,page):
        self.prefs=prefs; self.pet=pet=prefs.pet; self.loading=True
        page.section('外部程序接口')
        intro=QLabel('给想用自己的程序和她对话的人：接 AI 聊天、用 GPT-SoVITS 之类的声音回答，都在你自己的程序里做，桌宠不往外发任何东西。'
                     '打开后，你在打字输入框里打的话（下面单独开启）会带上时间记进 said.jsonl；你的程序往 trigger 文件夹里放一发“弹药”'
                     '（一个音频、一个动作、一段字幕，或者只是一段文字），她就照着说、照着做。只开这一项时，打的字不会触发语音指令的指令表。')
        intro.setWordWrap(True); page.addRow(intro)
        self.enabled=QCheckBox('开启外部程序接口'); self.enabled.toggled.connect(self.save); page.addRow(self.enabled)
        row=QWidget(); line=QHBoxLayout(row); line.setContentsMargins(0,0,0,0)
        folder=QLabel(str(pet_interface.FOLDER)); folder.setWordWrap(True); folder.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse); line.addWidget(folder,1)
        open_folder=QPushButton('打开接口文件夹'); open_folder.setMaximumWidth(260); open_folder.clicked.connect(self.open_folder); line.addWidget(open_folder)
        page.addRow('接口文件夹',row)
        files=QLabel('said.jsonl：你对她说的话，一行一条，带编号和时间。\n'
                     'trigger\\：放弹药的地方。先写成 名字.json.tmp 再改名成 名字.json，按文件名顺序一发一发处理，她正在说话时会等她说完。\n'
                     'trigger-log.jsonl：每发弹药的结果；有问题的弹药改名成 .bad 留着，原因写在这里。\n'
                     '完整格式和例子见桌宠文件夹里的 docs\\INTERFACES.md，tools\\examples\\echo_bridge.py 是一个能直接跑的复读机例子。')
        files.setWordWrap(True); page.addRow(files)
        self.status=QLabel(); self.status.setObjectName('settingsLabel'); self.status.setWordWrap(True); page.addRow('最近',self.status)
        self.timer=QTimer(self.status); self.timer.setInterval(1000); self.timer.timeout.connect(self.show_status); self.timer.start()
        page.section('打字输入框')
        typing_note=QLabel('在她脚下打开一个输入框（右键「和爱弥斯说句话…」）。打的字交给哪里看另外两个开关：开着外部程序接口，就记进 said.jsonl 交给你的程序；'
                           '开着语音指令，就像说出来一样匹配指令表。两个都开着时两样都做。')
        typing_note.setWordWrap(True); page.addRow(typing_note)
        self.typing=QCheckBox('开启打字输入框'); self.typing.toggled.connect(self.save_typing); page.addRow(self.typing)
        self.try_it=QPushButton('打开输入框'); self.try_it.setMaximumWidth(260); self.try_it.clicked.connect(pet.open_chat); page.addRow(self.try_it)
        self.loading=False; self.refresh()

    def refresh(self):
        self.loading=True; self.enabled.setChecked(self.pet.interface_on()); self.typing.setChecked(self.pet.typing_on()); self.loading=False
        self.try_it.setEnabled(self.pet.typing_on()); self.show_status()

    def save(self,value):
        if self.loading: return
        ok=self.pet.set_interface(value); self.prefs.status.setText('已自动保存' if ok else '保存失败，请检查文件夹是否可写。'); self.show_status()

    def save_typing(self,value):
        if self.loading: return
        ok=self.pet.set_typing(value); self.try_it.setEnabled(bool(value)); self.prefs.status.setText('已自动保存' if ok else '保存失败，请检查文件夹是否可写。')

    def open_folder(self):
        (pet_interface.FOLDER/'trigger').mkdir(parents=True,exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(pet_interface.FOLDER)))

    def show_status(self):
        if not self.pet.interface_on(): self.status.setText('没有开启。'); return
        waiting=len(pet_interface.pending(pet_interface.FOLDER/'trigger'))
        self.status.setText((self.pet.round_status or '还没有收到弹药。')+(f'\n排队中：{waiting} 发' if waiting else ''))
