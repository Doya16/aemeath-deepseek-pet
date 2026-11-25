"""外部程序接口: said.jsonl and the trigger folder, as the user's own programs see them."""
import importlib.util,io,json,pathlib,tempfile,time,unittest,wave
from unittest.mock import patch
from PySide6.QtWidgets import QApplication
from aemeath_pet import pet_interface as api
from aemeath_pet import pet as module
from aemeath_pet.config_io import save_atomic


def wav(path,seconds=.2):
    with wave.open(str(path),'wb') as w: w.setparams((1,2,16000,0,'NONE','not compressed')); w.writeframes(b'\0\0'*int(16000*seconds))
    return path


class FileTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.root=pathlib.Path(self.temp.name)
        self.trigger=self.root/'trigger';self.trigger.mkdir()

    def write(self,name,content):
        path=self.trigger/name;path.write_bytes(content.encode('utf-8') if isinstance(content,str) else content);return path

    def test_said_lines_are_json_with_id_time_and_rotate(self):
        a=api.record_said(self.root,'typed','今天好累');b=api.record_said(self.root,'voice','学习去','reading')
        lines=[json.loads(l) for l in (self.root/'said.jsonl').read_text('utf-8').splitlines()]
        self.assertEqual(lines,[a,b]);self.assertNotEqual(a['id'],b['id'])
        self.assertEqual({k:b[k] for k in ('version','source','text','command')},dict(version=1,source='voice',text='学习去',command='reading'))
        self.assertRegex(a['time'],r'^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d[+-]\d\d:\d\d$')
        with patch.object(api,'SAID_LIMIT',100):
            for i in range(5):api.record_said(self.root,'typed',f'第{i}句')
        self.assertTrue((self.root/'said.1.jsonl').is_file());self.assertLess((self.root/'said.jsonl').stat().st_size,400)

    def test_rounds(self):
        wav(self.root/'reply.wav')
        cases=[('a.json',{'audio':'reply.wav','action':'feed','subtitle':'喝口奶茶吧','extra':1},dict(audio=str((self.root/'reply.wav').resolve()),action='feed',subtitle='喝口奶茶吧',text='')),
               ('b.txt','只是一段话',dict(audio='',action='',subtitle='',text='只是一段话')),
               ('c.json',{'action':'pet'},dict(audio='',action='pet',subtitle='',text=''))]
        for name,content,expected in cases:
            path=self.write(name,content if isinstance(content,str) else json.dumps(content,ensure_ascii=False))
            self.assertEqual(api.load_round(path,self.root,module.STATES),expected,name)
        self.assertEqual(api.load_round(self.write('bom.txt','\ufeff你好'.encode('utf-8')),self.root,module.STATES)['text'],'你好')

    def test_bad_rounds_say_why(self):
        for content,word in (('{"action":"dance"}','不认识的动作'),('{"audio":"missing.wav"}','找不到音频'),('{"audio":"x.exe"}','只支持'),
                             ('{}','空的'),('[1]','对象'),('{"text":5}','字符串'),('{oops','JSON')):
            with self.assertRaises(ValueError) as caught:api.load_round(self.write('r.json',content),self.root,module.STATES)
            self.assertIn(word,str(caught.exception),content)

    def test_pending_order_skips_partial_and_rejected_files(self):
        for name in ('002.json','001.txt','003.json.tmp','000.json.bad','note.md'):self.write(name,'{}')
        self.assertEqual([p.name for p in api.pending(self.trigger)],['001.txt','002.json'])
        api.reject(self.trigger/'002.json',self.root,'坏了')
        self.assertTrue((self.trigger/'002.json.bad').is_file())
        log=json.loads((self.root/'trigger-log.jsonl').read_text('utf-8').splitlines()[-1])
        self.assertEqual((log['file'],log['result'],log['reason']),('002.json','rejected','坏了'))


class PetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([]);cls.app.setQuitOnLastWindowClosed(False)

    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=pathlib.Path(self.temp.name);path=self.root/'settings.json'
        save_atomic(path,dict(appearance=dict(audio_muted=True)))
        self.patches=[patch.object(module,'SETTINGS',path),patch.object(api,'FOLDER',self.root/'interface')]
        for p in self.patches:p.start()
        self.pet=module.Pet(offline=True);self.pet.timer.stop();self.pet.slow_timer.stop();self.pet.trigger_timer.stop()
        self.pet.voice_listener.find_runner=lambda:None  # never the real listener (model, microphone) in tests
        self.folder=self.root/'interface';self.trigger=self.folder/'trigger';self.trigger.mkdir(parents=True)
        self.played=[];self.answer=True
        self.mock=patch.object(self.pet.voice,'trigger',side_effect=lambda state,binding,options,**kw:self.played.append((state,(binding.get('audio_clips') or [{}])[0],kw)) or self.answer)
        self.mock.start()
    def tearDown(self):
        self.mock.stop()
        for w in (self.pet.chat_input,self.pet.preferences):
            if w:w.hide();w.deleteLater()
        self.pet.voice_listener.stop();self.pet.voice.stop();self.pet.hide()
        for p in self.patches:p.stop()
        self.app.processEvents();self.temp.cleanup()

    def shoot(self,name,round_):
        path=self.trigger/name;path.write_text(round_ if isinstance(round_,str) else json.dumps(round_,ensure_ascii=False),'utf-8');return path
    def said(self):
        path=self.folder/'said.jsonl'
        return [json.loads(l) for l in path.read_text('utf-8').splitlines()] if path.is_file() else []
    def fire(self):self.pet.round_until=0;self.pet.check_trigger()

    def test_off_by_default_nothing_is_written_or_fired(self):
        p=self.pet;p.on_typed('今天好累');self.assertEqual(self.said(),[]);self.assertNotIn('今天好累',p.bubble_text())
        self.shoot('1.json',{'text':'你好'});self.fire();self.assertTrue((self.trigger/'1.json').is_file())

    def test_only_the_interface_never_touches_the_command_table(self):
        p=self.pet;p.set_interface(True);self.assertFalse(p.voice_options()['enabled'])
        p.on_typed('摸摸头');self.assertNotEqual(p.state,'pet');self.assertEqual(p.bubble_text(),'……')
        self.assertEqual([(s['source'],s['text'],s['command']) for s in self.said()],[('typed','摸摸头','')])
        self.assertEqual(p.voice_listener.state,'off')

    def test_only_voice_commands_write_nothing_and_ignore_the_trigger(self):
        p=self.pet;p.set_voice_options(enabled=True);p.voice.busy=False
        p.on_typed('摸摸头');self.assertEqual(p.state,'pet');self.assertEqual(self.said(),[])
        self.shoot('1.txt','你好');self.fire();self.assertTrue((self.trigger/'1.txt').is_file())

    def test_both_on_commands_play_and_are_marked(self):
        p=self.pet;p.set_interface(True);p.set_voice_options(enabled=True)
        p.on_typed('摸摸头');p.on_typed('今天好累')
        self.assertEqual([(s['source'],s['text'],s['command']) for s in self.said()],[('typed','摸摸头','pet'),('typed','今天好累','')])
        self.assertEqual(p.bubble_text(),'……')

    def test_the_typing_bar_has_its_own_switch_off_by_default(self):
        p=self.pet;labels=lambda:[a.text() for a in p.context_menu().actions()]
        p.set_interface(True);p.set_voice_options(enabled=True);self.assertNotIn('和爱弥斯说句话…',labels())
        p.set_typing(True);self.assertIn('和爱弥斯说句话…',labels());self.assertTrue(p.interface_on())
        p.open_chat();self.assertTrue(p.chat_input.isVisible());p.set_typing(False);self.assertFalse(p.chat_input.isVisible())
        self.assertEqual(module.load_settings()['external_interface'],dict(enabled=True,typing=False))

    def test_typing_with_neither_feature_says_what_to_turn_on(self):
        p=self.pet;p.on_typed('你好');self.assertIn('请先在设置里打开',p.bubble_text());self.assertEqual(self.said(),[])

    def test_spoken_lines_are_written_without_her_name(self):
        p=self.pet;p.set_interface(True)
        p.on_voice_command(dict(state='reading',label='查阅中',text='爱弥斯学习去',body='学习去',id='x'))
        p.on_voice_heard(dict(text='爱弥斯今天吃什么',match='no-command',label='',body='今天吃什么'))
        p.on_voice_heard(dict(text='今天吃什么',match='no-wake-word',label='',body=''))
        self.assertEqual([(s['source'],s['text'],s['command']) for s in self.said()],[('voice','学习去','reading'),('voice','今天吃什么','')])

    def test_a_round_with_audio_action_and_subtitle(self):
        p=self.pet;p.set_interface(True);audio=wav(self.folder/'r.wav')
        self.shoot('001.json',{'audio':'r.wav','action':'feed','subtitle':'辛苦啦'});p.voice.busy=False;self.fire()
        self.assertEqual(p.state,'feed');self.assertEqual(p.silent_serial,p.controller.serial)
        state,clip,kw=self.played[-1];self.assertEqual((state,clip['file'],clip['subtitle'],kw['owner']),('round',str(audio.resolve()),'辛苦啦',p.controller.serial))
        self.assertEqual(p.bubble_text(),'辛苦啦');self.assertFalse((self.trigger/'001.json').exists())
        log=json.loads((self.folder/'trigger-log.jsonl').read_text('utf-8').splitlines()[-1]);self.assertEqual((log['file'],log['result']),('001.json','fired'))
        p.voice.busy=False;p.on_voice_changed();self.assertNotEqual(p.bubble_text(),'辛苦啦')

    def test_rounds_wait_for_her_line_and_go_in_order(self):
        p=self.pet;p.set_interface(True)
        self.shoot('002.txt','第二句');self.shoot('001.txt','第一句')
        p.voice.busy=True;self.fire();self.assertEqual(len(api.pending(self.trigger)),2)
        p.voice.busy=False;self.fire();self.assertEqual(p.bubble_text(),'第一句')
        p.check_trigger();self.assertEqual(len(api.pending(self.trigger)),1)  # the first one is still on screen
        self.fire();self.assertEqual(p.bubble_text(),'第二句')

    def test_an_action_alone_plays_like_a_command_and_muted_audio_still_shows_words(self):
        p=self.pet;p.set_interface(True);p.voice.busy=False
        self.shoot('1.json',{'action':'pet'});self.fire();self.assertEqual(p.state,'pet');self.assertEqual(p.silent_serial,-1)
        self.answer=False;wav(self.folder/'m.wav');self.shoot('2.json',{'audio':'m.wav','subtitle':'静音也看得到'});self.fire()
        self.assertEqual(p.bubble_text(),'静音也看得到');self.assertFalse(p.round_playing)

    def test_a_bad_round_is_set_aside_and_reported(self):
        p=self.pet;p.set_interface(True);p.voice.busy=False
        self.shoot('1.json',{'action':'dance'});self.fire()
        self.assertTrue((self.trigger/'1.json.bad').is_file());self.assertIn('不认识的动作',p.round_status)

    def test_the_settings_page(self):
        p=self.pet;p.open_preferences('外部程序接口');page=p.preferences.interface_page
        self.assertFalse(page.enabled.isChecked());self.assertIn('没有开启',page.status.text())
        page.enabled.setChecked(True);self.assertTrue(p.interface_on());self.assertTrue((self.folder/'trigger').is_dir())
        self.assertEqual(module.load_settings()['external_interface'],dict(enabled=True));self.assertFalse(p.voice_options()['enabled'])
        self.assertFalse(p.preferences.voice_page.enabled.isChecked());self.assertFalse(page.typing.isChecked());self.assertFalse(page.try_it.isEnabled())
        page.typing.setChecked(True);self.assertTrue(p.typing_on());self.assertTrue(page.try_it.isEnabled())


class ExampleTests(unittest.TestCase):
    def test_echo_bridge_answers_new_lines_through_the_trigger(self):
        spec=importlib.util.spec_from_file_location('echo_bridge',module.ROOT/'tools'/'examples'/'echo_bridge.py');echo=importlib.util.module_from_spec(spec);spec.loader.exec_module(echo)
        with tempfile.TemporaryDirectory() as temp:
            folder=pathlib.Path(temp)/'interface';seen=set()
            api.record_said(folder,'typed','旧的话');echo.new_lines(folder/'said.jsonl',seen)
            api.record_said(folder,'typed','好累');api.record_said(folder,'typed','摸摸头','pet')
            lines=[l for l in echo.new_lines(folder/'said.jsonl',seen) if not l['command']]
            self.assertEqual([l['text'] for l in lines],['好累'])
            path=echo.fire(folder/'trigger',echo.answer(lines[0]))
            self.assertEqual(api.load_round(path,folder,module.STATES),dict(audio='',action='feed',subtitle='',text='你说的是：好累'))
            self.assertEqual(list((folder/'trigger').glob('*.tmp')),[])


if __name__=='__main__':unittest.main()
