"""A small typing bar under the pet: type 「摸摸头」 and she reacts as if you had said it (voice_commands.match_typed)."""
from PySide6.QtCore import Qt,Signal
from PySide6.QtWidgets import QWidget,QHBoxLayout,QLineEdit,QPushButton,QFrame
from .appearance import font


class ChatInput(QWidget):
    submitted=Signal(str)

    def __init__(self,pet):
        super().__init__(None,Qt.WindowType.Tool|Qt.WindowType.FramelessWindowHint|Qt.WindowType.WindowStaysOnTopHint)
        self.pet=pet; self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground); self.setWindowTitle('和爱弥斯说句话')
        outer=QHBoxLayout(self); outer.setContentsMargins(6,6,6,6)
        self.panel=QFrame(); self.panel.setObjectName('chatPanel'); outer.addWidget(self.panel)
        row=QHBoxLayout(self.panel); row.setContentsMargins(14,6,8,6); row.setSpacing(6)
        self.dot=QFrame(); self.dot.setObjectName('chatDot'); self.dot.setFixedSize(8,8); row.addWidget(self.dot)
        self.edit=QLineEdit(); self.edit.setPlaceholderText('想和我说些什么？'); self.edit.setMaxLength(100)
        self.edit.returnPressed.connect(self.send); row.addWidget(self.edit,1)
        self.send_button=QPushButton('发送'); self.send_button.setObjectName('chatSend'); self.send_button.clicked.connect(self.send); row.addWidget(self.send_button)
        close=QPushButton('×'); close.setObjectName('chatClose'); close.setToolTip('收起输入框（Esc）'); close.clicked.connect(self.hide); row.addWidget(close)
        self.apply_style()

    def apply_style(self):
        o=self.pet.options; self.edit.setFont(font(o['bubble_font_family'],max(14,o['bubble_font_size']-2)))
        self.setStyleSheet('QFrame#chatPanel{background:#fbfcfe;border:1px solid #d3dceb;border-radius:20px;}'
                           'QFrame#chatDot{background:#3fbf7f;border-radius:4px;}'
                           'QLineEdit{border:0;background:transparent;color:#304966;padding:4px;}'
                           'QPushButton{border:0;background:transparent;color:#6b7c93;padding:4px 8px;font-size:15px;}'
                           'QPushButton:hover{color:#2f6db5;} QPushButton#chatSend{color:#2f6db5;font-weight:600;}')

    def send(self):
        text=self.edit.text().strip()
        if text: self.edit.clear(); self.submitted.emit(text)

    def keyPressEvent(self,event):
        if event.key()==Qt.Key.Key_Escape: self.hide(); return
        super().keyPressEvent(event)

    def open(self):
        self.apply_style(); self.place(); self.show(); self.raise_(); self.activateWindow(); self.edit.setFocus()

    def place(self):
        p=self.pet; r=p.pet_rect; s=p.scale_factor
        width=max(300,round(r.width()*s*1.5)); self.resize(width,self.sizeHint().height())
        x=round(p.x()+r.center().x()*s-width/2); y=round(p.y()+r.bottom()*s+4)
        screen=(p.screen() or self.screen()).availableGeometry()
        x=max(screen.left(),min(x,screen.right()-width+1))
        if y+self.height()>screen.bottom(): y=round(p.y()+r.top()*s-self.height()-4)
        self.move(x,max(screen.top(),y))
