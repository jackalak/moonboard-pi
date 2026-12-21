import logging
import string

X_GRID_NAMES = string.ascii_uppercase[0:11]

def position_trans(p,num_rows):
    """convert led number (strip number) to moonboard grid """
    col= p//num_rows
    row= (p%num_rows) +1
    if col%2==1:
        row=(num_rows+1)-row
    return X_GRID_NAMES[col]+str(row)
    
def decode_problem_string(s, flags):
    # START/MOVES/TOP: the normal hold set (S, P/R/L/M/F, E).
    # START2/MOVES2/TOP2: the second hold set on a shared-LED wall (X, Y, Z),
    # sent only by the Board Lights app so those holds get their own colours.
    # An empty problem ("l##") clears the board.
    holds = {'START':[],'MOVES':[],'TOP':[],'START2':[],'MOVES2':[],'TOP2':[],'START3':[],'MOVES3':[],'TOP3':[], 'FLAGS':[flags]}

    if flags.find("M") != -1:
        num_rows = 12
    else:
        num_rows = 18

    kinds = {'S':'START', 'P':'MOVES', 'R':'MOVES', 'L':'MOVES', 'M':'MOVES', 'F':'MOVES',
             'E':'TOP', 'X':'START2', 'Y':'MOVES2', 'Z':'TOP2',
             'U':'START3', 'V':'MOVES3', 'W':'TOP3'}
    for h in s.split(','):
        h = h.strip()
        if len(h) < 2 or h[0] not in kinds or not h[1:].isdigit():
            continue
        n = int(h[1:])
        if n >= 11 * num_rows:
            continue
        holds[kinds[h[0]]].append(position_trans(n, num_rows))
    return holds

class UnstuffSequence():
    """
    hold sequence come separated in parts due to BLE packet size limitation
    this class serves to put different parts together
    """
    START = 'l#'
    STOP= '#'

    def __init__(self,logger=None):
        if logger is None:
            self.logger= logging
        else:
            self.logger=logger
        self.s=''
        self.started=False
        self.flags=''

    def process_bytes(self, ba):
        """ 
        process new incoming bytes and return if new problem is available. 
        handle some error due to multiple connected devices sending simoultaneously.
        """
        try:
            s = bytearray.fromhex(ba).decode('ascii')
        except ValueError as e:
            print(f"Bad hex data: {ba}. Error: {e}")
            return
        except UnicodeDecodeError as e:
            print(f"Non-ASCII data: {ba}. Error: {e}")
            return

        self.logger.debug("incoming bytes:"+repr(s))

        # Ignore anything that is not app text (e.g. a stray 0x07 byte).
        if not s or not s.isprintable():
            self.logger.debug('ignored non-text data')
            return None

        # Flags "~...*" come either on their own or glued to the front of a
        # problem in the same write ("~B*l#S4,...#"), depending on the phone.
        if s[0] == '~':
            end = s.find('*')
            if end == -1:
                self.logger.debug('ignored flags without closing *')
                return None
            self.flags = s[1:end]
            if 'M' in self.flags:
                self.logger.debug('MINI')
            if 'D' in self.flags:
                self.logger.debug('BothLights')
            s = s[end+1:]
            if not s:
                return None

        if s.startswith(self.START):
            # A new problem always starts over, dropping any half-received one.
            self.logger.debug('START')
            self.s = s[len(self.START):]
            self.started = True
        elif self.started:
            self.s += s
        else:
            self.logger.debug('error: data before start, ignored')
            return None

        if self.s.endswith(self.STOP):
            self.logger.debug('STOP')
            ret = self.s[:-1]
            self.reset()
            return ret
        return None

    def reset(self):
        self.s = ''
        self.started = False
