import subprocess, time, urllib.request, sys, os

# Start server in background, redirect output to log
log_path = r'C:\Users\john\Documents\ClaudeUSEpc\ava\ui_boot.log'
proc = subprocess.Popen(
    [r'C:\Users\john\AppData\Local\Programs\Python\Python312\python.exe', 'run_ui.py', '--mock'],
    cwd=r'C:\Users\john\Documents\ClaudeUSEpc\ava',
    stdout=open(log_path, 'w'),
    stderr=subprocess.STDOUT,
    creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if sys.platform=='win32' else 0
)

print(f'Server PID: {proc.pid}')
open('server_pid.txt','w').write(str(proc.pid))

# Poll until up or 10s
for i in range(20):
    time.sleep(0.5)
    try:
        r = urllib.request.urlopen('http://localhost:8765/health', timeout=1)
        print(f'UP after {(i+1)*0.5:.1f}s: {r.read().decode()}')
        break
    except:
        pass
else:
    print('Server did not come up in 10s')

# Test endpoints
for url, label in [
    ('http://localhost:8765/health', 'health'),
    ('http://localhost:8765/', 'root'),
]:
    try:
        r = urllib.request.urlopen(url, timeout=3)
        body = r.read().decode()
        print(f'{label}: {len(body)} bytes')
        if label == 'root':
            print(f'  marked.js: {"marked.min.js" in body}')
            print(f'  highlight.js: {"highlight.min.js" in body}')
            print(f'  updateKeyCountDisplay: {"updateKeyCountDisplay" in body}')
    except Exception as e:
        print(f'{label} FAIL: {e}')

print('done')
