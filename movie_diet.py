"""
동영상 용량 줄이기 스크립트
- 파일 선택 창이 뜨면 동영상을 고르세요
- 같은 폴더에 "파일이름_result.mp4" 로 저장됩니다
- ffmpeg이 없으면 자동으로 설치합니다
"""

import subprocess
import os
import platform
import shutil
import zipfile
import urllib.request
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import threading


# ── ffmpeg 자동 설치 ───────────────────────────────────────────

# Windows 전용: ffmpeg을 스크립트 옆 ffmpeg_bin/ 폴더에 내려받아 씀
FFMPEG_LOCAL_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ffmpeg_bin")
FFMPEG_LOCAL_EXE = os.path.join(FFMPEG_LOCAL_DIR, "ffmpeg.exe")

# Windows용 ffmpeg 다운로드 URL (gyan.dev 정식 배포)
FFMPEG_ZIP_URL = "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip"


def ffmpeg_exe():
    """
    실제로 호출할 ffmpeg 경로 반환.
    PATH에 있으면 그걸 쓰고, 없으면 로컬에 내려받은 exe를 씀.
    """
    if shutil.which("ffmpeg"):
        return "ffmpeg"
    if os.path.isfile(FFMPEG_LOCAL_EXE):
        return FFMPEG_LOCAL_EXE
    return None


def install_ffmpeg_windows(progress_cb):
    """Windows: ffmpeg zip을 내려받아 ffmpeg_bin/ 에 압축 해제."""
    os.makedirs(FFMPEG_LOCAL_DIR, exist_ok=True)
    zip_path = os.path.join(FFMPEG_LOCAL_DIR, "ffmpeg.zip")

    try:
        progress_cb("ffmpeg 다운로드 중... (수십 MB, 잠시 기다려주세요)")
        urllib.request.urlretrieve(FFMPEG_ZIP_URL, zip_path)

        progress_cb("압축 해제 중...")
        with zipfile.ZipFile(zip_path, "r") as z:
            # zip 안에 ffmpeg-x.x-essentials_build/bin/ffmpeg.exe 가 있음
            for member in z.namelist():
                if member.endswith("bin/ffmpeg.exe"):
                    with z.open(member) as src, open(FFMPEG_LOCAL_EXE, "wb") as dst:
                        dst.write(src.read())
                    break

        os.remove(zip_path)  # zip 파일 정리

        if os.path.isfile(FFMPEG_LOCAL_EXE):
            progress_cb("✅ ffmpeg 설치 완료!")
            return True
        else:
            progress_cb("❌ 압축 해제 후 ffmpeg.exe를 찾지 못했습니다.")
            return False

    except Exception as e:
        progress_cb(f"❌ 설치 실패: {e}")
        return False


def install_ffmpeg_mac(progress_cb):
    """Mac: Homebrew로 설치 시도"""
    if shutil.which("brew") is None:
        progress_cb("❌ Homebrew가 없습니다. https://brew.sh 에서 먼저 설치해주세요.")
        return False
    progress_cb("brew install ffmpeg 실행 중... (시간이 걸릴 수 있어요)")
    r = subprocess.run(["brew", "install", "ffmpeg"], capture_output=True, text=True)
    if r.returncode == 0:
        progress_cb("✅ ffmpeg 설치 완료!")
        return True
    progress_cb(f"❌ 설치 실패:\n{r.stderr[-400:]}")
    return False


def ensure_ffmpeg(progress_cb):
    """ffmpeg이 없으면 OS에 맞게 자동 설치. 이미 있으면 즉시 True 반환."""
    if ffmpeg_exe():
        return True  # 이미 있음

    os_name = platform.system()
    progress_cb(f"ffmpeg을 찾지 못했습니다. 자동 설치를 시작합니다... (OS: {os_name})")

    if os_name == "Windows":
        return install_ffmpeg_windows(progress_cb)
    elif os_name == "Darwin":  # Mac
        return install_ffmpeg_mac(progress_cb)
    else:
        progress_cb("Linux입니다. 터미널에서 아래 명령어로 설치해주세요:\n  sudo apt install ffmpeg")
        return False


# ── 화질 옵션 ─────────────────────────────────────────────────
QUALITY = "medium"  # "high" / "medium" / "low"

CRF_MAP = {
    "high":   "20",  # 화질 우선,  용량 20~30% 감소
    "medium": "28",  # 균형,       용량 40~60% 감소  ← 기본값
    "low":    "35",  # 용량 우선,  용량 60~75% 감소
}


def make_output_path(input_file):
    """같은 폴더에 '파일이름_result.확장자' 경로 생성"""
    folder = os.path.dirname(input_file)
    name, ext = os.path.splitext(os.path.basename(input_file))
    return os.path.join(folder, f"{name}_result{ext}")


def compress_video(input_file, on_done, on_log):
    """
    별도 스레드에서 ffmpeg 압축 실행.
    on_done(success, message) 콜백으로 결과를 전달.
    on_log(msg) 콜백으로 진행 로그를 전달.
    """
    # ffmpeg 확인 및 자동 설치
    if not ensure_ffmpeg(on_log):
        on_done(False, "ffmpeg 설치에 실패했습니다.\n수동으로 설치 후 다시 시도해주세요.\nhttps://ffmpeg.org/download.html")
        return

    on_log("압축 시작...")
    output_file = make_output_path(input_file)
    crf = CRF_MAP.get(QUALITY, "28")

    cmd = [
        ffmpeg_exe(),
        "-i", input_file,
        "-vcodec", "libx264",
        "-crf", crf,
        "-preset", "slow",
        "-acodec", "aac",
        "-b:a", "128k",
        "-y",
        output_file
    ]

    result = subprocess.run(cmd, stderr=subprocess.PIPE, text=True)

    if result.returncode != 0:
        on_done(False, f"ffmpeg 오류:\n{result.stderr[-800:]}")
        return

    before = os.path.getsize(input_file)  / (1024 * 1024)
    after  = os.path.getsize(output_file) / (1024 * 1024)
    ratio  = (1 - after / before) * 100

    msg = (
        f"✅ 압축 완료!\n\n"
        f"저장 위치: {output_file}\n\n"
        f"압축 전: {before:.1f} MB\n"
        f"압축 후: {after:.1f} MB\n"
        f"절감률:  {ratio:.1f}%"
    )
    on_done(True, msg)


# ── GUI ───────────────────────────────────────────────────────
class App:
    def __init__(self, root):
        self.root = root
        root.title("동영상 용량 줄이기")
        root.resizable(False, False)
        root.geometry("440x280")

        # 파일 경로 표시
        self.path_var = tk.StringVar(value="파일을 선택하세요")
        tk.Label(root, text="선택된 파일:", anchor="w").pack(fill="x", padx=20, pady=(16, 2))
        tk.Label(root, textvariable=self.path_var, anchor="w",
                 wraplength=400, fg="#333", bg="#f0f0f0",
                 relief="sunken", padx=6, pady=4).pack(fill="x", padx=20)

        # 화질 선택
        frame = tk.Frame(root)
        frame.pack(fill="x", padx=20, pady=10)
        tk.Label(frame, text="화질 옵션:").pack(side="left")
        self.quality_var = tk.StringVar(value="medium")
        for val, label in [("high", "고화질"), ("medium", "균형"), ("low", "고압축")]:
            tk.Radiobutton(frame, text=label, variable=self.quality_var,
                           value=val).pack(side="left", padx=6)

        # 버튼
        btn_frame = tk.Frame(root)
        btn_frame.pack(pady=6)
        tk.Button(btn_frame, text="📂  파일 선택", width=14,
                  command=self.select_file).pack(side="left", padx=8)
        self.run_btn = tk.Button(btn_frame, text="▶  압축 시작", width=14,
                                 command=self.run, state="disabled")
        self.run_btn.pack(side="left", padx=8)

        # 로그 메시지 (ffmpeg 설치 진행 상황 등)
        self.log_var = tk.StringVar(value="")
        tk.Label(root, textvariable=self.log_var, anchor="w", fg="#555",
                 wraplength=400, justify="left").pack(fill="x", padx=20)

        # 진행 표시 바
        self.progress = ttk.Progressbar(root, mode="indeterminate")
        self.progress.pack(fill="x", padx=20, pady=(6, 0))

        self.input_file = None

        # 시작할 때 ffmpeg 유무를 미리 확인해서 상태 표시
        threading.Thread(target=self._check_ffmpeg_on_start, daemon=True).start()

    def _check_ffmpeg_on_start(self):
        if ffmpeg_exe():
            self.root.after(0, self.log_var.set, "✅ ffmpeg 확인됨 — 바로 사용 가능합니다.")
        else:
            self.root.after(0, self.log_var.set, "⚠️  ffmpeg 없음 — 압축 시작 시 자동 설치됩니다.")

    def select_file(self):
        path = filedialog.askopenfilename(
            title="동영상 파일 선택",
            filetypes=[("동영상 파일", "*.mp4 *.mov *.avi *.mkv *.wmv *.m4v"), ("모든 파일", "*.*")]
        )
        if path:
            self.input_file = path
            self.path_var.set(path)
            self.run_btn.config(state="normal")

    def run(self):
        if not self.input_file:
            return

        global QUALITY
        QUALITY = self.quality_var.get()

        # UI 잠금 + 진행 바 시작
        self.run_btn.config(state="disabled")
        self.progress.start(12)
        self.log_var.set("")

        # 압축은 별도 스레드에서 (UI가 멈추지 않도록)
        threading.Thread(
            target=compress_video,
            args=(self.input_file, self.on_done, self.on_log),
            daemon=True
        ).start()

    def on_log(self, msg):
        """스레드 → 메인 스레드로 로그 전달"""
        self.root.after(0, self.log_var.set, msg)

    def on_done(self, success, message):
        self.root.after(0, self._finish, success, message)

    def _finish(self, success, message):
        self.progress.stop()
        self.run_btn.config(state="normal")
        self.log_var.set("")
        if success:
            messagebox.showinfo("완료", message)
        else:
            messagebox.showerror("오류", message)


if __name__ == "__main__":
    root = tk.Tk()
    App(root)
    root.mainloop()