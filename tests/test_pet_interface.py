"""外部程序接口: messages.jsonl, the requests/ queue and results.jsonl, as the user's own programs see them."""
import importlib.util,json,pathlib,tempfile,unittest,wave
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
        self.requests=self.root/api.REQUESTS;self.requests.mkdir()

    def write(self,name,content):
        path=self.requests/name;path.write_bytes(content.encode('utf-8') if isinstance(content,str) else content);return path

    def test_messages_are_json_lines_with_id_time_and_rotate(self):
        a=api.record_message(self.root,'typed','今天好累');b=api.record_message(self.root,'voice','学习去','reading')
        lines=[json.loads(l) for l in (self.root/'messages.jsonl').read_text('utf-8').splitlines()]
        self.assertEqual(lines,[a,b]);self.assertNotEqual(a['id'],b['id']);self.assertRegex(a['id'],r'^[0-9a-f]{32}$')
        self.assertEqual({k:b[k] for k in ('version','source','text','command')},dict(version=1,source='voice',text='学习去',command='reading'))
        self.assertRegex(a['time'],r'^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d[+-]\d\d:\d\d$')
        with patch.object(api,'LOG_LIMIT',100):
            for i in range(5):api.record_message(self.root,'typed',f'第{i}句')
        self.assertTrue((self.root/'messages.1.jsonl').is_file());self.assertLess((self.root/'messages.jsonl').stat().st_size,400)

    def test_requests(self):
        wav(self.root/'reply.wav')
        cases=[('a.json',{'audio':'reply.wav','action':'feed','subtitle':'喝口奶茶吧','reply_to':'m1','extra':1},
                dict(reply_to='m1',audio=str((self.root/'reply.wav').resolve()),action='feed',subtitle='喝口奶茶吧',text='')),
               ('b.txt','只是一段话',dict(reply_to='',audio='',action='',subtitle='',text='只是一段话')),
               ('c.json',{'action':'pet'},dict(reply_to='',audio='',action='pet',subtitle='',text=''))]
        for name,content,expected in cases:
            path=self.write(name,content if isinstance(content,str) else json.dumps(content,ensure_ascii=False))
            self.assertEqual(api.load_request(path,self.root,module.STATES),expected,name)
        self.assertEqual(api.load_request(self.write('bom.txt','\ufeff你好'.encode('utf-8')),self.root,module.STATES)['text'],'你好')

    def test_bad_requests_say_why_and_keep_reply_to(self):
        for content,word in (('{"action":"dance"}','未知的动作'),('{"audio":"missing.wav"}','音频文件不存在'),('{"audio":"x.exe"}','只支持'),
                             ('{}','请求为空'),('[1]','JSON 对象'),('{"text":5}','必须是字符串'),('{oops','JSON 解析失败'),
                             ('{"reply_to":5,"text":"x"}','reply_to'),(b'\xff\xfe\x00','UTF-8')):
            with self.assertRaises(api.RequestError) as caught:api.load_request(self.write('r.json',content),self.root,module.STATES)
            self.assertIn(word,str(caught.exception),content)
        with self.assertRaises(api.RequestError) as caught:api.load_request(self.write('r.json','{"reply_to":"m9","action":"dance"}'),self.root,module.STATES)
        self.assertEqual(caught.exception.reply_to,'m9')

    def test_pending_order_skips_partial_and_rejected_files(self):
        for name in ('002.json','001.txt','003.json.tmp','000.json.rejected','note.md'):self.write(name,'{}')
        self.assertEqual([p.name for p in api.pending(self.requests)],['001.txt','002.json'])
        api.reject(self.requests/'002.json',self.root,'坏了','m2')
        self.assertTrue((self.requests/'002.json.rejected').is_file())
        log=json.loads((self.root/'results.jsonl').read_text('utf-8').splitlines()[-1])
        self.assertEqual((log['file'],log['status'],log['reason'],log['reply_to']),('002.json','rejected','坏了','m2'))


class PetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([]);cls.app.setQuitOnLastWindowClosed(False)

    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=pathlib.Path(self.temp.name);path=self.root/'settings.json'
        save_atomic(path,dict(appearance=dict(audio_muted=True)))
        self.patches=[patch.object(module,'SETTINGS',path),patch.object(api,'FOLDER',self.root/'interface')]
        for p in self.patches:p.start()
        self.pet=module.Pet(offline=True);self.pet.timer.stop();self.pet.slow_timer.stop();self.pet.request_timer.stop()
        self.pet.voice_listener.find_runner=lambda:None  # never the real listener (model, microphone) in tests
        self.folder=self.root/'interface';self.requests=self.folder/'requests';self.requests.mkdir(parents=True)
        self.played=[];self.answer=True
        self.mock=patch.object(self.pet.voice,'trigger',side_effect=lambda state,binding,options,**kw:self.played.append((state,(binding.get('audio_clips') or [{}])[0],kw)) or self.answer)
        self.mock.start()
    def tearDown(self):
        self.mock.stop()
        for w in (self.pet.chat_input,self.pet.preferences,self.pet.doc_viewer):
            if w:w.hide();w.deleteLater()
        self.pet.voice_listener.stop();self.pet.voice.stop();self.pet.hide()
        for p in self.patches:p.stop()
        self.app.processEvents();self.temp.cleanup()

    def submit(self,name,request):
        path=self.requests/name;path.write_text(request if isinstance(request,str) else json.dumps(request,ensure_ascii=False),'utf-8');return path
    def messages(self):
        path=self.folder/'messages.jsonl'
        return [json.loads(l) for l in path.read_text('utf-8').splitlines()] if path.is_file() else []
    def results(self):
        return [json.loads(l) for l in (self.folder/'results.jsonl').read_text('utf-8').splitlines()]
    def process(self):self.pet.request_until=0;self.pet.check_requests()

    def test_off_by_default_nothing_is_written_or_processed(self):
        p=self.pet;p.on_typed('今天好累');self.assertEqual(self.messages(),[]);self.assertNotIn('今天好累',p.bubble_text())
        self.submit('1.json',{'text':'你好'});self.process();self.assertTrue((self.requests/'1.json').is_file())

    def test_only_the_interface_never_touches_the_command_table(self):
        p=self.pet;p.set_interface(True);self.assertFalse(p.voice_options()['enabled'])
        p.on_typed('摸摸头');self.assertNotEqual(p.state,'pet');self.assertEqual(p.bubble_text(),'……')
        self.assertEqual([(s['source'],s['text'],s['command']) for s in self.messages()],[('typed','摸摸头','')])
        self.assertEqual(p.voice_listener.state,'off')

    def test_only_voice_commands_write_nothing_and_ignore_the_queue(self):
        p=self.pet;p.set_voice_options(enabled=True);p.voice.busy=False
        p.on_typed('摸摸头');self.assertEqual(p.state,'pet');self.assertEqual(self.messages(),[])
        self.submit('1.txt','你好');self.process();self.assertTrue((self.requests/'1.txt').is_file())

    def test_both_on_commands_play_and_are_marked(self):
        p=self.pet;p.set_interface(True);p.set_voice_options(enabled=True)
        p.on_typed('摸摸头');p.on_typed('今天好累')
        self.assertEqual([(s['source'],s['text'],s['command']) for s in self.messages()],[('typed','摸摸头','pet'),('typed','今天好累','')])
        self.assertEqual(p.bubble_text(),'……')

    def test_typing_with_neither_feature_says_what_to_turn_on(self):
        p=self.pet;p.on_typed('你好');self.assertIn('拓展功能',p.bubble_text());self.assertEqual(self.messages(),[])

    def test_spoken_lines_are_written_without_her_name(self):
        p=self.pet;p.set_interface(True)
        p.on_voice_command(dict(state='reading',label='查阅中',text='爱弥斯学习去',body='学习去',id='x'))
        p.on_voice_heard(dict(text='爱弥斯今天吃什么',match='no-command',label='',body='今天吃什么'))
        p.on_voice_heard(dict(text='今天吃什么',match='no-wake-word',label='',body=''))
        self.assertEqual([(s['source'],s['text'],s['command']) for s in self.messages()],[('voice','学习去','reading'),('voice','今天吃什么','')])

    def test_a_request_with_audio_action_and_subtitle(self):
        p=self.pet;p.set_interface(True);audio=wav(self.folder/'r.wav')
        self.submit('001.json',{'audio':'r.wav','action':'feed','subtitle':'辛苦啦','reply_to':'m1'});p.voice.busy=False;self.process()
        self.assertEqual(p.state,'feed');self.assertEqual(p.silent_serial,p.controller.serial)
        state,clip,kw=self.played[-1];self.assertEqual((state,clip['file'],clip['subtitle'],kw['owner']),('request',str(audio.resolve()),'辛苦啦',p.controller.serial))
        self.assertEqual(p.bubble_text(),'辛苦啦');self.assertFalse((self.requests/'001.json').exists())
        log=self.results()[-1];self.assertEqual((log['file'],log['status'],log['reply_to']),('001.json','accepted','m1'))
        self.assertIn('已处理 001.json',p.interface_status)
        p.voice.busy=False;p.on_voice_changed();self.assertNotEqual(p.bubble_text(),'辛苦啦')

    def test_requests_wait_for_her_line_and_go_in_order(self):
        p=self.pet;p.set_interface(True)
        self.submit('002.txt','第二句');self.submit('001.txt','第一句')
        p.voice.busy=True;self.process();self.assertEqual(len(api.pending(self.requests)),2)
        p.voice.busy=False;self.process();self.assertEqual(p.bubble_text(),'第一句')
        p.check_requests();self.assertEqual(len(api.pending(self.requests)),1)  # the first one is still on screen
        self.process();self.assertEqual(p.bubble_text(),'第二句')

    def test_an_action_alone_plays_like_a_command_and_muted_audio_still_shows_words(self):
        p=self.pet;p.set_interface(True);p.voice.busy=False
        self.submit('1.json',{'action':'pet'});self.process();self.assertEqual(p.state,'pet');self.assertEqual(p.silent_serial,-1)
        self.answer=False;wav(self.folder/'m.wav');self.submit('2.json',{'audio':'m.wav','subtitle':'静音也看得到'});self.process()
        self.assertEqual(p.bubble_text(),'静音也看得到');self.assertFalse(p.request_playing)

    def test_a_bad_request_is_set_aside_and_reported(self):
        p=self.pet;p.set_interface(True);p.voice.busy=False
        self.submit('1.json',{'action':'dance','reply_to':'m3'});self.process()
        self.assertTrue((self.requests/'1.json.rejected').is_file());self.assertIn('未知的动作',p.interface_status)
        self.assertEqual((self.results()[-1]['status'],self.results()[-1]['reply_to']),('rejected','m3'))

    def test_the_settings_page(self):
        p=self.pet;p.open_preferences('外部程序接口');d=p.preferences;page=d.interface_page
        self.assertIs(d.tabs.currentWidget(),d.extensions);self.assertEqual(d.extension_tabs.tabText(d.extension_tabs.currentIndex()),'外部程序接口')
        self.assertFalse(page.enabled.isChecked());self.assertIn('未启用',page.status.text())
        page.enabled.setChecked(True);self.assertTrue(p.interface_on());self.assertTrue((self.folder/'requests').is_dir())
        self.assertEqual(module.load_settings()['external_interface'],dict(enabled=True));self.assertFalse(p.voice_options()['enabled'])
        self.assertFalse(d.voice_page.enabled.isChecked());self.assertFalse(d.typing_page.enabled.isChecked());self.assertFalse(p.typing_on())
        page.show_status();self.assertIn('尚未收到请求',page.status.text())


class ExampleTests(unittest.TestCase):
    def test_echo_bridge_replies_to_new_messages_through_the_queue(self):
        spec=importlib.util.spec_from_file_location('echo_bridge',module.ROOT/'tools'/'examples'/'echo_bridge.py');echo=importlib.util.module_from_spec(spec);spec.loader.exec_module(echo)
        with tempfile.TemporaryDirectory() as temp:
            folder=pathlib.Path(temp)/'interface';seen=set()
            api.record_message(folder,'typed','旧的话');echo.new_messages(folder/'messages.jsonl',seen)
            tired=api.record_message(folder,'typed','好累');api.record_message(folder,'typed','摸摸头','pet')
            messages=[m for m in echo.new_messages(folder/'messages.jsonl',seen) if not m['command']]
            self.assertEqual([m['text'] for m in messages],['好累'])
            path=echo.submit(folder/'requests',echo.answer(messages[0]))
            self.assertEqual(api.load_request(path,folder,module.STATES),dict(reply_to=tired['id'],audio='',action='feed',subtitle='',text='你说的是：好累'))
            self.assertEqual(list((folder/'requests').glob('*.tmp')),[])


if __name__=='__main__':unittest.main()
