"""
Android Bug Report Assistant  (single file)
-------------------------------------------
1) EXTRACT   : pulls the bug report from the phone with ADB (your Bug_ReportV2 window)
2) ANALYZE   : filters the log by fault category, masks sensitive data, applies simple rules
3) COPY      : builds a ready message (prompt + description + findings + excerpt) for ChatGPT
Run:  python BugReport_Assistant.py      (Python 3 + Tkinter, adb in PATH, USB debugging on)
"""
import os
import re
import time
import zipfile
import threading
import subprocess
import tkinter as tk
from tkinter import ttk, scrolledtext, filedialog
from datetime import datetime

SAVE_FOLDER = "reports"
os.makedirs(SAVE_FOLDER, exist_ok=True)

# =====================================================================
# 1) LOG FILTER
# =====================================================================
# threadtime line: MM-DD HH:MM:SS.mmm [UID] PID TID L Tag: message
LOG_RE = re.compile(r'^(\d{2}-\d{2})\s+(\d{2}:\d{2}:\d{2}\.\d{3})\s+(?:(\S+)\s+)?(\d+)\s+(\d+)\s+'
                    r'([VDIWEFA])\s+(.+?)\s*:\s(.*)$')
RANK = {'V': 0, 'D': 1, 'I': 2, 'W': 3, 'E': 4, 'F': 5, 'A': 5}

# serious events that are always kept, whatever the fault category is
CRITICAL = re.compile(r'FATAL EXCEPTION|ANR in|WATCHDOG|am_crash|am_anr|Fatal signal|SIGSEGV|SIGABRT|'
                      r'kernel panic|tombstone', re.I)

# keywords per fault category (edit freely)
CATEGORIES = {
    'Camera':    r'camera|cameraserver|camerahal|cam_|mmcamera|V4L2',
    'Network':   r'wifi|wlan|wpa_supplicant|netd|ConnectivityService|dhcp|NetworkMonitor',
    'Bluetooth': r'bluetooth|bt_|btif|bluedroid',
    'SIM':       r'telephony|RILJ|rild|SimCard|UiccController|radio',
    'Audio':     r'audio|AudioFlinger|AudioPolicy|tinyalsa|mixer|pcm_',
    'Reboot':    r'watchdog|kernel panic|reboot|shutdown|last_kmsg|pstore|BootReceiver|boot\.reason|PS_HOLD',
    'Battery':   r'battery|BatteryStats|thermal|charger|healthd|temperature',
}


def read_report(path):
    """Text of the bug report: the largest .txt inside the zip, or the file itself if it is plain text."""
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as z:
            txts = [i for i in z.infolist() if i.filename.endswith('.txt')]
            main = max(txts, key=lambda i: i.file_size)
            return z.read(main).decode('utf-8', errors='replace')
    return open(path, encoding='utf-8', errors='replace').read()


def filter_lines(text, category, min_level='W', context=2, critical_context=8, max_lines=400):
    cat_re = re.compile(CATEGORIES[category], re.I)
    lines = text.splitlines()
    picked = {}                                   # line index -> priority
    for i, line in enumerate(lines):
        m = LOG_RE.match(line)
        if not m:
            continue
        level, tag, msg = m.group(6), m.group(7), m.group(8)
        critical = bool(CRITICAL.search(line))
        if critical or (RANK[level] >= RANK[min_level] and cat_re.search(tag + ' ' + msg)):
            w = critical_context if critical else context
            pr = (10 if critical else 0) + RANK[level]
            for j in range(max(0, i - w), min(len(lines), i + w + 1)):
                picked[j] = max(picked.get(j, 0), pr if j == i else pr - 1)
    out, seen, count = [], {}, {}
    for i in sorted(picked):                       # collapse exact repeats, keep a counter
        m = LOG_RE.match(lines[i])
        key = (m.group(7), m.group(8)) if m else lines[i]
        if key in seen:
            count[key] += 1
            continue
        seen[key] = True
        count[key] = 1
        out.append((i, key, picked[i]))
    if len(out) > max_lines:                       # keep the most important lines, restore time order
        out = sorted(sorted(out, key=lambda t: -t[2])[:max_lines])
    result = [lines[i] + (f'   [x{count[k]}]' if count[k] > 1 else '') for i, k, _ in out]
    return result, {'total': len(lines), 'kept': len(result)}


# =====================================================================
# 2) MASK SENSITIVE DATA  (applied before anything is shown or copied)
# =====================================================================
MASKS = [
    (re.compile(r'[\w.+-]+@[\w-]+\.[\w.-]+'), '<EMAIL>'),
    (re.compile(r'\b(?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}\b'), '<MAC>'),
    (re.compile(r'\b(?:\d{1,3}\.){3}\d{1,3}\b'), '<IP>'),
    (re.compile(r'(?i)(serial(?:no)?\s*[:=]\s*)\S+'), r'\1<SERIAL>'),
    (re.compile(r'/storage/emulated/\d+/\S*'), '/storage/emulated/0/<PATH>'),
    (re.compile(r'(?<![\d.:-])\d{15}(?![\d.:-])'), '<IMEI>'),
    (re.compile(r'(?i)(?:(?<![\w.:\-])\+\d{9,14}\b|(?<![\d.:\-x])0\d{9,10}(?![\d.:\-])|'
                r'(?<=number=)\+?\d{7,15}|(?<=phone=)\+?\d{7,15}|(?<=address=)\+?\d{7,15})'), '<PHONE>'),
]


def mask(text):
    for pattern, repl in MASKS:
        text = pattern.sub(repl, text)
    return text


# =====================================================================
# 3) SIMPLE RULES  (id, category, pattern, probable cause, checks, weight)
# =====================================================================
RULES = [
    ('CAM-01', 'Camera', r'Permission Denial.*camera|SecurityException.*camera|Lacking privileges.*camera',
     'رفض صلاحية الكاميرا للتطبيق', 'مراجعة صلاحيات التطبيق | تجربة كاميرا النظام | مسح بيانات التطبيق', 3),
    ('CAM-02', 'Camera', r'camera.*(service|server).*(died|crash)|DeadObjectException.*camera',
     'توقف خدمة الكاميرا في النظام', 'إعادة التشغيل | تحديث النظام | فحص وحدة الكاميرا', 3),
    ('CAM-03', 'Camera', r'(failed|unable|error).*(open|connect).*camera|camera.*(hal|driver).*(fail|error)',
     'فشل فتح الكاميرا من طبقة العتاد', 'فحص وحدة الكاميرا والتوصيلات | تحديث النظام', 3),
    ('NET-01', 'Network', r'4-Way Handshake failed|WRONG_KEY|AUTH_FAILED|ASSOC_REJECT',
     'فشل مصادقة الواي فاي', 'نسيان الشبكة وإعادة الاتصال | فحص الراوتر', 3),
    ('NET-02', 'Network', r'dhcp.*(timeout|timed out|fail|NAK)',
     'فشل الحصول على IP من الراوتر', 'إعادة تشغيل الراوتر | تجربة IP ثابت', 2),
    ('NET-03', 'Network', r'NetworkMonitor.*(valid(ation)? fail|no internet)|captive',
     'متصل بالشبكة بلا إنترنت فعلي', 'فحص DNS | تجربة شبكة أخرى', 2),
    ('NET-04', 'Network', r'(wlan|wcnss|cnss).*(firmware|subsystem restart|crash|SSR)',
     'عطل في برنامج تشغيل الواي فاي أو الفيرموير', 'تحديث النظام | فحص عتاد الواي فاي', 3),
    ('SIM-01', 'SIM', r'RADIO_NOT_AVAILABLE|rild.*(died|crash)',
     'عدم توفر المودم أو توقف خدمة الراديو', 'إعادة التشغيل | فحص IMEI', 3),
    ('SIM-02', 'SIM', r'CARDSTATE_ABSENT|SIM_STATE_ABSENT|SIM_ABSENT',
     'الهاتف لا يتعرف على الشريحة', 'تنظيف الشريحة والحامل | تجربة شريحة أخرى', 3),
    ('AUD-01', 'Audio', r'(audioserver|AudioFlinger).*(died|dead)|audio.*(hal|server).*died',
     'توقف خدمة الصوت', 'إعادة التشغيل | تحديث النظام', 3),
    ('AUD-02', 'Audio', r'pcm_(write|open).*(fail|error)|Unable to open PCM|cannot open.*mixer',
     'فشل فتح جهاز الصوت أو الكتابة إليه', 'فحص السماعة وشريحة الصوت | اختبار بسماعات خارجية', 3),
    ('REB-01', 'Reboot', r'WATCHDOG KILLING SYSTEM PROCESS|Blocked in (handler|monitor)',
     'تعليق خدمة نظام وقتلها (Watchdog)', 'تحديد الخدمة المعلّقة | فحص التطبيقات الجديدة | الإقلاع الآمن', 3),
    ('REB-02', 'Reboot', r'kernel panic|pstore|last_kmsg',
     'انهيار في نواة النظام (Kernel Panic)', 'قراءة last_kmsg | فحص الذاكرة والعتاد', 3),
    ('REB-03', 'Reboot', r'boot\.reason.*(shutdown|battery|watchdog|panic)|PS_HOLD|Hard Reset',
     'سبب الإقلاع المسجل يدل على إغلاق مفاجئ', 'مراجعة قيمة sys.boot.reason | فحص منظومة الطاقة', 2),
    ('BAT-01', 'Battery', r'(critical|high|over).*temperature|temperature.*(too high|critical)|overheat',
     'ارتفاع حرارة الجهاز أو البطارية', 'فحص البطارية والشاحن | إيقاف التطبيقات المستهلكة', 2),
    ('BT-01', 'Bluetooth', r'(bluetooth|btif|bt_).*(enable|init).*(fail|error)|bluetooth.*(crash|died)',
     'فشل تشغيل البلوتوث', 'إعادة ضبط إعدادات الشبكة | تحديث النظام', 2),
    ('GEN-01', 'any', r'FATAL EXCEPTION', 'تعطل تطبيق بسبب استثناء غير معالج', 'مراجعة سطر Process | مسح بيانات التطبيق', 2),
    ('GEN-02', 'any', r'ANR in', 'تطبيق لا يستجيب (ANR)', 'فحص حمل المعالج والذاكرة | مسح بيانات التطبيق', 2),
    ('GEN-03', 'any', r'Fatal signal|SIGSEGV|SIGABRT|tombstone', 'تعطل في كود أصلي (Native Crash)', 'تحديد العملية المتعطلة | تحديث النظام', 3),
]
RULES = [(i, c, re.compile(p, re.I), cause, steps, w) for i, c, p, cause, steps, w in RULES]


def analyze(lines, category, top=3):
    found = []
    for rid, cat, rx, cause, steps, w in RULES:
        if cat not in (category, 'any'):
            continue
        hits = [l for l in lines if rx.search(l)]
        if hits:
            found.append({'id': rid, 'cause': cause, 'steps': steps, 'hits': len(hits),
                          'score': w * min(len(hits), 5), 'evidence': hits[:3]})
    return sorted(found, key=lambda f: -f['score'])[:top]


# =====================================================================
# 4) MESSAGE FOR CHATGPT
# =====================================================================
PROMPT = (
    "أنت خبير في تحليل تقارير أخطاء أندرويد (Bug Report) وتساعد فني صيانة هواتف.\n"
    "وصف المشكلة: {desc}\n\n"
    "المطلوب:\n"
    "1) لخّص المشكلة في جملتين.\n"
    "2) اذكر الأسباب المحتملة (ثلاثة على الأكثر) مرتبة من الأرجح إلى الأقل، ومع كل سبب الأسطر الدالة عليه "
    "ودرجة ثقتك (عالية/متوسطة/منخفضة).\n"
    "3) اقترح خطوات فحص وإصلاح مرتبة من الأقل تدخلاً إلى الأكثر، ونبّه عند أي خطوة تفقد بيانات العميل.\n\n"
    "القواعد: لا تستنتج سبباً لا تسنده الأسطر المرفقة. إن كانت الأدلة غير كافية فقل ذلك صراحة. "
    "لا تجزم بعطل عتادي بل اذكره احتمالاً يستلزم فحص القطعة. اكتب بالعربية المبسطة.\n")


def build_message(desc, findings, excerpt):
    pre = '\n'.join(f"- {f['id']}: {f['cause']} ({f['hits']} سطر)" for f in findings) or '- لا شيء'
    return (PROMPT.format(desc=desc or 'غير محدد') + "\nنتيجة الفحص الأولي بالقواعد:\n" + pre +
            "\n\nمقتطفات السجل:\n" + '\n'.join(excerpt) + "\n")


# =====================================================================
# 5) WINDOW  (same look as Bug_ReportV2 + analysis controls)
# =====================================================================
class BugReportExtractor:

    def __init__(self, root):
        self.root = root
        self.root.title("Android Bug Report Extractor")
        self.root.geometry("780x720")
        self.root.configure(bg="#1B1B1B")
        self.root.resizable(False, False)
        self.connected = False
        self.last_report = None
        self.message = ""
        self.build_ui()
        self.monitor_device()

    # ---------- UI ----------
    def build_ui(self):
        tk.Label(self.root, text="ANDROID BUG REPORT EXTRACTOR", bg="#1B1B1B", fg="white",
                 font=("Segoe UI", 16, "bold")).pack(pady=12)

        frame = tk.Frame(self.root, bg="#252526")
        frame.pack(fill="x", padx=20)
        self.device_label = tk.Label(frame, text="Device: Not Connected", bg="#252526", fg="white", anchor="w")
        self.device_label.pack(fill="x", padx=15, pady=8)
        self.version_label = tk.Label(frame, text="Android Version: -", bg="#252526", fg="white", anchor="w")
        self.version_label.pack(fill="x", padx=15)

        self.status_label = tk.Label(self.root, text="Waiting", bg="#1B1B1B", fg="#FFC107", font=("Segoe UI", 11))
        self.status_label.pack(pady=8)
        self.percent_label = tk.Label(self.root, text="0%", bg="#1B1B1B", fg="#CCCCCC", font=("Segoe UI", 10))
        self.percent_label.pack()
        self.progress = ttk.Progressbar(self.root, mode="determinate", maximum=100, length=500)
        self.progress.pack(pady=8)

        self.extract_btn = tk.Button(self.root, text="EXTRACT BUG REPORT", state="disabled", width=32, height=2,
                                     bg="#2D89EF", fg="white", relief="flat", command=self.extract_report)
        self.extract_btn.pack()

        # --- analysis controls ---
        opts = tk.Frame(self.root, bg="#1B1B1B")
        opts.pack(fill="x", padx=20, pady=(12, 0))
        tk.Label(opts, text="Fault type:", bg="#1B1B1B", fg="white").pack(side="left")
        self.category = ttk.Combobox(opts, values=list(CATEGORIES), state="readonly", width=12)
        self.category.current(0)
        self.category.pack(side="left", padx=8)
        tk.Label(opts, text="Problem description:", bg="#1B1B1B", fg="white").pack(side="left", padx=(12, 0))
        self.desc = tk.Entry(opts, bg="#252526", fg="white", insertbackground="white", relief="flat", width=42)
        self.desc.pack(side="left", padx=8, fill="x", expand=True)

        btns = tk.Frame(self.root, bg="#1B1B1B")
        btns.pack(pady=10)
        self.analyze_btn = tk.Button(btns, text="ANALYZE FILE...", width=22, height=1, bg="#3E9B4F", fg="white",
                                     relief="flat", command=self.pick_and_analyze)
        self.analyze_btn.pack(side="left", padx=6)
        self.copy_btn = tk.Button(btns, text="COPY FOR CHATGPT", width=22, height=1, bg="#9A6B3C", fg="white",
                                  relief="flat", state="disabled", command=self.copy_message)
        self.copy_btn.pack(side="left", padx=6)

        self.log = scrolledtext.ScrolledText(self.root, width=90, height=18, bg="#111111", fg="white",
                                             insertbackground="white")
        self.log.pack(padx=20, pady=10)
        self.write_log("Application started")

    # ---------- helpers (safe to call from worker threads) ----------
    def ui(self, fn, *a, **k):
        self.root.after(0, lambda: fn(*a, **k))

    def write_log(self, msg):
        t = datetime.now().strftime("%H:%M:%S")
        self.log.insert(tk.END, f"[{t}] {msg}\n")
        self.log.see(tk.END)

    def log_t(self, msg):
        self.ui(self.write_log, msg)

    def run_adb(self, cmd):
        try:
            return subprocess.run(cmd, capture_output=True, text=True).stdout.strip()
        except Exception:
            return ""

    # ---------- device monitor (every 2 s) ----------
    def get_device_info(self):
        out = self.run_adb(["adb", "devices"])
        for line in out.splitlines():
            if "\tdevice" in line:
                model = self.run_adb(["adb", "shell", "getprop", "ro.product.model"])
                version = self.run_adb(["adb", "shell", "getprop", "ro.build.version.release"])
                return model, version
        return None, None

    def monitor_device(self):
        model, version = self.get_device_info()
        if model:
            self.connected = True
            self.device_label.config(text=f"Device: {model}")
            self.version_label.config(text=f"Android Version: {version}")
            self.status_label.config(text="Device Ready", fg="#4CAF50")
            self.extract_btn.config(state="normal")
        else:
            self.connected = False
            self.device_label.config(text="Device: Not Connected")
            self.version_label.config(text="Android Version: -")
            self.status_label.config(text="Waiting For Device", fg="#FF9800")
            self.extract_btn.config(state="disabled")
        self.root.after(2000, self.monitor_device)

    def set_progress(self, value):
        self.progress["value"] = value
        self.percent_label.config(text=f"{value}%")

    # ---------- extraction ----------
    def extract_report(self):
        def task():
            try:
                self.ui(self.extract_btn.config, state="disabled")
                self.ui(self.set_progress, 0)
                self.ui(self.status_label.config, text="Extracting...", fg="#FFC107")
                now = datetime.now().strftime("%Y%m%d_%H%M%S")
                file = os.path.join(SAVE_FOLDER, f"bugreport_{now}")
                self.log_t("Starting extraction...")
                process = subprocess.Popen(["adb", "bugreport", file], stdout=subprocess.PIPE,
                                           stderr=subprocess.STDOUT, text=True)
                progress = 0
                while process.poll() is None:          # adb gives no real percentage: estimated bar
                    if progress < 95:
                        progress += 1
                        self.ui(self.set_progress, progress)
                    time.sleep(0.3)
                process.wait()
                self.ui(self.set_progress, 100)
                if process.returncode == 0:
                    self.ui(self.status_label.config, text="Completed", fg="#4CAF50")
                    self.log_t("Bug Report Completed")
                    path = file if os.path.exists(file) else file + ".zip"
                    self.last_report = path
                    self.log_t("Saved: " + path)
                    self.run_analysis(path)           # analyse right away with the selected fault type
                else:
                    self.ui(self.status_label.config, text="Failed", fg="red")
                    self.log_t("Extraction Failed")
            except Exception as e:
                self.log_t(str(e))
            finally:
                if self.connected:
                    self.ui(self.extract_btn.config, state="normal")
        threading.Thread(target=task, daemon=True).start()

    # ---------- analysis ----------
    def pick_and_analyze(self):
        path = filedialog.askopenfilename(initialdir=SAVE_FOLDER, title="Choose a bug report (zip or txt)")
        if path:
            self.last_report = path
            threading.Thread(target=self.run_analysis, args=(path,), daemon=True).start()

    def run_analysis(self, path):
        try:
            cat = self.category.get()
            desc = self.desc.get().strip()
            self.log_t(f"Analyzing ({cat})...")
            lines, st = filter_lines(read_report(path), cat)
            excerpt = mask('\n'.join(lines)).splitlines()
            findings = analyze(excerpt, cat)
            self.log_t(f"Log lines: {st['total']} -> {st['kept']} kept")
            for f in findings:
                self.log_t(f"[{f['id']}] {f['cause']}  (matches: {f['hits']})")
                self.log_t("    checks: " + f['steps'])
            if not findings:
                self.log_t("No rule matched: evidence in the excerpt is not enough.")
            self.message = build_message(desc, findings, excerpt)
            out = os.path.splitext(path)[0] + "_message.txt"
            with open(out, "w", encoding="utf-8") as fh:
                fh.write(self.message)
            self.log_t("Message saved: " + out)
            self.ui(self.copy_btn.config, state="normal")
            self.log_t("Press COPY FOR CHATGPT, paste it in the chat (or upload the full zip with the same prompt).")
        except Exception as e:
            self.log_t("Analysis error: " + str(e))

    def copy_message(self):
        self.root.clipboard_clear()
        self.root.clipboard_append(self.message)
        self.write_log("Message copied to clipboard")


if __name__ == "__main__":
    root = tk.Tk()
    BugReportExtractor(root)
    root.mainloop()
