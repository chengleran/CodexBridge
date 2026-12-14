import json, os, secrets, socket
from pathlib import Path
import win32crypt

ROOT = Path(os.environ['LOCALAPPDATA'])/'CodexBridge'
CONFIG = Path(os.environ.get('CODEX_HOME') or Path.home()/'.codex')/'config.toml'
EXE = ROOT/'CodexBridge.exe'
STATE = ROOT/'local.json'
KEY = ROOT/'key.dpapi'
CATALOG = ROOT/'models.json'

class Problem(Exception):
    pass

def read_key():
    return win32crypt.CryptUnprotectData(KEY.read_bytes(), None,None,None,1)[1].decode('ascii')

def protect(key):
    return win32crypt.CryptProtectData(key.encode('ascii'),'CodexBridge',None,None,None,1)

def local():
    return json.loads(STATE.read_bytes())

def create_state():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0))
        return json.dumps({'port':sock.getsockname()[1], 'token':secrets.token_urlsafe(32),
                           'config':str(CONFIG)}).encode()

def url():
    conf=local()
    return f"http://127.0.0.1:{conf['port']}/{conf['token']}/v1"

def read(path):
    return path.read_bytes() if path.exists() else None

def write(path, data, expected):
    if read(path)!=expected:
        raise Problem('文件在操作期间发生变化，请重新打开程序。')
    if data==expected:
        return
    if data is None:
        path.unlink()
        return
    tmp=path.with_name('.bridge-'+secrets.token_hex(9)+'.tmp')
    try:
        tmp.write_bytes(data)
        if read(path)!=expected:
            raise Problem('文件在操作期间发生变化，请重新打开程序。')
        os.replace(tmp,path)
    finally:
        tmp.unlink(missing_ok=True)
