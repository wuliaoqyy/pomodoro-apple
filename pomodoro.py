"""
苹果风格桌面番茄钟软件
使用 CustomTkinter 实现
圆形进度环 + 底部按钮布局
"""

import customtkinter as ctk
import tkinter as tk
from tkinter import messagebox
import threading
import time
import ctypes
import pystray
from pystray import MenuItem, Menu
import math


# ==================== Windows 窗口效果工具类 ====================

class WindowEffect:
    """Windows 平台窗口效果工具类"""

    @staticmethod
    def enable_glass_effect(hwnd):
        """启用毛玻璃效果"""
        try:
            DWMWA_MICA_EFFECT = 1029
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                hwnd,
                DWMWA_MICA_EFFECT,
                ctypes.byref(ctypes.c_int(1)),
                4
            )
        except Exception:
            pass

    @staticmethod
    def set_always_on_top(hwnd, on_top=True):
        """设置窗口置顶"""
        try:
            HWND_TOPMOST = -1
            HWND_NOTOPMOST = -2
            SWP_NOMOVE = 0x0002
            SWP_NOSIZE = 0x0001

            flag = HWND_TOPMOST if on_top else HWND_NOTOPMOST
            ctypes.windll.user32.SetWindowPos(hwnd, flag, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE)
        except Exception:
            pass


# ==================== 番茄钟状态枚举 ====================

class TimerMode:
    """计时模式"""
    IDLE = "idle"
    WORK = "work"
    BREAK = "break"


# ==================== 主程序 ====================

class ApplePomodoro(ctk.CTk):
    """苹果风格番茄钟主类"""

    def __init__(self):
        super().__init__()

        # ===== 设置主题 =====
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")

        # ===== 状态变量 =====
        self.timer_mode = TimerMode.IDLE
        self.is_paused = False
        self.timer_thread = None
        self.timer_running = False
        self.is_topmost = True

        # ===== 时间设置 =====
        self.work_duration = 25 * 60
        self.break_duration = 5 * 60
        self.remaining_time = self.work_duration

        # ===== 窗口设置 =====
        self.title("番茄钟")
        self.geometry("280x420")
        self.resizable(False, False)

        # ===== 构建界面 =====
        self.setup_ui()

        # ===== 窗口效果 =====
        self.after(100, self.apply_window_effects)

        # ===== 系统托盘 =====
        self.after(200, self.setup_tray)

        # ===== 事件绑定 =====
        self.bind("<Button-1>", self.start_drag)
        self.bind("<B1-Motion>", self.do_drag)
        self.bind("<Button-3>", self.show_context_menu)

        # ===== 居中 =====
        self.center_window()

        # ===== 关闭协议 =====
        self.protocol("WM_DELETE_WINDOW", self.hide_to_tray)

        # ===== 初始绘制进度环 =====
        self.update_progress_ring()

        self.lift()

    def setup_ui(self):
        """构建用户界面"""
        # 主框架
        self.main_frame = ctk.CTkFrame(
            self,
            fg_color=("#1E1E1E", "#1E1E1E"),
            corner_radius=20,
            border_width=0
        )
        self.main_frame.pack(fill=tk.BOTH, expand=True, padx=0, pady=0)

        # 内部框架（毛玻璃效果）
        self.content_frame = ctk.CTkFrame(
            self.main_frame,
            fg_color=("#1E1E1E", "#1E1E1E"),
            corner_radius=20,
            border_width=0
        )
        self.content_frame.pack(fill=tk.BOTH, expand=True, padx=0, pady=0)

        # 标题栏
        title_frame = ctk.CTkFrame(
            self.content_frame,
            fg_color="transparent",
            height=30
        )
        title_frame.pack(fill=tk.X, padx=0, pady=(10, 0))
        title_frame.pack_propagate(False)

        title_label = ctk.CTkLabel(
            title_frame,
            text="Pomodoro",
            font=("SF Pro Display", 14, "bold"),
            text_color=("#FFFFFF", "#FFFFFF")
        )
        title_label.pack(side=tk.LEFT, padx=20)

        # 关闭按钮
        close_btn = ctk.CTkButton(
            title_frame,
            text="✕",
            width=24,
            height=24,
            font=("SF Pro Display", 12),
            fg_color="transparent",
            hover_color=("#FF453A", "#FF453A"),
            text_color=("#8E8E93", "#8E8E93"),
            corner_radius=12,
            command=self.hide_to_tray
        )
        close_btn.pack(side=tk.RIGHT, padx=15)

        # 圆形进度环容器
        progress_frame = ctk.CTkFrame(
            self.content_frame,
            fg_color="transparent"
        )
        progress_frame.pack(expand=True, fill=tk.BOTH)

        # 进度环画布
        self.canvas_size = 200
        self.canvas = tk.Canvas(
            progress_frame,
            width=self.canvas_size,
            height=self.canvas_size,
            bg="#1E1E1E",
            highlightthickness=0
        )
        self.canvas.place(relx=0.5, rely=0.5, anchor=tk.CENTER)

        # 进度环半径
        self.ring_radius = 85
        self.ring_center = self.canvas_size // 2

        # 绘制进度环
        self.progress_ring_bg = None  # 背景环
        self.progress_ring = None      # 进度环

        # 时间显示标签（在画布中心）
        self.time_canvas_label = tk.Label(
            progress_frame,
            text="25:00",
            font=("SF Pro Display", 48, "bold"),
            bg="#1E1E1E",
            fg="#FFFFFF",
            relief=tk.FLAT
        )
        self.time_canvas_label.place(relx=0.5, rely=0.5, anchor=tk.CENTER)

        # 模式标签
        self.mode_label = tk.Label(
            progress_frame,
            text="FOCUS",
            font=("SF Pro Display", 11, "normal"),
            bg="#1E1E1E",
            fg="#FF3B30",
            relief=tk.FLAT
        )
        self.mode_label.place(relx=0.5, rely=0.65, anchor=tk.CENTER)

        # 按钮容器（底部）
        button_frame = ctk.CTkFrame(
            self.content_frame,
            fg_color="transparent",
            height=60
        )
        button_frame.pack(fill=tk.X, side=tk.BOTTOM, padx=0, pady=(0, 15))
        button_frame.pack_propagate(False)

        # 开始按钮
        self.start_btn = ctk.CTkButton(
            button_frame,
            text="Start",
            width=70,
            height=36,
            font=("SF Pro Display", 13),
            fg_color=("#007AFF", "#007AFF"),
            hover_color=("#0056CC", "#0056CC"),
            text_color=("#FFFFFF", "#FFFFFF"),
            corner_radius=18,
            command=self.toggle_timer
        )
        self.start_btn.pack(side=tk.LEFT, padx=10)

        # 暂停按钮
        self.pause_btn = ctk.CTkButton(
            button_frame,
            text="Pause",
            width=70,
            height=36,
            font=("SF Pro Display", 13),
            fg_color=("#FF9500", "#FF9500"),
            hover_color=("#CC7700", "#CC7700"),
            text_color=("#FFFFFF", "#FFFFFF"),
            corner_radius=18,
            command=self.pause_timer
        )
        self.pause_btn.pack(side=tk.LEFT, padx=10)

        # 重置按钮
        self.reset_btn = ctk.CTkButton(
            button_frame,
            text="Reset",
            width=70,
            height=36,
            font=("SF Pro Display", 13),
            fg_color=("#8E8E93", "#8E8E93"),
            hover_color=("#636366", "#636366"),
            text_color=("#FFFFFF", "#FFFFFF"),
            corner_radius=18,
            command=self.reset_timer
        )
        self.reset_btn.pack(side=tk.LEFT, padx=10)

        # 设置按钮（右上角）
        settings_btn = ctk.CTkButton(
            title_frame,
            text="⚙",
            width=24,
            height=24,
            font=("SF Pro Display", 12),
            fg_color="transparent",
            hover_color=("#3A3A3C", "#3A3A3C"),
            text_color=("#8E8E93", "#8E8E93"),
            corner_radius=12,
            command=self.show_settings
        )
        settings_btn.pack(side=tk.RIGHT, padx=(0, 50))

    def update_progress_ring(self):
        """更新圆形进度环"""
        self.canvas.delete("all")

        # 获取当前总时间和进度
        if self.timer_mode == TimerMode.WORK:
            total_time = self.work_duration
            ring_color = "#FF3B30"  # 红色
        elif self.timer_mode == TimerMode.BREAK:
            total_time = self.break_duration
            ring_color = "#34C759"  # 绿色
        else:
            total_time = self.work_duration
            ring_color = "#FF3B30"

        # 计算进度角度 (0-360)
        progress = self.remaining_time / total_time
        angle = 360 * (1 - progress)  # 从顶部开始顺时针

        # 绘制背景环
        self.canvas.create_arc(
            self.ring_center - self.ring_radius,
            self.ring_center - self.ring_radius,
            self.ring_center + self.ring_radius,
            self.ring_center + self.ring_radius,
            start=90,
            extent=359.9,
            style=tk.ARC,
            outline="#3E3E40",
            width=8,
            tags="bg_ring"
        )

        # 绘制进度环
        if progress > 0:
            self.canvas.create_arc(
                self.ring_center - self.ring_radius,
                self.ring_center - self.ring_radius,
                self.ring_center + self.ring_radius,
                self.ring_center + self.ring_radius,
                start=90,
                extent=-angle,  # 逆时针绘制
                style=tk.ARC,
                outline=ring_color,
                width=8,
                tags="progress_ring"
            )

        # 更新时间显示
        minutes = self.remaining_time // 60
        seconds = self.remaining_time % 60
        self.time_canvas_label.config(text=f"{minutes:02d}:{seconds:02d}")

        # 更新模式标签
        if self.timer_mode == TimerMode.WORK:
            self.mode_label.config(text="FOCUS", fg="#FF3B30")
        elif self.timer_mode == TimerMode.BREAK:
            self.mode_label.config(text="BREAK", fg="#34C759")
        else:
            self.mode_label.config(text="FOCUS", fg="#FF3B30")

    def apply_window_effects(self):
        """应用窗口效果"""
        self.update()
        hwnd = int(self.winfo_id())
        WindowEffect.enable_glass_effect(hwnd)
        if self.is_topmost:
            WindowEffect.set_always_on_top(hwnd, True)

    def setup_tray(self):
        """初始化系统托盘"""
        try:
            from PIL import Image, ImageDraw

            size = 64
            image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
            draw = ImageDraw.Draw(image)
            draw.ellipse([4, 4, size-4, size-4], fill=(255, 59, 48, 255))
            draw.text((size//2-8, size//2-10), "P", fill="white")

            menu = Menu(
                MenuItem("显示窗口", self.show_window),
                MenuItem("隐藏窗口", self.hide_to_tray),
                MenuItem("置顶窗口", self.toggle_top),
                MenuItem("退出", self.quit_app)
            )

            self.tray_icon = pystray.Icon(
                "pomodoro",
                image,
                "番茄钟",
                menu
            )

            threading.Thread(
                target=self.tray_icon.run,
                daemon=True
            ).start()
        except Exception as e:
            print(f"托盘初始化失败: {e}")

    # ==================== 拖动窗口 ====================

    def start_drag(self, event):
        self.drag_start_x = event.x
        self.drag_start_y = event.y

    def do_drag(self, event):
        x = self.winfo_x() + (event.x - self.drag_start_x)
        y = self.winfo_y() + (event.y - self.drag_start_y)
        self.geometry(f"+{x}+{y}")

    def center_window(self):
        self.update_idletasks()
        width = self.winfo_width()
        height = self.winfo_height()
        x = (self.winfo_screenwidth() // 2) - (width // 2)
        y = (self.winfo_screenheight() // 2) - (height // 2)
        self.geometry(f"+{x}+{y}")

    # ==================== 计时器核心逻辑 ====================

    def toggle_timer(self):
        if self.timer_mode == TimerMode.IDLE:
            self.start_timer()
        elif self.timer_running:
            self.pause_timer()
        else:
            self.resume_timer()

    def start_timer(self):
        if self.timer_mode == TimerMode.IDLE:
            self.timer_mode = TimerMode.WORK
        self.timer_running = True
        self.is_paused = False

        self.timer_thread = threading.Thread(
            target=self._timer_loop,
            daemon=True
        )
        self.timer_thread.start()

    def pause_timer(self):
        if self.timer_running:
            self.timer_running = False
            self.is_paused = True

    def resume_timer(self):
        self.timer_running = True
        self.is_paused = False

        self.timer_thread = threading.Thread(
            target=self._timer_loop,
            daemon=True
        )
        self.timer_thread.start()

    def reset_timer(self):
        self.timer_running = False
        self.is_paused = False
        self.timer_mode = TimerMode.IDLE

        self.remaining_time = self.work_duration
        self.update_progress_ring()

    def _timer_loop(self):
        while self.timer_running and self.remaining_time > 0:
            time.sleep(1)
            self.remaining_time -= 1
            self.after(0, self.update_progress_ring)

        if self.remaining_time == 0 and self.timer_running:
            self.after(0, self.on_timer_complete)

    def on_timer_complete(self):
        self.timer_running = False

        if self.timer_mode == TimerMode.WORK:
            self.show_window()
            messagebox.showinfo("完成", "工作时间完成！休息一下吧~")
            self.switch_to_break_mode()
        else:
            self.show_window()
            messagebox.showinfo("完成", "休息时间完成！开始工作吧~")
            self.switch_to_work_mode()

    # ==================== 模式切换 ====================

    def switch_to_work_mode(self):
        self.timer_mode = TimerMode.WORK
        self.remaining_time = self.work_duration
        self.update_progress_ring()

    def switch_to_break_mode(self):
        self.timer_mode = TimerMode.BREAK
        self.remaining_time = self.break_duration
        self.update_progress_ring()

    # ==================== 设置窗口 ====================

    def show_settings(self):
        settings_win = ctk.CTkToplevel(self)
        settings_win.title("设置")
        settings_win.geometry("300x220")
        settings_win.resizable(False, False)
        settings_win.transient(self)
        settings_win.grab_set()

        main_frame = ctk.CTkFrame(
            settings_win,
            fg_color=("#1E1E1E", "#1E1E1E"),
            corner_radius=15
        )
        main_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

        ctk.CTkLabel(
            main_frame,
            text="工作时间（分钟）:",
            font=("SF Pro Display", 12),
            text_color=("#E0E0E0", "#FFFFFF"),
            anchor="w"
        ).pack(pady=(15, 5), padx=20, fill=tk.X)

        work_entry = ctk.CTkEntry(
            main_frame,
            width=120,
            placeholder_text="25"
        )
        work_entry.insert(0, str(self.work_duration // 60))
        work_entry.pack(pady=(0, 15), padx=20)

        ctk.CTkLabel(
            main_frame,
            text="休息时间（分钟）:",
            font=("SF Pro Display", 12),
            text_color=("#E0E0E0", "#FFFFFF"),
            anchor="w"
        ).pack(pady=(0, 5), padx=20, fill=tk.X)

        break_entry = ctk.CTkEntry(
            main_frame,
            width=120,
            placeholder_text="5"
        )
        break_entry.insert(0, str(self.break_duration // 60))
        break_entry.pack(pady=(0, 15), padx=20)

        def apply_settings():
            try:
                work_min = int(work_entry.get())
                break_min = int(break_entry.get())

                if work_min <= 0 or break_min <= 0:
                    messagebox.showerror("错误", "请输入有效的时间")
                    return

                self.work_duration = work_min * 60
                self.break_duration = break_min * 60

                if not self.timer_running:
                    if self.timer_mode == TimerMode.WORK:
                        self.remaining_time = self.work_duration
                    else:
                        self.remaining_time = self.break_duration
                    self.update_progress_ring()

                messagebox.showinfo("成功", "设置已更新")
                settings_win.destroy()
            except ValueError:
                messagebox.showerror("错误", "请输入数字")

        ctk.CTkButton(
            main_frame,
            text="应用",
            width=260,
            height=40,
            font=("SF Pro Display", 13),
            fg_color=("#007AFF", "#007AFF"),
            hover_color=("#0056CC", "#0056CC"),
            text_color=("#FFFFFF", "#FFFFFF"),
            corner_radius=20,
            command=apply_settings
        ).pack(pady=(10, 15))

    # ==================== 窗口控制 ====================

    def show_window(self):
        self.deiconify()
        self.lift()
        self.after(0, lambda: self.focus_force())

    def hide_to_tray(self):
        self.withdraw()

    def toggle_top(self):
        self.is_topmost = not self.is_topmost
        hwnd = int(self.winfo_id())
        WindowEffect.set_always_on_top(hwnd, self.is_topmost)

    def show_context_menu(self, event):
        menu = tk.Menu(self, tearoff=0)
        menu.add_command(label="显示窗口", command=self.show_window)
        menu.add_command(label="隐藏窗口", command=self.hide_to_tray)
        menu.add_command(label="切换置顶", command=self.toggle_top)
        menu.add_separator()
        menu.add_command(label="退出", command=self.quit_app)
        menu.post(event.x_root, event.y_root)

    def quit_app(self):
        if hasattr(self, 'tray_icon'):
            self.tray_icon.stop()
        self.quit()


def main():
    app = ApplePomodoro()
    app.mainloop()


if __name__ == "__main__":
    main()