"""A warning the user agrees to: Yes stays locked for a few seconds first. Call it as warn.sure(...), the web page
swaps it for its own dialog."""
import tkinter as tk

WAIT_S = 3


def sure(title, text, parent=None):
    win = tk.Toplevel(parent, bg='#19191b')
    win.title(title)
    win.resizable(False, False)
    said = []
    look = dict(bg='#232325', fg='#ededed', activebackground='#2a2a2d', activeforeground='#ededed',
                disabledforeground='#85858b', relief='flat', borderwidth=0, width=10, pady=5, highlightthickness=1,
                highlightbackground='#2b2b2e', highlightcolor='#ededed')
    tk.Label(win, text=text, bg='#19191b', fg='#ededed', wraplength=420, justify='left').pack(padx=22, pady=(20, 16))
    row = tk.Frame(win, bg='#19191b')
    row.pack(anchor='e', padx=22, pady=(0, 16))
    yes = tk.Button(row, state='disabled', command=lambda: (said.append(True), win.destroy()), **look)
    no = tk.Button(row, text='Cancel', command=win.destroy, **look)
    yes.pack(side='left', padx=(0, 8))
    no.pack(side='left')
    win.bind('<Escape>', lambda e: win.destroy())

    def tick(left):
        if not win.winfo_exists():
            return
        if left:
            yes.configure(text='Yes (%d)' % left)
            win.after(1000, tick, left - 1)
        else:
            yes.configure(text='Yes', state='normal')
    over = win.master.winfo_toplevel()
    if over.winfo_viewable():           # a child of a hidden window would be hidden too
        win.transient(over)
        win.update_idletasks()
        win.geometry('+%d+%d' % (over.winfo_rootx() + (over.winfo_width() - win.winfo_reqwidth()) // 2,
                                 over.winfo_rooty() + (over.winfo_height() - win.winfo_reqheight()) // 3))
    try:
        win.wait_visibility()
        win.grab_set()
    except tk.TclError:                 # closed already, or another window holds the grab
        pass
    if win.winfo_exists():
        tick(WAIT_S)
        no.focus_force()
        win.wait_window()
    return bool(said)
