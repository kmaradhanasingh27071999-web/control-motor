"""Encoder GUI - MATLAB GUI_COrrected.mlapp ka Python (tkinter + pyserial) version.

Protocol (Arduino firmware ke hisaab se, 9600 baud):
  PC -> Arduino : 0xAA, high, low   (target angle * 100, int16 big-endian)
  PC -> Arduino : 0xBB, 0x00, 0x00  (stop)
  Arduino -> PC : 0xAA, high, low   (current angle * 100, int16 big-endian)
"""
import struct
import threading
import tkinter as tk
from tkinter import ttk, messagebox

import serial
from serial.tools import list_ports

BAUD = 9600
DEFAULT_PORT = "COM14"
BLUE = "#268CDD"


class EncoderGUI:
    def __init__(self, root):
        self.root = root
        root.title("ENCODER GUI")
        root.geometry("760x460")
        root.configure(bg="white")
        root.protocol("WM_DELETE_WINDOW", self.on_close)

        self.ser = None
        self.reader = None
        self.running = False
        self.latest = None
        self.lock = threading.Lock()

        big = ("Calibri", 18, "bold")

        tk.Label(root, text="ENCODER GUI", font=("Calibri", 32, "bold"),
                 fg=BLUE, bg="white").pack(pady=(15, 10))

        pr = tk.Frame(root, bg="white")
        pr.pack(pady=5)
        tk.Label(pr, text="COM Port", font=("Calibri", 14, "bold"), bg="white").pack(side="left", padx=5)
        self.port_var = tk.StringVar()
        self.port_box = ttk.Combobox(pr, textvariable=self.port_var, width=12, font=("Calibri", 14))
        self.port_box.pack(side="left", padx=5)
        tk.Button(pr, text="Refresh", command=self.refresh_ports).pack(side="left", padx=5)
        self.refresh_ports()

        row = tk.Frame(root, bg="white")
        row.pack(pady=20)
        tk.Label(row, text="Target Angle", font=big, bg="white").grid(row=0, column=0, padx=10)
        self.target_var = tk.StringVar(value="0")
        self.target_entry = tk.Entry(row, textvariable=self.target_var, font=big, width=8, justify="center")
        self.target_entry.grid(row=0, column=1, padx=10)
        self.target_entry.bind("<Return>", lambda e: self.send())
        tk.Label(row, text="Encoder Reading", font=big, bg="white").grid(row=0, column=2, padx=10)
        self.reading_var = tk.StringVar(value="0.00")
        tk.Label(row, textvariable=self.reading_var, font=big, width=9, relief="sunken",
                 bg="#f4f4f4").grid(row=0, column=3, padx=10)

        row2 = tk.Frame(root, bg="white")
        row2.pack(pady=10)
        tk.Button(row2, text="Send", font=big, width=8, command=self.send).grid(row=0, column=0, padx=10)
        tk.Button(row2, text="Stop", font=big, width=8, fg="white", bg="#d9534f",
                  command=self.stop_motor).grid(row=0, column=1, padx=10)
        self.live_var = tk.BooleanVar(value=True)
        tk.Checkbutton(row2, text="Live Reading", variable=self.live_var, font=("Calibri", 14, "bold"),
                       bg="white").grid(row=0, column=2, padx=10)

        row3 = tk.Frame(root, bg="white")
        row3.pack(pady=20)
        tk.Button(row3, text="Connect", font=big, fg="#49DB40", bg="white", width=10,
                  command=self.connect).grid(row=0, column=0, padx=10)
        self.lamp = tk.Canvas(row3, width=40, height=40, bg="white", highlightthickness=0)
        self.lamp_id = self.lamp.create_oval(4, 4, 36, 36, fill="red", outline="gray")
        self.lamp.grid(row=0, column=1, padx=15)
        tk.Button(row3, text="Disconnect", font=big, fg="red", bg="white", width=10,
                  command=self.disconnect).grid(row=0, column=2, padx=10)

        self.status = tk.Label(root, text="Disconnected", bg="white", fg="gray", font=("Calibri", 12))
        self.status.pack(pady=5)

        self.update_ui()

    def refresh_ports(self):
        ports = [p.device for p in list_ports.comports()]
        if DEFAULT_PORT not in ports:
            ports.append(DEFAULT_PORT)
        self.port_box["values"] = ports
        if not self.port_var.get():
            self.port_var.set(DEFAULT_PORT)

    def set_lamp(self, ok):
        self.lamp.itemconfig(self.lamp_id, fill="#00cc00" if ok else "red")

    def connect(self):
        if self.ser and self.ser.is_open:
            return
        try:
            self.ser = serial.Serial(self.port_var.get().strip(), BAUD, timeout=0.05)
            self.ser.reset_input_buffer()
            self.running = True
            self.reader = threading.Thread(target=self.read_loop, daemon=True)
            self.reader.start()
            self.set_lamp(True)
            self.status.config(text=f"Connected to {self.port_var.get()}", fg="green")
        except Exception as e:
            self.ser = None
            self.set_lamp(False)
            self.status.config(text="Connection failed", fg="red")
            messagebox.showerror("Connect error", str(e))

    def disconnect(self):
        self.running = False
        if self.reader:
            self.reader.join(timeout=1)
            self.reader = None
        if self.ser:
            try:
                self.ser.close()
            except Exception:
                pass
            self.ser = None
        self.set_lamp(False)
        self.status.config(text="Disconnected", fg="gray")

    def read_loop(self):
        buf = bytearray()
        while self.running:
            try:
                data = self.ser.read(256)
            except Exception:
                self.running = False
                break
            if not data:
                continue
            buf.extend(data)
            i, last = 0, None
            while i + 2 < len(buf):
                if buf[i] == 0xAA:
                    val = struct.unpack(">h", bytes(buf[i + 1:i + 3]))[0]
                    if -18000 <= val <= 18000:
                        last = val / 100.0
                        i += 3
                        continue
                i += 1
            del buf[:i]
            if len(buf) > 512:
                del buf[:-2]
            if last is not None:
                with self.lock:
                    self.latest = last

    def write_frame(self, header, value=0):
        if not (self.ser and self.ser.is_open):
            messagebox.showwarning("Not connected", "Pehle Connect karo.")
            return False
        try:
            self.ser.write(bytes([header]) + struct.pack(">h", value))
            return True
        except Exception as e:
            messagebox.showerror("Write error", str(e))
            return False

    def send(self):
        try:
            angle = float(self.target_var.get())
        except ValueError:
            messagebox.showwarning("Invalid", "Target angle number hona chahiye.")
            return
        if not -180 <= angle <= 180:
            messagebox.showwarning("Invalid", "Angle -180 se 180 ke beech me rakho.")
            return
        self.write_frame(0xAA, int(round(angle * 100)))

    def stop_motor(self):
        self.write_frame(0xBB, 0)

    def update_ui(self):
        if self.live_var.get():
            with self.lock:
                v = self.latest
            if v is not None:
                self.reading_var.set(f"{v:.2f}")
        if self.ser is not None and not self.running:
            self.disconnect()
            self.status.config(text="Connection lost", fg="red")
        self.root.after(50, self.update_ui)

    def on_close(self):
        self.disconnect()
        self.root.destroy()


if __name__ == "__main__":
    root = tk.Tk()
    EncoderGUI(root)
    root.mainloop()
