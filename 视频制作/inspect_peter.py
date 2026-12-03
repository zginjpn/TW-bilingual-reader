import ctypes,os,sys,time,tkinter as tk
from pathlib import Path
try: ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception: pass
sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'jp-translator'))
os.environ['JP_TRANSLATOR_FONT_SIZE']='24'
import ui_wakuro
from ebook import load_book
def pump(r,s=0.2):
    e=time.time()+s
    while time.time()<e: r.update(); time.sleep(0.02)
root=tk.Tk(); root.tk.call('tk','scaling',96/72); app=ui_wakuro.WakuroApp(root)
root.geometry('1920x1040+0+0'); pump(root,0.8)
app.source_var.set('English'); app._on_source_change(); app.target_var.set('日本語'); app._on_target_change()
book=load_book(r'D:\TW_demo\books\The_Tale_of_Peter_Rabbit_en.epub')
app.ebook=book; app._source_text='\n\n'.join(b.text for b in book.blocks if b.kind=='text')
app._start_ebook_translation(book)
e=time.time()+120
while app._busy and time.time()<e: pump(root,0.05)
pump(root,0.5)
print('pairs',len(app.pairs),'blocks',len(book.blocks))
for i,p in enumerate(app.pairs[:18]):
    print(i,'para',p.get('para'),'|',p['source'][:55],'|',p['target'][:55])
print('images:')
for bi,b in enumerate(book.blocks):
    if b.kind=='image': print(' image block',bi,'alt',b.alt,'size',len(b.data))
root.destroy()
