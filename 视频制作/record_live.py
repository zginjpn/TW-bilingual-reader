"""Record two real mouse-driven clips of TW (text demo / e-book demo)."""
import ctypes, json, os, shutil, subprocess, sys, threading, time, tkinter as tk
from pathlib import Path
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    try: ctypes.windll.user32.SetProcessDPIAware()
    except Exception: pass
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'jp-translator'))
os.environ['JP_TRANSLATOR_FONT_SIZE'] = '24'
import pyautogui
import imageio_ffmpeg
import ui_wakuro
from ebook import load_book

HERE = Path(__file__).resolve().parent
OUT = HERE / 'live'; OUT.mkdir(exist_ok=True)
DEMO = Path(r'D:\TW_demo')
FF = imageio_ffmpeg.get_ffmpeg_exe()
SAMPLE_JA = '円を直径で2つに分けると、それぞれの形は半円になります。'


class SilentTTS:
    """Visual read-aloud state; the actual voice is mixed in post."""
    def stop(self): pass
    def speak(self, text, lang='ja'):
        time.sleep(1.4)
        return ''
    def shutdown(self): pass


def pump(root, sec=0.3):
    end = time.time() + sec
    while time.time() < end:
        root.update(); time.sleep(0.02)


def start_rec(name, ox, oy, w, h, duration):
    raw = OUT / f'{name}_raw.mp4'
    cmd = [FF, '-y', '-hide_banner', '-loglevel', 'error',
           '-f', 'gdigrab', '-framerate', '30',
           '-offset_x', str(ox), '-offset_y', str(oy),
           '-video_size', f'{w}x{h}', '-draw_mouse', '1',
           '-i', 'desktop', '-t', str(duration),
           '-c:v', 'libx264', '-preset', 'ultrafast', '-crf', '18',
           '-pix_fmt', 'yuv420p', str(raw)]
    return raw, subprocess.Popen(cmd, creationflags=0x08000000)


class CursorTrack(threading.Thread):
    def __init__(self, t0):
        super().__init__(daemon=True)
        self.t0 = t0
        self.stop_flag = False
        self.points = []

    def run(self):
        while not self.stop_flag:
            t = time.time() - self.t0
            x, y = pyautogui.position()
            self.points.append([round(t, 3), int(x), int(y)])
            time.sleep(1 / 30)

    def stop(self):
        self.stop_flag = True
        self.join(timeout=1)


def ja_then_other(pair):
    """「日本語 → 英語など」の順になるように (text, lang, text2, lang2) を返す。"""
    source = pair.get('source', '') or ''
    target = pair.get('target', '') or ''
    src_lang = pair.get('source_lang', 'ja')
    tgt_lang = pair.get('target_lang', 'en')
    if src_lang == 'ja':
        return source, src_lang, target, tgt_lang
    if tgt_lang == 'ja':
        return target, tgt_lang, source, src_lang
    return source, src_lang, target, tgt_lang


def main():
    root = tk.Tk(); root.tk.call('tk', 'scaling', 96.0 / 72.0)
    app = ui_wakuro.WakuroApp(root)
    app._tts = SilentTTS()
    # temporary wheel binding for the recording (the app has no explicit one)
    app.preview_text.bind('<MouseWheel>', lambda e: (
        app.preview_text.yview_scroll(int(-e.delta / 120) * 2, 'units'), 'break')[1])
    root.geometry('1920x1040+0+0'); root.attributes('-topmost', True)
    pump(root, 1.0); root.focus_force(); pump(root, 0.4)
    ox, oy = root.winfo_rootx(), root.winfo_rooty()
    cw, ch = root.winfo_width(), root.winfo_height()
    print('window', ox, oy, cw, ch)
    meta = {}

    # ---------------- clip 1
    app._set_input(ui_wakuro.SAMPLE_TEXT)
    app.convert()
    end = time.time() + 30
    while app._busy and time.time() < end:
        pump(root, 0.05)
    pump(root, 0.5)
    app._set_input(''); pump(root, 0.5)
    sample = (ox + 575 + 30, oy + 102 + 16)
    convert = (ox + 18 + 94, oy + 96 + 22)

    raw1, p1 = start_rec('live1', ox, oy, cw, ch, 12.5)
    t0 = time.time(); track = CursorTrack(t0); track.start()
    time.sleep(0.7)
    root.lift(); root.focus_force(); pump(root, 0.2)
    pyautogui.moveTo(*sample, duration=0.55); time.sleep(0.1)
    pyautogui.click(); t_sample = time.time() - t0
    pump(root, 0.9)
    pyautogui.moveTo(*convert, duration=0.6); time.sleep(0.1)
    pyautogui.click(); t_convert = time.time() - t0
    pump(root, 3.0)
    pyautogui.moveTo(ox + 220, oy + 225, duration=0.6); time.sleep(0.1)
    pyautogui.click(); t_read = time.time() - t0
    pump(root, 2.8)
    p1.wait(timeout=25); track.stop()
    (OUT / 'cursor1.json').write_text(json.dumps(track.points), encoding='utf-8')
    print('live1', round(t_sample,2), round(t_convert,2), round(t_read,2), 'size', raw1.stat().st_size)
    ja1, ja1_lang, other1, other1_lang = (
        ja_then_other(app.pairs[0]) if app.pairs else (SAMPLE_JA, 'ja', '', 'en'))
    meta['live1'] = dict(t_sample=t_sample, t_convert=t_convert, t_read=t_read,
                         tts=ja1, tts_lang=ja1_lang,
                         tts2=other1, tts2_lang=other1_lang)

    # ---------------- clip 2
    app.source_var.set('English'); app._on_source_change()
    app.target_var.set('日本語'); app._on_target_change()
    book = load_book(str(DEMO / 'books' / 'The_Tale_of_Peter_Rabbit_en.epub'))
    app.ebook = book
    app._source_text = '\n\n'.join(b.text for b in book.blocks if b.kind == 'text')
    app._start_ebook_translation(book)
    end = time.time() + 180
    while app._busy and time.time() < end:
        pump(root, 0.05)
    pump(root, 0.6)
    target_idx = 8
    target_tag = f'p{target_idx}t'
    target_line = None
    for ln in range(1, 200):
        if target_tag in app.preview_text.tag_names(f'{ln}.0'):
            target_line = ln
            break
    if target_line:
        app.preview_text.see(f'{target_line}.0'); pump(root, 0.3)
        app.preview_text.yview_scroll(-14, 'units'); pump(root, 0.3)
    print('peter pairs', len(app.pairs), 'target line', target_line,
          'tts', app.pairs[target_idx]['target'][:50])

    raw2, p2 = start_rec('live2', ox, oy, cw, ch, 12.0)
    t0 = time.time(); track = CursorTrack(t0); track.start()
    time.sleep(0.7)
    root.lift(); root.focus_force(); pump(root, 0.2)
    pyautogui.moveTo(ox + 700, oy + 600, duration=0.5); pump(root, 0.2)
    for _ in range(8):
        ctypes.windll.user32.mouse_event(0x0800, 0, 0, -120, 0); pump(root, 0.09)
    pump(root, 0.6)
    t_scroll = time.time() - t0
    # find the target line after scrolling; scroll a bit more if needed
    click_pt = None; tts_text = app.pairs[target_idx].get('target', '')
    for attempt in range(8):
        for ln in range(1, 200):
            if target_tag not in app.preview_text.tag_names(f'{ln}.0'):
                continue
            info = app.preview_text.dlineinfo(f'{ln}.0')
            if not info:
                continue
            y = app.doc_text.winfo_rooty() + info[1] + info[3] // 2
            if 230 < y - oy < 850:
                click_pt = (app.doc_text.winfo_rootx() + info[0] + 140, y)
                print('click line', ln, click_pt)
                break
        if click_pt:
            break
        ctypes.windll.user32.mouse_event(0x0800, 0, 0, -120, 0); pump(root, 0.25)
    if click_pt is None:
        click_pt = (ox + 300, oy + 400)
    pyautogui.moveTo(*click_pt, duration=0.6); time.sleep(0.1)
    pyautogui.click(); t_read = time.time() - t0
    pump(root, 2.6)
    p2.wait(timeout=25); track.stop()
    (OUT / 'cursor2.json').write_text(json.dumps(track.points), encoding='utf-8')
    print('live2', round(t_scroll,2), round(t_read,2), 'size', raw2.stat().st_size)
    ja2, ja2_lang, other2, other2_lang = ja_then_other(app.pairs[target_idx])
    meta['live2'] = dict(t_scroll=t_scroll, t_read=t_read,
                         tts=ja2, tts_lang=ja2_lang,
                         tts2=other2, tts2_lang=other2_lang)
    (OUT / 'live_meta.json').write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding='utf-8')

    # 動画用の 1024x555 / 30fps フレームを自動生成
    for clip, dur in (('live1', 11.5), ('live2', 11.2)):
        d = OUT / f'{clip}_frames'
        shutil.rmtree(d, ignore_errors=True)
        d.mkdir()
        subprocess.run([FF, '-y', '-hide_banner', '-loglevel', 'error',
                        '-ss', '0.4', '-t', str(dur), '-i', str(OUT / f'{clip}_raw.mp4'),
                        '-vf', 'scale=1024:555', '-r', '30', '-q:v', '2',
                        str(d / 'f_%04d.jpg')], check=True)
        print('frames', clip, len(list(d.glob('*.jpg'))))
    root.destroy()


if __name__ == '__main__':
    main()
