import tkinter as tk
from tkinter import messagebox
import json
import serial
import serial.tools.list_ports
import threading
import time

from FineVision_Util import play_reward_sound

class PumpControllerApp:
    MILLIKEY_USB_VID = 0x16C0
    MILLIKEY_USB_PID = 0x048A
    MILLIKEY_BAUDRATE = 128000
    EXTERNAL_BUTTON_DEBOUNCE_S = 0.75
    MAX_PUMP_MS = 65535
    MAX_INTERVAL_MS = 2147483647

    def __init__(self, root):
        self.root = root
        self.root.title("水泵快捷控制面板")
        self.root.minsize(410, 0)
        self.root.resizable(False, False)
        
        self.serial_port = None
        self._repeat_job = None
        self._pump_until = 0.0
        self.default_speed = 255  # 默认全速 5V
        self._sound_lock = threading.Lock()
        self._external_button_last_reward_time = float("-inf")
        self._millikey_serial = None
        self._millikey_last_pressed = False
        self._millikey_reward_pending = False
        self._external_button_active = True
        self._millikey_stop_event = threading.Event()
        
        self._build_ui()
        self._refresh_ports()
        self._init_external_button_listener()
        
        self.root.after(300, self.auto_connect_arduino)
        self.root.after(20, self._poll_serial)
        self.root.after(20, self._dispatch_millikey_reward)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
    
    def auto_connect_arduino(self):
        """启动时自动连接 COM4"""
        try:
            port = "COM4"
            self.serial_port = serial.Serial(port, 115200, timeout=1, write_timeout=0.5)
            self.serial_port.reset_input_buffer()
            self.port_var.set(port)
            self.btn_connect.config(text="断开")
            self.lbl_status.config(text=f"状态: 已自动连接到 {port}", fg="green")
        except:
            self.lbl_status.config(text=f"状态: COM4 连接失败", fg="red")

    def _build_ui(self):
        # ================= 连接区域 =================
        frame_conn = tk.LabelFrame(self.root, text="串口连接", padx=10, pady=10)
        frame_conn.pack(fill="x", padx=10, pady=10)
        
        self.port_var = tk.StringVar()
        self.port_menu = tk.OptionMenu(frame_conn, self.port_var, "")
        self.port_menu.pack(side="left", fill="x", expand=True, padx=(0, 10))
        
        self.btn_refresh = tk.Button(frame_conn, text="刷新", command=self._refresh_ports)
        self.btn_refresh.pack(side="left", padx=(0, 5))
        
        self.btn_connect = tk.Button(frame_conn, text="连接", command=self._toggle_connection)
        self.btn_connect.pack(side="left")

        # ================= 控制按钮区域 =================
        frame_ctrl = tk.LabelFrame(self.root, text="快捷控制", padx=10, pady=10)
        frame_ctrl.pack(fill="both", expand=True, padx=10, pady=5)
        
        self.single_ms = tk.StringVar(value="500")
        self.quick_ms = tk.StringVar(value="2000")
        self.large_ms = tk.StringVar(value="50000")
        self.interval_ms = tk.StringVar(value="5000")
        self._pump_controls = []

        for label, color, variable, command in (
            ("单次给水", "#c8e6c9", self.single_ms, self.trigger_single_reward),
            ("快速给水", "#e0f7fa", self.quick_ms,
             lambda: self._trigger_reward("快速给水", self.quick_ms)),
            ("大量给水", "#b2ebf2", self.large_ms,
             lambda: self._trigger_reward("大量给水", self.large_ms)),
        ):
            row = tk.Frame(frame_ctrl)
            row.pack(fill="x", pady=4)
            button = tk.Button(row, text=label, command=command, bg=color, height=2)
            button.pack(side="left", fill="x", expand=True, padx=(0, 8))
            self._pump_controls.append(button)
            self._pack_ms_entry(row, variable)

        drain = tk.Button(frame_ctrl, text="反转 60 秒（排空管路）",
                          command=lambda: self.send_pump_cmd(129, 60000),
                          bg="#fff9c4", height=2)
        drain.pack(fill="x", pady=4)
        self._pump_controls.append(drain)

        repeat_row = tk.Frame(frame_ctrl)
        repeat_row.pack(fill="x", pady=(10, 4))
        self.btn_repeat = tk.Button(repeat_row, text="开始定时给水",
                                    command=self._toggle_repeat, bg="#b3e5fc", height=2)
        self.btn_repeat.pack(side="left", fill="x", expand=True, padx=(0, 8))
        tk.Label(repeat_row, text="间隔").pack(side="left", padx=(0, 4))
        self._pack_ms_entry(repeat_row, self.interval_ms)

        tk.Button(frame_ctrl, text="紧急停止", font=("Arial", 12, "bold"),
                  fg="white", command=self.send_stop_cmd, bg="#ef5350",
                  height=2).pack(fill="x", pady=(8, 4))

        self.external_button_enabled = tk.BooleanVar(value=True)
        tk.Checkbutton(
            frame_ctrl,
            text="监听 MilliKey 第一个按钮（共用单次给水时长）",
            variable=self.external_button_enabled,
            command=self._set_external_button_enabled,
            anchor="w",
        ).pack(fill="x", pady=(6, 0))

        # 状态栏
        self.lbl_status = tk.Label(self.root, text="状态: 未连接", fg="red")
        self.lbl_status.pack(side="bottom", pady=5)

    def _pack_ms_entry(self, row, variable):
        entry = tk.Entry(row, textvariable=variable, width=10, justify="right")
        entry.pack(side="left")
        self._pump_controls.append(entry)
        tk.Label(row, text="ms").pack(side="left", padx=(4, 0))

    def _read_ms(self, variable, label, maximum):
        try:
            value = int(variable.get())
        except ValueError:
            value = 0
        if not 1 <= value <= maximum:
            message = f"{label}须为 1–{maximum} ms 的整数"
            self.lbl_status.config(text=message, fg="red")
            return None
        return value

    def _toggle_repeat(self):
        if self._repeat_job is not None:
            self.send_stop_cmd()
            return

        duration = self._read_ms(self.single_ms, "单次给水时长", self.MAX_PUMP_MS)
        if duration is None:
            return
        interval = self._read_ms(self.interval_ms, "定时间隔", self.MAX_INTERVAL_MS)
        if interval is None:
            return
        if interval <= duration:
            self.lbl_status.config(text="定时间隔须大于单次给水时长", fg="red")
            return
        if time.monotonic() < self._pump_until:
            self.lbl_status.config(text="请等本次水泵操作结束，再开始定时给水", fg="red")
            return
        self._repeat_reward(duration, interval)

    def _repeat_reward(self, duration, interval):
        self._repeat_job = None
        if not self.send_pump_cmd(128, duration, show_dialog=False):
            self._cancel_repeat()
            return

        self._repeat_job = self.root.after(interval, self._repeat_reward, duration, interval)
        self.btn_repeat.config(text="停止定时给水")
        for control in self._pump_controls:
            control.config(state="disabled")
        self.lbl_status.config(
            text=f"定时给水中｜每隔 {interval} ms 给水 {duration} ms", fg="green"
        )

    def _cancel_repeat(self):
        if self._repeat_job is not None:
            self.root.after_cancel(self._repeat_job)
            self._repeat_job = None
        self.btn_repeat.config(text="开始定时给水")
        for control in self._pump_controls:
            control.config(state="normal")

    def _refresh_ports(self):
        """刷新可用串口列表"""
        ports = serial.tools.list_ports.comports()
        menu = self.port_menu["menu"]
        menu.delete(0, "end")
        
        port_list = [port.device for port in ports]
        if port_list:
            for p in port_list:
                menu.add_command(label=p, command=lambda value=p: self.port_var.set(value))
            self.port_var.set(port_list[0])
        else:
            self.port_var.set("未找到串口")

    def _toggle_connection(self):
        """连接或断开串口"""
        if self.serial_port and self.serial_port.is_open:
            # 断开前停止定时给水并关闭当前脉冲。
            if self._repeat_job is not None:
                self.send_stop_cmd()
            self.serial_port.close()
            self._pump_until = 0.0
            self.btn_connect.config(text="连接")
            self.lbl_status.config(text="状态: 已断开", fg="red")
        else:
            # 执行连接
            port = self.port_var.get()
            if not port or port == "未找到串口":
                messagebox.showwarning("警告", "请选择有效的 COM 端口！")
                return
            try:
                self.serial_port = serial.Serial(port, 115200, timeout=1, write_timeout=0.5)
                self.serial_port.reset_input_buffer()
                self.btn_connect.config(text="断开")
                self.lbl_status.config(text=f"状态: 已连接到 {port}", fg="green")
            except Exception as e:
                messagebox.showerror("连接失败", f"无法连接到 {port}:\n{e}")

    def _poll_serial(self):
        """监听 Arduino 的脚踏通知，并让电脑扬声器发出三声短音。"""
        try:
            if self.serial_port and self.serial_port.is_open:
                while self.serial_port.in_waiting:
                    line = self.serial_port.readline().decode("utf-8", errors="ignore").strip()
                    if "Pressed" in line:
                        self.lbl_status.config(text="状态: 已收到脚踏信号，正在播放提示音", fg="green")
                        # self._start_pedal_sound()   #以关闭电脑端声音
        except (serial.SerialException, OSError) as error:
            if self._repeat_job is not None:
                self._cancel_repeat()
            self.lbl_status.config(text=f"状态: 串口读取失败: {error}", fg="red")
        finally:
            self.root.after(10, self._poll_serial)

    def _init_external_button_listener(self):
        """通过 MilliKey 自带串口读取按钮，不向 Windows 发送键盘输入。"""
        threading.Thread(
            target=self._poll_external_button,
            name="MilliKeyButtonMonitor",
            daemon=True,
        ).start()

    def _poll_external_button(self):
        """持续读取 MilliKey 第一个按钮的物理状态并识别按下边沿。"""
        while not self._millikey_stop_event.is_set():
            if not self._external_button_active:
                self._millikey_last_pressed = False
                time.sleep(0.1)
                continue

            try:
                if self._millikey_serial is None or not self._millikey_serial.is_open:
                    self._connect_millikey()
                pressed = self._read_millikey_button_1()
                if pressed and not self._millikey_last_pressed:
                    self._millikey_reward_pending = True
                self._millikey_last_pressed = pressed
            except (serial.SerialException, OSError, ValueError, KeyError, json.JSONDecodeError):
                self._close_millikey_serial()
                self._millikey_last_pressed = False
                time.sleep(1.0)

    def _set_external_button_enabled(self):
        self._external_button_active = self.external_button_enabled.get()

    def _dispatch_millikey_reward(self):
        """在 Tk 主线程执行串口给水和界面更新。"""
        if self._millikey_reward_pending:
            self._millikey_reward_pending = False
            if self._external_button_active and self._repeat_job is None:
                self._handle_external_button_press()
        self.root.after(10, self._dispatch_millikey_reward)

    def _connect_millikey(self):
        """按硬件 ID 自动寻找并连接 MilliKey 的 USB 串口。"""
        port_name = next(
            (
                port.device
                for port in serial.tools.list_ports.comports()
                if port.vid == self.MILLIKEY_USB_VID
                and port.pid == self.MILLIKEY_USB_PID
            ),
            None,
        )
        if port_name is None:
            raise serial.SerialException("未找到 MilliKey")
        self._millikey_serial = serial.Serial(
            port_name,
            self.MILLIKEY_BAUDRATE,
            timeout=0.2,
        )
        self._millikey_serial.reset_input_buffer()

    def _read_millikey_button_1(self):
        """读取 MilliKey 配置响应中的第一个物理按钮状态。"""
        self._millikey_serial.write(b"GET CONFIG\n")
        response = self._millikey_serial.readline().decode(
            "utf-8", errors="replace"
        ).strip()
        if not response:
            raise serial.SerialException("MilliKey 无响应")
        config = json.loads(response)
        return bool(config["hardware"]["buttons"][0]["pressed"])

    def _close_millikey_serial(self):
        if self._millikey_serial is not None:
            try:
                self._millikey_serial.close()
            except (serial.SerialException, OSError):
                pass
            self._millikey_serial = None

    def _handle_external_button_press(self, now=None):
        """MilliKey 按钮每按一次给水一次，并过滤键盘连发。"""
        if now is None:
            now = time.monotonic()

        if now - self._external_button_last_reward_time < self.EXTERNAL_BUTTON_DEBOUNCE_S:
            return
        self._external_button_last_reward_time = now
        self.trigger_single_reward(source="MilliKey 按钮 1")

    def _on_close(self):
        if self._repeat_job is not None:
            self.send_stop_cmd()
        self._millikey_stop_event.set()
        self._close_millikey_serial()
        if self.serial_port and self.serial_port.is_open:
            self.serial_port.close()
        self.root.destroy()

    def _start_pedal_sound(self):
        """在 Windows 当前默认音频设备上播放快速六声提示音。"""
        if not self._sound_lock.acquire(blocking=False):
            return
        threading.Thread(target=self._play_pedal_beeps, daemon=True).start()

    def _play_pedal_beeps(self):
        """复用 Orientation/Saccade 任务的 0.5 秒快速给水提示音。"""
        try:
            play_reward_sound()
            self.root.after(
                0,
                lambda: self.lbl_status.config(text="状态: 提示音播放完成", fg="green"),
            )
        except RuntimeError as error:
            self.root.after(
                0,
                lambda: self.lbl_status.config(text=f"状态: 提示音播放失败: {error}", fg="red"),
            )
        finally:
            self._sound_lock.release()

    def trigger_single_reward(self, source="单次给水"):
        self._trigger_reward(source, self.single_ms)

    def _trigger_reward(self, source, variable):
        if self._repeat_job is not None:
            return
        duration = self._read_ms(variable, "给水时长", self.MAX_PUMP_MS)
        if duration is not None and self.send_pump_cmd(128, duration):
            self.lbl_status.config(text=f"{source}｜已发送 {duration} ms 给水指令", fg="green")

    def send_pump_cmd(self, cmd_type, duration_ms, *, show_dialog=True):
        """发送一个由 Arduino 自行计时结束的水泵脉冲。"""
        if not self.serial_port or not self.serial_port.is_open:
            if show_dialog:
                messagebox.showwarning("未连接", "请先连接 Arduino 串口！")
            else:
                self.lbl_status.config(text="定时给水已停止｜Arduino 未连接", fg="red")
            return False

        payload = bytes([cmd_type]) + duration_ms.to_bytes(2, "big") + bytes([self.default_speed])
        try:
            if self.serial_port.write(payload) != len(payload):
                raise serial.SerialTimeoutException("串口写入不完整")
        except (serial.SerialException, OSError) as error:
            if show_dialog:
                messagebox.showerror("发送错误", f"指令发送失败：{error}")
            else:
                self.lbl_status.config(text=f"定时给水已停止｜发送失败：{error}", fg="red")
            return False

        self._pump_until = time.monotonic() + duration_ms / 1000
        action = "正转" if cmd_type == 128 else "反转"
        self.lbl_status.config(text=f"已发送 {action} {duration_ms} ms 指令", fg="green")
        return True

    def send_stop_cmd(self):
        """取消定时任务，并向 Arduino 发送停止指令。"""
        self._cancel_repeat()
        if not self.serial_port or not self.serial_port.is_open:
            self.lbl_status.config(text="定时任务已取消｜Arduino 未连接", fg="red")
            return
        try:
            if self.serial_port.write(bytes([130])) != 1:
                raise serial.SerialTimeoutException("串口写入不完整")
        except (serial.SerialException, OSError) as error:
            self.lbl_status.config(text=f"定时任务已取消｜停止指令发送失败：{error}", fg="red")
            return

        self._pump_until = 0.0
        self.lbl_status.config(text="已发送停止指令", fg="green")


if __name__ == "__main__":
    root = tk.Tk()
    app = PumpControllerApp(root)
    root.mainloop()
