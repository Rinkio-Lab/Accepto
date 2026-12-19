"""文件属性探测测试 — 隐藏 / 系统 / 只读（跨平台）"""
import os
import sys
import tempfile

import pytest

from app.attributes import get_attributes, IS_WINDOWS


class TestFileAttributes:
    def _tmp_file(self):
        fd, path = tempfile.mkstemp(prefix="fattr_", suffix=".txt")
        os.close(fd)
        return path

    def test_returns_three_flags(self):
        path = self._tmp_file()
        try:
            attrs = get_attributes(path)
            assert set(attrs) == {"hidden", "system", "readonly"}
            assert all(isinstance(v, bool) for v in attrs.values())
            # 新建的普通文件不应带隐藏/系统属性
            assert attrs["hidden"] is False
            assert attrs["system"] is False
        finally:
            os.remove(path)

    @pytest.mark.skipif(not IS_WINDOWS, reason="仅 Windows 有文件属性位")
    def test_windows_hidden_and_system(self):
        path = self._tmp_file()
        try:
            ok = self._set_windows_attrs(path, 0x2 | 0x4)  # HIDDEN | SYSTEM
            if not ok:
                pytest.skip("当前文件系统不支持设置属性位")
            attrs = get_attributes(path)
            assert attrs["hidden"] is True
            assert attrs["system"] is True
        finally:
            self._set_windows_attrs(path, 0x80)  # NORMAL
            os.remove(path)

    @pytest.mark.skipif(IS_WINDOWS, reason="Windows 不按点文件判定隐藏")
    def test_posix_dotfile_hidden(self):
        tmpdir = tempfile.mkdtemp()
        path = os.path.join(tmpdir, ".hidden_file")
        with open(path, "w") as f:
            f.write("x")
        try:
            assert get_attributes(path)["hidden"] is True
        finally:
            os.remove(path)
            os.rmdir(tmpdir)

    def test_missing_path_is_safe(self):
        """路径不存在也不能抛异常，避免列表接口 500"""
        attrs = get_attributes(os.path.join(tempfile.gettempdir(), "不存在的文件_x9.txt"))
        assert attrs["hidden"] is False

    @staticmethod
    def _set_windows_attrs(path: str, flags: int) -> bool:
        import ctypes
        kernel32 = ctypes.windll.kernel32
        return bool(kernel32.SetFileAttributesW(str(path), flags))
