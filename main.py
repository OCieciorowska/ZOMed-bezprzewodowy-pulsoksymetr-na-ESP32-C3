import time
import struct
from machine import Pin, I2C
import bluetooth
from micropython import const
import ssd1306
from max30102 import MAX30102
import hrcalc

_IRQ_CENTRAL_CONNECT = const(1)
_IRQ_CENTRAL_DISCONNECT = const(2)

_FLAG_READ = const(0x0002)
_FLAG_WRITE = const(0x0008)
_FLAG_NOTIFY = const(0x0010)

_UART_UUID = bluetooth.UUID("6E400001-B5A3-F393-E0A9-E50E24DCCA9E")
_UART_TX_UUID = bluetooth.UUID("6E400003-B5A3-F393-E0A9-E50E24DCCA9E")
_UART_RX_UUID = bluetooth.UUID("6E400002-B5A3-F393-E0A9-E50E24DCCA9E")

_UART_TX = (_UART_TX_UUID, _FLAG_READ | _FLAG_NOTIFY)
_UART_RX = (_UART_RX_UUID, _FLAG_WRITE)
_UART_SERVICE = (_UART_UUID, (_UART_TX, _UART_RX))

_ADV_TYPE_FLAGS = const(0x01)
_ADV_TYPE_NAME = const(0x09)
_ADV_TYPE_UUID128_COMPLETE = const(0x07)


def advertising_payload(limited_disc=False, br_edr=False, name=None, services=None, include_flags=True):
    payload = bytearray()

    def _append(adv_type, value):
        nonlocal payload
        if len(payload) + 2 + len(value) <= 31:
            payload += struct.pack("BB", len(value) + 1, adv_type) + value

    if include_flags:
        flags = (0x01 if limited_disc else 0x02) + (0x00 if br_edr else 0x04)
        _append(_ADV_TYPE_FLAGS, struct.pack("B", flags))

    if services:
        for uuid in services:
            b = bytes(uuid)
            if len(b) == 16:
                _append(_ADV_TYPE_UUID128_COMPLETE, b)

    if name:
        _append(_ADV_TYPE_NAME, name.encode("utf-8"))

    return payload


class BLEPulsoksymetr:
    def __init__(self, name="ZOMed-Pulse"):
        self._ble = bluetooth.BLE()
        self._ble.active(True)
        self._ble.irq(self._irq)
        ((self._tx_handle, self._rx_handle),) = self._ble.gatts_register_services((_UART_SERVICE,))
        self._connections = set()
        self._name = name
        self._adv_data = advertising_payload(name=name)
        self._resp_data = advertising_payload(services=[_UART_UUID], include_flags=False)
        self._advertise()

    def _irq(self, event, data):
        if event == _IRQ_CENTRAL_CONNECT:
            conn_handle, _, _ = data
            self._connections.add(conn_handle)
            print("Polaczono przez BLE, handle:", conn_handle)
        elif event == _IRQ_CENTRAL_DISCONNECT:
            conn_handle, _, _ = data
            self._connections.discard(conn_handle)
            print("Rozlaczono BLE, handle:", conn_handle)
            self._advertise()

    def _advertise(self, interval_us=250000):
        self._ble.gap_advertise(None)
        self._ble.gap_advertise(interval_us, adv_data=self._adv_data, resp_data=self._resp_data)
        print("Rozglaszanie BLE jako:", self._name)

    @property
    def is_connected(self):
        return len(self._connections) > 0

    def send(self, text: str):
        raw = text.encode("utf-8")
        for conn_handle in list(self._connections):
            try:
                self._ble.gatts_notify(conn_handle, self._tx_handle, raw)
            except OSError as e:
                print("Blad wysylania BLE:", e)


def wait_ms_ble_friendly(ms: int, ble: BLEPulsoksymetr):
    deadline = time.ticks_add(time.ticks_ms(), ms)
    while time.ticks_diff(deadline, time.ticks_ms()) > 0:
        time.sleep_ms(20)
        if not ble.is_connected and ms > 500:
            break


ble = BLEPulsoksymetr(name="ZOMed-Pulse")

i2c = I2C(0, scl=Pin(7), sda=Pin(6), freq=400000)
oled = ssd1306.SSD1306_I2C(128, 64, i2c)
sensor = MAX30102(i2c=i2c)
sensor.setup_sensor()

oled.fill(0)
oled.text("Pulsoksymetr", 15, 16)
oled.text("BLE: ZOMed-Pulse", 0, 38)
oled.show()
time.sleep_ms(1200)

try:
    while True:
        sensor.check()
        if sensor.available():
            ir_test = sensor.pop_ir_from_storage()
            if ir_test < 10000:
                oled.fill(0)
                oled.text("Brak palca!", 20, 16)
                oled.text("Przyloz palec", 10, 38)
                oled.show()
                wait_ms_ble_friendly(400, ble)
                continue

        oled.fill(0)
        oled.text("Pomiar w toku...", 0, 16)
        oled.text("Nie ruszaj", 20, 38)
        oled.show()

        ir_data = []
        red_data = []

        while len(ir_data) < 200:
            sensor.check()
            if sensor.available():
                ir_data.append(sensor.pop_ir_from_storage())
                red_data.append(sensor.pop_red_from_storage())
            time.sleep_ms(5)

        hr, hr_valid, spo2, spo2_valid = hrcalc.calc_hr_and_spo2(ir_data, red_data)

        oled.fill(0)
        if hr_valid and spo2_valid:
            oled.text("Wyniki:", 35, 0)
            oled.text(f"Puls: {hr} BPM", 0, 25)
            oled.text(f"SpO2: {spo2} %", 0, 45)

            if ble.is_connected:
                wiadomosc = f"{hr},{spo2}\n"
                ble.send(wiadomosc)
                print("Wyslano przez BLE:", wiadomosc.strip())
        else:
            oled.text("Blad pomiaru", 15, 20)
            oled.text("Sprobuj ponownie", 0, 40)

        oled.show()
        wait_ms_ble_friendly(1200, ble)

except Exception as e:
    oled.fill(0)
    oled.text("BLAD:", 0, 0)
    oled.text(str(e)[:16], 0, 20)
    oled.text(str(e)[16:32], 0, 40)
    oled.show()
    print("Krytyczny blad:", e)
