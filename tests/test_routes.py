"""Flask 路由集成测试 — 覆盖所有 API 端点的正常/错误场景"""
import os
import tempfile
import zipfile
import pytest
from app import create_app


class TestRoutes:
    """路由端到端测试套件"""

    @pytest.fixture
    def client(self):
        """创建 Flask 测试客户端"""
        tmp = tempfile.mkdtemp()
        share = os.path.join(tmp, "shared")
        os.makedirs(share)
        # 创建测试文件和目录
        os.makedirs(os.path.join(share, "subdir"))
        with open(os.path.join(share, "test.txt"), "w") as f:
            f.write("hello world")
        with open(os.path.join(share, "code.py"), "w") as f:
            f.write("print('hello')")
        with open(os.path.join(share, "image.jpg"), "w") as f:
            f.write("fake jpg data")
        # 创建测试 ZIP
        with zipfile.ZipFile(os.path.join(share, "test.zip"), "w") as zf:
            zf.writestr("inside.txt", "zipped content")

        app = create_app(share)
        app.config["TESTING"] = True

        with app.test_client() as c:
            yield c

        import shutil
        try:
            shutil.rmtree(tmp)
        except Exception:
            pass

    # ---- /api/list ----
    def test_list_root(self, client):
        resp = client.get("/api/list?path=/")
        assert resp.status_code == 200
        data = resp.get_json()
        assert "files" in data
        assert len(data["files"]) >= 3

    def test_list_subdir(self, client):
        resp = client.get("/api/list?path=/subdir")
        assert resp.status_code == 200
        data = resp.get_json()
        assert data["files"] == []

    def test_list_nonexistent(self, client):
        resp = client.get("/api/list?path=/nonexistent")
        assert resp.status_code == 404

    def test_list_traversal(self, client):
        resp = client.get("/api/list?path=../../../etc")
        assert resp.status_code == 403

    # ---- /api/download ----
    def test_download_file(self, client):
        resp = client.get("/api/download?path=/test.txt")
        assert resp.status_code == 200
        assert b"hello world" in resp.data

    def test_download_nonexistent(self, client):
        resp = client.get("/api/download?path=/nope.txt")
        assert resp.status_code == 404

    def test_download_traversal(self, client):
        resp = client.get("/api/download?path=../../../etc/passwd")
        assert resp.status_code == 403

    # ---- /api/preview ----
    def test_preview_text(self, client):
        resp = client.get("/api/preview?path=/test.txt")
        assert resp.status_code == 200
        assert b"hello world" in resp.data

    def test_preview_nonexistent(self, client):
        resp = client.get("/api/preview?path=/nope.txt")
        assert resp.status_code == 404

    def test_preview_traversal(self, client):
        resp = client.get("/api/preview?path=../../../etc/passwd")
        assert resp.status_code == 403

    # ---- /api/tree ----
    def test_tree_root(self, client):
        resp = client.get("/api/tree?path=/")
        assert resp.status_code == 200
        data = resp.get_json()
        assert "children" in data
        # 应包含 subdir（唯一子目录）
        names = [c["name"] for c in data["children"]]
        assert "subdir" in names

    def test_tree_subdir(self, client):
        resp = client.get("/api/tree?path=/subdir")
        assert resp.status_code == 200
        data = resp.get_json()
        assert data["children"] == []

    def test_tree_nonexistent(self, client):
        resp = client.get("/api/tree?path=/nonexistent")
        assert resp.status_code == 404

    def test_tree_excludes_files_by_default(self, client):
        """/api/tree 默认只返回目录，前端树默认不显示文件"""
        resp = client.get("/api/tree?path=/")
        data = resp.get_json()
        assert all(c["is_dir"] for c in data["children"])
        assert "test.txt" not in [c["name"] for c in data["children"]]

    def test_tree_include_files(self, client):
        """/api/tree?files=1 返回文件节点，带 ext 与 is_dir=False"""
        resp = client.get("/api/tree?path=/&files=1")
        data = resp.get_json()
        names = {c["name"]: c for c in data["children"]}
        assert "test.txt" in names
        assert names["test.txt"]["is_dir"] is False
        assert names["test.txt"]["ext"] == "txt"
        # 目录节点保持 is_dir=True
        assert names["subdir"]["is_dir"] is True

    def test_files_serves_inline(self, client):
        """/files/ 直链内联返回（HTML 预览依赖它以 text/html 打开）"""
        resp = client.get("/files/test.txt")
        assert resp.status_code == 200
        assert "text/" in resp.headers["Content-Type"]

    def test_preview_html_is_downloaded_not_rendered(self, client):
        """/api/preview 对 HTML 仍强制 text/plain，避免在应用同源下执行脚本"""
        html_path = os.path.join(client.application.config["SHARE_ROOT_PATH"], "page.html")
        with open(html_path, "w", encoding="utf-8") as f:
            f.write("<h1>hi</h1>")
        resp = client.get("/api/preview?path=/page.html")
        assert resp.status_code == 200
        assert resp.headers["Content-Type"].startswith("text/plain")

    def test_tree_traversal(self, client):
        resp = client.get("/api/tree?path=../../../etc")
        assert resp.status_code == 403

    # ---- /api/zip ----
    def test_zip_list(self, client):
        resp = client.get("/api/zip?path=/test.zip")
        assert resp.status_code == 200
        data = resp.get_json()
        assert len(data["children"]) >= 1

    def test_zip_bad_file(self, client):
        resp = client.get("/api/zip?path=/test.txt")
        assert resp.status_code == 400

    def test_zip_traversal(self, client):
        resp = client.get("/api/zip?path=../../../etc/test.zip")
        assert resp.status_code == 403

    # ---- /api/zip-download ----
    def test_zip_download(self, client):
        resp = client.get("/api/zip-download?path=/test.zip&inner=inside.txt")
        assert resp.status_code == 200
        assert b"zipped content" in resp.data

    def test_zip_download_traversal(self, client):
        resp = client.get("/api/zip-download?path=../../../etc/test.zip&inner=file.txt")
        assert resp.status_code == 403

    # ---- 首页 ----
    def test_index(self, client):
        resp = client.get("/")
        assert resp.status_code == 200
        assert b"LAN File Server" in resp.data


class TestWatchAndMounts:
    """SSE 有界流 + 多挂载点行为测试"""

    def test_watch_stream_is_bounded(self):
        """SSE 必须能自行结束，不能永久占用工作线程"""
        import time as time_mod
        from app import create_app
        from app import routes

        tmp = tempfile.mkdtemp()
        app = create_app(tmp)
        app.config["TESTING"] = True

        original = (routes.WATCH_INTERVAL_SECONDS, routes.WATCH_MAX_TICKS)
        routes.WATCH_INTERVAL_SECONDS = 0
        routes.WATCH_MAX_TICKS = 2
        try:
            with app.test_client() as c:
                started = time_mod.perf_counter()
                resp = c.get("/api/watch?path=/")
                elapsed = time_mod.perf_counter() - started
                assert resp.status_code == 200
                assert resp.mimetype == "text/event-stream"
                assert b"reconnect" in resp.data
                assert elapsed < 5
        finally:
            routes.WATCH_INTERVAL_SECONDS, routes.WATCH_MAX_TICKS = original
            import shutil
            shutil.rmtree(tmp, ignore_errors=True)

    def test_multi_root_root_lists_mounts(self):
        """多挂载点：根目录展示挂载点名称，与 /api/tree 保持一致"""
        from app import create_app

        parent = tempfile.mkdtemp()
        dir_a = os.path.join(parent, "alpha")
        dir_b = os.path.join(parent, "beta")
        os.makedirs(os.path.join(dir_a, "inner"))
        os.makedirs(dir_b)

        app = create_app({"alpha": dir_a, "beta": dir_b})
        app.config["TESTING"] = True
        try:
            with app.test_client() as c:
                data = c.get("/api/list?path=/").get_json()
                names = sorted(f["name"] for f in data["files"])
                assert names == ["alpha", "beta"]

                # 进入挂载点内部：此前会被拼成 <first_root>/alpha 而 404
                inner = c.get("/api/list?path=/alpha")
                assert inner.status_code == 200
                assert "inner" in [f["name"] for f in inner.get_json()["files"]]

                # 挂载点解析后仍受路径约束
                assert c.get("/api/list?path=/alpha/../../../etc").status_code == 403
        finally:
            import shutil
            shutil.rmtree(parent, ignore_errors=True)
