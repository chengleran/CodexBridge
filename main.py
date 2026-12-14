import os,sys,ctypes,threading,queue
from pathlib import Path
from settings import STATE, CONFIG, Problem, read

def gui():
    import tkinter as tk
    from tkinter import messagebox
    import setup_bridge as b
    import pythoncom
    try:ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except OSError:pass
    root=tk.Tk()
    root.title('Codex Bridge  ·  本地模型路由')
    root.resizable(False,False)
    root.configure(bg='#f4f7f8')
    root.iconbitmap(str(Path(__file__).with_name('bridge.ico')))
    font='Microsoft YaHei UI'
    ink='#132e37'
    teal='#006b61'
    muted='#49646e'
    bg='#f4f7f8'
    scale=root.winfo_fpixels('1i')/96
    def px(x):return round(scale*x)
    def label(parent,text,sz=10,fg=ink,bold=False,**kw):
        w=tk.Label(parent,text=text,font=(font,sz,'bold' if bold else 'normal'),bg=parent.cget('bg'),
                   fg=fg,justify='left',anchor='w',wraplength=px(430),**kw)
        w.pack(fill='x')
        return w
    header=tk.Frame(root,bg='#113842',padx=px(25),pady=px(19))
    header.pack(fill='x')
    label(header,'CODEX  /  BRIDGE     1.0',9,'#87e8d2',True)
    label(header,'在同一条对话里切换模型',17,'white',True,pady=px(4))
    label(header,'ChatGPT    +    DeepSeek Flash    /    V4 Pro',10,'#d1e7ec')
    body=tk.Frame(root,bg=bg,padx=px(25),pady=px(19))
    body.pack(fill='both',expand=True)
    label(body,'DeepSeek API Key',11,ink,True)
    label(body,'官方接口  ·  api.deepseek.com',9,muted,pady=px(3))
    box=tk.Frame(body,bg='#96afb3',padx=1,pady=1)
    box.pack(fill='x',pady=px(7))
    key=tk.Entry(box,show='●',bd=0,relief='flat',font=('Consolas',12),width=43,fg=ink,insertbackground=teal)
    key.pack(fill='x',ipady=px(9),padx=0)
    label(body,'密钥由当前 Windows 账户加密保存。选择 DeepSeek 时会向其发送本轮对话上下文，按 API 用量计费。',9,muted)
    state=label(body,'',10,teal,pady=px(8),height=3)
    def button(text,fn,primary):
        w=tk.Button(body,text=text,command=fn,font=(font,11,'bold' if primary else 'normal'),bd=0,
                    fg='white' if primary else ink,bg=teal if primary else '#e1ebed',
                    activeforeground='white',activebackground='#164b54',cursor='hand2',relief='flat')
        w.pack(fill='x',ipady=px(6),pady=px(3))
        return w
    events=queue.Queue()
    busy=False
    def refresh():
        try:
            installed=b.active(b.parse(read(CONFIG)))
            action.config(text='更新密钥 / 修复路由' if installed else '验证密钥并一键配置',state='normal')
            if installed:
                undo.pack(fill='x',ipady=px(6),pady=px(3))
                status='路由运行中' if b.contact() else '路由未运行'
                state.config(text=status+'。留空可使用已保存的密钥修复路由。',fg=teal)
            else:
                undo.pack_forget()
                state.config(text='请先登录 Codex。配置时将备份设置，并添加 Windows 登录自启和开始菜单入口。',fg=teal)
        except Exception as e:
            state.config(text=str(e) if isinstance(e,Problem) else '读取配置失败，请检查文件权限。',fg='#a03625')
            action.config(state='disabled')
            undo.pack_forget()
    def worker(remove,value):
        pythoncom.CoInitialize()
        try:
            if remove:b.restore()
            else:b.install(value,lambda text:events.put(('progress',text)))
            events.put(('done','已恢复 ChatGPT 直连并移除密钥、自启和快捷方式。请重新打开 Codex。' if remove else
                        '配置完成！在 Codex 输入框的模型菜单中选择模型。若列表未刷新，请完全退出并重新打开 Codex 一次。'))
        except Exception as e:
            events.put(('error',str(e) if isinstance(e,Problem) else '操作未完成（'+type(e).__name__+'）。请检查文件权限或网络连接后重试。'))
        finally:pythoncom.CoUninitialize()
    def poll():
        nonlocal busy
        try:kind,text=events.get_nowait()
        except queue.Empty:
            root.after(90,poll)
            return
        if kind=='progress':
            state.config(text=text,fg=teal)
            root.after(90,poll)
            return
        busy=False
        key.config(state='normal')
        undo.config(state='normal')
        refresh()
        if kind=='done':key.delete(0,'end')
        state.config(text=text,fg=teal if kind=='done' else '#a03625')
    def begin(remove=False):
        nonlocal busy
        if busy or str(action.cget('state'))=='disabled':return
        if remove and not messagebox.askokcancel('恢复直连','将关闭此路由并删除本工具保存的密钥和自启项。请先等正在生成的回复完成。',parent=root):return
        value=key.get().strip()
        if not remove and not value and not STATE.exists():
            state.config(text='请先粘贴自己的 DeepSeek API Key。',fg='#a03625')
            return
        busy=True
        for w in (key,action,undo):w.config(state='disabled')
        state.config(text='正在处理，请稍候…',fg=teal)
        threading.Thread(target=worker,args=(remove,value),daemon=True).start()
        root.after(90,poll)
    action=button('验证密钥并一键配置',begin,True)
    undo=button('恢复 ChatGPT 直连',lambda:begin(True),False)
    refresh()
    root.bind('<Return>',lambda _:begin())
    root.protocol('WM_DELETE_WINDOW',lambda:None if busy else root.destroy())
    root.update_idletasks()
    root.geometry('+%d+%d'%(max(0,(root.winfo_screenwidth()-root.winfo_width())//2),max(0,(root.winfo_screenheight()-root.winfo_height())//2)))
    key.focus_set()
    root.mainloop()

if __name__=='__main__':
    if sys.argv[1:]==['--serve']:
        try:
            import asyncio,gateway
            asyncio.run(gateway.serve())
        except Exception:sys.exit(1)
    else:
        import win32event,win32api
        handle=win32event.CreateMutex(None,False,r'Local\CodexBridgeControl1')
        if win32api.GetLastError()==183:
            ctypes.windll.user32.MessageBoxW(None,'配置窗口已经打开。','Codex Bridge',64)
        else:gui()
