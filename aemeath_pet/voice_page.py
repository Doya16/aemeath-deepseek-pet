"""设置 → 语音与对话: voice commands on/off, the recognizer's state, the model download and the command table."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QLabel,QCheckBox,QPushButton,QLineEdit,QTableWidget,QTableWidgetItem,QComboBox,QHBoxLayout,
                               QWidget,QDoubleSpinBox,QHeaderView,QAbstractItemView)
from . import voice_commands
from .binding_editor import TRIGGERS

ACTIONS=[(TRIGGERS[s][0],s) for s in voice_commands.STATES]
MIC_HINT='请在 Windows 设置 → 隐私和安全性 → 麦克风 里允许桌面应用使用麦克风，并检查默认录音设备。'
STATUS={
    'off':'语音指令没有开启。',
    'starting':'正在启动语音监听…',
    'loading-model':'正在加载识别模型，第一次需要几秒…',
    'listening':'正在听。对着麦克风说「爱弥斯，摸摸头」试试。',
    'restarting':'语音监听意外退出，正在重新启动…',
}
HEARD={'command':'→ {label}','no-wake-word':'（没有叫她的名字）','wake-word-only':'（叫了名字，等你说指令）','no-command':'（不是指令表里的说法）','cooldown':'（离上一条指令太近）'}


class VoicePage:
    def __init__(self,prefs,page):
        self.prefs=prefs; self.pet=pet=prefs.pet; self.loading=True
        page.section('语音指令')
        intro=QLabel('对着麦克风说「爱弥斯，摸摸头」，她会用自己的动作、台词和字幕回应。识别全部在这台电脑上完成：不联网，不发给任何模型，也不进入 DeepSeek 对话；不是指令的话不会写进任何文件。')
        intro.setWordWrap(True); page.addRow(intro)
        self.enabled=QCheckBox('开启语音指令（开启后麦克风保持打开）'); self.enabled.toggled.connect(lambda v:self.save(enabled=v)); page.addRow(self.enabled)
        self.status=QLabel(); self.status.setObjectName('settingsLabel'); self.status.setWordWrap(True); page.addRow('现在',self.status)
        row=QWidget(); line=QHBoxLayout(row); line.setContentsMargins(0,0,0,0)
        self.model=QLabel(); self.model.setWordWrap(True); line.addWidget(self.model,1)
        self.download=QPushButton('下载识别模型'); self.download.setMaximumWidth(260); self.download.clicked.connect(self.toggle_download); line.addWidget(self.download)
        page.addRow('识别模型',row)
        note=QLabel('识别模型是 FunAudioLLM 的 SenseVoice（k2-fsa/sherpa-onnx 转换版，约 230 MB），点按钮才会下载：先走 hf-mirror 镜像，不行再走 Hugging Face，下载后逐个校验。用过 DeepSeek Harness 语音输入的，会直接用那里已有的模型。识别引擎借用 DeepSeek Harness 自带的，不用另外安装；Harness 不需要开着。')
        note.setWordWrap(True); page.addRow(note)

        page.section('名字与指令')
        self.wake=QLineEdit(); self.wake.setPlaceholderText('爱弥斯、小爱'); self.wake.editingFinished.connect(self.save_wake); page.addRow('怎么叫她',self.wake)
        wake_note=QLabel('用顿号或逗号隔开。识别常把名字写成同音字（爱米斯、艾迷斯……），这些都能认出来，也可以自己加。'); wake_note.setWordWrap(True); page.addRow(wake_note)
        self.require=QCheckBox('必须先叫她的名字（推荐，避免平时说话误触发）'); self.require.toggled.connect(lambda v:self.save(require_wake_word=v)); page.addRow(self.require)
        self.table=QTableWidget(0,2); self.table.setHorizontalHeaderLabels(['说法（用顿号或逗号隔开）','她的动作'])
        self.table.horizontalHeader().setSectionResizeMode(0,QHeaderView.ResizeMode.Stretch); self.table.horizontalHeader().setSectionResizeMode(1,QHeaderView.ResizeMode.ResizeToContents)
        self.table.verticalHeader().setVisible(False); self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setMinimumHeight(360); self.table.itemChanged.connect(lambda _:self.save_table()); page.addRow(self.table)
        buttons=QWidget(); line=QHBoxLayout(buttons); line.setContentsMargins(0,0,0,0)
        for text,slot in (('添加一条',self.add_row),('删除选中的',self.remove_rows),('恢复默认指令表',self.reset_table)):
            button=QPushButton(text); button.clicked.connect(slot); line.addWidget(button)
        line.addStretch(1); page.addRow(buttons)
        table_note=QLabel('说法里的字和听到的话逐字比；四个字以上的说法允许听错一个字，语音还能认同音字（磨磨→摸摸）。「拖动中」和「鼠标停留」也能用，播一小会儿就自己回来。改完立即生效。')
        table_note.setWordWrap(True); page.addRow(table_note)

        page.section('识别细节')
        self.numbers={}
        for key,label,low,high,step,suffix,tip in (
            ('vad_threshold','听声音的门槛',.2,.9,.05,'','环境吵、经常被别的声音触发就调高（0.5–0.8）；说话常常没反应就调低。'),
            ('min_silence','停顿多久算说完',.1,1.5,.05,' 秒','调小反应更快，但容易把一句话切成两段。'),
            ('cooldown','两条指令最短间隔',0,30,.5,' 秒','避免一句话被认成连续两次。')):
            spin=QDoubleSpinBox(); spin.setRange(low,high); spin.setSingleStep(step); spin.setDecimals(2); spin.setSuffix(suffix); spin.setKeyboardTracking(False)
            spin.setToolTip(tip); spin.valueChanged.connect(lambda v,key=key:self.save(**{key:v})); self.numbers[key]=spin; page.addRow(label,spin)

        page.section('打字说话')
        typing=QLabel('右键桌宠选「和爱弥斯说句话…」会在她脚下打开输入框。输入指令表里的说法（不用叫名字），按回车发送；她还不会的话会告诉你。')
        typing.setWordWrap(True); page.addRow(typing)
        open_chat=QPushButton('打开输入框'); open_chat.clicked.connect(pet.open_chat); page.addRow(open_chat)

        pet.voice_listener.status.connect(lambda *_:self.show_status()); pet.voice_listener.heard.connect(lambda *_:self.show_status())
        # The download reports from its own thread: queue onto the settings window's thread.
        pet.model_download.progress.connect(self.model.setText,Qt.ConnectionType.QueuedConnection)
        pet.model_download.finished.connect(self.download_finished,Qt.ConnectionType.QueuedConnection)
        self.loading=False; self.refresh()

    # Showing.
    def refresh(self):
        self.loading=True; o=self.pet.voice_options()
        self.enabled.setChecked(o['enabled']); self.require.setChecked(o['require_wake_word']); self.wake.setText('、'.join(o['wake_words']))
        for key,spin in self.numbers.items(): spin.setValue(o[key])
        self.fill_table(o['commands']); self.loading=False; self.show_model(); self.show_status()

    def fill_table(self,commands):
        self.table.blockSignals(True); self.table.setRowCount(0)
        for command in commands: self.append(command)
        self.table.blockSignals(False)

    def append(self,command):
        row=self.table.rowCount(); self.table.insertRow(row)
        self.table.setItem(row,0,QTableWidgetItem('、'.join(command['phrases'])))
        combo=QComboBox()
        for label,state in ACTIONS: combo.addItem(label,state)
        combo.setCurrentIndex(max(0,combo.findData(command['state']))); combo.currentIndexChanged.connect(lambda _:self.save_table())
        self.table.setCellWidget(row,1,combo)

    def show_model(self):
        if self.pet.model_download.running: self.download.setText('取消下载'); return
        folder=voice_commands.model_dir()
        if folder is None: self.model.setText(f'还没有下载（约 {voice_commands.MODEL_BYTES/1048576:.0f} MB）。'); self.download.setText('下载识别模型'); self.download.setVisible(True)
        else:
            self.model.setText('已就绪'+('（用的是 DeepSeek Harness 语音输入的模型）。' if folder==voice_commands.HARNESS_MODEL else '。'))
            self.download.setVisible(False)

    def show_status(self):
        listener=self.pet.voice_listener; state=listener.state
        if not self.pet.voice_options()['enabled']: text=STATUS['off']
        elif state in STATUS: text=STATUS[state]
        else: text=listener.error or state
        if state=='mic-error': text+='\n'+MIC_HINT
        heard=self.pet.voice_heard
        if state=='listening' and heard.get('text'):
            text+=f"\n最近听到：「{heard['text']}」"+HEARD.get(heard.get('match',''),'').format(label=heard.get('label',''))
        self.status.setText(text)

    # Saving.
    def save(self,**changes):
        if self.loading: return
        ok=self.pet.set_voice_options(**changes); self.prefs.status.setText('已自动保存' if ok else '保存失败，请检查文件夹是否可写。'); self.show_status()

    def save_wake(self):
        words=voice_commands.split_phrases(self.wake.text())
        if words: self.save(wake_words=words)
        else: self.wake.setText('、'.join(self.pet.voice_options()['wake_words']))

    def rows(self):
        result=[]
        for row in range(self.table.rowCount()):
            item=self.table.item(row,0); combo=self.table.cellWidget(row,1)
            phrases=voice_commands.split_phrases(item.text() if item else '')
            if phrases and combo is not None: result.append(dict(phrases=phrases,state=combo.currentData()))
        return result

    def save_table(self):
        if not self.loading: self.save(commands=self.rows())

    def add_row(self):
        self.table.blockSignals(True); self.append(dict(phrases=[],state='pet')); self.table.blockSignals(False)
        self.table.setCurrentCell(self.table.rowCount()-1,0); self.table.editItem(self.table.item(self.table.rowCount()-1,0))

    def remove_rows(self):
        for row in sorted({i.row() for i in self.table.selectedIndexes()},reverse=True): self.table.removeRow(row)
        self.save_table()

    def reset_table(self):
        self.fill_table(voice_commands.DEFAULT_COMMANDS); self.save_table()

    # The model.
    def toggle_download(self):
        download=self.pet.model_download
        if download.running: download.cancel(); self.model.setText('正在取消…'); return
        if download.start(): self.download.setText('取消下载'); self.model.setText('开始下载…')

    def download_finished(self,ok,text):
        self.show_model(); self.model.setText(text if not ok else self.model.text())
        if ok: self.pet.apply_voice_commands()
