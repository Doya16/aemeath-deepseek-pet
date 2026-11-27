"""拓展功能中心: the catalog, install state, dependencies (asking before switching on what a feature needs, and before
switching off what another feature relies on), uninstall, updates announced in release notes, and the page itself."""
import pathlib,tempfile,unittest
from unittest.mock import patch
from PySide6.QtWidgets import QApplication,QScrollArea,QLabel
from aemeath_pet import extensions,chat_model,voice_commands,pet_interface as api
from aemeath_pet import pet as module
from aemeath_pet.config_io import save_atomic
from aemeath_pet.updates import UpdateResult

METAPHORS=('弹药','扳机','开火','装填')
NOTES='''修复若干问题。

## 拓展功能更新
- 对话模型 1.1.0：支持把回复交给外部程序配音
- 外部程序接口 1.0.0：版本没有变化
- 不存在的功能 9.9.9：忽略

## 其他
- 打字输入框 2.0.0：不在拓展功能标题下，忽略
'''


class RuleTests(unittest.TestCase):
    def test_install_state_and_migration(self):
        s={}
        self.assertFalse(any(extensions.installed(s,e['id']) for e in extensions.CATALOG))
        self.assertTrue(extensions.installed(dict(external_interface=dict(enabled=True)),'interface'))  # switched on by an older build
        extensions.set_installed(s,'chat_model',True); self.assertEqual(s['extensions']['chat_model'],dict(installed=True,version='1.0.0'))
        extensions.set_installed(s,'chat_model',False); self.assertFalse(extensions.installed(s,'chat_model'))
        self.assertFalse(extensions.installed(dict(extensions=dict(interface=dict(installed=False)),external_interface=dict(enabled=True)),'interface'))

    def test_dependencies(self):
        s=dict(chat_input=dict(enabled=True),chat_model=dict(enabled=True))
        self.assertEqual(extensions.dependents(s,'typing'),['chat_model'])
        s['voice_commands']=dict(enabled=True); self.assertEqual(extensions.dependents(s,'typing'),[])  # voice still reaches the model
        self.assertEqual(extensions.dependents(dict(chat_input=dict(enabled=True)),'typing'),[])
        self.assertEqual(extensions.choices({},'chat_model'),['typing','voice']); self.assertEqual(extensions.choices({},'interface'),[])
        self.assertEqual(extensions.choices(dict(chat_input=dict(enabled=True)),'chat_model'),[])
        self.assertEqual(extensions.choices({},'typing'),['chat_model','interface','voice'])

    def test_updates_from_release_notes(self):
        self.assertEqual(extensions.release_updates(NOTES),{'chat_model':('1.1.0','支持把回复交给外部程序配音')})
        self.assertEqual(extensions.release_updates(''),{}); self.assertEqual(extensions.release_updates(None),{})


class CenterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.app=QApplication.instance() or QApplication([]); cls.app.setQuitOnLastWindowClosed(False)

    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(); self.root=pathlib.Path(self.temp.name); path=self.root/'settings.json'
        save_atomic(path,dict(appearance=dict(audio_muted=True)))
        self.own_model=self.root/'voice'/'models'/'sensevoice'
        self.patches=[patch.object(module,'SETTINGS',path),patch.object(api,'FOLDER',self.root/'interface'),patch.object(api,'DEFAULT_PORT',0),
                      patch.object(chat_model,'FOLDER',self.root/'chat'),
                      # Never the real voice model on this computer.
                      patch.object(voice_commands,'MODEL_HOME',self.own_model),patch.object(voice_commands,'HARNESS_MODEL',self.root/'harness-model')]
        for p in self.patches: p.start()
        self.pet=p=module.Pet(offline=True); p.timer.stop(); p.slow_timer.stop(); p.request_timer.stop()
        p.voice_listener.find_runner=lambda:None; p.voice_listener.start=lambda config:None
        self.voice=patch.object(p.voice,'trigger',return_value=True); self.voice.start()
        self.model=False; self.started=[]
        p.extension_downloaded=lambda ext_id:self.model if ext_id=='voice' else True
        p.start_extension_download=lambda ext_id:self.started.append(ext_id) or True
        p.open_preferences('拓展功能'); self.app.processEvents(); self.d=p.preferences; self.c=self.d.extensions
        self.questions=[]; self.answers=[]
        self.c.ask=lambda title,text,buttons:(self.questions.append((title,text,[b[0] for b in buttons])),self.answers.pop(0))[1]

    def tearDown(self):
        self.voice.stop(); p=self.pet
        if p.api: p.api.stop()
        for w in (p.chat_input,p.preferences,p.doc_viewer):
            if w: w.hide(); w.deleteLater()
        p.voice_listener.stop(); p.voice.stop(); p.hide()
        for x in self.patches: x.stop()
        self.app.processEvents(); self.temp.cleanup()

    def on(self,ext_id): return extensions.enabled(self.pet.settings,ext_id)

    def labels(self): return [self.c.list.item(i).text().split('\n') for i in range(self.c.list.count())]

    def test_the_page_lists_every_feature_with_four_tabs(self):
        d=self.d; c=self.c
        self.assertIs(d.tabs.currentWidget(),c)
        for title in ('语音指令','外部程序接口','打字输入框','对话模型'): self.assertNotIn(title,[d.tabs.tabText(i) for i in range(d.tabs.count())])
        self.assertEqual(self.labels(),[['语音指令','未安装'],['对话模型','未安装'],['外部程序接口','未安装'],['打字输入框','未安装']])
        self.assertEqual([c.tabs.tabText(i) for i in range(c.tabs.count())],['介绍','演示','设置','开发文档'])
        for row,ext in enumerate(extensions.CATALOG):
            c.list.setCurrentRow(row); self.app.processEvents()
            self.assertEqual(c.title.text(),ext['name']); self.assertTrue(c.install_button.isVisible()); self.assertFalse(c.enable.isVisible())
            self.assertFalse(c.settings_page().isEnabled())  # settings wait for 安装
            intro=(module.ROOT/'docs'/ext['intro']).read_text('utf8'); self.assertIn(intro.splitlines()[0][2:],c.intro.toPlainText())
            self.assertFalse([w for w in METAPHORS if w in intro],ext['intro'])
            self.assertIn('演示视频还在制作中',c.demo_text.text()); self.assertFalse(c.demo_button.isVisible())
        for page in (d.voice_page,d.interface_page,d.typing_page,d.chat_model_page): self.assertFalse(page.enabled.isVisible())
        d.select_page('打字输入框'); self.assertEqual(c.current,'typing'); self.assertEqual(c.tabs.currentIndex(),2)
        self.assertIs(d.current_page(),c.settings_page('typing')); self.assertIsInstance(d.current_page(),QScrollArea)
        d.select_page('字体与大小'); self.assertEqual(d.tabs.tabText(d.tabs.currentIndex()),'字体与大小')

    def test_installing_the_chat_model_switches_on_the_typing_bar(self):
        c=self.c; c.select('chat_model'); self.answers=['typing']
        self.assertTrue(c.install('chat_model'))
        self.assertEqual(self.questions[0][2],['typing','voice',None])  # no 'only this one': the model needs a way in
        self.assertTrue(self.on('typing') and self.on('chat_model'))
        self.assertTrue(extensions.installed(self.pet.settings,'typing')); self.assertEqual(self.started,[])
        self.assertEqual(dict(self.labels())['对话模型'],'已启用'); self.assertTrue(c.enable.isChecked()); self.assertTrue(c.settings_page().isEnabled())
        saved=module.load_settings()['extensions']; self.assertEqual(saved['chat_model']['version'],'1.0.0')

    def test_choosing_voice_asks_before_the_download_and_switches_on_after_it(self):
        c=self.c; self.answers=['voice','yes']
        self.assertTrue(c.install('chat_model'))
        self.assertIn('约 230 MB',self.questions[1][1]); self.assertEqual(self.started,['voice'])
        self.assertIn('voice',c.pending); self.assertFalse(self.on('voice')); self.assertTrue(self.on('chat_model'))
        self.model=True; c.download_finished(True,'完成')
        self.assertTrue(self.on('voice')); self.assertFalse(c.pending)
        # A download that fails leaves the feature installed but off.
        self.pet.set_extension_enabled('voice',False); self.model=False; self.answers=['yes']
        c.toggle('voice',True); c.download_finished(False,'网络错误'); self.assertFalse(self.on('voice')); self.assertIn('网络错误',self.d.status.text())

    def test_cancel_and_declining_the_download_change_nothing(self):
        c=self.c; self.answers=[None]; self.assertFalse(c.install('chat_model'))
        self.answers=['voice',None]; self.assertFalse(c.install('chat_model'))
        self.assertFalse(any(self.on(e['id']) or extensions.installed(self.pet.settings,e['id']) for e in extensions.CATALOG))

    def test_the_typing_bar_may_go_alone_or_with_a_helper(self):
        c=self.c; self.answers=['']; self.assertTrue(c.install('typing'))
        self.assertEqual(self.questions[0][2],['chat_model','interface','voice','',None])
        self.assertTrue(self.on('typing')); self.assertFalse(self.on('chat_model'))
        c.switch_off('typing'); self.answers=['interface']; c.toggle('typing',True)
        self.assertTrue(self.on('typing') and self.on('interface')); self.assertTrue(self.pet.api.listening())
        # An already-installed, download-free feature with its needs met is switched on without a question.
        asked=len(self.questions); c.toggle('interface',False); c.toggle('interface',True); self.assertEqual(len(self.questions),asked)

    def test_switching_off_what_another_feature_needs(self):
        c=self.c; self.answers=['typing']; c.install('chat_model')
        self.answers=[None]; self.assertFalse(c.toggle('typing',False)); self.assertTrue(self.on('typing'))
        self.assertIn('「对话模型」',self.questions[-1][1])
        self.answers=['one']; self.assertTrue(c.toggle('typing',False)); self.assertFalse(self.on('typing')); self.assertTrue(self.on('chat_model'))
        self.pet.set_extension_enabled('typing',True); self.answers=['all']
        self.assertTrue(c.toggle('typing',False)); self.assertFalse(self.on('typing') or self.on('chat_model'))
        # Nothing relies on the model: switching it off asks nothing.
        asked=len(self.questions); self.pet.set_extension_enabled('chat_model',True); c.toggle('chat_model',False); self.assertEqual(len(self.questions),asked)

    def test_uninstall_deletes_only_the_pets_own_download(self):
        c=self.c; self.model=True
        c.install('voice'); self.assertTrue(self.on('voice')); self.assertEqual(self.started,[])
        harness=self.root/'harness-model'; harness.mkdir(); (harness/'model.onnx').write_bytes(b'x')
        self.answers=['yes']; self.assertTrue(c.uninstall('voice'))
        self.assertFalse(self.on('voice')); self.assertFalse(extensions.installed(self.pet.settings,'voice')); self.assertTrue((harness/'model.onnx').exists())
        # With the pet's own complete model on disk, uninstall says so and deletes it.
        c.install('voice'); self.own_model.mkdir(parents=True)
        with patch.object(voice_commands,'complete',lambda folder,sizes=True:pathlib.Path(folder)==self.own_model):
            self.answers=['yes']; self.assertTrue(c.uninstall('voice'))
        self.assertIn('识别模型',self.questions[-1][1]); self.assertFalse(self.own_model.exists()); self.assertTrue(harness.exists())
        c.install('voice'); self.answers=[None]; self.assertFalse(c.uninstall('voice')); self.assertTrue(extensions.installed(self.pet.settings,'voice'))

    def test_updates_listed_in_the_next_release(self):
        c=self.c; self.answers=['typing']; c.install('chat_model'); c.select('chat_model')
        self.assertFalse(c.update_button.isVisible())
        self.pet.updates.latest=UpdateResult('available','1.0.2','https://example.invalid',NOTES)
        installs=[]; self.pet.updates.install=lambda:installs.append(1)
        c.refresh(); self.assertEqual(dict(self.labels())['对话模型'],'有更新'); self.assertEqual(dict(self.labels())['打字输入框'],'已启用')
        self.assertTrue(c.update_button.isVisible()); self.assertIn('v1.0.2',c.update_button.text()); self.assertIn('配音',c.update_note.text())
        c.update_button.click(); self.assertEqual(installs,[1])
        self.pet.updates.latest=None; c.refresh(); self.assertFalse(c.update_button.isVisible())

    def test_no_sideways_scrolling_at_the_smallest_window(self):
        d=self.d; d.resize(d.minimumWidth(),d.minimumHeight()); d.show(); self.app.processEvents()
        for ext in extensions.CATALOG:
            d.select_page(ext['name']); self.app.processEvents(); page=d.current_page()
            self.assertIsInstance(page,QScrollArea); self.assertEqual(page.horizontalScrollBar().maximum(),0,ext['name'])
            words=' '.join(label.text() for label in page.findChildren(QLabel)); self.assertFalse([w for w in METAPHORS if w in words],ext['name'])


if __name__=='__main__': unittest.main()
