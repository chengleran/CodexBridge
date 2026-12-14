import os,sys,subprocess,json,time,re,hashlib,http.client,urllib.request,urllib.error
from pathlib import Path
from datetime import datetime
import tomlkit, pythoncom
from win32com.shell import shell, shellcon
from settings import ROOT,CONFIG,EXE,STATE,KEY,CATALOG,Problem,local,create_state,url,read,write,protect,read_key

def shortcuts():
    def folder(id):
        return Path(shell.SHGetFolderPath(0,id,None,0))
    return {folder(shellcon.CSIDL_STARTUP)/'CodexBridge.lnk':'--serve',
            folder(shellcon.CSIDL_PROGRAMS)/'CodexBridge.lnk':''}

def make_link(path,args):
    link=pythoncom.CoCreateInstance(shell.CLSID_ShellLink,None,pythoncom.CLSCTX_INPROC_SERVER,shell.IID_IShellLink)
    link.SetPath(str(EXE))
    link.SetWorkingDirectory(str(ROOT))
    link.SetArguments(args)
    link.SetDescription('Codex · DeepSeek 本地模型路由')
    link.QueryInterface(pythoncom.IID_IPersistFile).Save(str(path),0)

def run(args):
    return subprocess.run(args,cwd=ROOT,stdin=subprocess.DEVNULL,capture_output=True,
                          creationflags=subprocess.CREATE_NO_WINDOW,timeout=25)

def locate():
    ps=Path(os.environ['SystemRoot'])/'System32/WindowsPowerShell/v1.0/powershell.exe'
    try:
        result=run([str(ps),'-NoProfile','-NonInteractive','-Command',
               '[Console]::OutputEncoding=[Text.Encoding]::UTF8; (Get-AppxPackage -Name OpenAI.Codex | Select-Object -First 1).InstallLocation'])
        base=result.stdout.decode('utf-8-sig').strip()
        if base:
            candidate=Path(base)/'app/resources/codex.exe'
            if candidate.is_file():return candidate
    except (OSError,UnicodeError,subprocess.TimeoutExpired):
        pass
    for folder in os.get_exec_path():
        path=Path(folder.strip('"'))
        if path.is_absolute() and (path/'codex.exe').is_file():return path/'codex.exe'
    raise Problem('找不到 Codex。请安装 Windows 版 Codex，并先用 ChatGPT 登录一次。')

def get_models():
    codex=locate()
    status=run([str(codex),'login','status'])
    if status.returncode or b'chatgpt' not in (status.stdout+status.stderr).lower():
        raise Problem('请先在 Codex 中用 ChatGPT 登录，再点击配置。')
    args=[str(codex),'debug','models']
    try:
        result=run(args)
        models=json.loads(result.stdout)['models']
    except (subprocess.TimeoutExpired,ValueError,KeyError,TypeError):
        try:models=json.loads(run(args+['--bundled']).stdout)['models']
        except (ValueError,KeyError,TypeError):raise Problem('此版本无法导出模型目录，请更新 Codex 后重试。')
    models=[m for m in models if not m['slug'].startswith('deepseek')]
    base=next((m for m in models if m['slug'].startswith('gpt-') and m.get('visibility')=='list'),None)
    if not base:raise Problem('没有可用的 GPT 模型，请核对 ChatGPT 登录状态。')
    for m in models:m['prefer_websockets']=False
    extra=json.loads(Path(__file__).with_name('deepseek.json').read_bytes())
    for n,m in enumerate(extra):
        m['priority']=5+n
        # Reuse this client's local tool guidance, with the actual model identity.
        instructions=base['base_instructions']
        m['base_instructions']='You are '+m['display_name']+' by DeepSeek, running as a coding assistant in Codex. '+re.sub(
            r'^You are Codex, an agent based on GPT-[\w.-]+\. +','',instructions,count=1)
        m['model_messages']=None
    return json.dumps({'models':models+extra},ensure_ascii=False).encode()

class Direct(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args):return None

def validate(key):
    if not (key.startswith('sk-') and key.isascii() and key.isprintable() and ' ' not in key and len(key)>10):
        raise Problem('请粘贴以 sk- 开头的完整 DeepSeek API Key。')
    req=urllib.request.Request('https://api.deepseek.com/models',headers={'Authorization':'Bearer '+key})
    try:
        with urllib.request.build_opener(Direct()).open(req,timeout=15) as response:
            ids={m['id'] for m in json.load(response)['data']}
    except urllib.error.HTTPError as e:
        raise Problem('DeepSeek 验证失败（HTTP '+str(e.code)+'），请检查密钥和账户。')
    except (OSError,KeyError,ValueError,TypeError):
        raise Problem('暂时无法验证密钥，请检查到 api.deepseek.com 的网络连接。')
    if not {'deepseek-flash','deepseek-v4-pro'}<=ids:
        raise Problem('此密钥未列出所需的 Flash 和 V4 Pro 模型，请检查账户。')

def contact(stop=False):
    try:
        s=local()
        conn=http.client.HTTPConnection('127.0.0.1',s['port'],timeout=1)
        try:
            path='/'+s['token']+'/v1/'
            conn.request('POST' if stop else 'GET',path+('shutdown' if stop else 'health'))
            out=json.loads(conn.getresponse().read(512))
            if stop:return out.get('ok',False)
            return out.get('router')=='CodexBridge/1' and out.get('proof')==hashlib.sha256(s['token'].encode()).hexdigest()
        finally:conn.close()
    except (OSError,ValueError,KeyError,http.client.HTTPException):return False

def start():
    if contact():return
    env=dict(os.environ,PYINSTALLER_RESET_ENVIRONMENT='1')
    p=subprocess.Popen([str(EXE),'--serve'],cwd=ROOT,env=env,creationflags=subprocess.CREATE_NO_WINDOW)
    for _ in range(80):
        time.sleep(.25)
        if contact():return
        if p.poll() is not None:break
    raise Problem('路由未能启动，请检查端口占用、应用权限和安全软件。')

def parse(raw):
    try:return tomlkit.parse((raw or b'').decode('utf-8-sig'))
    except Exception:raise Problem('无法解析 Codex 的 config.toml，请检查文件格式。')

def active(c):
    if c.get('model_provider','openai')!='openai' or c.get('profile'):
        raise Problem('当前启用了其他提供商或配置档案。请先恢复默认 ChatGPT 配置。')
    if STATE.exists() and Path(local()['config'])!=CONFIG:
        raise Problem('本账户已绑定其他 Codex 配置目录，请在原目录恢复直连后再安装。')
    if 'openai_base_url' not in c and 'model_catalog_json' not in c:return False
    if STATE.exists() and c.get('openai_base_url')==url() and c.get('model_catalog_json')==CATALOG.as_posix():return True
    raise Problem('已检测到其他路由或模型目录。为保留现有设置，请先通过原工具恢复直连。')

def save_config(raw,text):
    data=text.encode('utf-8-sig' if (raw or b'').startswith(b'\xef\xbb\xbf') else 'utf-8')
    parse(data)
    if raw is not None:
        backup=ROOT/'backups'
        backup.mkdir(exist_ok=True)
        (backup/datetime.now().strftime('%Y%m%d-%H%M%S-%f.toml')).write_bytes(raw)
    CONFIG.parent.mkdir(parents=True,exist_ok=True)
    write(CONFIG,data,raw)

def install(key,progress):
    raw=read(CONFIG)
    c=parse(raw)
    was=active(c)
    ROOT.mkdir(parents=True,exist_ok=True)
    progress('正在检查 Codex 登录状态和可用模型…')
    catalog=get_models()
    progress('正在向 DeepSeek 验证密钥…')
    if not key and was:key=read_key()
    validate(key)
    progress('正在启动本地路由并检查连接…')
    changes=[]
    running=contact()
    def update(path,data):
        old=read(path)
        write(path,data,old)
        changes.append((path,data,old))
    try:
        if not STATE.exists():update(STATE,create_state())
        if not EXE.exists():update(EXE,Path(sys.executable).read_bytes())
        elif Path(sys.executable)!=EXE and EXE.read_bytes()!=Path(sys.executable).read_bytes():
            raise Problem('已安装不同版本的 CodexBridge，请先用原版本恢复直连并移除旧程序。')
        update(ROOT/'NOTICES.txt',Path(__file__).with_name('NOTICES.txt').read_bytes())
        update(CATALOG,catalog)
        update(KEY,protect(key))
        start()
        progress('正在备份设置，添加登录自启和开始菜单入口…')
        for path,args in shortcuts().items():
            old=read(path)
            if old and not was:raise Problem('开始菜单中已有同名快捷方式，请先核对。')
            make_link(path,args)
            changes.append((path,read(path),old))
        if not was:
            original=(raw or b'').decode('utf-8-sig')
            nl='\r\n' if '\r\n' in original else '\n'
            additions={'openai_base_url':url(),'model_catalog_json':CATALOG.as_posix()}
            text=''.join(k+' = '+json.dumps(v,ensure_ascii=False)+nl for k,v in additions.items())+original
            if not active(parse(text.encode())):raise Problem('配置校验失败。')
            save_config(raw,text)
    except Exception:
        if not running and contact():
            contact(True)
            time.sleep(.7)
        for path,current,old in reversed(changes):
            try:write(path,old,current)
            except (OSError,Problem):pass
        raise

def restore():
    raw=read(CONFIG)
    c=parse(raw)
    if not active(c):raise Problem('当前没有启用此程序的路由。')
    del c['openai_base_url'],c['model_catalog_json']
    if str(c.get('model','')).startswith('deepseek'):
        del c['model']
    text=c.as_string()
    if 'openai_base_url' in parse(text.encode()) or 'model_catalog_json' in parse(text.encode()):
        raise Problem('无法移除路由设置，请检查配置文件。')
    save_config(raw,text)
    for path in shortcuts():path.unlink(missing_ok=True)
    if contact():contact(True)
    KEY.unlink(missing_ok=True)
    CATALOG.unlink(missing_ok=True)
    STATE.unlink(missing_ok=True)
