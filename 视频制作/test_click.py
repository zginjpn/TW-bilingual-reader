import ctypes, os, sys, time, tkinter as tk
from pathlib import Path
try: ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception: pass
sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'jp-translator'))
os.environ['JP_TRANSLATOR_FONT_SIZE']='24'
import pyautogui, ui_wakuro

def pump(root,sec=0.3):
    end=time.time()+sec
    while time.time()<end: root.update(); time.sleep(0.02)

root=tk.Tk(); root.tk.call('tk','scaling',96/72)
app=ui_wakuro.WakuroApp(root); root.geometry('1920x1040+0+0'); root.attributes('-topmost',True)
pump(root,1); root.focus_force(); pump(root,0.5)
ox,oy=root.winfo_rootx(),root.winfo_rooty()
print('root',ox,oy,'size',root.winfo_width(),root.winfo_height())
print('text before',len(app._get_input()),'view',app._view,'focus',root.focus_get())
pyautogui.moveTo(575+30+ox,102+16+oy,duration=0.4); print('pos',pyautogui.position()); pyautogui.click(); pump(root,0.8)
print('after sample text',len(app._get_input()),'view',app._view,'placeholder',app._placeholder_active,'focus',root.focus_get())
pyautogui.click(); pump(root,0.8)
print('after sample2 text',len(app._get_input()),'view',app._view)
pyautogui.moveTo(18+94+ox,96+22+oy,duration=0.4); pyautogui.click(); pump(root,1.5)
print('after convert pairs',len(app.pairs),'view',app._view,'status',app.status_label.cget('text'))
root.destroy()
