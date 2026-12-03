import ctypes, os, sys, time, tkinter as tk
from pathlib import Path
try: ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception: pass
sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'jp-translator'))
os.environ['JP_TRANSLATOR_FONT_SIZE']='24'
import pyautogui, ui_wakuro
from ebook import load_book

def pump(root,sec=0.3):
    end=time.time()+sec
    while time.time()<end: root.update(); time.sleep(0.02)
class T:
    def stop(self): pass
    def speak(self,text,lang='ja'): time.sleep(1.4); return ''
    def shutdown(self): pass
root=tk.Tk(); root.tk.call('tk','scaling',96/72)
app=ui_wakuro.WakuroApp(root); app._tts=T()
root.geometry('1920x1040+0+0'); root.attributes('-topmost',True)
pump(root,1); root.focus_force(); pump(root,0.5)
ox,oy=root.winfo_rootx(),root.winfo_rooty()
app.source_var.set('English'); app._on_source_change(); app.target_var.set('日本語'); app._on_target_change()
book=load_book(r'D:\TW_demo\books\The_Tale_of_Peter_Rabbit_en.epub')
app.ebook=book; app._source_text='\n\n'.join(b.text for b in book.blocks if b.kind=='text')
app._start_ebook_translation(book)
end=time.time()+180
while app._busy and time.time()<end: pump(root,0.05)
pump(root,0.6)
print('pairs',len(app.pairs),'yview',app.preview_text.yview())
imgs=app.preview_text.dump('1.0','end',image=True); print('imgs',len(imgs))
if imgs:
    idx=imgs[0][2]; app.preview_text.see(idx); pump(root,0.2); app.preview_text.yview_scroll(-12,'units'); pump(root,0.3)
print('after pos yview',app.preview_text.yview())
# move over text and scroll
pyautogui.moveTo(ox+700,oy+600,duration=0.3); pyautogui.click(); pump(root,0.4)
print('after activate yview',app.preview_text.yview())
pyautogui.scroll(-5); pump(root,1.0)
print('after wheel yview',app.preview_text.yview())
pyautogui.scroll(-5); pump(root,1.0)
print('after wheel2 yview',app.preview_text.yview())
# click a target line
for ln in range(1,80):
    tags=app.preview_text.tag_names(f'{ln}.0'); info=app.preview_text.dlineinfo(f'{ln}.0')
    if info and any(t.endswith('t') and t.startswith('p') for t in tags):
        y=app.doc_text.winfo_rooty()+info[1]+info[3]//2
        if 150<y-oy<900:
            x=app.doc_text.winfo_rootx()+info[0]+120
            print('click',ln,tags,(x,y),'statusbefore',app.status_label.cget('text'))
            pyautogui.moveTo(x,y,duration=0.3); pyautogui.click(); pump(root,0.3)
            print('after click1 status',app.status_label.cget('text'),'speech',app.speech_label.cget('text'))
            pyautogui.click(); pump(root,0.6)
            print('after click2 status',app.status_label.cget('text'),'speech',app.speech_label.cget('text'))
            break
# scrollbar drag test
print('before drag yview',app.preview_text.yview())
sx=ox+1840; sy=oy+300
pyautogui.moveTo(sx,sy,duration=0.2); pyautogui.mouseDown(); pyautogui.moveTo(sx,sy+300,duration=0.8); pyautogui.mouseUp(); pump(root,0.8)
print('after drag yview',app.preview_text.yview())
root.destroy()
