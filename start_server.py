import subprocess, time, sys

proc = subprocess.Popen(
    [r'C:\Users\john\AppData\Local\Programs\Python\Python312\python.exe', 'run_ui.py', '--mock'],
    cwd=r'C:\Users\john\Documents\ClaudeUSEpc\ava',
    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True
)
time.sleep(4)
proc.terminate()
out = proc.stdout.read()
sys.stdout.write(out[:3000])
sys.stdout.flush()
