import ctypes,os,sys,time,tkinter as tk
from pathlib import Path
try: ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception: pass
sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'jp-translator'))
os.environ['JP_TRANSLATOR_FONT_SIZE']='24'
import pyautogui, ui_wakuro
def pump(r,s=0.3):
    e=time.time()+s
    while time.time()<e: r.update(); time.sleep(0.02)
class T:
    def stop(self): pass
    def speak(self,t,l='ja'): time.sleep(1); return ''
    def shutdown(self): pass
root=tk.Tk(); root.tk.call('tk','scaling',96/72); app=ui_wakuro.WakuroApp(root); app._tts=T()
root.geometry('1920x1040+0+0'); root.attributes('-topmost',True); root.focus_force(); pump(root,1)
ox,oy=root.winfo_rootx(),root.winfo_rooty()
app._set_input(('これはテスト用の長い文章です。\n'*120)); pump(root,0.5)
hits=[]
app.preview_text.bind('<MouseWheel>', lambda e: (hits.append(e.delta), app.preview_text.yview_scroll(int(-e.delta/120)*2,'units'), 'break')[1])
print('before',app.preview_text.yview(),'focus',root.focus_get())
pyautogui.moveTo(ox+500,oy+500,duration=0.2); pyautogui.click(); pump(root,0.3)
print('after click focus',root.focus_get())
pyautogui.scroll(-3); pump(root,0.6)
print('after scroll',app.preview_text.yview(),'hits',hits)
pyautogui.scroll(-3); pump(root,0.6)
print('after scroll2',app.preview_text.yview(),'hits',hits)
root.destroy()
