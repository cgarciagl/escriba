import ctypes, sys, time, os
from ctypes import wintypes as w
sys.path.insert(0,'src')
from PIL import ImageGrab, Image
from escriba.plataforma import wallpaper_win as W
esc=W.Escritorio(); u=esc.u
u.GetWindowTextW.argtypes=(w.HWND,w.LPWSTR,ctypes.c_int)
def arbol(h,n=0):
    c=u.FindWindowExW(h,None,None,None)
    while c:
        r=w.RECT(); u.GetWindowRect(c,ctypes.byref(r))
        print('  '*n,hex(c),esc._clase(c),'st',hex(u.GetWindowLongPtrW(c,-16)&0xffffffff),'ex',hex(u.GetWindowLongPtrW(c,-20)&0xffffffff),(r.left,r.top,r.right,r.bottom),'vis',u.IsWindowVisible(c))
        if n<1: arbol(c,n+1)
        c=u.FindWindowExW(h,c,None,None)
padre,iconos=esc.buscar_capa()
arbol(padre)
W.poner=None
d=W.Dispositivo('agua'); rect=(0,0,1024,768)
rojo=(1024,768,bytes((0,255,0,255))*1024*768)
def px(): 
    return [ImageGrab.grab(include_layered_windows=c).getpixel((500,300)) for c in (False,True)]
print('antes',px())
def probar(nombre,ex,swap,antes=True):
    global E
    orig=W._EX_LAYERED,W._EX_TRANSPARENT,W._EX_NOACTIVATE,W._EX_TOOLWINDOW
    W._EX_LAYERED,W._EX_TRANSPARENT,W._EX_NOACTIVATE,W._EX_TOOLWINDOW=ex,0,0,0
    try:
        h=esc.crear(rect,padre,iconos)
        arbol(padre) if nombre=='base' else None
        r=[]
        l=W.Lienzo(d,h,1024,768) if swap else None
        if l:
            l.poner_imagen(rojo,0.0)
            pr=W._metodo(l._cadena,8,ctypes.c_long,w.UINT,w.UINT)
            for i in range(20):
                l.pintar(i/30,1.0,(.5,.5),[(0,0,0,0)]*16); r.append(hex(pr(0,0)&0xffffffff)); time.sleep(.03); esc.atender_mensajes()
        else:
            u.GetDC.restype=ctypes.c_void_p; u.GetDC.argtypes=(w.HWND,)
            dc=u.GetDC(h); g=ctypes.WinDLL('gdi32'); g.CreateSolidBrush.restype=ctypes.c_void_p
            u.FillRect.argtypes=(ctypes.c_void_p,ctypes.c_void_p,ctypes.c_void_p)
            print('fill',u.FillRect(dc,ctypes.byref(w.RECT(0,0,1024,768)),g.CreateSolidBrush(0x00ff00)))
        time.sleep(.3)
        print(nombre,px(),set(r))
        u.SetWindowPos(h,0,0,0,1024,768,0x50); time.sleep(.3)
        print(nombre,'arriba de todo',px())
        if l: l.cerrar()
        u.DestroyWindow(h)
    except Exception as e: print(nombre,'ERR',repr(e))
    W._EX_LAYERED,W._EX_TRANSPARENT,W._EX_NOACTIVATE,W._EX_TOOLWINDOW=orig
probar('base',0x80000|0x20|0x80|0x08000000,True)
probar('gdi layered',0x80000,False)
g=ctypes.WinDLL('gdi32'); g.CreateSolidBrush.restype=ctypes.c_void_p
u.GetDC.restype=ctypes.c_void_p; u.GetDC.argtypes=(w.HWND,)
u.FillRect.argtypes=(ctypes.c_void_p,ctypes.c_void_p,ctypes.c_void_p)
def llenar(h): u.FillRect(u.GetDC(h),ctypes.byref(w.RECT(0,0,1024,768)),g.CreateSolidBrush(0x00ff00)); time.sleep(.4)
# hija desde el principio
h=u.CreateWindowExW(0x80000,'EscribaFondo',None,0x50000000,0,0,1024,768,padre,None,esc._instancia,None)
print('hija directa',h,ctypes.get_last_error())
if h:
    print(' attr',u.SetLayeredWindowAttributes(h,0,255,2)); u.SetWindowPos(h,iconos,0,0,1024,768,0x50); llenar(h); print(' px',px()); u.DestroyWindow(h)
# atributos tras SetParent
h=esc.crear(rect,padre,iconos); u.SetLayeredWindowAttributes(h,0,255,2); llenar(h); print('attr despues',px()); u.DestroyWindow(h)
h=u.CreateWindowExW(0x80000|0x80,'EscribaFondo',None,0x90000000,0,0,1024,768,None,None,esc._instancia,None)
u.SetLayeredWindowAttributes(h,0,255,2); llenar(h); print('primer nivel',px())
u.SetParent(h,padre); time.sleep(.3); print('popup en progman',px()); u.SetWindowLongPtrW(h,-16,0x50000000); u.SetWindowPos(h,iconos,0,0,1024,768,0x70); llenar(h); print('luego child',px()); u.DestroyWindow(h)
