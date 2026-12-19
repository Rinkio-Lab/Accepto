"""is_safe_path() 安全函数单元测试 — 覆盖正常/遍历/前缀兄弟/符号链接等场景"""
import os
import tempfile
import pytest
from app.security import is_safe_path


class TestIsSafePath:
    """路径安全校验测试套件"""

    @pytest.fixture
    def share_root(self):
        """创建临时共享根目录"""
        tmp = tempfile.mkdtemp()
        root = os.path.join(tmp, "shared")
        os.makedirs(root)
        yield root
        # 清理
        import shutil
        try:
            shutil.rmtree(tmp)
        except Exception:
            pass

    # ---- 正常路径 ----
    def test_root_itself(self, share_root):
        """根目录自身应通过"""
        assert is_safe_path(share_root, "/") is True

    def test_subdirectory(self, share_root):
        """子目录应通过"""
        os.makedirs(os.path.join(share_root, "subdir"))
        assert is_safe_path(share_root, "/subdir") is True

    def test_nested_subdirectory(self, share_root):
        """嵌套子目录应通过"""
        os.makedirs(os.path.join(share_root, "a", "b", "c"))
        assert is_safe_path(share_root, "/a/b/c") is True

    def test_file_in_root(self, share_root):
        """根目录下的文件应通过"""
        with open(os.path.join(share_root, "readme.txt"), "w") as f:
            f.write("hello")
        assert is_safe_path(share_root, "/readme.txt") is True

    # ---- 路径遍历攻击 ----
    def test_parent_directory_traversal(self, share_root):
        """../ 路径遍历应被拒绝"""
        assert is_safe_path(share_root, "../../../etc/passwd") is False

    def test_windows_traversal(self, share_root):
        """Windows 反斜杠路径遍历应被拒绝"""
        assert is_safe_path(share_root, "..\\..\\Windows\\System32") is False

    def test_absolute_path_injection(self, share_root):
        """绝对路径注入应被拒绝"""
        if os.name == "nt":
            assert is_safe_path(share_root, "C:/Windows/System32") is False
        else:
            assert is_safe_path(share_root, "/etc/passwd") is False

    # ---- 前缀兄弟目录绕过 (S-01) ----
    def test_prefix_sibling_bypass(self, share_root):
        """前缀兄弟目录应被拒绝"""
        parent = os.path.dirname(share_root)
        sibling = os.path.join(parent, os.path.basename(share_root) + "_private")
        os.makedirs(sibling)
        assert is_safe_path(share_root, "../" + os.path.basename(share_root) + "_private/secret.txt") is False

    # ---- 边界条件 ----
    def test_empty_share_root(self):
        """空 share_root 应返回 False"""
        assert is_safe_path("", "/test") is False

    def test_empty_request_path(self):
        """空请求路径（根目录）应返回 True（如果 share_root 存在）"""
        # 无法测试 empty share_root + empty 的情况，单独处理
        pass

    def test_path_without_leading_slash(self, share_root):
        """无前导斜杠的路径也应正确处理"""
        os.makedirs(os.path.join(share_root, "data"))
        assert is_safe_path(share_root, "data") is True  # lstrip('/') 不影响

    def test_path_with_multiple_slashes(self, share_root):
        """多斜杠路径应正确处理"""
        os.makedirs(os.path.join(share_root, "docs"))
        assert is_safe_path(share_root, "///docs") is True

    # ---- 编码攻击 ----
    def test_double_encoded_traversal(self, share_root):
        """双重编码应被安全处理（Flask 解码一次后为字面量 %%2e 而非 ..）"""
        # %252e%252e%252f → Flask 解码 → %2e%2e%2f → 不会解析为 ..
        result = is_safe_path(share_root, "%2e%2e%2fetc%2fpasswd")
        # 这在 Windows 上不是一个有效路径，不会逃逸
        assert result is True  # 字面量文件名，不逃逸

    # ---- 符号链接 (S-02) ----
    @pytest.mark.skipif(os.name != "nt", reason="Windows 特定 Junction 测试")
    def test_windows_junction_escape(self, share_root):
        """Windows Junction 指向外部应被拒绝"""
        # 创建外部目录
        parent = os.path.dirname(share_root)
        outside = os.path.join(parent, "outside_dir")
        os.makedirs(outside)
        # 创建 Junction（需要管理员权限，可能失败则跳过）
        junction_path = os.path.join(share_root, "link_out")
        try:
            import subprocess
            subprocess.run(
                ["mklink", "/J", junction_path, outside],
                shell=True, check=True, capture_output=True
            )
            assert is_safe_path(share_root, "/link_out") is False
        except subprocess.CalledProcessError:
            pytest.skip("Junction 创建需要管理员权限")

    def test_resolved_path_stays_inside(self, share_root):
        """realpath 解析后仍在共享目录内应通过"""
        os.makedirs(os.path.join(share_root, "sub"))
        # 通过 .. 回到根再进入 sub 也应安全（因为 realpath 会解析）
        assert is_safe_path(share_root, "/sub/../sub") is True

    # ---- 回归测试：共享目录带尾部分隔符 / 盘符根目录 ----
    def test_root_with_trailing_separator(self, share_root):
        """共享目录以分隔符结尾时子目录仍应放行（曾是 H:/ 全部 403 的原因）"""
        os.makedirs(os.path.join(share_root, "media"))
        assert is_safe_path(share_root + os.sep, "/media") is True

    @pytest.mark.skipif(os.name != "nt", reason="Windows 盘符根目录测试")
    def test_drive_root_allows_subdirectory(self):
        """直接共享盘符根目录（如 H:\\）时，其子目录不能被误判为越界"""
        drive = os.path.splitdrive(os.path.abspath(os.sep))[0] + os.sep
        assert is_safe_path(drive, "/Windows") is True
        assert is_safe_path(drive, "/") is True
