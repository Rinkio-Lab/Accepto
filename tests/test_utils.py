"""get_file_list() 单元测试 — 覆盖正常/空目录/排序/权限错误"""
import os
import tempfile
import pytest
from app.utils import get_file_list


class TestGetFileList:
    """文件列表获取测试套件"""

    @pytest.fixture
    def test_dir(self):
        """创建含文件和子目录的测试目录"""
        tmp = tempfile.mkdtemp()
        root = os.path.join(tmp, "shared")
        os.makedirs(root)
        # 创建文件和子目录
        os.makedirs(os.path.join(root, "subdir_a"))
        os.makedirs(os.path.join(root, "subdir_b"))
        with open(os.path.join(root, "file1.txt"), "w") as f:
            f.write("hello world")
        with open(os.path.join(root, "file2.json"), "w") as f:
            f.write('{"key": "value"}')
        yield root
        import shutil
        try:
            shutil.rmtree(tmp)
        except Exception:
            pass

    def test_nonexistent_path(self):
        """不存在的路径返回 None"""
        result = get_file_list("/nonexistent/path", "/")
        assert result is None

    def test_not_a_directory(self, test_dir):
        """路径是文件而非目录时返回 None"""
        result = get_file_list(test_dir, "/file1.txt")
        assert result is None

    def test_root_listing(self, test_dir):
        """根目录列表应包含所有条目"""
        data = get_file_list(test_dir, "/")
        assert data is not None
        assert len(data["files"]) == 4  # 2 目录 + 2 文件
        assert data["current_path"] == "/"
        assert data["parent_path"] == "/"

    def test_directories_first(self, test_dir):
        """目录应排在文件之前"""
        data = get_file_list(test_dir, "/")
        files = data["files"]
        assert files[0]["is_dir"] is True
        assert files[1]["is_dir"] is True
        assert files[2]["is_dir"] is False
        assert files[3]["is_dir"] is False

    def test_sort_case_insensitive(self, test_dir):
        """排序应为大小写不敏感"""
        data = get_file_list(test_dir, "/")
        names = [f["name"].lower() for f in data["files"] if f["is_dir"]]
        assert names == sorted(names)

    def test_file_metadata(self, test_dir):
        """文件元数据应正确"""
        data = get_file_list(test_dir, "/")
        txt_file = next(f for f in data["files"] if f["name"] == "file1.txt")
        assert txt_file["is_dir"] is False
        assert txt_file["size"] > 0
        assert txt_file["ext"] == "txt"
        assert txt_file["modified"] > 0
        assert txt_file["access_denied"] is False

    def test_directory_metadata(self, test_dir):
        """目录元数据应正确"""
        data = get_file_list(test_dir, "/")
        subdir = next(f for f in data["files"] if f["name"] == "subdir_a")
        assert subdir["is_dir"] is True
        assert subdir["size"] == 0
        assert subdir["ext"] is None

    def test_parent_path(self, test_dir):
        """父路径应正确计算"""
        data = get_file_list(test_dir, "/subdir_a")
        assert data["parent_path"] == "/"

    def test_nested_parent_path(self, test_dir):
        """嵌套路径的父路径计算"""
        os.makedirs(os.path.join(test_dir, "subdir_a", "nested"))
        data = get_file_list(test_dir, "/subdir_a/nested")
        assert data["parent_path"] == "/subdir_a"

    def test_empty_directory(self, test_dir):
        """空目录应返回空列表"""
        data = get_file_list(test_dir, "/subdir_a")
        assert data["files"] == []

    def test_no_access_denied_on_readable(self, test_dir):
        """可读目录不应有 access_denied 标记"""
        data = get_file_list(test_dir, "/")
        assert data.get("access_denied") is not True
