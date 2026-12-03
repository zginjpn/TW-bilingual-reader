import os,sys,time,tkinter as tk
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'jp-translator'))
os.environ['JP_TRANSLATOR_FONT_SIZE']='24'
import ui_wakuro
from ebook import load_book
def pump(root,s=0.2):
    e=time.time()+s
    while time.time()<e: root.update(); time.sleep(0.02)
root=tk.Tk(); root.tk.call('tk','scaling',96/72); app=ui_wakuro.WakuroApp(root)
root.geometry('1920x1040+0+0'); pump(root,0.8)
app.source_var.set('English'); app._on_source_change(); app.target_var.set('日本語'); app._on_target_change()
book=load_book(r'D:\TW_demo\books\The_Tale_of_Peter_Rabbit_en.epub')
app.ebook=book; app._source_text='\n\n'.join(b.text for b in book.blocks if b.kind=='text')
app._start_ebook_translation(book)
e=time.time()+120
while app._busy and time.time()<e: pump(root,0.05)
pump(root,0.5)
print('pairs',len(app.pairs),'yview',app.preview_text.yview(),'mapped',app.preview_text.winfo_ismapped())
print('text root',app.preview_text.winfo_rootx(),app.preview_text.winfo_rooty(),app.preview_text.winfo_width(),app.preview_text.winfo_height())
print('scrollbar candidates:')
for w in app.preview_text.master.winfo_children():
    print(' ',w.__class__.__name__,w.winfo_rootx(),w.winfo_rooty(),w.winfo_width(),w.winfo_height(),w.winfo_ismapped())
app.preview_text.yview_moveto(0.5); pump(root,0.5); print('after moveto .5',app.preview_text.yview())
app.preview_text.yview_scroll(5,'pages'); pump(root,0.5); print('after scroll 5 pages',app.preview_text.yview())
app.preview_text.yview_scroll(5,'units'); pump(root,0.5); print('after scroll 5 units',app.preview_text.yview())
root.destroy()
