import asyncio
import threading
import time
import tkinter as tk
import customtkinter as ctk
from bleak import BleakClient, BleakScanner

DEVICE_NAME = "ZOMed-Pulse"
UART_SERVICE_UUID = "6e400001-b5a3-f393-e0a9-e50e24dcca9e"
UART_TX_UUID = "6e400003-b5a3-f393-e0a9-e50e24dcca9e"

ctk.set_appearance_mode("dark")


class ZOMedApp(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.title("ZOMed - Pulsoksymetr")
        self.geometry("760x620")
        self.configure(fg_color="#000000")
        self.resizable(False, False)

        self.current_hr = 72
        self.running = True
        self.connected = False
        self._line_buffer = ""

        self._build_ui()
        self._init_ecg_animation()

        self.ble_thread = threading.Thread(target=self._ble_thread_entry, daemon=True)
        self.ble_thread.start()

        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_ui(self):
        top_frame = ctk.CTkFrame(self, fg_color="transparent")
        top_frame.pack(fill="x", padx=30, pady=(25, 15))

        left_spacer = ctk.CTkFrame(top_frame, fg_color="transparent", width=180, height=40)
        left_spacer.pack(side="left")

        title_box = ctk.CTkFrame(top_frame, fg_color="#555555", corner_radius=6, width=200, height=46)
        title_box.pack(side="left", expand=True)
        title_box.pack_propagate(False)
        title_label = ctk.CTkLabel(
            title_box, text="ZOMed", font=("Helvetica", 22, "bold"), text_color="#FFFFFF"
        )
        title_label.pack(expand=True)

        status_frame = ctk.CTkFrame(top_frame, fg_color="transparent", width=190, height=40)
        status_frame.pack(side="right")

        self.status_dot = ctk.CTkLabel(
            status_frame, text="●", font=("Helvetica", 18), text_color="#E53935"
        )
        self.status_dot.pack(side="left", padx=(0, 6))

        self.status_label = ctk.CTkLabel(
            status_frame,
            text="BLE connecting...",
            font=("Helvetica", 13, "bold"),
            text_color="#FFFFFF",
        )
        self.status_label.pack(side="left")

        cards_frame = ctk.CTkFrame(self, fg_color="transparent")
        cards_frame.pack(fill="x", padx=45, pady=15)

        hr_card = ctk.CTkFrame(cards_frame, fg_color="#555555", corner_radius=8, width=300, height=175)
        hr_card.pack(side="left", padx=(0, 35))
        hr_card.pack_propagate(False)

        ctk.CTkLabel(
            hr_card, text="Heart Rate", font=("Helvetica", 20, "bold"), text_color="#000000"
        ).pack(pady=(16, 10))

        hr_val_frame = ctk.CTkFrame(hr_card, fg_color="transparent")
        hr_val_frame.pack(expand=True)

        self.heart_icon = ctk.CTkLabel(
            hr_val_frame, text="♥", font=("Helvetica", 40), text_color="#E53935"
        )
        self.heart_icon.pack(side="left", padx=(0, 12))

        self.hr_value = ctk.CTkLabel(
            hr_val_frame, text="--", font=("Helvetica", 68, "bold"), text_color="#E53935"
        )
        self.hr_value.pack(side="left")

        ctk.CTkLabel(
            hr_val_frame, text="BPM", font=("Helvetica", 18, "bold"), text_color="#E53935"
        ).pack(side="left", anchor="s", pady=(0, 14), padx=(6, 0))

        spo2_card = ctk.CTkFrame(cards_frame, fg_color="#555555", corner_radius=8, width=300, height=175)
        spo2_card.pack(side="right", padx=(35, 0))
        spo2_card.pack_propagate(False)

        ctk.CTkLabel(
            spo2_card, text="SpO2", font=("Helvetica", 20, "bold"), text_color="#000000"
        ).pack(pady=(16, 10))

        spo2_val_frame = ctk.CTkFrame(spo2_card, fg_color="transparent")
        spo2_val_frame.pack(expand=True)

        ctk.CTkLabel(
            spo2_val_frame, text="○", font=("Helvetica", 38), text_color="#4FC3F7"
        ).pack(side="left", padx=(0, 12))

        self.spo2_value = ctk.CTkLabel(
            spo2_val_frame, text="--", font=("Helvetica", 68, "bold"), text_color="#4FC3F7"
        )
        self.spo2_value.pack(side="left")

        ctk.CTkLabel(
            spo2_val_frame, text="%", font=("Helvetica", 22, "bold"), text_color="#4FC3F7"
        ).pack(side="left", anchor="s", pady=(0, 14), padx=(6, 0))

        self.canvas_w = 680
        self.canvas_h = 260
        self.canvas = tk.Canvas(
            self,
            width=self.canvas_w,
            height=self.canvas_h,
            bg="#000000",
            highlightthickness=0,
        )
        self.canvas.pack(pady=(20, 10))

    def _init_ecg_animation(self):
        self.ecg_pattern = [
            0, 0, 0, 0, 0.08, 0.14, 0.08, 0, 0,
            -0.18, 0.95, -0.55, 0.12, 0, 0,
            0.18, 0.28, 0.18, 0.05, 0, 0, 0, 0, 0, 0
        ]
        self.num_points = 170
        self.y_values = [0.0] * self.num_points
        self.phase_ticks = 0
        self._animate_ecg()

    def _animate_ecg(self):
        if not self.running:
            return

        bpm = max(40, min(180, self.current_hr))
        ticks_per_beat = max(len(self.ecg_pattern), int((60.0 / bpm) / 0.025))

        if self.connected:
            if self.phase_ticks < len(self.ecg_pattern):
                val = self.ecg_pattern[self.phase_ticks]
            else:
                val = 0.0
            self.phase_ticks = (self.phase_ticks + 1) % ticks_per_beat
        else:
            val = 0.0

        self.y_values.pop(0)
        self.y_values.append(val)

        self.canvas.delete("all")
        mid_y = self.canvas_h * 0.58
        scale_y = 125
        step_x = self.canvas_w / (self.num_points - 1)

        coords = []
        for i, v in enumerate(self.y_values):
            x = i * step_x
            y = mid_y - v * scale_y
            coords.extend([x, y])

        self.canvas.create_line(
            coords, fill="#D32F2F", width=4, joinstyle=tk.MITER, smooth=False
        )

        self.after(25, self._animate_ecg)

    def _set_status(self, connected: bool):
        self.connected = connected
        if connected:
            self.status_dot.configure(text_color="#66BB6A")
            self.status_label.configure(text="BLE connected")
        else:
            self.status_dot.configure(text_color="#E53935")
            self.status_label.configure(text="BLE disconnected")

    def _update_values(self, hr: str, spo2: str):
        self.hr_value.configure(text=hr)
        self.spo2_value.configure(text=spo2)
        try:
            self.current_hr = int(hr)
        except ValueError:
            pass

    def _handle_notification(self, _sender, data: bytearray):
        try:
            chunk = data.decode("utf-8", errors="ignore")
        except Exception:
            return

        self._line_buffer += chunk
        while "\n" in self._line_buffer:
            line, self._line_buffer = self._line_buffer.split("\n", 1)
            line = line.strip()
            parts = line.split(",")
            if len(parts) == 2:
                hr, spo2 = parts[0].strip(), parts[1].strip()
                if hr and spo2:
                    self.after(0, self._update_values, hr, spo2)

    @staticmethod
    def _matches_device(device, adv_data) -> bool:
        name = (device.name or "") or (adv_data.local_name or "")
        if name == DEVICE_NAME:
            return True
        uuids = [u.lower() for u in (adv_data.service_uuids or [])]
        return UART_SERVICE_UUID in uuids

    async def _ble_loop(self):
        while self.running:
            self.after(0, self._set_status, False)
            device = None

            try:
                device = await BleakScanner.find_device_by_filter(self._matches_device, timeout=4.0)
            except Exception as e:
                print("BLE scan error:", e)
                device = None

            if not self.running:
                break

            if device is None:
                await asyncio.sleep(1.0)
                continue

            disconnected_event = asyncio.Event()

            def on_disconnect(_client):
                print("BLE disconnected by peer/OS")
                disconnected_event.set()

            try:
                async with BleakClient(device, disconnected_callback=on_disconnect) as client:
                    self._line_buffer = ""
                    self.after(0, self._set_status, True)
                    print("BLE connected to:", device.address)
                    await client.start_notify(UART_TX_UUID, self._handle_notification)

                    while self.running and not disconnected_event.is_set():
                        await asyncio.sleep(0.5)
            except Exception as e:
                print("BLE connection error:", e)
            finally:
                self.after(0, self._set_status, False)

            if self.running:
                await asyncio.sleep(1.0)

    def _ble_thread_entry(self):
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            loop.run_until_complete(self._ble_loop())
        finally:
            loop.close()

    def _on_close(self):
        self.running = False
        time.sleep(0.2)
        self.destroy()


if __name__ == "__main__":
    app = ZOMedApp()
    app.mainloop()
