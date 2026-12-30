"""Transient browser PTY attachments. Only attach to a validated existing hc terminal."""
import base64, fcntl, os, pty, secrets, select, struct, subprocess, sys, termios, threading, time
from .core import CoreError

# Child gets a controlling terminal before invoking hc; no shell interpolation.
CHILD = "import fcntl,os,sys,termios; fcntl.ioctl(0,termios.TIOCSCTTY,0); os.execv(sys.argv[1],sys.argv[1:])"
MAX_BUFFER=2*1024*1024
TTL=45
class Attachment:
    def __init__(self,binary,addr,scope,cols=80,rows=26):
        self.addr=addr;self.scope=scope;self.token=secrets.token_urlsafe(32);self.last=time.monotonic()
        self.lock=threading.RLock();self.buffer=bytearray();self.closed=False;self.reason=""
        master,slave=pty.openpty();self.fd=master
        try:
            fcntl.ioctl(slave,termios.TIOCSWINSZ,struct.pack("HHHH",rows,cols,0,0))
            self.proc=subprocess.Popen([sys.executable,"-c",CHILD,os.path.abspath(binary),"attach",addr],
                stdin=slave,stdout=slave,stderr=slave,start_new_session=True,env={**os.environ,"TERM":"xterm-256color"})
        except Exception:
            os.close(master);raise
        finally:os.close(slave)
        os.set_blocking(master,False)
        threading.Thread(target=self._reader,daemon=True).start()
    def _reader(self):
        while not self.closed:
            try:
                if not select.select([self.fd],[],[],0.25)[0]:continue
                with self.lock:
                    if self.closed:return
                    chunk=os.read(self.fd,65536)
                    if not chunk:break
                    if len(self.buffer)+len(chunk)>MAX_BUFFER:
                        self.close("Output buffer full; reconnect to refresh the terminal.");return
                    self.buffer.extend(chunk)
            except (OSError,ValueError):break
        self.close("Attachment ended. The Herdr session may still be running.")
    def read(self):
        with self.lock:
            self.last=time.monotonic()
            chunk=bytes(self.buffer[:65536]);del self.buffer[:len(chunk)]
            return {"data":base64.b64encode(chunk).decode("ascii"),"closed":self.closed and not self.buffer,"reason":self.reason}
    def write(self,value):
        with self.lock:
            if self.closed:raise CoreError("Terminal detached. Reconnect.")
            self.last=time.monotonic()
            try:
                if not select.select([],[self.fd],[],1)[1]:raise CoreError("Terminal busy; input not sent")
                n=os.write(self.fd,value)
                if n!=len(value):raise CoreError("Partial input; inspect terminal before retrying")
            except OSError as e:raise CoreError("Terminal input failed; inspect before retrying") from e
    def close(self,reason="Detached"):
        with self.lock:
            if self.closed:return
            self.closed=True;self.reason=reason
            try:os.close(self.fd)
            except OSError:pass
            # End only the local attach client, never hc kill or the agent.
            try:
                self.proc.terminate();self.proc.wait(timeout=0.5)
            except subprocess.TimeoutExpired:
                self.proc.kill();self.proc.wait(timeout=1)
            except OSError:pass

class Attachments:
    def __init__(self):
        self.lock=threading.RLock();self.items={}
    def sweep(self):
        with self.lock:
            for token,a in list(self.items.items()):
                if time.monotonic()-a.last>TTL:
                    a.close("Browser detached after inactivity");self.items.pop(token,None)
    def open(self,binary,addr,scope,cols,rows):
        self.sweep()
        with self.lock:
            if not binary:raise CoreError("hc is not installed")
            if any(not a.closed and a.addr==addr for a in self.items.values()):raise CoreError("This terminal is already attached in Onepiece World. Close the other view first.")
            if len(self.items)>=8:raise CoreError("Too many browser attachments")
            a=Attachment(binary,addr,scope,cols,rows);self.items[a.token]=a
            # A lost browser should not leave input ownership behind.
            def expire():
                while True:
                    time.sleep(5);self.sweep()
                    with self.lock:
                        if a.token not in self.items:return
            threading.Thread(target=expire,daemon=True).start()
            return a.token
    def get(self,token,addr,scope):
        if not isinstance(token,str):raise CoreError("Invalid attachment")
        with self.lock:
            a=self.items.get(token)
            if not a or (a.addr,a.scope)!=(addr,scope):raise CoreError("Attachment not found; reconnect")
            return a
    def close(self,token,addr,scope):
        a=self.get(token,addr,scope)
        with self.lock:self.items.pop(token,None)
        a.close()
    def active(self,addr):
        with self.lock:return any(a.addr==addr and not a.closed for a in self.items.values())
    def close_all(self):
        with self.lock:items=list(self.items.values());self.items.clear()
        for a in items:a.close()
