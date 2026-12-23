import sys
import dbus, dbus.mainloop.glib
from gi.repository import GLib
from gatt_base.gatt_lib_advertisement import Advertisement
from gatt_base.gatt_lib_characteristic import Characteristic
from gatt_base.gatt_lib_service import Service
import string,json
import subprocess
import logging
from moonboard_app_protocol import UnstuffSequence, decode_problem_string

import os
import re
import errno
import threading
import pty
 
BLUEZ_SERVICE_NAME =           'org.bluez'
DBUS_OM_IFACE =                'org.freedesktop.DBus.ObjectManager'
LE_ADVERTISING_MANAGER_IFACE = 'org.bluez.LEAdvertisingManager1'
GATT_MANAGER_IFACE =           'org.bluez.GattManager1'
GATT_CHRC_IFACE =              'org.bluez.GattCharacteristic1'
UART_SERVICE_UUID =            '6e400001-b5a3-f393-e0a9-e50e24dcca9e'
UART_RX_CHARACTERISTIC_UUID =  '6e400002-b5a3-f393-e0a9-e50e24dcca9e'
UART_TX_CHARACTERISTIC_UUID =  '6e400003-b5a3-f393-e0a9-e50e24dcca9e'


def board_name(default='Moonboard B'):
    """The name phones see when they scan.

    A second Pi gets its own name from the one-line file /etc/moonboard-name
    (for example "Moonboard A"), so every Pi can run the same code. The name
    has to fit in the scan response: at most 29 plain characters.
    """
    try:
        with open('/etc/moonboard-name') as f:
            name = f.readline().strip()
    except (IOError, OSError):
        return default
    if name and len(name) <= 29 and all(32 <= ord(c) < 127 for c in name):
        return name
    return default


LOCAL_NAME =                   board_name()
SERVICE_NAME=                  'com.moonboard'
# Name the MoonBoard app sees when it scans.
ADV_NAME =                     LOCAL_NAME
# The board advertises from its own static random address, separate from the
# Pi's public Bluetooth address. Phones paired with "raspberrypi" therefore see
# the board as a new, never-paired LE device, so any phone can connect without
# pairing. Static random addresses need the top two bits set (first byte C0-FF).
# It is made from the Pi's own Bluetooth address with the top two bits set
# (B8:27:EB:87:88:47 gives F8:27:EB:87:88:47), so two Pis never share one.


def board_address(default='F8:27:EB:87:88:47', wait_seconds=20):
    """The static random address to advertise from, made from this Pi's own."""
    import time
    for _ in range(wait_seconds * 2):
        try:
            out = subprocess.run(['hcitool', 'dev'], stdout=subprocess.PIPE,
                                 stderr=subprocess.DEVNULL, timeout=5).stdout.decode(errors='replace')
            found = re.search(r'hci0\s+((?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2})', out)
            if found and found.group(1) != '00:00:00:00:00:00':
                parts = found.group(1).upper().split(':')
                parts[0] = '{:02X}'.format(int(parts[0], 16) | 0xC0)
                return ':'.join(parts)
        except (OSError, ValueError, subprocess.SubprocessError):
            pass
        time.sleep(0.5)     # the controller isn't up yet
    return default


ADV_ADDRESS =                  board_address()
# Re-enable advertising this often, in case a connect/disconnect was missed.
ADV_WATCHDOG_SECONDS =         15
mainloop = None

class RxCharacteristic(Characteristic):
    def __init__(self, bus, index, service, process_rx):
        Characteristic.__init__(self, bus, index, UART_RX_CHARACTERISTIC_UUID,
                                ['write'], service)
        self.process_rx=process_rx

    def WriteValue(self, value, options):
        pass
        #self.process_rx(value)

class UartService(Service):
    def __init__(self, bus,path, index, process_rx):
        Service.__init__(self, bus,path, index, UART_SERVICE_UUID, True)
        self.add_characteristic(RxCharacteristic(bus, 1, self, process_rx))       

class OutStream:
    def __init__(self, fileno):
        self._fileno = fileno
        self._buffer = b""

    def read_lines(self):
        try:
            output = os.read(self._fileno, 1000)
        except OSError as e:
            if e.errno != errno.EIO: raise
            output = b""
        lines = output.split(b"\n")
        lines[0] = self._buffer + lines[0] # prepend previous
                                           # non-finished line.
        if output:
            self._buffer = lines[-1]
            finished_lines = lines[:-1]
            readable = True
        else:
            self._buffer = b""
            if len(lines) == 1 and not lines[0]:
                # We did not have buffer left, so no output at all.
                lines = []
            finished_lines = lines
            readable = False

        finished_lines = [line.rstrip(b"\r")
                         for line in finished_lines]
        
        return finished_lines, readable


class MoonApplication(dbus.service.Object):
    IFACE = "com.moonboard.method"
    def __init__(self, bus, socket,logger):
        self.path = '/com/moonboard'
        self.services = []
        self.logger=logger
        self.unstuffer= UnstuffSequence(self.logger)
        dbus.service.Object.__init__(self, bus, self.path)
        self.add_service(UartService(bus,self.get_path(), 0, self.process_rx)) 

        monitor_thread = threading.Thread(target=self.monitor_btmon)  
        monitor_thread.start()

    def monitor_btmon(self): 
        out_r, out_w = pty.openpty()
        cmd = ["sudo","btmon"]
        process = subprocess.Popen(cmd, stdout=out_w)
        f = OutStream(out_r)
        # Only take "Data:" lines that belong to an ATT write from a phone.
        # Other Bluetooth traffic also prints "Data:" lines and used to
        # garble problems that were half received.
        lines_since_write = None
        incoming = False
        while True:
            lines, readable = f.read_lines()
            if not readable: break
            for line in lines:
                if line == '':
                    continue
                line = re.sub(r'\x1b\[[0-9;]*m', '', line.decode(errors='replace'))
                # btmon marks packets from phones with ">" and packets the Pi
                # sends with "<". Only writes from phones carry app data; the
                # Pi's own GATT client writes (e.g. a 0x07 byte) must be ignored.
                if line.startswith('> '):
                    incoming = True
                elif line.startswith('< ') or line.startswith('@ '):
                    incoming = False
                if 'Disconnect Complete' in line or 'Connection Complete' in line:
                    # The controller stops advertising when a phone connects
                    # and does not resume on disconnect: turn it back on so
                    # the board stays visible to every other phone.
                    self.logger.info('BLE link change: ' + line.strip())
                    GLib.idle_add(start_adv, self.logger)
                if 'ATT: ' in line:
                    lines_since_write = 0 if ('Write' in line and incoming) else None
                elif lines_since_write is not None:
                    lines_since_write += 1
                    if lines_since_write > 3:
                        lines_since_write = None
                if 'Data:' in line and lines_since_write is not None:
                    data = line.replace(' ','').replace('\x1b','').replace('[0m','').replace('Data:','')
                    lines_since_write = None
                    self.logger.info('New data '+ data)
                    try:
                        self.process_rx(data)
                    except Exception as e:
                        self.logger.error('Could not process data {}: {}'.format(data, e))
                        self.unstuffer.reset()

    def process_rx(self,ba):
        new_problem_string= self.unstuffer.process_bytes(ba)
        flags = self.unstuffer.flags

        if new_problem_string is not None:
            problem= decode_problem_string(new_problem_string, flags)
            GLib.idle_add(self.new_problem, json.dumps(problem))
            self.unstuffer.flags = ''
            GLib.idle_add(start_adv, self.logger)

    @dbus.service.signal(dbus_interface="com.moonboard",
                            signature="s")
    def new_problem(self, problem):
        self.logger.info('Signal new problem: '+ str(problem))

    def get_path(self):
        return dbus.ObjectPath(self.path)

    def add_service(self, service):
        self.services.append(service)

    @dbus.service.method(DBUS_OM_IFACE, out_signature='a{oa{sa{sv}}}')
    def GetManagedObjects(self):
        response = {}
        for service in self.services:
            response[service.get_path()] = service.get_properties()
            chrcs = service.get_characteristics()
            for chrc in chrcs:
                response[chrc.get_path()] = chrc.get_properties()
        return response

def register_app_cb():
    print('GATT application registered')


def register_app_error_cb(error):
    print('Failed to register application: ' + str(error))
    mainloop.quit()


def run(*popenargs, **kwargs):
    input = kwargs.pop("input", None)
    check = kwargs.pop("handle", False)

    if input is not None:
        if 'stdin' in kwargs:
            raise ValueError('stdin and input arguments may not both be used.')
        kwargs['stdin'] = subprocess.PIPE

    process = subprocess.Popen(*popenargs, **kwargs)
    try:
        stdout, stderr = process.communicate(input)
    except:
        process.kill()
        process.wait()
        raise
    retcode = process.poll()
    if check and retcode:
        raise subprocess.CalledProcessError(
            retcode, process.args, output=stdout, stderr=stderr)
    return retcode, stdout, stderr


def hci_cmd(ocf, payload):
    """Send one LE controller command (OGF 0x08) and return the HCI status byte."""
    cmd = ["hcitool", "-i", "hci0", "cmd", "0x08", ocf] + payload.split()
    if os.geteuid() != 0:
        cmd = ["sudo"] + cmd
    result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    # hcitool prints the Command Complete event; its last byte is the status.
    out = result.stdout.decode(errors='replace').split()
    return out[-1] if out else None


def setup_adv(logger):
    logger.info('setup adv: "{}" from {}'.format(ADV_NAME, ADV_ADDRESS))
    hci_cmd("0x000a", "00")  # advertising off while we change it

    # LE Set Random Address: our own static address (sent LSB first).
    addr = ' '.join(reversed(ADV_ADDRESS.lower().split(':')))
    hci_cmd("0x0005", addr)

    # Advertising data: flags (LE general discoverable, no BR/EDR),
    # TX power, and the 128-bit Nordic UART service UUID the app looks for.
    adv = "02 01 06 02 0a 00 11 07 9e ca dc 24 0e e5 a9 e0 93 f3 a3 b5 01 00 40 6e"
    n = len(adv.split())
    hci_cmd("0x0008", "{:02x} {} {}".format(n, adv, ' '.join(['00'] * (31 - n))))

    # Scan response: complete local name.
    name = ' '.join('{:02x}'.format(b) for b in ADV_NAME.encode())
    name_len = len(ADV_NAME.encode())
    sr = "{:02x} 09 {}".format(name_len + 1, name)
    n = len(sr.split())
    hci_cmd("0x0009", "{:02x} {} {}".format(n, sr, ' '.join(['00'] * (31 - n))))

    # Advertising parameters: 100-150 ms interval (quicker to find than the
    # old 400-600 ms), connectable undirected, own address = random (static),
    # all three channels, no filter.
    hci_cmd("0x0006", "a0 00 f0 00 00 01 00 00 00 00 00 00 00 07 00")


def start_adv(logger, start=True, quiet=False):
    status = hci_cmd("0x000a", "01" if start else "00")
    if not quiet:
        logger.info('{} adv (status {})'.format('start' if start else 'stop', status))
    return False  # so GLib.idle_add runs this only once


def adv_watchdog(logger):
    # 0x0c means "already advertising"; anything else is worth a log line.
    status = hci_cmd("0x000a", "01")
    if status not in ('00', '0C'):
        logger.info('adv watchdog: enable status {}'.format(status))
    return True  # keep the timer running

def main(logger,adapter):
    global mainloop

    logger.info("Bluetooth adapter: "+ str(adapter))

    dbus.mainloop.glib.DBusGMainLoop(set_as_default=True)
    bus = dbus.SystemBus()

    try:
        bus_name = dbus.service.BusName(SERVICE_NAME,
                                        bus=bus,
                                        do_not_queue=True)
    except dbus.exceptions.NameExistsException:
        sys.exit(1)

    # The MoonBoard connection needs no pairing. With pairing on, phones that
    # were ever paired with the Pi get a "Bluetooth pairing request" popup and
    # are dropped after ~30 s while the Pi waits for a confirmation nobody
    # gives. Keep pairing off so any phone just connects.
    try:
        adapter_props = dbus.Interface(bus.get_object(BLUEZ_SERVICE_NAME, adapter),
                                       'org.freedesktop.DBus.Properties')
        adapter_props.Set('org.bluez.Adapter1', 'Pairable', dbus.Boolean(False))
        logger.info('pairing turned off')
    except dbus.exceptions.DBusException as e:
        logger.error('could not turn pairing off: {}'.format(e))

    app = MoonApplication(bus_name,None,logger)

    service_manager = dbus.Interface(
                                bus.get_object(BLUEZ_SERVICE_NAME, adapter),
                                GATT_MANAGER_IFACE)

 
    loop = GLib.MainLoop()

    logger.info('app path: '+ app.get_path())

    service_manager.RegisterApplication(app.get_path(), {},
                                        reply_handler=register_app_cb,
                                        error_handler=register_app_error_cb)
    
    setup_adv(logger)
    start_adv(logger)
    GLib.timeout_add_seconds(ADV_WATCHDOG_SECONDS, adv_watchdog, logger)

    # Run the loop
    try:
        loop.run()
    except KeyboardInterrupt:
        print("keyboard interrupt received")
    except Exception as e:
        print("Unexpected exception occurred: '{}'".format(str(e)))
    finally:
        loop.quit()

 
if __name__ == '__main__':
    
    import argparse
    parser = argparse.ArgumentParser(description='Moonboard bluetooth service')
    parser.add_argument('--debug',  action = "store_true")

    args = parser.parse_args()
    argsd=vars(args)

    logger = logging.getLogger('moonboard.ble')
    logger.setLevel(logging.DEBUG)
    logger.addHandler(logging.StreamHandler())

    if args.debug:
        logger.setLevel(logging.DEBUG)
    else:
        logger.setLevel(logging.INFO)

    main(logger,adapter='/org/bluez/hci0')
