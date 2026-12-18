import io
import struct
from unittest import TestCase
from unittest.mock import Mock, patch
from PIL import Image
import display
import share


class MirrorTests(TestCase):
    def test_area(self):
        a=share.geometry('1024x600+896+600')
        self.assertEqual(a.checked((1920,1200)).box(),(896,600,1920,1200))
        self.assertEqual(a.touch(display.action(b'tap 0 0\n')),['mousemove','896','600','click','1'])
        with self.assertRaises(ValueError):
            a.checked((1920,1080))

    def test_list(self):
        sample='Monitors: 2\n 0: +*eDP-1 1920/301x1200/180+0+0 eDP-1\n 1: +HDMI-1 1280/300x800/200+1920+0 HDMI-1'
        self.assertEqual(share.monitors(sample),{'eDP-1':share.Area(0,0,1920,1200),'HDMI-1':share.Area(1920,0,1280,800)})

    def test_crop(self):
        frame=Image.new('RGB',(1920,1200),'red')
        area=share.Area(200,40,1024,600)
        frame.paste('green',area.box())
        self.assertEqual(share.render(frame,area).getcolors(),[(1024*600,(0,128,0))])

    def test_black_bars_and_touch(self):
        for size in ((1920,1200),(1920,1080),(600,1000)):
            a=share.Area(0,0,*size)
            output=share.render(Image.new('RGB',size,'white'),a)
            self.assertEqual(output.size,(1024,600))
            self.assertEqual(output.getbbox(),a.fit().box())
            self.assertEqual(a.touch(display.action(b'tap 0 0\n')),[])
            self.assertEqual(a.touch(display.action(b'tap 512 300\n'))[1:3],list(map(str,(size[0]//2,size[1]//2))))

    def test_resize_stops(self):
        with patch('share.grab',return_value=Image.new('RGB',(640,480))):
            with self.assertRaises(SystemExit):
                share.Mirror(share.Area(0,0,100,100),(1920,1200),None,False).capture()

    def test_stream(self):
        frame=Image.new('RGB',(1920,1200),'white')
        for touch in (False, True):
            mirror=share.Mirror(share.Area(200,100,1024,600),frame.size,None,touch)
            conn=Mock()
            conn.makefile.return_value=io.BytesIO(b'PEBBLE1\nslide-lock\ntap 30 60\ndown\n')
            with patch('share.grab',return_value=frame),patch('display.adb') as adb,patch('display.sp.run') as run,patch('display.time.sleep'):
                with self.assertRaisesRegex(ValueError,'disconnected'):
                    display.stream(conn,None,'overlay',mirror)
                adb.assert_called_once_with('shell','input','keyevent','82',timeout=4)
                first=conn.sendall.call_args_list[0].args[0]
                self.assertEqual(len(first)-4,struct.unpack('!I',first[:4])[0])
                self.assertEqual(Image.open(io.BytesIO(first[4:])).size,share.TABLET)
                self.assertEqual(conn.sendall.call_args.args[0],bytes(4))
                if touch:
                    self.assertEqual(run.call_args_list[0].args[0],['xdotool','mousemove','230','160','click','1'])
                    self.assertEqual(run.call_args_list[1].args[0][1:4],['mousemove','712','400'])
                else:
                    run.assert_not_called()


class RateTests(TestCase):
    def test_budget(self):
        self.assertEqual(display.DEFAULT_FPS,30)
        self.assertAlmostEqual(display.delay(30,.01,False),1/30-.01)
        self.assertEqual(display.delay(30,.040,False),0)
        self.assertAlmostEqual(display.delay(30,.01,True),.115)
        self.assertAlmostEqual(display.delay(5,.01,True),.19)

    def test_rates(self):
        with patch('display.time.monotonic',return_value=0), patch('builtins.print') as p:
            rates=display.Rates()
            for n in range(150):
                t=n/30
                rates.sample(t,t+.009,t+.012,t+1/30,100000)
            report=p.call_args.args[0]
            self.assertIn('30.0 changed fps',report)
            self.assertIn('3.00 MB/s',report)

    def test_packet_limit(self):
        import random
        pixels=random.Random(1).randbytes(1024*600*3)
        frame=Image.frombytes('RGB',(1024,600),pixels)
        payload=display.packet(frame,None,95)
        self.assertLessEqual(len(payload)-4,1024*1024)
        self.assertEqual(display.packet(frame,frame),bytes(4))

    def test_fast_mode(self):
        image=Image.new('RGB',(1920,1200),'white')
        area=share.Area(0,0,*image.size)
        fast=share.render(image,area,fast=True)
        self.assertEqual(fast.size,(768,450))
        self.assertEqual(Image.open(io.BytesIO(display.packet(fast,None)[4:])).size,fast.size)
        self.assertEqual(area.touch(display.action(b'tap 512 300\n'))[1:3],['960','600'])

    def test_bounded_pipeline(self):
        import threading
        for depth in (1,2):
            sent=[]
            release=threading.Event()
            class Link:
                def readline(self,n):
                    if not sent:
                        return b'PEBBLE1\n'
                    if not release.wait(1):
                        raise ValueError('stalled')
                    return b''
                def sendall(self,data):
                    sent.append(data)
                    if len(sent)==depth:
                        release.set()
            link=Link()
            conn=Mock()
            from contextlib import nullcontext
            conn.makefile.return_value=nullcontext(link)
            conn.sendall=link.sendall
            source=share.Mirror(share.Area(0,0,1024,600),(1024,600),None,False)
            source.pipeline=depth
            with patch('share.grab',return_value=Image.new('RGB',source.size)),patch('display.time.sleep'):
                with self.assertRaisesRegex(ValueError,'disconnected'):
                    display.stream(conn,None,source=source)
            self.assertEqual(len(sent),depth)
