"""One live popup per Windows user session and Claude session ID."""

import ctypes
from ctypes import wintypes
import hashlib
import os
import tempfile
from uuid import uuid4

CREATED_ALREADY = 183
EVENT_MODIFY_STATE = 2


def kernel():
    api = ctypes.WinDLL("kernel32", use_last_error=True)
    api.CreateEventW.argtypes = (ctypes.c_void_p, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR)
    api.CreateEventW.restype = wintypes.HANDLE
    api.OpenEventW.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR)
    api.OpenEventW.restype = wintypes.HANDLE
    api.SetEvent.argtypes = (wintypes.HANDLE,)
    api.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
    api.WaitForSingleObject.restype = wintypes.DWORD
    api.CloseHandle.argtypes = (wintypes.HANDLE,)
    return api


class PopupSession:
    def __init__(self, session_id):
        identity = os.path.normcase(tempfile.gettempdir()) + "\0" + session_id
        self.name = "Local\\ClaudeAskPopup_" + hashlib.sha256(identity.encode()).hexdigest()
        self.api = kernel()
        self.handle = None
        self.lifetime = self.name + "_" + uuid4().hex
        self.lifetime_handle = None

    def __enter__(self):
        handle = self.api.CreateEventW(None, True, False, self.name)
        error = ctypes.get_last_error()
        if not handle:
            raise ctypes.WinError(error)
        if error == CREATED_ALREADY:
            self.api.CloseHandle(handle)
            return None
        self.handle = handle
        self.lifetime_handle = self.api.CreateEventW(None, True, False, self.lifetime)
        if not self.lifetime_handle:
            error = ctypes.get_last_error()
            self.__exit__()
            raise ctypes.WinError(error)
        return self

    def __exit__(self, *_):
        if self.lifetime_handle:
            self.api.CloseHandle(self.lifetime_handle)
            self.lifetime_handle = None
        if self.handle:
            self.api.CloseHandle(self.handle)
            self.handle = None

    def cancelled(self):
        return self.api.WaitForSingleObject(self.handle, 0) == 0

    def cancel(self):
        handle = self.api.OpenEventW(EVENT_MODIFY_STATE, False, self.name)
        if not handle:
            return False
        try:
            return bool(self.api.SetEvent(handle))
        finally:
            self.api.CloseHandle(handle)
