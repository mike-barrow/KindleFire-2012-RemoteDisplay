"""Common USB transport and optional private Xvfb browser session."""
import io, os, re, secrets, socket, struct, subprocess as sp, sys, tempfile, time
from pathlib import Path
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from PIL import ImageGrab

DEFAULT_FPS = 30
DEFAULT_QUALITY = 85

def adb(*args, timeout=10):
    return sp.check_output(['adb','-d',*args], text=True, timeout=timeout, stderr=sp.STDOUT).strip()

def action(message):
    if message == b'ok\n':
        return []
    if message in (b'up\n', b'down\n'):
        return ['click','--repeat','3','4' if message==b'up\n' else '5']
    match = re.fullmatch(rb'tap (\d{1,4}) (\d{1,3})\n',message)
    if match:
        x,y=map(int,match.groups())
        if x<1024 and y<600:
            return ['mousemove',str(x),str(y),'click','1']
    raise ValueError('Invalid viewer response or disconnected cable')

def packet(frame,last,quality=DEFAULT_QUALITY):
    if frame.size not in ((1024,600),(768,450)):
        raise ValueError('Unexpected screen size')
    if last is not None and frame.tobytes() == last.tobytes():
        return bytes(4)
    # The installed viewer accepts at most one MiB per JPEG.
    while True:
        output=io.BytesIO()
        frame.save(output,'JPEG',quality=quality,subsampling=2 if frame.width==768 else 0)
        data=output.getvalue()
        if len(data)<=1024*1024:
            return struct.pack('!I',len(data))+data
        if quality<=50:
            raise ValueError('Frame exceeds viewer buffer')
        quality-=10


def delay(fps,elapsed,idle):
    # Count capture, input, USB and decode time toward the frame budget.
    rate=min(fps,8) if idle else fps
    return max(0.0,1.0/rate-elapsed)


class Rates:
    def __init__(self):
        self.start=time.monotonic()
        self.total=self.changed=self.octets=0
        self.capture=self.encode=self.roundtrip=0.0

    def sample(self,begin,captured,encoded,acked,size):
        self.total+=1
        if size>4:
            self.changed+=1
            self.octets+=size
            self.capture+=captured-begin
            self.encode+=encoded-captured
            self.roundtrip+=acked-encoded
        seconds=acked-self.start
        if seconds>=5:
            report=(f'{self.changed/seconds:.1f} changed fps | {self.total/seconds:.1f} polls/s'
                    f' | {self.octets/seconds/1e6:.2f} MB/s')
            if self.changed:
                ms=1000/self.changed
                report+=(f' | capture+scale {ms*self.capture:.1f} ms'
                         f' | JPEG {ms*self.encode:.1f} ms'
                         f' | sent-to-reply {ms*self.roundtrip:.1f} ms')
            print(report)
            self.__init__()


def prepare_viewer():
    base=Path(__file__).resolve().parent
    sp.run(['sha256sum','-c','Pebble.apk.sha256'],cwd=base,check=True)
    if adb('shell','getprop','ro.product.model')!='KFOT':
        raise SystemExit('Connect one KFOT via USB and enable ADB.')
    installed=adb('shell','dumpsys','package','local.pebble.display')
    if not re.search(r'\bversionCode=5\b',installed):
        sp.run(['adb','-d','install','--no-streaming','-r',str(base/'Pebble.apk')],check=True)


def stream(conn,browser,mode="normal",source=None):
    conn.settimeout(6)
    with conn.makefile('rb') as replies:
        if replies.readline(32)!=b'PEBBLE1\n':
            raise ValueError('Viewer did not answer')
        if source is None:
            print('Kindle connected. Tap to click, swipe vertically to scroll. Ctrl+C stops the desktop.')
        else:
            print('Kindle connected. Ctrl+C stops sharing.')
        if source is None and os.environ.pop("PEBBLE_POWER_TEST", "") == "1":
            sp.Popen([sys.executable, "-u", str(Path(__file__).with_name("power.py")),
                      "active", "120", "--wait"])
        menu_allowed = mode == "overlay"
        fps=getattr(source,'fps',DEFAULT_FPS)
        quality=getattr(source,'quality',DEFAULT_QUALITY)
        depth=getattr(source,'pipeline',2)
        stats=Rates() if getattr(source,'stats',False) else None
        changed_at=time.monotonic()
        print(f'Target {fps} fps, JPEG quality {quality}, pipeline {depth}. Idle polling up to 8 Hz.')
        pending=deque()

        def read_reply():
            # One serial reader timestamps each FIFO response while capture runs.
            return replies.readline(32),time.monotonic()

        def consume():
            nonlocal changed_at,menu_allowed
            future,begin,captured,encoded,size=pending.popleft()
            reply,acked=future.result()
            if stats:
                stats.sample(begin,captured,encoded,acked,size)
            if reply!=b'ok\n':
                changed_at=acked
            if reply == b'slide-lock\n':
                if menu_allowed:
                    menu_allowed=False
                    try:
                        adb('shell','input','keyevent','82',timeout=4)
                        print('Kindle reported the swipe lock. Sent Menu once.')
                    except sp.SubprocessError:
                        print('Menu key failed. Swipe the Kindle manually.')
            else:
                args=action(reply)
                if source is not None:
                    args=source.inputs(args)
                if args:
                    menu_allowed=False
                    sp.run(['xdotool',*args],check=True)

        last=None
        with ThreadPoolExecutor(max_workers=1) as reader:
            while browser is None or browser.poll() is None:
                # No unbounded backlog if the tablet is slower than the target.
                while pending and (len(pending)>=depth or pending[0][0].done()):
                    consume()
                begin=time.monotonic()
                frame=source.capture() if source is not None else ImageGrab.grab(xdisplay=os.environ['DISPLAY'])
                captured=time.monotonic()
                payload=packet(frame,last,quality)
                encoded=time.monotonic()
                conn.sendall(payload)
                pending.append((reader.submit(read_reply),begin,captured,encoded,len(payload)))
                last=frame
                if len(payload)>4:
                    changed_at=encoded
                idle=encoded-changed_at>1
                if idle or depth==1:
                    while pending:
                        consume()
                pause=delay(fps,time.monotonic()-begin,idle)
                if pause:
                    time.sleep(pause)

def connect(browser,mode="normal",source=None):
    if adb('shell','getprop','ro.product.model')!='KFOT':
        raise ValueError('Expected a KFOT')
    name='pebble'+secrets.token_hex(16)
    with tempfile.TemporaryDirectory(dir='/tmp') as folder:
        path=folder+'/display'
        host='localfilesystem:'+path
        adb('forward',host,'localabstract:'+name)
        try:
            response=adb('shell','am','start','-S','-n','local.pebble.display/.Viewer','--es','channel',name,'--es','showLocked','yes' if mode=='overlay' else 'no')
            if 'Error' in response or 'Exception' in response:
                raise ValueError(response)
            # Android starts the listener on a worker thread.
            time.sleep(1.5)
            with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as conn:
                conn.connect(path)
                stream(conn,browser,mode,source)
        finally:
            try: adb('forward','--remove',host,timeout=3)
            except sp.SubprocessError: pass

def main(browser_bin,url,mode="normal"):
    import qrcode
    profile=Path.home()/'.local/share/pebble-display'
    if 'chromium' in Path(browser_bin).name and Path('/snap/bin/chromium').exists():
        profile=Path.home()/'snap/chromium/common/pebble-display'
    profile.mkdir(parents=True,exist_ok=True,mode=0o700)
    if not url:
        qrcode.make('Pebble display USB test - no login required').save(str(profile/'test.png'))
        page=profile/'test.html'
        page.write_text('''<!doctype html><meta charset="utf-8"><title>Pebble USB test</title>
<style>body{background:#0c2633;color:white;margin:0;font:22px sans-serif;display:flex;align-items:center;
justify-content:center;height:100vh;gap:54px}img{width:360px;image-rendering:pixelated}h1{margin:12px 0}
button{border:0;background:#86efd3;color:#0c2633;font:bold 23px sans-serif;padding:18px 28px;border-radius:12px}
small{color:#86efd3;letter-spacing:3px}</style>
<img src="test.png"><div><small>PEBBLE / USB</small><h1>Display test</h1>
<p>Scan the code with your phone.<br>It contains plain text only.</p>
<button onclick="this.textContent='Touch works ✓'">Tap to check touch</button></div>''')
        url=page.as_uri()
    wm=sp.Popen(['openbox'])
    browser=sp.Popen([browser_bin,'--ozone-platform=x11','--user-data-dir='+str(profile/'chrome'),
        '--no-first-run','--no-default-browser-check','--disable-background-mode','--disable-sync',
        '--disable-gpu','--kiosk',url])
    try:
        while browser.poll() is None:
            try: connect(browser,mode)
            except (OSError,ValueError,sp.SubprocessError) as err:
                print('Display interrupted:',getattr(err,'output',None) or str(err))
                print('Wake/unlock and reconnect the KFOT. Retrying in 5 seconds.')
                time.sleep(5)
        if browser.returncode:
            raise SystemExit('Browser exited with status '+str(browser.returncode))
    except KeyboardInterrupt:
        print('Closing Pebble desktop.')
    finally:
        for proc in (browser,wm):
            if proc.poll() is None:
                proc.terminate()
                try: proc.wait(6)
                except sp.TimeoutExpired: proc.kill()

if __name__=='__main__':
    main(*sys.argv[1:])
