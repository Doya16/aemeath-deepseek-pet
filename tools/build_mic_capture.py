"""Compile tools/mic-capture/MicCapture.cs into resources/voice-listener/mic-capture.exe with the .NET Framework's csc.

The voice-command listener reads 16 kHz mono PCM from it (mic-capture.exe --stream). It is built from source on every
release build, never taken prebuilt. Windows lists it as 「爱弥斯 · 语音指令麦克风」 under microphone privacy.
"""
import os,pathlib,subprocess,sys,tempfile
root=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
from aemeath_pet.paths import VERSION

def compiler():
    windows=pathlib.Path(os.environ.get('SystemRoot','C:/Windows'))
    for folder in ('Framework64','Framework'):
        path=windows/'Microsoft.NET'/folder/'v4.0.30319'/'csc.exe'
        if path.is_file(): return path
    raise SystemExit('csc.exe (.NET Framework 4) not found')

def build(out=root/'resources/voice-listener/mic-capture.exe'):
    out.parent.mkdir(parents=True,exist_ok=True)
    numbers='.'.join((VERSION.split('.')+['0'])[:4])
    info=('using System.Reflection;\n'
          '[assembly: AssemblyTitle("爱弥斯 · 语音指令麦克风")]\n[assembly: AssemblyDescription("爱弥斯 · 语音指令麦克风")]\n'
          '[assembly: AssemblyProduct("爱弥斯DeepSeek桌宠")]\n[assembly: AssemblyCompany("Doya16")]\n'
          f'[assembly: AssemblyVersion("{numbers}")]\n[assembly: AssemblyFileVersion("{numbers}")]\n')
    with tempfile.TemporaryDirectory() as temp:
        info_path=pathlib.Path(temp)/'AssemblyInfo.cs'; info_path.write_text(info,'utf-8-sig')
        subprocess.run([str(compiler()),'/nologo','/optimize+','/target:exe','/platform:anycpu','/codepage:65001',
                        f'/out:{out}',str(root/'tools/mic-capture/MicCapture.cs'),str(info_path)],check=True)
    return out

if __name__=='__main__':print(build())
