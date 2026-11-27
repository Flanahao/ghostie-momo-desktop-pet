"""Only uses Win32's last input timestamp; no key logging or application content."""
import os, ctypes

def idle_seconds():
    if os.name!="nt":return 0.
    from ctypes import wintypes as W
    class LASTINPUTINFO(ctypes.Structure):
        _fields_=[("cbSize",W.UINT),("dwTime",W.DWORD)]
    info=LASTINPUTINFO(ctypes.sizeof(LASTINPUTINFO),0)
    u=ctypes.WinDLL("user32",use_last_error=True)
    k=ctypes.WinDLL("kernel32",use_last_error=True)
    u.GetLastInputInfo.argtypes=[ctypes.POINTER(LASTINPUTINFO)]
    u.GetLastInputInfo.restype=W.BOOL
    k.GetTickCount.argtypes=[];k.GetTickCount.restype=W.DWORD
    if not u.GetLastInputInfo(ctypes.byref(info)):return 0.
    return ((k.GetTickCount()-info.dwTime)&0xFFFFFFFF)/1000
