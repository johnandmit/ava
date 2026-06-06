import subprocess, time, threading, sys

proc = subprocess.Popen(
    [r'C:\Users\john\AppData\Local\Programs\Python\Python312\python.exe', 'run_ui.py', '--mock'],
    cwd=r'C:\Users\john\Documents\ClaudeUSEpc\ava',
    stdout=open('ui_boot.log','w'), stderr=subprocess.STDOUT
)

# Wait for server to come up
time.sleep(5)

# Hit the health endpoint
import urllib.request
try:
    r = urllib.request.urlopen('http://localhost:8765/health', timeout=3)
    print('HEALTH:', r.read().decode())
except Exception as e:
    print('HEALTH FAIL:', e)

# Hit root
try:
    r2 = urllib.request.urlopen('http://localhost:8765/', timeout=3)
    body = r2.read().decode()
    print('ROOT OK, size:', len(body))
    print('has marked.js:', 'marked.min.js' in body)
    print('has highlight.js:', 'highlight.min.js' in body)
except Exception as e:
    print('ROOT FAIL:', e)

proc.terminate()

# Print log
try:
    log = open('ui_boot.log').read()
    print('--- SERVER LOG ---')
    print(log[:2000])
except: pass
