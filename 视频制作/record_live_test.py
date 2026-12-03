import ctypes, os, sys, time, tkinter as tk, subprocess
from pathlib import Path
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    try: ctypes.windll.user32.SetProcessDPIAware()
    except Exception: pass
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'jp-translator'))
os.environ['JP_TRANSLATOR_FONT_SIZE']='24'
import pyautogui
import imageio_ffmpeg
import ui_wakuro

HERE=Path(__file__).resolve().parent
OUT=HERE/'live'; OUT.mkdir(exist_ok=True)

def pump(root, sec=0.3):
    end=time.time()+sec
    while time.time()<end:
        root.update(); time.sleep(0.02)

root=tk.Tk(); root.tk.call('tk','scaling',96.0/72.0)
app=ui_wakuro.WakuroApp(root)
root.geometry('1920x1040+0+0'); root.attributes('-topmost',True); root.focus_force()
pump(root,1.0)
ox,oy=root.winfo_rootx(),root.winfo_rooty(); cw,ch=root.winfo_width(),root.winfo_height()
print('window',ox,oy,cw,ch)

# warm cache
app._set_input(ui_wakuro.SAMPLE_TEXT)
app.convert(); end=time.time()+30
while app._busy and time.time()<end: pump(root,0.05)
pump(root,0.5); print('warm pairs',len(app.pairs))
app._set_input(''); pump(root,0.5)

def center(w):
    return (w.winfo_rootx()+w.winfo_width()//2, w.winfo_rooty()+w.winfo_height()//2)
sample=(575+30+ox,102+16+oy); conv=(18+94+ox,96+22+oy)
print('coords',sample,conv,'screen',pyautogui.size())

ff=imageio_ffmpeg.get_ffmpeg_exe(); raw=OUT/'test_raw.mp4'
cmd=[ff,'-y','-hide_banner','-loglevel','error','-f','gdigrab','-framerate','30',
     '-offset_x',str(ox),'-offset_y',str(oy),'-video_size',f'{cw}x{ch}','-draw_mouse','1',
     '-i','desktop','-t','9','-c:v','libx264','-preset','ultrafast','-crf','18','-pix_fmt','yuv420p',str(raw)]
p=subprocess.Popen(cmd, creationflags=0x08000000)
time.sleep(0.8)
root.lift(); root.focus_force(); pump(root,0.2)
pyautogui.moveTo(*sample,duration=0.5); time.sleep(0.15); pyautogui.click(); pump(root,1.0)
pyautogui.moveTo(*conv,duration=0.6); time.sleep(0.15); pyautogui.click(); pump(root,4.0)
# click first line (approx) after result
pyautogui.moveTo(ox+180, oy+260, duration=0.6); pyautogui.click(); pump(root,1.5)
p.wait(timeout=20)
pump(root,0.3)
print('recorded',raw, raw.exists(), raw.stat().st_size if raw.exists() else 0)
root.destroy()
