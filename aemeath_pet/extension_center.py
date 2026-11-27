"""设置 → 拓展功能: the list of optional features on the left; for the selected one, its version, state and buttons
(安装 / 启用 / 更新 / 卸载) and four tabs: 介绍, 演示, 设置 (the feature's own settings page) and 开发文档.
Rules for installing, dependencies and updates: extensions.py and docs/extensions/README.md."""
import shutil
from PySide6.QtCore import Qt,QUrl
from PySide6.QtGui import QDesktopServices,QTextDocument
from PySide6.QtWidgets import (QWidget,QHBoxLayout,QVBoxLayout,QListWidget,QListWidgetItem,QLabel,QPushButton,QCheckBox,QTabWidget,
                               QStackedWidget,QTextBrowser,QMessageBox)
from . import extensions,voice_commands
from .appearance import font
from .paths import ROOT

DOCS=ROOT/'docs'
LIST_WIDTH=150
BADGES={'none':('未安装','#eef1f5','#5b6b80'),'downloading':('下载中','#e8f1fb','#185fa5'),'off':('已安装 · 未启用','#eef1f5','#5b6b80'),
        'on':('已启用','#e7f4ec','#2b7a4b'),'update':('有更新','#fbf1de','#8a5a0b')}
TABS=('介绍','演示','设置','开发文档')


class ExtensionCenter(QWidget):
    def __init__(self,prefs):
        super().__init__(); self.prefs=prefs; self.pet=pet=prefs.pet; self.current=extensions.CATALOG[0]['id']
        self.settings_pages={}; self.pending=set()  # features to switch on once their download finishes
        outer=QVBoxLayout(self); outer.setContentsMargins(0,10,0,0); outer.setSpacing(8)
        note=QLabel('可选功能，默认全部关闭。选择左侧的功能查看介绍、演示和设置；某项功能需要其他功能配合时，安装或启用时会请你确认一并开启。')
        note.setObjectName('settingsNote'); note.setWordWrap(True); outer.addWidget(note)
        body=QHBoxLayout(); body.setSpacing(12); outer.addLayout(body,1)
        self.list=QListWidget(); self.list.setFixedWidth(LIST_WIDTH); self.list.setObjectName('extensionList')
        for ext in extensions.CATALOG:
            item=QListWidgetItem(ext['name']); item.setData(Qt.ItemDataRole.UserRole,ext['id']); self.list.addItem(item)
        self.list.currentRowChanged.connect(self.on_row); body.addWidget(self.list)
        detail=QVBoxLayout(); detail.setSpacing(8); body.addLayout(detail,1)
        head=QHBoxLayout(); head.setSpacing(8)
        self.title=QLabel(); self.title.setObjectName('extensionTitle'); head.addWidget(self.title)
        self.version=QLabel(); self.version.setObjectName('settingsLabel'); head.addWidget(self.version)
        self.badge=QLabel(); head.addWidget(self.badge); head.addStretch(1); detail.addLayout(head)
        self.summary=QLabel(); self.summary.setWordWrap(True); detail.addWidget(self.summary)
        self.size=QLabel(); self.size.setObjectName('settingsLabel'); detail.addWidget(self.size)
        actions=QHBoxLayout(); actions.setSpacing(10)
        self.install_button=QPushButton('安装'); self.install_button.clicked.connect(lambda:self.install(self.current)); actions.addWidget(self.install_button)
        self.enable=QCheckBox('启用'); self.enable.clicked.connect(lambda on:self.toggle(self.current,on)); actions.addWidget(self.enable)
        self.update_button=QPushButton('更新'); self.update_button.clicked.connect(self.update_program); actions.addWidget(self.update_button)
        self.uninstall_button=QPushButton('卸载'); self.uninstall_button.clicked.connect(lambda:self.uninstall(self.current)); actions.addWidget(self.uninstall_button)
        actions.addStretch(1); detail.addLayout(actions)
        self.update_note=QLabel(); self.update_note.setWordWrap(True); self.update_note.setObjectName('extensionUpdate'); detail.addWidget(self.update_note)
        self.tabs=QTabWidget(); detail.addWidget(self.tabs,1)
        self.intro=self.browser(); self.tabs.addTab(self.intro,'介绍')
        demo=QWidget(); demo_layout=QVBoxLayout(demo); demo_layout.setContentsMargins(12,12,12,12)
        self.demo_text=QLabel(); self.demo_text.setWordWrap(True); demo_layout.addWidget(self.demo_text)
        self.demo_button=QPushButton('在浏览器中观看'); self.demo_button.clicked.connect(self.open_demo); demo_layout.addWidget(self.demo_button,0,Qt.AlignmentFlag.AlignLeft)
        demo_layout.addStretch(1); self.tabs.addTab(demo,'演示')
        self.settings_stack=QStackedWidget(); self.tabs.addTab(self.settings_stack,'设置')
        self.dev=self.browser(); self.tabs.addTab(self.dev,'开发文档')
        self.setStyleSheet('QLabel#extensionTitle{font-size:17px;font-weight:600;}'
                           'QLabel#extensionUpdate{background:#fbf1de;color:#8a5a0b;border-radius:6px;padding:6px 10px;}'
                           'QListWidget#extensionList::item{padding:8px 6px;}')
        pet.model_download.finished.connect(self.download_finished,Qt.ConnectionType.QueuedConnection)
        pet.updates.status_changed.connect(lambda *_:self.refresh())
        self.list.setCurrentRow(0)

    def browser(self):
        view=QTextBrowser(); view.setOpenExternalLinks(True); view.setSearchPaths([str(DOCS),str(DOCS/'extensions')]); return view

    # Building.
    def add_settings(self,title,scroll):
        """Called by Preferences.extension_tab: the feature's own settings page (a Page scroll area)."""
        ext_id=extensions.TITLES[title]; self.settings_pages[ext_id]=scroll; self.settings_stack.addWidget(scroll)
        if ext_id==self.current: self.settings_stack.setCurrentWidget(scroll)

    def select(self,ext_id,tab=None):
        row=[e['id'] for e in extensions.CATALOG].index(ext_id); self.list.setCurrentRow(row)
        if tab: self.tabs.setCurrentIndex(TABS.index(tab))

    def settings_page(self,ext_id=None): return self.settings_pages.get(ext_id or self.current)

    def current_widget(self):
        """The visible page: a feature's settings scroll area on 设置, else the tab's own widget."""
        return self.settings_stack.currentWidget() if self.tabs.currentIndex()==TABS.index('设置') else self.tabs.currentWidget()

    def on_row(self,row):
        if row<0: return
        self.current=extensions.CATALOG[row]['id']; ext=extensions.get(self.current)
        if self.current in self.settings_pages: self.settings_stack.setCurrentWidget(self.settings_pages[self.current])
        self.show_doc(self.intro,ext['intro']); self.show_doc(self.dev,ext['doc'])
        demo=ext['demo']
        self.demo_text.setText(demo['title'] if demo else '演示视频还在制作中。做好后会放在这里，点击在浏览器中观看。')
        self.demo_button.setVisible(bool(demo and demo.get('url')))
        self.refresh()

    def show_doc(self,view,name):
        path=DOCS/name
        view.setFont(font(self.pet.options['font_family'],int(self.pet.options['ui_font_size'])))
        if path.is_file(): view.setSource(QUrl.fromLocalFile(str(path)),QTextDocument.ResourceType.MarkdownResource)
        else: view.setPlainText(f'找不到文档：{path}\n请重新解压完整程序包。')

    def open_demo(self):
        demo=extensions.get(self.current)['demo']
        if demo and demo.get('url'): QDesktopServices.openUrl(QUrl(demo['url']))

    # State.
    def updates(self):
        latest=getattr(self.pet.updates,'latest',None)
        return extensions.release_updates(latest.notes) if latest and latest.status=='available' else {}

    def state(self,ext_id):
        if ext_id in self.pending and self.pet.model_download.running: return 'downloading'
        settings=self.pet.settings
        if not extensions.installed(settings,ext_id): return 'none'
        if ext_id in self.updates(): return 'update'
        return 'on' if extensions.enabled(settings,ext_id) else 'off'

    def refresh(self):
        for row in range(self.list.count()):
            item=self.list.item(row); ext_id=item.data(Qt.ItemDataRole.UserRole); text,_,_=BADGES[self.state(ext_id)]
            item.setText(extensions.get(ext_id)['name']+'\n'+text)
        ext=extensions.get(self.current); state=self.state(self.current); settings=self.pet.settings
        text,background,colour=BADGES[state]
        self.title.setText(ext['name']); self.version.setText('v'+ext['version']); self.summary.setText(ext['summary']); self.size.setText(ext['size'])
        self.badge.setText(text); self.badge.setStyleSheet(f'background:{background};color:{colour};border-radius:6px;padding:2px 8px;')
        on_disk=extensions.installed(settings,self.current)
        self.install_button.setVisible(not on_disk); self.install_button.setEnabled(state!='downloading')
        self.install_button.setText('安装（'+ext['size'].removeprefix('需要')+'）' if ext['download'] and not self.pet.extension_downloaded(self.current) else '安装')
        self.enable.setVisible(on_disk); self.enable.setChecked(extensions.enabled(settings,self.current))
        self.uninstall_button.setVisible(on_disk)
        update=self.updates().get(self.current)
        self.update_button.setVisible(bool(update)); self.update_note.setVisible(bool(update))
        if update:
            latest=self.pet.updates.latest
            self.update_button.setText(f'随程序更新到 v{latest.version}')
            self.update_note.setText(f'{ext["name"]} {update[0]} 已发布'+(f'：{update[1]}' if update[1] else '')+f'。它随程序新版 v{latest.version} 一起安装，你的设置会保留。')
        page=self.settings_pages.get(self.current)
        if page: page.setEnabled(on_disk)
        self.tabs.setTabToolTip(TABS.index('设置'),'' if on_disk else '安装后才能修改设置。')

    def status(self,text): self.prefs.status.setText(text)

    # Dialogs; tests replace ask().
    def ask(self,title,text,buttons):
        """buttons: [(key, label)], the first is the default; returns the chosen key, or None when closed."""
        box=QMessageBox(QMessageBox.Icon.Question,title,text,parent=self); keys={}
        for index,(key,label) in enumerate(buttons):
            button=box.addButton(label,QMessageBox.ButtonRole.AcceptRole if key else QMessageBox.ButtonRole.RejectRole); keys[button]=key
            if index==0: box.setDefaultButton(button)
        box.exec(); return keys.get(box.clickedButton())

    def describe(self,ext_id):
        ext=extensions.get(ext_id)
        note=f"（{ext['size'].removeprefix('需要')}）" if ext['download'] and not self.pet.extension_downloaded(ext_id) else ''
        return ext['name']+note

    def plan(self,ext_id,planned=None):
        """The features to switch on, needs first, or None when the user cancels."""
        planned=list(planned or [])
        if ext_id in planned or extensions.enabled(self.pet.settings,ext_id): return planned
        planned.append(ext_id)
        ext=extensions.get(ext_id); on=extensions.switched_on(self.pet.settings)|set(planned)
        if extensions.satisfied(ext_id,on): return planned
        options=sorted(ext['needs'],key=lambda n:(extensions.get(n)['download'] and not self.pet.extension_downloaded(n),list(ext['needs']).index(n)))
        buttons=[(n,'一并启用「'+self.describe(n)+'」'+('（推荐）' if i==0 else '')) for i,n in enumerate(options)]
        if not ext['hard']: buttons.append(('',f"只启用「{ext['name']}」"))
        buttons.append((None,'取消'))
        names='、'.join('「'+extensions.get(n)['name']+'」' for n in options)
        text=ext['reason']+f'\n\n请选择一项和「{ext["name"]}」一起启用：{names}。'
        if not ext['hard']: text+=f'\n也可以只启用「{ext["name"]}」，以后再启用其他功能。'
        choice=self.ask('拓展功能 · 需要其他功能配合',text,buttons)
        if choice is None: return None
        if choice=='': return planned
        # The chosen need is planned with this feature already counted as on (打字输入框 then needs nothing more).
        planned=self.plan(choice,planned)
        if planned is None: return None
        planned.remove(ext_id); return planned+[ext_id]

    def confirm_downloads(self,planned):
        downloads=[n for n in planned if extensions.get(n)['download'] and not self.pet.extension_downloaded(n)]
        if not downloads: return True
        lines='\n'.join('· 「'+extensions.get(n)['name']+'」'+extensions.get(n)['size'] for n in downloads)
        return self.ask('拓展功能 · 需要下载',f'接下来要下载：\n{lines}\n\n下载完成后才会启用。是否继续？',[('yes','下载并安装'),(None,'取消')])=='yes'

    def switch_on(self,planned):
        """Install and switch on the planned features in order; ones that need a download wait for it."""
        for ext_id in planned:
            settings=self.pet.settings
            if not extensions.installed(settings,ext_id): self.pet.set_extension_installed(ext_id,True)
            if extensions.get(ext_id)['download'] and not self.pet.extension_downloaded(ext_id):
                self.pending.add(ext_id); self.pet.start_extension_download(ext_id); continue
            if ext_id in self.pending: continue
            self.pet.set_extension_enabled(ext_id,True)
        names='、'.join('「'+extensions.get(n)['name']+'」' for n in planned)
        self.status(f'正在下载，完成后启用：{names}' if self.pending else f'已启用：{names}')
        self.refresh(); self.refresh_pages()

    # Actions.
    def install(self,ext_id):
        planned=self.plan(ext_id)
        if planned is None or not self.confirm_downloads(planned): self.refresh(); return False
        if not planned:  # already on: only mark it installed
            self.pet.set_extension_installed(ext_id,True); self.refresh(); return True
        self.switch_on(planned); return True

    def toggle(self,ext_id,on):
        if on:
            planned=self.plan(ext_id)
            if planned is None or not self.confirm_downloads(planned): self.refresh(); return False
            self.switch_on(planned); return True
        return self.switch_off(ext_id)

    def switch_off(self,ext_id,why='关闭'):
        others=extensions.dependents(self.pet.settings,ext_id)
        if others:
            names='、'.join('「'+extensions.get(n)['name']+'」' for n in others); name=extensions.get(ext_id)['name']
            choice=self.ask('拓展功能 · 其他功能会受影响',f'{why}「{name}」后，{names}就没有办法收到你的话了。\n\n要一并关闭{names}吗？',
                            [('all',f'一并关闭{names}'),('one',f'只{why}「{name}」'),(None,'取消')])
            if choice is None: self.refresh(); return False
            if choice=='all':
                for other in others: self.pet.set_extension_enabled(other,False)
        self.pending.discard(ext_id); self.pet.set_extension_enabled(ext_id,False)
        self.status(f"已关闭「{extensions.get(ext_id)['name']}」"); self.refresh(); self.refresh_pages(); return True

    def uninstall(self,ext_id):
        ext=extensions.get(ext_id)
        extra='并删除已下载的'+ext['files'] if ext['download'] and self.pet.own_download(ext_id) else ''
        if self.ask('拓展功能 · 卸载',f"卸载「{ext['name']}」：关闭这项功能{('，'+extra) if extra else ''}。\n你的设置会保留，重新安装后恢复。",
                    [('yes','卸载'),(None,'取消')])!='yes': return False
        if extensions.enabled(self.pet.settings,ext_id) and not self.switch_off(ext_id,'卸载'): return False
        if ext_id in self.pending: self.pending.discard(ext_id); self.pet.model_download.cancel()
        removed=self.pet.remove_extension_download(ext_id)
        self.pet.set_extension_installed(ext_id,False)
        self.status(f"已卸载「{ext['name']}」"+('，已删除下载的文件' if removed else '')); self.refresh(); self.refresh_pages(); return True

    def update_program(self):
        self.status('正在更新程序，拓展功能会一起更新…'); self.pet.updates.install()

    def download_finished(self,ok,text):
        waiting=[n for n in self.pending if extensions.get(n)['download']]
        for ext_id in waiting:
            self.pending.discard(ext_id)
            if ok and self.pet.extension_downloaded(ext_id):
                self.pet.set_extension_enabled(ext_id,True); self.status(f"下载完成，已启用「{extensions.get(ext_id)['name']}」")
            else: self.status(f"「{extensions.get(ext_id)['name']}」下载没有完成：{text}")
        self.refresh(); self.refresh_pages()

    def refresh_pages(self):
        for name in ('voice_page','chat_model_page','interface_page','typing_page'):
            page=getattr(self.prefs,name,None)
            if page: page.refresh()
