"""Share a live X11 desktop, monitor or fixed region over the KFOT USB link."""
import argparse
import base64
import ctypes as ct
from dataclasses import dataclass
import io
import os
import re
import subprocess as sp
import sys
import time

from PIL import Image, ImageDraw, ImageGrab
import display

TABLET = (1024, 600)


@dataclass(frozen=True)
class Area:
    x: int
    y: int
    w: int
    h: int

    def checked(self, size):
        if (min(self.x, self.y) < 0 or min(self.w, self.h) < 1 or
                self.x+self.w > size[0] or self.y+self.h > size[1]):
            raise ValueError(f'{self} falls outside the {size[0]}x{size[1]} display')
        return self

    def __str__(self):
        return f'{self.w}x{self.h}+{self.x}+{self.y}'

    def box(self):
        return (self.x, self.y, self.x+self.w, self.y+self.h)

    def fit(self):
        scale = min(TABLET[0]/self.w, TABLET[1]/self.h)
        w,h = max(1,round(self.w*scale)),max(1,round(self.h*scale))
        return Area((1024-w)//2, (600-h)//2, w,h)

    def touch(self, args):
        if not args:
            return []
        fit = self.fit()
        if args[0]=='mousemove':
            x,y = int(args[1])-fit.x, int(args[2])-fit.y
            if not (0 <= x < fit.w and 0 <= y < fit.h):
                return []
            return ['mousemove',str(self.x+x*self.w//fit.w),
                    str(self.y+y*self.h//fit.h),*args[3:]]
        # The v1.4 viewer only reports a direction for swipes.
        return ['mousemove',str(self.x+self.w//2),str(self.y+self.h//2),*args]


def geometry(text):
    match=re.fullmatch(r'(\d+)x(\d+)\+(\d+)\+(\d+)',text)
    if not match:
        raise argparse.ArgumentTypeError('Use WIDTHxHEIGHT+LEFT+TOP')
    w,h,x,y=map(int,match.groups())
    return Area(x,y,w,h)


def monitors(output):
    result={}
    for line in output.splitlines():
        match=re.match(r'\s*\d+:\s+[+*]*([^ ]+)\s+(\d+)(?:/\d+)?x(\d+)(?:/\d+)?([+-]\d+)([+-]\d+)',line)
        if match:
            label=match[1]
            w,h,x,y=map(int,match.groups()[1:])
            result[label]=Area(x,y,w,h)
    return result


def choose(frame):
    # Draw on a frozen image so the selection overlay is never streamed.
    import tkinter as tk
    root=tk.Tk()
    root.withdraw()
    root.title('Drag over the area to share • Esc cancels')
    w,h=frame.size
    ratio=min(1.0,root.winfo_screenwidth()*.9/w,root.winfo_screenheight()*.80/h)
    pw,ph=max(1,int(w*ratio)),max(1,int(h*ratio))
    buf=io.BytesIO()
    frame.resize((pw,ph)).save(buf,'PNG')
    image=tk.PhotoImage(data=base64.b64encode(buf.getvalue()).decode('ascii'))
    canvas=tk.Canvas(root,width=pw,height=ph,highlightthickness=0,cursor='crosshair')
    canvas.pack()
    canvas.create_image(0,0,anchor='nw',image=image)
    outline=canvas.create_rectangle(0,0,0,0,outline='#00e9be',width=3)
    label=tk.Label(root,text='Drag a rectangle to share. Release to start. Esc cancels.',pady=8)
    label.pack()
    anchor=[]
    result=[]
    def drag(event):
        if not anchor:
            return
        x1,x2=sorted((anchor[0],min(pw,max(0,event.x))))
        y1,y2=sorted((anchor[1],min(ph,max(0,event.y))))
        canvas.coords(outline,x1,y1,x2,y2)
        l,t=round(x1*w/pw),round(y1*h/ph)
        area=Area(l,t,round(x2*w/pw)-l,round(y2*h/ph)-t)
        label.config(text=f'{area}    •    Release to start sharing    •    Esc cancels')
        return area
    def finish(event):
        area=drag(event)
        if area and min(area.w,area.h)>=8:
            result.append(area)
            root.destroy()
    def begin(event):
        anchor[:] = [event.x,event.y]
    canvas.bind('<ButtonPress-1>',begin)
    canvas.bind('<B1-Motion>',drag)
    canvas.bind('<ButtonRelease-1>',finish)
    root.bind('<Escape>',lambda e:root.destroy())
    root.deiconify()
    root.lift()
    root.focus_force()
    root.mainloop()
    if not result:
        raise SystemExit('Selection cancelled.')
    return result[0]


class Pointer:
    def __init__(self):
        lib=self.lib=ct.CDLL('libX11.so.6')
        lib.XOpenDisplay.argtypes=[ct.c_char_p]
        lib.XOpenDisplay.restype=ct.c_void_p
        lib.XDefaultRootWindow.argtypes=[ct.c_void_p]
        lib.XDefaultRootWindow.restype=ct.c_ulong
        lib.XQueryPointer.argtypes=[ct.c_void_p,ct.c_ulong]+[ct.c_void_p]*7
        lib.XCloseDisplay.argtypes=[ct.c_void_p]
        self.handle=lib.XOpenDisplay(None)
        if not self.handle:
            raise ValueError('Cannot open X display for cursor tracking.')
        self.root=lib.XDefaultRootWindow(self.handle)

    def position(self):
        fields=[ct.c_ulong(),ct.c_ulong(),ct.c_int(),ct.c_int(),ct.c_int(),ct.c_int(),ct.c_uint()]
        if self.lib.XQueryPointer(self.handle,self.root,*map(ct.byref,fields)):
            return fields[2].value,fields[3].value

    def close(self):
        self.lib.XCloseDisplay(self.handle)


def render(image, area, cursor=None, fast=False):
    fit=area.fit()
    target=TABLET
    if fast:
        # Same aspect ratio, so the existing viewer maps touches in logical coordinates.
        target=(768,450)
        w,h=max(1,round(fit.w*.75)),max(1,round(fit.h*.75))
        fit=Area((768-w)//2,(450-h)//2,w,h)
    part=image if area.box()==(0,0,*image.size) else image.crop(area.box())
    if part.size!=(fit.w,fit.h):
        method=getattr(Image,'Resampling',Image).BILINEAR
        part=part.resize((fit.w,fit.h),method)
    frame=Image.new('RGB',target)
    frame.paste(part,(fit.x,fit.y))
    if cursor:
        dx,dy=cursor[0]-area.x,cursor[1]-area.y
        if 0<=dx<area.w and 0<=dy<area.h:
            x,y=fit.x+dx*fit.w//area.w,fit.y+dy*fit.h//area.h
            ImageDraw.Draw(frame).polygon([(x,y),(x+1,y+16),(x+5,y+12),(x+9,y+18),
                                           (x+12,y+16),(x+8,y+10),(x+15,y+10)],fill='white',outline='black')
    return frame


def grab():
    try:
        frame=ImageGrab.grab(xdisplay=os.environ['DISPLAY'])
        return frame if frame.mode=='RGB' else frame.convert('RGB')
    except OSError as exc:
        raise SystemExit(f"Cannot capture X display {os.environ['DISPLAY']} ({exc}). Run in a terminal inside the X11 session as its owner.")


class Mirror:
    def __init__(self,area,size,pointer,touch,fast=False):
        self.fast=fast
        self.area,self.size,self.pointer,self.touch=area,size,pointer,touch

    def capture(self):
        frame=grab()
        if frame.size!=self.size:
            raise SystemExit('Display size changed. Restart sharing to confirm the new area.')
        return render(frame,self.area,self.pointer.position() if self.pointer else None,self.fast)

    def inputs(self,args):
        return self.area.touch(args) if self.touch else []


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--display',help='X display (defaults to this session)')
    group=parser.add_mutually_exclusive_group()
    group.add_argument('--region',type=geometry,help='WIDTHxHEIGHT+LEFT+TOP')
    group.add_argument('--monitor',help='monitor name from --list')
    group.add_argument('--list',action='store_true',help='list monitors and exit')
    group.add_argument('--select',action='store_true',help='drag a rectangle on a desktop preview')
    parser.add_argument('--touch',action='store_true',help='let tablet taps and swipes operate the desktop')
    parser.add_argument('--show-locked',action='store_true',help='dismiss a swipe-only lock as the display connects')
    parser.add_argument('--no-cursor',action='store_true',help='hide the pointer marker')
    parser.add_argument('--check',action='store_true',help='test in memory without USB or sharing')
    parser.add_argument('--fps',type=int,default=display.DEFAULT_FPS,help='maximum updates per second (1–60, default %(default)s)')
    parser.add_argument('--quality',type=int,default=display.DEFAULT_QUALITY,help='JPEG quality (40–95, default %(default)s)')
    parser.add_argument('--fast',action='store_true',help='send 768x450 with reduced colour detail for faster decoding')
    parser.add_argument('--pipeline',type=int,choices=(1,2),default=2,help='maximum outstanding frames (default 2, use 1 for comparison)')
    parser.add_argument('--stats',action='store_true',help='print five-second USB and processing statistics')
    args=parser.parse_args()
    if not 1<=args.fps<=60 or not 40<=args.quality<=95:
        parser.error('Use --fps 1–60 and --quality 40–95.')
    if args.display:
        os.environ['DISPLAY']=args.display
    if not os.environ.get('DISPLAY'):
        parser.error('No DISPLAY. Start this from a terminal inside your desktop or X2Go session.')
    if os.getenv('XDG_SESSION_TYPE')=='wayland' and not args.display:
        parser.error('Use an X11 or X2Go session. Native Wayland capture is unsupported.')
    size=grab().size
    print(f"X display {os.environ['DISPLAY']} • {size[0]}×{size[1]}")
    area=args.region or Area(0,0,*size)
    if args.monitor or args.list:
        info=monitors(sp.check_output(['xrandr','--listmonitors'],text=True))
        if args.list:
            for name,rect in info.items():
                print(name,rect)
            if not info:
                print('No named monitors. Use --select or --region.')
            return
        if args.monitor not in info:
            parser.error('Unknown monitor. Try --list or --region.')
        area=info[args.monitor]
    if args.select:
        area=choose(grab())
    area.checked(size)
    print('Source',area,'•', 'touch enabled' if args.touch else 'view only')
    pointer=None if args.no_cursor else Pointer()
    try:
        source=Mirror(area,size,pointer,args.touch,args.fast)
        source.fps,source.quality,source.stats=args.fps,args.quality,args.stats
        source.pipeline=args.pipeline
        source.capture()
        if args.check:
            print('Capture and scaling OK. Nothing sent.')
            return
        if args.show_locked:
            print('Swipe dismissal enabled. People nearby can see this area on the Kindle.')
        display.prepare_viewer()
        while True:
            try:
                display.connect(None,'overlay' if args.show_locked else 'normal',source)
            except (OSError,ValueError,sp.SubprocessError) as err:
                print('USB interrupted:',getattr(err,'output',None) or str(err))
                print('Retrying in 5 seconds. Ctrl+C stops sharing.')
                time.sleep(5)
    finally:
        if pointer:
            pointer.close()


if __name__=='__main__':
    try:
        main()
    except KeyboardInterrupt:
        print('Stopped sharing. Desktop left running.')
    except (ValueError,OSError,sp.SubprocessError,ImportError) as exc:
        sys.exit(str(exc))
