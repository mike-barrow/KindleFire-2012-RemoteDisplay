#!/usr/bin/env python3
"""Sample the KFOT battery over USB. No Android settings are changed."""
import argparse
import csv
from datetime import datetime
import os
from pathlib import Path
import re
import subprocess
import sys
import time

STATUS = {1:'unknown', 2:'charging', 3:'discharging', 4:'not charging', 5:'full'}


def query(serial, *args):
    return subprocess.check_output(['adb', '-s', serial, 'shell', *args],
                                   text=True, timeout=12).strip()


def read_sample(battery, power):
    values = dict(re.findall(r'^[ \t]*([\w ]+):[ \t]*([^\r\n]+)', battery, re.M))
    values = {k.strip():v.strip() for k,v in values.items()}
    level, scale = int(values['level']), int(values['scale'])
    if scale <= 0 or not 0 <= level <= scale or values.get('present') == 'false':
        raise ValueError('Battery level unavailable')
    state = re.search(r'\bmPowerState=(\d+)\b', power)
    screen = 'unknown'
    if state:
        screen = 'on' if int(state.group(1)) & 1 else 'off'
    elif 'SCREEN_ON_BIT' in power:
        screen = 'on'
    viewer = any("PebbleDisplay:USB" in line and 'activated' in line
                 for line in power.splitlines())
    return dict(percent=round(100*level/scale, 2), status=STATUS.get(int(values['status']), 'unknown'),
                usb=values.get('USB powered','unknown'), ac=values.get('AC powered','unknown'),
                screen=screen, viewer=viewer, mV=values.get('voltage',''),
                temp_tenths_C=values.get('temperature',''))


def valid(row, mode):
    if 'true' not in (row['usb'],row['ac']):
        return False
    if mode == 'active':
        return row['viewer'] and row['screen']=='on'
    return not row['viewer'] and row['screen']=='off'


def verdict(start, end, mode, minutes):
    delta = end - start
    if minutes < 60:
        return 'Short sample only. Use at least 60 minutes.'
    if delta <= -2:
        return 'NET LOSS. This setup is draining the battery.'
    if delta >= 2:
        return 'NET GAIN. The battery gained charge during this run.'
    if max(start, end) >= 90:
        return 'Inconclusive near full charge. Repeat starting around 40–80%.'
    if mode == 'idle':
        return 'No clear evidence of idle recharging. Extend the test.'
    return 'Approximately level. Extend to a full duty cycle before relying on continuous operation.'


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=('active','idle','status'))
    parser.add_argument('minutes',type=int,nargs='?',default=120)
    parser.add_argument('--wait', action='store_true',help='Wait five seconds for the viewer to settle.')
    args=parser.parse_args()
    if args.wait:
        time.sleep(5)
    if args.minutes < 1:
        parser.error('Duration must be positive.')
    serial=subprocess.check_output(['adb','-d','get-serialno'],text=True,timeout=12).strip()
    if not serial.startswith('D026') or query(serial,'getprop','ro.product.model')!='KFOT':
        raise ValueError('Connect only the KFOT and check adb devices.')
    def sample():
        return read_sample(query(serial,'dumpsys','battery'),query(serial,'dumpsys','power'))
    if args.mode=='status':
        print(sample())
        return
    os.umask(0o077)
    directory=Path.home()/'.local/state/pebble-display'
    directory.mkdir(parents=True,exist_ok=True)
    path=directory/(args.mode+datetime.now().strftime('-%Y%m%d-%H%M%S.csv'))
    print('Saving samples to',path,flush=True)
    with path.open('x',newline='') as out:
        start=time.monotonic()
        for minute in range(args.minutes+1):
            time.sleep(max(0,start+minute*60-time.monotonic()))
            row=sample()
            elapsed=time.monotonic()-start
            row.update(time=datetime.now().astimezone().isoformat(), elapsed_s=round(elapsed))
            if minute==0:
                initial=row['percent']
                writer=csv.DictWriter(out,fieldnames=list(row))
                writer.writeheader()
            writer.writerow(row)
            out.flush()
            pct=row['percent']
            print(f"{minute:4} min  {pct:g}%  {row['status']}  screen {row['screen']}  "
                  f"change {pct-initial:+g} points",flush=True)
            if not valid(row,args.mode) or elapsed > minute*60+35:
                raise ValueError('Interrupted or wrong power/screen state. Active needs v1.4 visible. Idle needs the session stopped and screen off. No verdict.')
            if pct <= 20 and args.mode=='active':
                raise ValueError('Low battery. Stop the display and charge the tablet. Monitor does not stop the viewer.')
        print(verdict(initial,pct,args.mode,elapsed/60))


if __name__=='__main__':
    try:
        main()
    except (OSError,KeyError,ValueError,subprocess.SubprocessError) as exc:
        sys.exit('Battery test stopped: '+str(exc))
    except KeyboardInterrupt:
        sys.exit('Stopped without a verdict.')
