# ruff: noqa
import os,subprocess,sys,time
sys.path.insert(0,'src')
from AppKit import NSScreen,NSWorkspace
def sh(c): print("$",c); print(subprocess.run(c,shell=True,capture_output=True,text=True).stdout[:3000],flush=True)
w=NSWorkspace.sharedWorkspace(); s=NSScreen.mainScreen(); u=w.desktopImageURLForScreen_(s)
print("inicial",u, w.desktopImageOptionsForScreen_(s)); sh(f"ls -laL '{u.path()}'; lsof -Fn -c Wallpaper | grep -i -E 'png|jpg|heic|mov|^p'")
from escriba.plataforma import wallpaper_mac as m
m.preparar(); mo=m.Motor('agua'); print('bateria',mo.con_bateria(), mo._autonomia())
try:
    e=mo.escenas()[0]; print(e, mo._dinamicos.values()); a,b,p=mo.cargar(e)
    from PIL import Image; os.makedirs('shots',exist_ok=True); Image.frombytes('RGBA',(a,b),p).convert('RGB').save('shots/defecto-leido.png'); sh('screencapture -x shots/defecto-real.png')
except BaseException as x: print('ERR',repr(x))
sh("ls /System/Library/Desktop\\ Pictures | head -60")
