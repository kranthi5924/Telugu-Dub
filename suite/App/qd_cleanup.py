"""Delete only a confirmed, closed QuickDub Trash project."""
from pathlib import Path
import json, shutil, stat, os

def check(root, target, info, current=None):
    root, target = Path(root).absolute(), Path(target).absolute()
    if root.resolve()!=root or target.parent!=root or target.resolve()!=target or not target.is_dir():
        raise ValueError('Expected a project folder directly inside Projects.')
    if current and Path(current).resolve().is_relative_to(target):
        raise ValueError('Close this project before deleting it.')
    def safe(p):
        s=p.lstat()
        if stat.S_ISLNK(s.st_mode) or getattr(s,'st_file_attributes',0)&0x400 or p.is_mount():
            raise ValueError('Linked files or folders found. Review the project manually.')
        return s
    safe(target)
    project=target/'Project.json'
    safe(project)
    obj=json.loads(project.read_text(encoding='utf-8-sig'))
    if not isinstance(obj.get('rows'),list) or info(target).get('status')!='Trash':
        raise ValueError('Only projects currently in Trash can be deleted.')
    if obj.get('video') and (target/obj['video']).resolve().is_relative_to(target):
        raise ValueError('Move the original video out of this project before deleting it.')
    files=[]
    def fail(exc):raise exc
    for base,dirs,names in os.walk(target,onerror=fail):
        for name in dirs+names:
            p=Path(base)/name
            s=safe(p)
            files.append((str(p.relative_to(target)),s.st_size,s.st_mtime_ns,s.st_ino))
    return target,sorted(files)

def remove(root, target, info, current, confirmed):
    fresh=check(root,target,info,current)
    if fresh!=confirmed:raise ValueError('Project changed. Review it again.')
    shutil.rmtree(fresh[0])

def show(parent,projects,pm,state,refresh):
    import tkinter as tk
    from tkinter import messagebox as mb,ttk
    w=tk.Toplevel(parent)
    w.title('QuickDub  /  Trash')
    w.geometry('680x375')
    w.transient(parent)
    w.configure(bg='#19191c')
    tk.Label(w,text='Trash',font=('Segoe UI',16,'bold'),fg='white',bg='#19191c').pack(anchor='w',padx=18,pady=12)
    tk.Label(w,text='Restore from View all → Trash. Permanent deletion cannot be undone.',fg='#f5c69c',bg='#19191c').pack(anchor='w',padx=18)
    tree=ttk.Treeview(w,columns=('name','folder'),show='headings',selectmode='browse')
    tree.heading('name',text='Project')
    tree.heading('folder',text='Folder')
    tree.pack(fill='both',expand=True,padx=18,pady=12)
    items={}
    def reload():
        tree.delete(*tree.get_children())
        items.clear()
        for x in pm.catalog(projects):
            if x['status']=='Trash':
                items[tree.insert('','end',values=(x['name'],x['d'].name))]=x
        if not items:tree.insert('','end',values=('Trash is empty',''))
        delete.config(state='disabled')
    def purge():
        if state.get('busy') or not tree.selection():return
        x=items.get(tree.selection()[0])
        if not x:return
        try:
            snapshot=check(projects,x['d'],pm.info,state.get('path'))
            path,files=snapshot
            prompt=f"Delete {x['name']} permanently?\n\n{path}\n\nAll contents ({sum(f[1] for f in files)/1048576:.1f} MB), including takes, subtitles, previews, exports and any other files in this folder, will be removed. This bypasses the Recycle Bin."
            if not mb.askyesno('Delete permanently',prompt,parent=w,icon='warning',default='no'):return
            if state.get('busy'):return
            remove(projects,path,pm.info,state.get('path'),snapshot)
            reload()
            refresh()
        except Exception as exc:mb.showerror('Trash',str(exc),parent=w)
    delete=tk.Button(w,text='Delete permanently',command=purge,bg='#aa2929',fg='white',padx=10,pady=5)
    delete.pack(side='right',padx=18,pady=(0,12))
    tk.Button(w,text='Close',command=w.destroy,padx=12,pady=5).pack(side='right',pady=(0,12))
    tree.bind('<<TreeviewSelect>>',lambda e:delete.config(state='normal' if tree.selection() and tree.selection()[0] in items else 'disabled'))
    reload()
    w.grab_set()
