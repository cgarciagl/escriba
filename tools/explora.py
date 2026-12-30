import os,subprocess,sys,time
from AppKit import *
from Foundation import *
import Quartz
def sh(c): print("$",c); print(subprocess.run(c,shell=True,capture_output=True,text=True).stdout[:6000],flush=True)
sh("sw_vers; ps axo pid,comm | grep -i -E 'wallpap|Dock$|Finder'")
w=NSWorkspace.sharedWorkspace(); s=NSScreen.mainScreen()
print(s.frame(), s.backingScaleFactor(), w.desktopImageURLForScreen_(s), w.desktopImageOptionsForScreen_(s))
for i in Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionOnScreenOnly,0): print(i.get('kCGWindowLayer'),i.get('kCGWindowOwnerName'),i.get('kCGWindowName'),dict(i.get('kCGWindowBounds')))
d=os.path.abspath(sys.argv[1]); sh(f"ls {d}; screencapture -x /tmp/z.png; ls -la /tmp/z.png")
sh(f"""osascript -e 'tell application "System Events" to tell current desktop' -e 'set picture rotation to 1' -e 'set random order to false' -e 'set pictures folder to "{d}"' -e 'set change interval to 10' -e 'end tell' 2>&1""")
sh("""osascript -e 'tell application "System Events" to get properties of current desktop' 2>&1""")
for k in range(3):
    time.sleep(8)
    print(subprocess.run([sys.executable,"-c","from AppKit import *;w=NSWorkspace.sharedWorkspace();print(w.desktopImageURLForScreen_(NSScreen.mainScreen()))"],capture_output=True,text=True).stdout, 'viejo', w.desktopImageURLForScreen_(s))
    sh("lsof -Fn -c Wallpaper 2>&1 | grep -i -E 'png|jpg|heic|^p'; screencapture -x "+d+f"/../rota-{k}.png")
sh("plutil -p ~/Library/Application\\ Support/com.apple.wallpaper/Store/Index.plist | head -150; ls -la ~/Library/Application\\ Support/com.apple.wallpaper/ ~/Library/Containers | grep -i wallp; find ~/Library/Containers/com.apple.wallpaper* 2>/dev/null | head -40")
